"""Versioned MemoryPolicy (harness rules) for MemRSI mini evolution.

In full MemRSI, the LLM proposer edits Python RL credit-assignment code.
In 01-memrsi-mini, the LLM proposer edits this explicit `MemoryPolicy` harness:
- transaction rules (how ADD / UPDATE / DELETE / NOOP are chosen)
- history preservation & retrieval tiers (State / History / Records)
- temporal anchoring & cancellation handling
- free-form natural-language instructions injected into the memory manager prompt
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class MemoryPolicy:
    version: str
    description: str
    # Structural harness knobs (used by both --mode mock and --mode claude prompts)
    conflict_resolution: str = "append_only"  # append_only | overwrite_no_history | slot_update_with_history
    retraction_handling: str = "ignore"  # ignore | delete_with_reason | aggressive_prune_all_old
    temporal_grounding: str = "relative_text"  # relative_text | absolute_iso
    noise_filtering: str = "keep_all"  # keep_all | noop_chitchat
    retrieval_tiers: list[str] = field(default_factory=lambda: ["state"])
    protect_invariants: bool = False
    # Prompt rules (directly injected into Claude's memory manager system prompt)
    manager_rules: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def apply_patch(self, new_version: str, description: str, patch: dict[str, Any]) -> MemoryPolicy:
        """Return a new MemoryPolicy with validated patch fields applied (never mutates self)."""
        data = deepcopy(self.to_dict())
        data["version"] = new_version
        data["description"] = description

        allowed_scalars = {
            "conflict_resolution": {"append_only", "overwrite_no_history", "slot_update_with_history"},
            "retraction_handling": {"ignore", "delete_with_reason", "aggressive_prune_all_old"},
            "temporal_grounding": {"relative_text", "absolute_iso"},
            "noise_filtering": {"keep_all", "noop_chitchat"},
        }
        for key, allowed in allowed_scalars.items():
            if key in patch and patch[key] in allowed:
                data[key] = patch[key]

        if "protect_invariants" in patch and isinstance(patch["protect_invariants"], bool):
            data["protect_invariants"] = patch["protect_invariants"]

        if "retrieval_tiers" in patch and isinstance(patch["retrieval_tiers"], list):
            valid_tiers = [t for t in patch["retrieval_tiers"] if t in {"state", "history", "records"}]
            if valid_tiers:
                data["retrieval_tiers"] = valid_tiers

        if "add_rules" in patch and isinstance(patch["add_rules"], list):
            for rule in patch["add_rules"]:
                if isinstance(rule, str) and rule.strip() and rule.strip() not in data["manager_rules"]:
                    data["manager_rules"].append(rule.strip())

        if "replace_rules" in patch and isinstance(patch["replace_rules"], list):
            cleaned = [r.strip() for r in patch["replace_rules"] if isinstance(r, str) and r.strip()]
            if cleaned:
                data["manager_rules"] = cleaned

        return MemoryPolicy(**data)

    def render_manager_instructions(self) -> str:
        """Render the policy as concrete system instructions for the LLM memory manager."""
        lines = [
            f"Memory Manager Harness Policy ({self.version}): {self.description}",
            f"- Conflict resolution mode: {self.conflict_resolution}",
            f"- Retraction/cancellation mode: {self.retraction_handling}",
            f"- Temporal grounding mode: {self.temporal_grounding}",
            f"- Noise filtering mode: {self.noise_filtering}",
            f"- Protect long-lived invariants (allergies, core identity): {self.protect_invariants}",
            f"- Reader-visible memory tiers: {', '.join(self.retrieval_tiers)}",
            "",
            "Active Extraction & Transaction Rules:",
        ]
        for i, rule in enumerate(self.manager_rules, 1):
            lines.append(f"{i}. {rule}")
        return "\n".join(lines)


def make_e0_baseline_policy() -> MemoryPolicy:
    """Deliberately naive Generation-0 (E0) memory manager baseline.

    Typical failure modes of a naive E0 memory agent:
    1. Uses ADD for almost everything instead of UPDATE, leaving stale + new facts colliding in State.
    2. Ignores explicit cancellations/retractions instead of issuing DELETE with a reason.
    3. Leaves relative dates ('下个月', '前天') unanchored and drops concrete outcomes/dates.
    4. Only exposes State to the frozen reader (so History transitions are invisible).
    5. Stores chitchat noise instead of emitting NOOP.
    """
    return MemoryPolicy(
        version="E0",
        description="Naive append-only baseline (State-only reader, no UPDATE/DELETE discipline)",
        conflict_resolution="append_only",
        retraction_handling="ignore",
        temporal_grounding="relative_text",
        noise_filtering="keep_all",
        retrieval_tiers=["state"],
        protect_invariants=False,
        manager_rules=[
            "从对话中提取用户提到的个人事实与计划，默认直接用 ADD 写入 State。",
            "保持简短摘要，尽量少做复杂的 UPDATE 或 DELETE 操作。",
            "直接摘录用户原文中的时间词（如「下个月」「前天」「上周」），无需换算绝对日期。",
        ],
    )


def summarize_policy_diff(old: MemoryPolicy, new: MemoryPolicy) -> list[str]:
    """Return human-readable diff lines between two policies."""
    diffs: list[str] = []
    for field_name in (
        "conflict_resolution",
        "retraction_handling",
        "temporal_grounding",
        "noise_filtering",
        "retrieval_tiers",
        "protect_invariants",
    ):
        a = getattr(old, field_name)
        b = getattr(new, field_name)
        if a != b:
            diffs.append(f"{field_name}: {a!r} -> {b!r}")

    added_rules = [r for r in new.manager_rules if r not in old.manager_rules]
    removed_rules = [r for r in old.manager_rules if r not in new.manager_rules]
    for r in added_rules:
        diffs.append(f"+rule: {r}")
    for r in removed_rules:
        diffs.append(f"-rule: {r}")
    return diffs or ["(no structural diff)"]
