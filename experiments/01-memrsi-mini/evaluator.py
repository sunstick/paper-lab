"""Episode runner, deterministic 20-question rubric grader, and error-bucket diagnostics."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from dataset import DIALOGUES, QUESTIONS, DialogueSession, EvalQuestion, format_dialogue_text
from memory_store import ThreeTierMemoryBank, TransactionResult
from policy import MemoryPolicy


class AgentBackend(Protocol):
    """Unified interface implemented by MockBackend (--mode mock) and ClaudeBackend (--mode claude)."""

    name: str

    def generate_transaction(
        self,
        session: DialogueSession,
        bank: ThreeTierMemoryBank,
        policy: MemoryPolicy,
    ) -> tuple[list[dict[str, Any]], str]:
        """Return (actions, session_summary) for one dialogue session."""
        ...

    def answer_question(
        self,
        question: EvalQuestion,
        memory_context: str,
        bank: ThreeTierMemoryBank,
        policy: MemoryPolicy,
    ) -> str:
        """Frozen reader answers a recall question using ONLY the memory context."""
        ...

    def propose_policy_revision(
        self,
        round_idx: int,
        best_policy: MemoryPolicy,
        best_eval: EvaluationReport,
        prior_attempts: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Inspect failure buckets & transaction logs and propose ONE focused policy revision."""
        ...


@dataclass
class QuestionGrade:
    qid: str
    bucket: str
    question: str
    answer: str
    reference_answer: str
    passed: bool
    missing_groups: list[list[str]] = field(default_factory=list)
    triggered_forbidden: list[str] = field(default_factory=list)
    retrieved_context: str = ""


@dataclass
class EvaluationReport:
    policy_version: str
    policy_description: str
    score: int
    total: int
    accuracy: float
    valid_tx_count: int
    total_tx_count: int
    state_size: int
    history_size: int
    bucket_scores: dict[str, dict[str, int]]
    grades: list[QuestionGrade]
    tx_logs: list[dict[str, Any]]
    memory_snapshot: dict[str, Any]
    retrieval_top_k: int | None = None

    def wrong_questions(self) -> list[QuestionGrade]:
        return [g for g in self.grades if not g.passed]

    def worst_bucket(self) -> str:
        return min(
            self.bucket_scores.keys(),
            key=lambda b: (self.bucket_scores[b]["passed"] / max(1, self.bucket_scores[b]["total"]), b),
        )

    def to_diagnostic_dict(self) -> dict[str, Any]:
        """Compact diagnostic payload fed to the LLM Proposer (mirrors MemRSI diagnostics)."""
        return {
            "policy_version": self.policy_version,
            "retrieval_mode": f"top_k={self.retrieval_top_k}" if self.retrieval_top_k else "full_dump",
            "score": f"{self.score}/{self.total} ({self.accuracy:.1%})",
            "valid_transactions": f"{self.valid_tx_count}/{self.total_tx_count}",
            "memory_counts": {
                "state_entries": self.state_size,
                "history_entries": self.history_size,
            },
            "bucket_breakdown": self.bucket_scores,
            "wrong_questions": [
                {
                    "qid": g.qid,
                    "bucket": g.bucket,
                    "question": g.question,
                    "agent_answer": g.answer,
                    "expected": g.reference_answer,
                    "missing_facts": g.missing_groups,
                    "stale_or_contradictory_terms": g.triggered_forbidden,
                    "reader_saw": g.retrieved_context,
                }
                for g in self.wrong_questions()
            ],
            "transaction_logs": self.tx_logs,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_version": self.policy_version,
            "policy_description": self.policy_description,
            "score": self.score,
            "total": self.total,
            "accuracy": round(self.accuracy, 4),
            "valid_tx_count": self.valid_tx_count,
            "total_tx_count": self.total_tx_count,
            "state_size": self.state_size,
            "history_size": self.history_size,
            "bucket_scores": self.bucket_scores,
            "grades": [asdict(g) for g in self.grades],
            "tx_logs": self.tx_logs,
            "memory_snapshot": self.memory_snapshot,
        }


def grade_answer(question: EvalQuestion, answer: str) -> QuestionGrade:
    """Deterministic rubric grader: all required fact groups must match and no forbidden stale terms."""
    normalized = answer.strip().lower()
    missing_groups: list[list[str]] = []
    for group in question.required_groups:
        if not any(term.lower() in normalized for term in group):
            missing_groups.append(list(group))

    triggered_forbidden: list[str] = [
        term for term in question.forbidden_terms if term.lower() in normalized
    ]

    passed = len(missing_groups) == 0 and len(triggered_forbidden) == 0
    return QuestionGrade(
        qid=question.qid,
        bucket=question.bucket,
        question=question.question,
        answer=answer.strip(),
        reference_answer=question.reference_answer,
        passed=passed,
        missing_groups=missing_groups,
        triggered_forbidden=triggered_forbidden,
    )


def evaluate_policy(
    policy: MemoryPolicy,
    backend: AgentBackend,
    dialogues: list[DialogueSession] = DIALOGUES,
    questions: list[EvalQuestion] = QUESTIONS,
    top_k: int | None = None,
) -> EvaluationReport:
    """Run all 10 dialogues through the 3-tier bank under `policy`, then grade the 20 fixed QAs."""
    record_history = policy.conflict_resolution != "overwrite_no_history"
    bank = ThreeTierMemoryBank(record_history_on_mutation=record_history)
    tx_results: list[TransactionResult] = []

    for session in dialogues:
        if backend.name == "claude":
            print(f"  [Memory Manager] {policy.version} processing {session.session_id} ({session.session_date})...", flush=True)
        actions, summary = backend.generate_transaction(session, bank, policy)
        raw_text = format_dialogue_text(session)
        res = bank.apply_transaction(
            session_id=session.session_id,
            session_date=session.session_date,
            raw_dialogue=raw_text,
            actions=actions,
            session_summary=summary,
        )
        tx_results.append(res)

    full_context = bank.render_for_reader(policy.retrieval_tiers)
    grades: list[QuestionGrade] = []
    bucket_scores: dict[str, dict[str, int]] = {}

    if backend.name == "claude":
        mode_tag = f"top_k={top_k}" if top_k else "full_dump"
        print(f"  [Frozen Reader]  {policy.version} ({mode_tag}) answering {len(questions)} fixed questions", end="", flush=True)
    for q in questions:
        q_context = (
            bank.retrieve_for_reader(q.question, policy.retrieval_tiers, top_k=top_k)
            if top_k is not None
            else full_context
        )
        answer = backend.answer_question(q, q_context, bank, policy)
        grade = grade_answer(q, answer)
        if top_k is not None:
            grade.retrieved_context = q_context
        grades.append(grade)
        if backend.name == "claude":
            print("." if grade.passed else "x", end="", flush=True)
        bucket = bucket_scores.setdefault(q.bucket, {"passed": 0, "total": 0})
        bucket["total"] += 1
        if grade.passed:
            bucket["passed"] += 1
    if backend.name == "claude":
        print(" done", flush=True)

    score = sum(1 for g in grades if g.passed)
    total = len(grades)
    valid_tx_count = sum(1 for r in tx_results if r.valid)

    return EvaluationReport(
        policy_version=policy.version,
        policy_description=policy.description,
        score=score,
        total=total,
        accuracy=score / total if total else 0.0,
        valid_tx_count=valid_tx_count,
        total_tx_count=len(tx_results),
        state_size=len(bank.state),
        history_size=len(bank.history),
        bucket_scores=bucket_scores,
        grades=grades,
        tx_logs=[
            {
                "session_id": r.session_id,
                "valid": r.valid,
                "applied_ops": r.applied_ops,
                "errors": r.errors,
            }
            for r in tx_results
        ],
        memory_snapshot=bank.to_dict(),
        retrieval_top_k=top_k,
    )
