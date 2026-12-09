"""01-memrsi-mini: Minimal 1-hour reproduction of MemRSI (arXiv:2611.36706).

Runs:
1. E0 Baseline (naive append-only memory manager, State-only reader) on 10 dialogues & 20 fixed QAs.
2. MemRSI Recursive Policy-Harness Evolution with a STRICT evaluation ratchet (accept iff score > best).
3. Optional Unratcheted Control (blindly accepts every proposal without rollback) for side-by-side proof.

Usage:
    # 1) Zero-cost offline deterministic reproduction (<1s, zero dependencies):
    python3 main.py --mode mock

    # 2) Live Claude API reproduction (uses `claude-opus-5-5` via official `anthropic` SDK):
    python3 main.py --mode claude --rounds 3
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backends import ClaudeBackend, MockBackend
from evaluator import AgentBackend, EvaluationReport, evaluate_policy
from policy import MemoryPolicy, make_e0_baseline_policy, summarize_policy_diff

BUCKET_ORDER = [
    "current_state",
    "history_change",
    "temporal",
    "retraction",
    "invariant_detail",
]


def format_bucket_bar(report: EvaluationReport) -> str:
    parts = []
    for b in BUCKET_ORDER:
        stat = report.bucket_scores.get(b, {"passed": 0, "total": 0})
        parts.append(f"{b}={stat['passed']}/{stat['total']}")
    return " | ".join(parts)


def print_eval_summary(label: str, report: EvaluationReport) -> None:
    print(f"\n[{label}] {report.policy_version}: {report.score}/{report.total} ({report.accuracy:.1%})")
    print(f"  Policy  : {report.policy_description}")
    print(
        f"  Memory  : State={report.state_size} | History={report.history_size} | "
        f"ValidTx={report.valid_tx_count}/{report.total_tx_count}"
    )
    print(f"  Buckets : {format_bucket_bar(report)}")
    wrongs = report.wrong_questions()
    if wrongs:
        sample = ", ".join(f"{w.qid}({w.bucket})" for w in wrongs[:8])
        more = f" ... (+{len(wrongs) - 8})" if len(wrongs) > 8 else ""
        print(f"  Missed  : {sample}{more}")
    else:
        print("  Missed  : (none — 20/20 perfect recall!)")


def run_experiment(
    backend: AgentBackend,
    rounds: int,
    compare_unratcheted: bool,
    output_path: Path | None,
    top_k: int | None = None,
) -> dict[str, Any]:
    ret_label = f"top_k={top_k}" if top_k is not None else "full_dump"
    print("=" * 78)
    print(f"MemRSI Mini Reproduction (01-memrsi-mini) | backend={backend.name} | retrieval={ret_label} | rounds={rounds}")
    print("=" * 78)

    # --- Step 1: E0 Baseline ---
    e0_policy = make_e0_baseline_policy()
    e0_eval = evaluate_policy(e0_policy, backend, top_k=top_k)
    print_eval_summary("BASELINE", e0_eval)

    best_policy: MemoryPolicy = e0_policy
    best_eval: EvaluationReport = e0_eval
    accepted_gen = 0

    ratchet_history: list[dict[str, Any]] = []
    unratcheted_policy: MemoryPolicy = e0_policy
    unratcheted_trajectory: list[dict[str, Any]] = [
        {"round": 0, "version": "E0", "score": e0_eval.score, "accuracy": round(e0_eval.accuracy, 4)}
    ]
    ratchet_trajectory: list[dict[str, Any]] = [
        {"round": 0, "version": "E0", "score": e0_eval.score, "accuracy": round(e0_eval.accuracy, 4)}
    ]

    # --- Step 2: Recursive Evolution Loop with Strict Ratchet ---
    for r in range(1, rounds + 1):
        print("\n" + "-" * 78)
        print(f"Evolution Round {r}/{rounds} (current frontier: {best_policy.version} @ {best_eval.score}/{best_eval.total})")

        proposal = backend.propose_policy_revision(
            round_idx=r,
            best_policy=best_policy,
            best_eval=best_eval,
            prior_attempts=ratchet_history,
        )
        hypothesis = str(proposal.get("hypothesis", "(no hypothesis)"))
        targeted_bucket = str(proposal.get("targeted_bucket", "unknown"))
        description = str(proposal.get("description", f"Round {r} candidate"))
        patch = proposal.get("patch", {})

        cand_version = f"E{accepted_gen + 1}_cand_r{r}"
        cand_policy = best_policy.apply_patch(cand_version, description, patch)
        diffs = summarize_policy_diff(best_policy, cand_policy)

        print(f"  Target Bucket : {targeted_bucket}")
        print(f"  Hypothesis    : {hypothesis}")
        print("  Policy Diff   :")
        for d in diffs:
            print(f"    * {d}")

        cand_eval = evaluate_policy(cand_policy, backend, top_k=top_k)
        delta = cand_eval.score - best_eval.score
        accepted = cand_eval.score > best_eval.score

        if accepted:
            accepted_gen += 1
            promoted_version = f"E{accepted_gen}"
            cand_policy.version = promoted_version
            cand_eval.policy_version = promoted_version
            best_policy = cand_policy
            best_eval = cand_eval
            verdict = f"ACCEPT (+{delta} -> new frontier {promoted_version}: {best_eval.score}/{best_eval.total})"
        else:
            verdict = (
                f"REJECT & ROLLBACK (cand={cand_eval.score}/{cand_eval.total}, "
                f"delta={delta:+d} <= 0; stay on {best_policy.version}={best_eval.score}/{best_eval.total})"
            )

        print_eval_summary("CANDIDATE", cand_eval)
        print(f"  >>> RATCHET VERDICT: {verdict}")

        attempt_record = {
            "round": r,
            "targeted_bucket": targeted_bucket,
            "hypothesis": hypothesis,
            "description": description,
            "diff": diffs,
            "candidate_score": cand_eval.score,
            "best_score_before": best_eval.score - delta if accepted else best_eval.score,
            "delta": delta,
            "accepted": accepted,
            "resulting_frontier_version": best_policy.version,
            "resulting_frontier_score": best_eval.score,
            "bucket_scores": cand_eval.bucket_scores,
        }
        ratchet_history.append(attempt_record)
        ratchet_trajectory.append(
            {
                "round": r,
                "version": best_policy.version,
                "score": best_eval.score,
                "accuracy": round(best_eval.accuracy, 4),
                "candidate_score": cand_eval.score,
                "accepted": accepted,
            }
        )

        # Control group: blindly accept the same patch without rollback.
        if compare_unratcheted:
            unratcheted_policy = unratcheted_policy.apply_patch(f"U{r}", description, patch)
            unratcheted_eval = evaluate_policy(unratcheted_policy, backend, top_k=top_k)
            unratcheted_trajectory.append(
                {
                    "round": r,
                    "version": f"U{r}",
                    "score": unratcheted_eval.score,
                    "accuracy": round(unratcheted_eval.accuracy, 4),
                }
            )

        if best_eval.score == best_eval.total and r < rounds:
            print(f"\nReached 20/20 perfect score at Round {r} ({best_policy.version}); stopping early.")
            break

    # --- Step 3: Summary Comparison Table ---
    accepted_count = sum(1 for h in ratchet_history if h["accepted"])
    rejected_count = len(ratchet_history) - accepted_count

    print("\n" + "=" * 78)
    print("FINAL SUMMARY: E0 Baseline vs. Unratcheted Control vs. MemRSI Ratchet")
    print("=" * 78)
    print(f"E0 Baseline         : {e0_eval.score:2d}/{e0_eval.total} ({e0_eval.accuracy:.1%})")
    print(
        f"MemRSI Ratchet Best : {best_eval.score:2d}/{best_eval.total} ({best_eval.accuracy:.1%}) "
        f"[frontier={best_policy.version}, accepted={accepted_count}, rejected={rejected_count}]"
    )
    if compare_unratcheted:
        last_u = unratcheted_trajectory[-1]
        min_u = min(unratcheted_trajectory[1:], key=lambda x: x["score"]) if len(unratcheted_trajectory) > 1 else last_u
        print(
            f"Unratcheted Control : final={last_u['score']:2d}/{e0_eval.total} ({last_u['accuracy']:.1%}), "
            f"worst_dip={min_u['score']:2d}/{e0_eval.total} at Round {min_u['round']}"
        )

    print("\nRound-by-Round Trajectory:")
    header = f"{'Round':<6} | {'Cand':<6} | {'Decision':<10} | {'Ratchet Frontier':<18}"
    if compare_unratcheted:
        header += f" | {'Unratcheted':<12}"
    print(header)
    print("-" * len(header))
    for i, rt in enumerate(ratchet_trajectory):
        frontier_col = f"{rt['version']} ({rt['score']}/20)"
        if rt["round"] == 0:
            cand_col = f"{rt['score']}/20"
            row = f"{'R0':<6} | {cand_col:<6} | {'BASE':<10} | {frontier_col:<18}"
        else:
            dec = "ACCEPT" if rt["accepted"] else "ROLLBACK"
            cand_col = f"{rt['candidate_score']}/20"
            row = f"{'R' + str(rt['round']):<6} | {cand_col:<6} | {dec:<10} | {frontier_col:<18}"
        if compare_unratcheted and i < len(unratcheted_trajectory):
            ut = unratcheted_trajectory[i]
            u_col = f"{ut['version']} ({ut['score']}/20)"
            row += f" | {u_col:<12}"
        print(row)

    print("\nBucket Progression (E0 -> Final Ratchet Frontier):")
    for b in BUCKET_ORDER:
        b0 = e0_eval.bucket_scores[b]
        bf = best_eval.bucket_scores[b]
        print(f"  - {b:<18}: {b0['passed']}/{b0['total']} -> {bf['passed']}/{bf['total']}")

    artifact: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "backend": backend.name,
        "rounds_requested": rounds,
        "e0_eval": e0_eval.to_dict(),
        "final_best_policy": best_policy.to_dict(),
        "final_best_eval": best_eval.to_dict(),
        "ratchet_history": ratchet_history,
        "ratchet_trajectory": ratchet_trajectory,
        "unratcheted_trajectory": unratcheted_trajectory if compare_unratcheted else None,
    }
    if isinstance(backend, ClaudeBackend):
        artifact["token_usage"] = backend.token_usage
        print(f"\nClaude Token Usage: {backend.token_usage}")

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSaved full trace to: {output_path}")

    return artifact


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="01-memrsi-mini: Minimal MemRSI reproduction")
    parser.add_argument(
        "--mode",
        choices=["mock", "claude"],
        default="mock",
        help="Execution backend: 'mock' (offline zero-cost deterministic) or 'claude' (live Anthropic SDK).",
    )
    parser.add_argument(
        "--model",
        default="claude-opus-5-5",
        help="Claude model ID when --mode claude (default: claude-opus-5-5).",
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=None,
        help="Number of recursive evolution rounds (default: 5 for mock, 3 for claude).",
    )
    parser.add_argument(
        "--compare-unratcheted",
        action="store_true",
        default=None,
        help="Also run the unratcheted control trajectory (default: on for mock, off for claude to save tokens).",
    )
    parser.add_argument(
        "--no-unratcheted",
        action="store_true",
        help="Disable the unratcheted control trajectory.",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=None,
        help="Restrict Frozen Reader to BM25 Top-K retrieved memories per question (e.g. --top-k 2 or 3). Omit for full dump.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Path to write JSON run trace (default: runs/latest_<mode>.json).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    rounds = args.rounds if args.rounds is not None else (5 if args.mode == "mock" else 3)
    if args.no_unratcheted:
        compare_unratcheted = False
    elif args.compare_unratcheted:
        compare_unratcheted = True
    else:
        compare_unratcheted = args.mode == "mock"

    backend: AgentBackend = MockBackend() if args.mode == "mock" else ClaudeBackend(model=args.model)
    suffix = f"{args.mode}_topk{args.top_k}" if args.top_k is not None else args.mode
    default_out = Path(__file__).resolve().parent / "runs" / f"latest_{suffix}.json"
    out_path = args.output if args.output is not None else default_out

    run_experiment(
        backend=backend,
        rounds=rounds,
        compare_unratcheted=compare_unratcheted,
        output_path=out_path,
        top_k=args.top_k,
    )


if __name__ == "__main__":
    main()
