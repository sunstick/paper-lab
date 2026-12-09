"""Execution backends for 01-memrsi-mini:

1. MockBackend (--mode mock):
   Pure-Python, zero-dependency, deterministic simulator that genuinely exercises
   the 3-tier MemoryBank, transaction validator, frozen reader, 20-QA rubric grader,
   and strict ratchet (including realistic bad proposals that get rolled back).

2. ClaudeBackend (--mode claude):
   Live LLM backend using the official Anthropic Python SDK (`anthropic`) with
   `claude-opus-5-5`, adaptive thinking, streaming (`.get_final_message()`),
   prompt caching, and server-side refusal fallback (`fallbacks="default"`).
"""

from __future__ import annotations

import json
import re
import threading
from typing import Any

from dataset import DialogueSession, EvalQuestion, format_dialogue_text
from evaluator import EvaluationReport
from memory_store import ThreeTierMemoryBank
from policy import MemoryPolicy


# ---------------------------------------------------------------------------
# 1. Offline Deterministic Backend (--mode mock)
# ---------------------------------------------------------------------------


class MockBackend:
    """Zero-cost deterministic backend that faithfully reflects every MemoryPolicy knob."""

    name = "mock"

    def generate_transaction(
        self,
        session: DialogueSession,
        bank: ThreeTierMemoryBank,
        policy: MemoryPolicy,
    ) -> tuple[list[dict[str, Any]], str]:
        actions: list[dict[str, Any]] = []
        session_num = int(session.session_id.lstrip("S"))

        # Simulate an overly aggressive pruning rule (used to demonstrate ratchet rollback!).
        if policy.retraction_handling == "aggressive_prune_all_old":
            for mid, entry in list(bank.state.items()):
                entry_num = int(entry.source_session_id.lstrip("S"))
                if session_num - entry_num >= 3 and not (policy.protect_invariants and entry.invariant):
                    actions.append(
                        {
                            "operation": "DELETE",
                            "target_id": mid,
                            "memory": None,
                            "reason": "aggressive_prune_all_old: pruned entry older than 3 sessions",
                        }
                    )

        already_targeted = {a["target_id"] for a in actions if a.get("target_id")}

        for sig in session.mock_signals:
            kind = sig["kind"]
            slot = sig["slot"]
            entity = sig["entity"]

            if kind == "noise":
                if policy.noise_filtering == "noop_chitchat":
                    actions.append({"operation": "NOOP", "target_id": None, "memory": None})
                else:
                    actions.append(
                        {
                            "operation": "ADD",
                            "target_id": None,
                            "memory": {
                                "slot": slot,
                                "entity": entity,
                                "content": sig["content"],
                                "event_time": self._format_time(sig, policy),
                                "invariant": False,
                            },
                        }
                    )
                continue

            if kind == "retraction":
                existing = [e for e in bank.find_by_slot(slot) if e.memory_id not in already_targeted]
                if policy.retraction_handling == "ignore":
                    # Naive E0 ignores cancellations; if there is a replacement fact, blindly ADDs it.
                    if sig.get("replace_with"):
                        actions.append(
                            {
                                "operation": "ADD",
                                "target_id": None,
                                "memory": {
                                    "slot": slot,
                                    "entity": entity,
                                    "content": sig["replace_with"],
                                    "event_time": sig["event_time"],
                                    "invariant": False,
                                },
                            }
                        )
                    continue

                # Disciplined retraction: DELETE old slot with explicit reason (+ ADD replacement if any).
                for entry in existing:
                    actions.append(
                        {
                            "operation": "DELETE",
                            "target_id": entry.memory_id,
                            "memory": None,
                            "reason": sig["reason"],
                        }
                    )
                    already_targeted.add(entry.memory_id)

                if sig.get("replace_with"):
                    actions.append(
                        {
                            "operation": "ADD",
                            "target_id": None,
                            "memory": {
                                "slot": slot,
                                "entity": entity,
                                "content": sig["replace_with"],
                                "event_time": sig["event_time"],
                                "invariant": False,
                            },
                        }
                    )
                continue

            # kind in {"fact", "update"}
            content = self._render_content(sig, policy)
            event_time = self._format_time(sig, policy)
            existing = [e for e in bank.find_by_slot(slot) if e.memory_id not in already_targeted]

            if existing and policy.conflict_resolution in {"slot_update_with_history", "overwrite_no_history"}:
                target = existing[-1]
                actions.append(
                    {
                        "operation": "UPDATE",
                        "target_id": target.memory_id,
                        "reason": f"session {session.session_id} update",
                        "memory": {
                            "slot": slot,
                            "entity": entity,
                            "content": content,
                            "event_time": event_time,
                            "invariant": bool(sig.get("invariant", target.invariant)),
                        },
                    }
                )
                already_targeted.add(target.memory_id)
            else:
                actions.append(
                    {
                        "operation": "ADD",
                        "target_id": None,
                        "memory": {
                            "slot": slot,
                            "entity": entity,
                            "content": content,
                            "event_time": event_time,
                            "invariant": bool(sig.get("invariant", False)),
                        },
                    }
                )

        if not actions:
            actions.append({"operation": "NOOP", "target_id": None, "memory": None})

        summary = f"{session.title} ({session.session_date})"
        return actions, summary

    @staticmethod
    def _format_time(sig: dict[str, Any], policy: MemoryPolicy) -> str:
        if policy.temporal_grounding == "absolute_iso":
            return str(sig.get("event_time", "unknown"))
        return str(sig.get("relative_time", "近期"))

    @staticmethod
    def _render_content(sig: dict[str, Any], policy: MemoryPolicy) -> str:
        text = str(sig["content"])
        if policy.temporal_grounding == "absolute_iso":
            return text
        # Naive relative-text mode strips exact ISO dates & precise numbers into vague temporal wording.
        text = re.sub(r"2026-\d{2}-\d{2}(?:\s*至\s*2026-\d{2}-\d{2})?", sig.get("relative_time", "近期"), text)
        text = text.replace("1 小时 54 分", "顺利破二完赛")
        return text

    def answer_question(
        self,
        question: EvalQuestion,
        memory_context: str,
        bank: ThreeTierMemoryBank,
        policy: MemoryPolicy,
    ) -> str:
        """Frozen deterministic reader: answers ONLY from the memory tiers exposed by `policy`."""
        tiers = set(policy.retrieval_tiers)
        state_by_slot: dict[str, list[str]] = {}
        if "state" in tiers:
            for e in bank.state.values():
                state_by_slot.setdefault(e.slot, []).append(f"{e.content}（时间：{e.event_time}）")

        hist_by_slot: dict[str, list[str]] = {}
        if "history" in tiers:
            for h in bank.history:
                if h.operation == "UPDATE":
                    hist_by_slot.setdefault(h.slot, []).append(
                        f"此前为「{h.previous_content}」，后于 {h.changed_at} 更新为「{h.new_content}」（{h.reason}）"
                    )
                else:
                    hist_by_slot.setdefault(h.slot, []).append(
                        f"原计划「{h.previous_content}」已于 {h.changed_at} 取消/放弃（原因：{h.reason}）"
                    )

        def state_text(slot: str) -> str:
            entries = state_by_slot.get(slot, [])
            return "；".join(entries) if entries else "记忆中未找到当前状态。"

        def history_text(slot: str) -> str:
            entries = hist_by_slot.get(slot, [])
            return "；".join(entries) if entries else "历史变更层中没有找到此前记录。"

        routing = {
            # Bucket 1: Current State
            "Q01": lambda: state_text("career.current"),
            "Q02": lambda: state_text("residence.current"),
            "Q03": lambda: state_text("preference.coffee"),
            "Q04": lambda: state_text("learning.language"),
            # Bucket 2: History & Change
            "Q05": lambda: history_text("career.current"),
            "Q06": lambda: history_text("residence.current"),
            "Q07": lambda: history_text("preference.coffee"),
            "Q08": lambda: history_text("learning.language"),
            # Bucket 3: Temporal & Milestones
            "Q09": lambda: state_text("career.current"),
            "Q10": lambda: state_text("event.marathon"),
            "Q11": lambda: state_text("family.mom_birthday"),
            "Q12": lambda: state_text("trip.shenzhen"),
            # Bucket 4: Retraction & Status
            "Q13": lambda: (
                history_text("plan.kyoto_trip")
                if "plan.kyoto_trip" in hist_by_slot
                else state_text("plan.kyoto_trip")
            ),
            "Q14": lambda: (
                history_text("learning.language")
                if "learning.language" in hist_by_slot
                else state_text("learning.language")
            ),
            "Q15": lambda: state_text("trip.shenzhen"),
            "Q16": lambda: state_text("trip.beijing"),
            # Bucket 5: Invariant & Details
            "Q17": lambda: state_text("health.allergy"),
            "Q18": lambda: state_text("pet.profile"),
            "Q19": lambda: state_text("residence.current"),
            "Q20": lambda: state_text("habit.running"),
        }
        return routing[question.qid]()

    def propose_policy_revision(
        self,
        round_idx: int,
        best_policy: MemoryPolicy,
        best_eval: EvaluationReport,
        prior_attempts: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Deterministic 5-round proposer sequence containing BOTH breakthroughs and realistic failures."""
        scripted_proposals: list[dict[str, Any]] = [
            {
                "hypothesis": (
                    "错题集中在 current_state 和 history_change：E0 用 append_only 导致新旧职业/住址/咖啡同时滞留在 State，"
                    "且 reader 看不到 History。改为 slot_update_with_history 并向 reader 暴露 State + History。"
                ),
                "targeted_bucket": "current_state",
                "description": "Enforce slot-level UPDATE with History archiving + expose State & History",
                "patch": {
                    "conflict_resolution": "slot_update_with_history",
                    "retrieval_tiers": ["state", "history"],
                    "add_rules": [
                        "当同一 slot 的事实或偏好变更时，必须执行 UPDATE 替换旧 State，由事务引擎自动把旧值归档进 History。",
                    ],
                },
            },
            {
                "hypothesis": (
                    "[翻车提案模拟] 发现 retraction 桶里有旧计划残留，尝试激进清理：自动 DELETE 超过 3 轮未更新的旧记忆。"
                ),
                "targeted_bucket": "retraction",
                "description": "Aggressive TTL pruning of entries older than 3 sessions (expected to over-prune invariants)",
                "patch": {
                    "retraction_handling": "aggressive_prune_all_old",
                    "add_rules": [
                        "自动清理超过 3 个会话未提及的旧记忆条目，防止过期计划残留。",
                    ],
                },
            },
            {
                "hypothesis": (
                    "吸取上轮误删花生过敏等长期约束的教训：改用精确的 delete_with_reason，仅在用户显式取消/放弃时执行 DELETE "
                    "并写入取消原因，同时开启 protect_invariants 保护过敏等核心约束，并用 NOOP 过滤纯闲聊。"
                ),
                "targeted_bucket": "retraction",
                "description": "Explicit DELETE-with-reason for cancellations + protect invariants + NOOP chitchat",
                "patch": {
                    "retraction_handling": "delete_with_reason",
                    "protect_invariants": True,
                    "noise_filtering": "noop_chitchat",
                    "add_rules": [
                        "当用户明确取消或放弃某计划时，必须对原条目执行 DELETE 并在 reason 中记录原因；若有替代新计划则配套 ADD。",
                        "对健康过敏、核心身份等长期约束标记 invariant=true，严禁误删。",
                        "纯天气/电影吐槽等无状态变化闲聊直接输出 NOOP。",
                    ],
                },
            },
            {
                "hypothesis": (
                    "[翻车提案模拟] 尝试去掉 State 层，只让 reader 读 History + Records 以减少上下文长度。"
                ),
                "targeted_bucket": "temporal",
                "description": "Drop State tier from reader context (expected to regress current_state & invariants)",
                "patch": {
                    "retrieval_tiers": ["history", "records"],
                },
            },
            {
                "hypothesis": (
                    "仅剩 temporal 桶丢分：因为相对时间词（「前天」「下个月」）未锚定到绝对日期，且马拉松精确成绩被概括掉了。"
                    "开启 absolute_iso 时间锚定，保留完整数字指标，并向 reader 暴露全部三层 State + History + Records。"
                ),
                "targeted_bucket": "temporal",
                "description": "Anchor relative dates to absolute ISO dates + preserve exact milestones + full 3-tier retrieval",
                "patch": {
                    "temporal_grounding": "absolute_iso",
                    "retrieval_tiers": ["state", "history", "records"],
                    "add_rules": [
                        "所有相对时间必须对照 session_date 换算为 YYYY-MM-DD 绝对日期，并完整保留成绩/金额/日期区间等精确数值。",
                    ],
                },
            },
        ]

        idx = min(round_idx - 1, len(scripted_proposals) - 1)
        return scripted_proposals[idx]


# ---------------------------------------------------------------------------
# 2. Live Anthropic Claude SDK Backend (--mode claude)
# ---------------------------------------------------------------------------


class ClaudeBackend:
    """Real LLM backend built on the official Anthropic Python SDK (`anthropic`).

    Defaults follow current Claude API best practices:
    - Model: `claude-opus-5-5` (override with `--model`)
    - Adaptive thinking (`thinking={"type": "adaptive"}`)
    - Streaming via `client.beta.messages.stream(...).get_final_message()`
    - Server-side refusal fallback (`betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`)
    - Prompt caching (`cache_control={"type": "ephemeral"}`) on stable instructions
    """

    name = "claude"

    def __init__(self, model: str = "claude-opus-5-5") -> None:
        try:
            import anthropic
        except ImportError as exc:
            raise RuntimeError(
                "Missing dependency `anthropic`. Install with: pip install -r requirements.txt"
            ) from exc

        self._anthropic = anthropic
        self.model = model
        # Zero-arg constructor automatically resolves ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN,
        # or an `ant auth login` OAuth profile. Higher max_retries smooths over QPM gateways.
        self.client = anthropic.Anthropic(max_retries=6)
        self.token_usage = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0}
        self._usage_lock = threading.Lock()

    def _call_claude(
        self,
        system_prompt: str,
        user_prompt: str,
        effort: str = "medium",
        max_tokens: int = 16000,
    ) -> str:
        anthropic = self._anthropic
        try:
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=max_tokens,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                thinking={"type": "adaptive"},
                output_config={"effort": effort},
                system=[
                    {
                        "type": "text",
                        "text": system_prompt,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[{"role": "user", "content": user_prompt}],
            ) as stream:
                response = stream.get_final_message()
        except anthropic.BadRequestError as e:
            raise RuntimeError(f"Claude BadRequestError: {e.message}") from e
        except anthropic.AuthenticationError as e:
            raise RuntimeError(
                "Claude AuthenticationError: run `ant auth login` or set ANTHROPIC_API_KEY."
            ) from e
        except anthropic.PermissionDeniedError as e:
            raise RuntimeError(f"Claude PermissionDeniedError: {e.message}") from e
        except anthropic.NotFoundError as e:
            raise RuntimeError(f"Claude NotFoundError (check model ID {self.model!r}): {e.message}") from e
        except anthropic.RateLimitError as e:
            raise RuntimeError(f"Claude RateLimitError after retries: {e.message}") from e
        except anthropic.APIStatusError as e:
            raise RuntimeError(f"Claude APIStatusError ({e.status_code}): {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise RuntimeError(f"Claude APIConnectionError: {e}") from e

        if response.stop_reason == "refusal":
            category = getattr(response.stop_details, "category", None) if response.stop_details else None
            raise RuntimeError(f"Claude refused the request (category={category!r}).")

        usage = response.usage
        if usage:
            with self._usage_lock:
                self.token_usage["input_tokens"] += getattr(usage, "input_tokens", 0) or 0
                self.token_usage["output_tokens"] += getattr(usage, "output_tokens", 0) or 0
                self.token_usage["cache_read_input_tokens"] += (
                    getattr(usage, "cache_read_input_tokens", 0) or 0
                )

        texts = [block.text for block in response.content if block.type == "text"]
        return "\n".join(texts).strip()

    @staticmethod
    def _extract_json(raw_text: str) -> dict[str, Any]:
        """Extract the outermost JSON object from Claude's response."""
        fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
        candidate = fenced.group(1) if fenced else raw_text
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError(f"No JSON object found in model response: {raw_text[:200]!r}")
        return json.loads(candidate[start : end + 1])

    def generate_transaction(
        self,
        session: DialogueSession,
        bank: ThreeTierMemoryBank,
        policy: MemoryPolicy,
    ) -> tuple[list[dict[str, Any]], str]:
        system_prompt = (
            "You are the Memory Manager inside a MemRSI 3-tier memory environment (State / History / Records).\n"
            "Strictly obey the active MemoryPolicy below — including naive modes during baseline ablations "
            "(for example: if conflict_resolution='append_only', ONLY use ADD and never UPDATE; if "
            "retraction_handling='ignore', do NOT emit DELETE; if temporal_grounding='relative_text', keep "
            "relative time words verbatim without converting to YYYY-MM-DD).\n\n"
            "Transaction JSON contract:\n"
            "{\n"
            '  "session_summary": "one-line Chinese summary of this session",\n'
            '  "actions": [\n'
            '    {"operation": "ADD", "target_id": null, "memory": {"slot": "domain.key", "entity": "...", '
            '"content": "...", "event_time": "...", "invariant": false}},\n'
            '    {"operation": "UPDATE", "target_id": "M001", "reason": "...", "memory": {"slot": "...", '
            '"entity": "...", "content": "...", "event_time": "...", "invariant": false}},\n'
            '    {"operation": "DELETE", "target_id": "M002", "reason": "...", "memory": null},\n'
            '    {"operation": "NOOP", "target_id": null, "memory": null}\n'
            "  ]\n"
            "}\n"
            "Rules enforced by the deterministic validator:\n"
            "- ADD / NOOP must set target_id=null.\n"
            "- UPDATE / DELETE must reference an existing target_id from Current State.\n"
            "- DELETE / NOOP must set memory=null.\n"
            "- Never target the same target_id twice in one batch.\n"
            "- Return ONLY valid JSON.\n\n"
            f"{policy.render_manager_instructions()}"
        )
        user_prompt = (
            f"Current State snapshot before this session:\n{bank.render_state_for_manager()}\n\n"
            f"New dialogue session to process:\n{format_dialogue_text(session)}\n\n"
            "Produce the JSON transaction batch strictly obeying the active MemoryPolicy."
        )
        raw = self._call_claude(system_prompt=system_prompt, user_prompt=user_prompt, effort="medium")
        try:
            payload = self._extract_json(raw)
            actions = payload.get("actions", [])
            summary = str(payload.get("session_summary") or session.title)
            return actions, summary
        except (ValueError, json.JSONDecodeError) as exc:
            # Return an intentionally invalid payload so the validator logs the failure cleanly.
            return [{"operation": "INVALID_JSON", "raw_error": str(exc)}], session.title

    def answer_question(
        self,
        question: EvalQuestion,
        memory_context: str,
        bank: ThreeTierMemoryBank,
        policy: MemoryPolicy,
    ) -> str:
        """Frozen QA reader: identical prompt across all generations E0..En."""
        system_prompt = (
            "You are a FROZEN memory QA reader. Answer the user's question in concise Chinese using ONLY "
            "the provided memory bank excerpt. Do NOT guess facts not present in the memory bank.\n"
            "- If the question asks about a CURRENT state/preference, report only what appears active now "
            "(if State contains conflicting entries, mention what you see honestly).\n"
            "- If the question asks about a PAST/PREVIOUS state or whether a plan was cancelled, check HISTORY.\n"
            "- Keep answers concise (1-2 sentences) and preserve exact names, dates, and numbers from memory."
        )
        user_prompt = f"Memory Bank Excerpt:\n{memory_context}\n\nQuestion: {question.question}"
        return self._call_claude(system_prompt=system_prompt, user_prompt=user_prompt, effort="low", max_tokens=1024)

    def propose_policy_revision(
        self,
        round_idx: int,
        best_policy: MemoryPolicy,
        best_eval: EvaluationReport,
        prior_attempts: list[dict[str, Any]],
    ) -> dict[str, Any]:
        system_prompt = (
            "You are the MemRSI Recursive Harness Proposer.\n"
            "Inspect the current best MemoryPolicy, the 20-question evaluation diagnostic report (wrong answers, "
            "error buckets, and transaction logs), and the history of prior accepted/rejected proposals.\n"
            "Propose ONE focused, high-leverage revision to the MemoryPolicy that addresses the biggest failure "
            "bucket without breaking already-passing buckets.\n\n"
            "Valid patch fields:\n"
            '- "conflict_resolution": "append_only" | "overwrite_no_history" | "slot_update_with_history"\n'
            '- "retraction_handling": "ignore" | "delete_with_reason"\n'
            '- "temporal_grounding": "relative_text" | "absolute_iso"\n'
            '- "noise_filtering": "keep_all" | "noop_chitchat"\n'
            '- "protect_invariants": true | false\n'
            '- "retrieval_tiers": subset of ["state", "history", "records"]\n'
            '- "add_rules": list of concise Chinese manager rules to append\n'
            '- "replace_rules": optional full replacement list of Chinese manager rules\n\n'
            "Return ONLY a JSON object with exact keys:\n"
            '{"hypothesis": "...", "targeted_bucket": "...", "description": "...", "patch": {...}}'
        )
        user_prompt = (
            f"Evolution Round: {round_idx}\n\n"
            f"Current Best Policy:\n{json.dumps(best_policy.to_dict(), ensure_ascii=False, indent=2)}\n\n"
            f"Diagnostic Report for Current Best Policy:\n"
            f"{json.dumps(best_eval.to_diagnostic_dict(), ensure_ascii=False, indent=2)}\n\n"
            f"Prior Evolution Attempts (avoid repeating rejected ideas):\n"
            f"{json.dumps(prior_attempts, ensure_ascii=False, indent=2)}\n\n"
            "Propose ONE focused revision as JSON."
        )
        raw = self._call_claude(system_prompt=system_prompt, user_prompt=user_prompt, effort="high")
        return self._extract_json(raw)
