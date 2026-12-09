"""Pure-Python 3-tier memory store (State / History / Records) & transaction validator.

Modeled directly on MemRSI's MemRSI-Env design:
- State   : Canonical facts & preferences that are true *right now*.
- History : Structured log of transitions (UPDATE / DELETE) capturing what changed & when.
- Records : Append-only provenance log of observed sessions and executed transactions.

Every session produces a single transaction batch {"actions": [...]} with operations:
- ADD    : Insert a new State entry (target_id must be None, memory required).
- UPDATE : Replace an existing State entry in-place AND archive prior content to History.
- DELETE : Remove an existing State entry AND archive deletion + reason to History.
- NOOP   : Explicitly skip chitchat/redundant turns (target_id=None, memory=None).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

VALID_OPERATIONS = {"ADD", "UPDATE", "DELETE", "NOOP"}


@dataclass
class StateEntry:
    memory_id: str
    slot: str
    entity: str
    content: str
    event_time: str
    updated_at: str
    source_session_id: str
    version: int = 1
    invariant: bool = False


@dataclass
class HistoryEntry:
    history_id: str
    memory_id: str
    slot: str
    operation: str  # UPDATE | DELETE
    previous_content: str
    new_content: str | None
    reason: str
    changed_at: str
    source_session_id: str


@dataclass
class RawRecord:
    record_id: str
    session_id: str
    session_date: str
    summary: str
    raw_dialogue: str
    actions_attempted: list[dict[str, Any]]
    valid: bool
    validation_errors: list[str] = field(default_factory=list)


@dataclass
class TransactionResult:
    session_id: str
    valid: bool
    errors: list[str]
    applied_ops: list[str]


def validate_transaction(
    actions: Any,
    existing_state: dict[str, StateEntry],
) -> tuple[bool, list[str]]:
    """Deterministically validate a transaction batch against the current State snapshot.

    Returns (is_valid, error_messages). Never mutates `existing_state`.
    """
    errors: list[str] = []
    if not isinstance(actions, list):
        return False, ["Top-level 'actions' must be a list."]

    claimed_targets: set[str] = set()

    for idx, action in enumerate(actions):
        prefix = f"action[{idx}]"
        if not isinstance(action, dict):
            errors.append(f"{prefix}: must be a JSON object.")
            continue

        op = action.get("operation")
        if op not in VALID_OPERATIONS:
            errors.append(f"{prefix}: invalid operation {op!r}; expected one of {sorted(VALID_OPERATIONS)}.")
            continue

        target_id = action.get("target_id")
        memory = action.get("memory")

        if op == "NOOP":
            if target_id is not None:
                errors.append(f"{prefix}: NOOP forbids target_id (got {target_id!r}).")
            if memory is not None:
                errors.append(f"{prefix}: NOOP requires memory=null.")
            continue

        if op == "ADD":
            if target_id is not None:
                errors.append(f"{prefix}: ADD forbids target_id (got {target_id!r}).")
            errors.extend(_validate_memory_payload(memory, prefix))
            continue

        if op == "UPDATE":
            if not isinstance(target_id, str) or target_id not in existing_state:
                errors.append(f"{prefix}: UPDATE target_id {target_id!r} not found in State.")
            elif target_id in claimed_targets:
                errors.append(f"{prefix}: conflicting multiple operations on target_id {target_id!r}.")
            else:
                claimed_targets.add(target_id)
            errors.extend(_validate_memory_payload(memory, prefix))
            continue

        if op == "DELETE":
            if not isinstance(target_id, str) or target_id not in existing_state:
                errors.append(f"{prefix}: DELETE target_id {target_id!r} not found in State.")
            elif target_id in claimed_targets:
                errors.append(f"{prefix}: conflicting multiple operations on target_id {target_id!r}.")
            else:
                claimed_targets.add(target_id)
            if memory is not None:
                errors.append(f"{prefix}: DELETE requires memory=null (use 'reason' for rationale).")

    return len(errors) == 0, errors


def _validate_memory_payload(memory: Any, prefix: str) -> list[str]:
    errs: list[str] = []
    if not isinstance(memory, dict):
        return [f"{prefix}: memory must be an object with slot, entity, content, event_time."]
    for required_key in ("slot", "entity", "content", "event_time"):
        val = memory.get(required_key)
        if not isinstance(val, str) or not val.strip():
            errs.append(f"{prefix}: memory.{required_key} must be a non-empty string.")
    return errs


def _tokenize_for_retrieval(text: str) -> list[str]:
    """Mixed Chinese character 2-gram + alphanumeric word tokenizer for pure-Python TF-IDF retrieval."""
    lowered = text.lower()
    # Extract alphanumeric words (e.g. "ai", "infra", "a2", "8500", "2026")
    words = re.findall(r"[a-z0-9]+", lowered)
    # Extract contiguous Chinese spans and emit bigrams (plus single chars for short spans)
    zh_spans = re.findall(r"[一-鿿]+", lowered)
    zh_tokens: list[str] = []
    for span in zh_spans:
        if len(span) == 1:
            zh_tokens.append(span)
        else:
            zh_tokens.extend(span[i : i + 2] for i in range(len(span) - 1))
    return words + zh_tokens


def _score_bm25_like(query_tokens: list[str], docs_tokens: list[list[str]]) -> list[float]:
    """Deterministic BM25-style lexical relevance scoring (no recency bias)."""
    n_docs = len(docs_tokens)
    if n_docs == 0 or not query_tokens:
        return [0.0] * n_docs

    df: Counter[str] = Counter()
    for toks in docs_tokens:
        for t in set(toks):
            df[t] += 1

    avgdl = sum(len(toks) for toks in docs_tokens) / max(1, n_docs)
    k1 = 1.2
    b = 0.75
    q_counts = Counter(query_tokens)

    scores: list[float] = []
    for toks in docs_tokens:
        dl = len(toks)
        tf = Counter(toks)
        score = 0.0
        for term, qf in q_counts.items():
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            denom = freq + k1 * (1.0 - b + b * dl / max(1.0, avgdl))
            score += qf * idf * (freq * (k1 + 1.0)) / denom
        scores.append(score)
    return scores


class ThreeTierMemoryBank:
    """In-memory 3-tier bank: State (now), History (transitions), Records (provenance)."""

    def __init__(self, record_history_on_mutation: bool = True) -> None:
        self.state: dict[str, StateEntry] = {}
        self.history: list[HistoryEntry] = []
        self.records: list[RawRecord] = []
        self.record_history_on_mutation = record_history_on_mutation
        self._mem_seq = 0
        self._hist_seq = 0
        self._rec_seq = 0

    def _next_mem_id(self) -> str:
        self._mem_seq += 1
        return f"M{self._mem_seq:03d}"

    def _next_hist_id(self) -> str:
        self._hist_seq += 1
        return f"H{self._hist_seq:03d}"

    def _next_rec_id(self) -> str:
        self._rec_seq += 1
        return f"R{self._rec_seq:03d}"

    def find_by_slot(self, slot: str) -> list[StateEntry]:
        return [entry for entry in self.state.values() if entry.slot == slot]

    def apply_transaction(
        self,
        session_id: str,
        session_date: str,
        raw_dialogue: str,
        actions: list[dict[str, Any]],
        session_summary: str = "",
    ) -> TransactionResult:
        """Validate and atomically execute a transaction batch against State/History/Records."""
        is_valid, errors = validate_transaction(actions, self.state)
        applied_ops: list[str] = []

        if is_valid:
            # Resolve targets against snapshot before mutating (mirrors MemRSI executor semantics).
            updates = [a for a in actions if a["operation"] == "UPDATE"]
            deletes = [a for a in actions if a["operation"] == "DELETE"]
            adds = [a for a in actions if a["operation"] == "ADD"]
            noops = [a for a in actions if a["operation"] == "NOOP"]

            for action in updates:
                tid = action["target_id"]
                mem = action["memory"]
                prev = self.state[tid]
                if self.record_history_on_mutation:
                    self.history.append(
                        HistoryEntry(
                            history_id=self._next_hist_id(),
                            memory_id=tid,
                            slot=prev.slot,
                            operation="UPDATE",
                            previous_content=prev.content,
                            new_content=mem["content"].strip(),
                            reason=str(action.get("reason") or "state updated").strip(),
                            changed_at=session_date,
                            source_session_id=session_id,
                        )
                    )
                self.state[tid] = StateEntry(
                    memory_id=tid,
                    slot=mem["slot"].strip(),
                    entity=mem["entity"].strip(),
                    content=mem["content"].strip(),
                    event_time=mem["event_time"].strip(),
                    updated_at=session_date,
                    source_session_id=session_id,
                    version=prev.version + 1,
                    invariant=bool(mem.get("invariant", prev.invariant)),
                )
                applied_ops.append(f"UPDATE({tid}:{mem['slot']})")

            for action in deletes:
                tid = action["target_id"]
                prev = self.state.pop(tid)
                if self.record_history_on_mutation:
                    self.history.append(
                        HistoryEntry(
                            history_id=self._next_hist_id(),
                            memory_id=tid,
                            slot=prev.slot,
                            operation="DELETE",
                            previous_content=prev.content,
                            new_content=None,
                            reason=str(action.get("reason") or "retracted / invalidated").strip(),
                            changed_at=session_date,
                            source_session_id=session_id,
                        )
                    )
                applied_ops.append(f"DELETE({tid}:{prev.slot})")

            for action in adds:
                mem = action["memory"]
                mid = self._next_mem_id()
                self.state[mid] = StateEntry(
                    memory_id=mid,
                    slot=mem["slot"].strip(),
                    entity=mem["entity"].strip(),
                    content=mem["content"].strip(),
                    event_time=mem["event_time"].strip(),
                    updated_at=session_date,
                    source_session_id=session_id,
                    version=1,
                    invariant=bool(mem.get("invariant", False)),
                )
                applied_ops.append(f"ADD({mid}:{mem['slot']})")

            for _ in noops:
                applied_ops.append("NOOP")

        self.records.append(
            RawRecord(
                record_id=self._next_rec_id(),
                session_id=session_id,
                session_date=session_date,
                summary=session_summary or f"Session {session_id} ({len(applied_ops)} ops)",
                raw_dialogue=raw_dialogue,
                actions_attempted=actions if isinstance(actions, list) else [],
                valid=is_valid,
                validation_errors=errors,
            )
        )

        return TransactionResult(
            session_id=session_id,
            valid=is_valid,
            errors=errors,
            applied_ops=applied_ops,
        )

    def render_state_for_manager(self) -> str:
        """Compact snapshot of current State shown to the memory manager before each session."""
        if not self.state:
            return "(empty State)"
        lines = []
        for entry in self.state.values():
            inv = " [INVARIANT]" if entry.invariant else ""
            lines.append(
                f"- {entry.memory_id} | slot={entry.slot} | entity={entry.entity} | "
                f"time={entry.event_time}{inv}: {entry.content}"
            )
        return "\n".join(lines)

    def render_for_reader(self, tiers: list[str], include_updated_at: bool = True) -> str:
        """Serialize selected memory tiers for the frozen QA reader (full-dump mode)."""
        sections: list[str] = []

        if "state" in tiers:
            lines = ["## STATE (当前最新有效记忆 / What is true now)"]
            if not self.state:
                lines.append("(none)")
            else:
                for entry in self.state.values():
                    upd = f" | updated={entry.updated_at}" if include_updated_at else ""
                    lines.append(
                        f"- [{entry.memory_id} | {entry.slot} | event_time={entry.event_time}{upd}]: {entry.content}"
                    )
            sections.append("\n".join(lines))

        if "history" in tiers:
            lines = ["## HISTORY (历史变更与取消记录 / What changed & when)"]
            if not self.history:
                lines.append("(none)")
            else:
                for h in self.history:
                    if h.operation == "UPDATE":
                        lines.append(
                            f"- [{h.history_id} | {h.slot} | UPDATE on {h.changed_at}]: "
                            f"之前「{h.previous_content}」 → 变更为「{h.new_content}」（原因：{h.reason}）"
                        )
                    else:
                        lines.append(
                            f"- [{h.history_id} | {h.slot} | DELETE on {h.changed_at}]: "
                            f"已取消/失效「{h.previous_content}」（原因：{h.reason}）"
                        )
            sections.append("\n".join(lines))

        if "records" in tiers:
            lines = ["## RECORDS (会话事件与时间戳摘要 / Observed provenance)"]
            for r in self.records:
                status = "OK" if r.valid else f"INVALID({'; '.join(r.validation_errors)})"
                lines.append(f"- [{r.record_id} | {r.session_id} @ {r.session_date} | {status}]: {r.summary}")
            sections.append("\n".join(lines))

        return "\n\n".join(sections)

    def retrieve_for_reader(self, query: str, tiers: list[str], top_k: int) -> str:
        """Frozen Top-K retriever: returns only the top_k most relevant items across exposed tiers.

        Crucially:
        - Ranks purely by BM25 relevance to `query` (NO recency bias), mirroring real vector/BM25 retrieval.
        - Omits `updated_at` on State items so stale append-only duplicates genuinely compete with fresh ones.
        - Rewards clean UPDATE / DELETE / NOOP + History separation (less bloat = higher recall in Top-K).
        """
        candidates: list[tuple[str, str, str]] = []  # (tier, formatted_line, searchable_text)

        if "state" in tiers:
            for entry in self.state.values():
                line = f"- [STATE {entry.memory_id} | {entry.slot} | event_time={entry.event_time}]: {entry.content}"
                search_text = f"{entry.slot} {entry.entity} {entry.content} {entry.event_time}"
                candidates.append(("state", line, search_text))

        if "history" in tiers:
            for h in self.history:
                if h.operation == "UPDATE":
                    line = (
                        f"- [HISTORY {h.history_id} | {h.slot} | UPDATE on {h.changed_at}]: "
                        f"之前「{h.previous_content}」 → 变更为「{h.new_content}」（原因：{h.reason}）"
                    )
                    search_text = f"之前 原来 曾经 变更 {h.slot} {h.previous_content} {h.new_content} {h.reason} {h.changed_at}"
                else:
                    line = (
                        f"- [HISTORY {h.history_id} | {h.slot} | DELETE on {h.changed_at}]: "
                        f"已取消/失效「{h.previous_content}」（原因：{h.reason}）"
                    )
                    search_text = f"取消 放弃 没去 之前 原来 {h.slot} {h.previous_content} {h.reason} {h.changed_at}"
                candidates.append(("history", line, search_text))

        if "records" in tiers:
            for r in self.records:
                line = f"- [RECORD {r.record_id} | {r.session_id} @ {r.session_date}]: {r.summary}"
                search_text = f"{r.session_date} {r.summary}"
                candidates.append(("records", line, search_text))

        if not candidates:
            return "(no memories available in exposed tiers)"

        q_tokens = _tokenize_for_retrieval(query)
        docs_tokens = [_tokenize_for_retrieval(c[2]) for c in candidates]
        scores = _score_bm25_like(q_tokens, docs_tokens)

        # Deterministic sort: highest BM25 score first; ties broken by insertion order (earlier stays first,
        # which realistically hurts append-only bloat when stale facts tie with newer ones).
        ranked_indices = sorted(range(len(candidates)), key=lambda i: (-scores[i], i))[:top_k]

        lines = [
            f"## RETRIEVED MEMORIES (Top-{top_k} from tiers={', '.join(tiers)}; total_pool={len(candidates)})"
        ]
        for idx in ranked_indices:
            lines.append(candidates[idx][1])
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": {k: asdict(v) for k, v in self.state.items()},
            "history": [asdict(h) for h in self.history],
            "records": [
                {
                    "record_id": r.record_id,
                    "session_id": r.session_id,
                    "session_date": r.session_date,
                    "summary": r.summary,
                    "valid": r.valid,
                    "validation_errors": r.validation_errors,
                    "actions_count": len(r.actions_attempted),
                }
                for r in self.records
            ],
        }
