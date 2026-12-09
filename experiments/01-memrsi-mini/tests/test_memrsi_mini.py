"""Unit tests for 01-memrsi-mini: 3-tier memory store, validator, grader, and ratchet."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backends import MockBackend
from dataset import DIALOGUES, QUESTIONS
from evaluator import evaluate_policy, grade_answer
from memory_store import ThreeTierMemoryBank, validate_transaction
from policy import make_e0_baseline_policy


class TestDatasetIntegrity(unittest.TestCase):
    def test_counts(self) -> None:
        self.assertEqual(len(DIALOGUES), 10)
        self.assertEqual(len(QUESTIONS), 20)

    def test_balanced_buckets(self) -> None:
        counts: dict[str, int] = {}
        for q in QUESTIONS:
            counts[q.bucket] = counts.get(q.bucket, 0) + 1
        self.assertEqual(
            counts,
            {
                "current_state": 4,
                "history_change": 4,
                "temporal": 4,
                "retraction": 4,
                "invariant_detail": 4,
            },
        )


class TestThreeTierMemoryAndValidator(unittest.TestCase):
    def test_add_update_delete_lifecycle_populates_all_three_tiers(self) -> None:
        bank = ThreeTierMemoryBank(record_history_on_mutation=True)

        # 1. ADD
        res1 = bank.apply_transaction(
            session_id="S01",
            session_date="2026-01-10",
            raw_dialogue="raw s01",
            actions=[
                {
                    "operation": "ADD",
                    "target_id": None,
                    "memory": {
                        "slot": "preference.coffee",
                        "entity": "林溪",
                        "content": "平时喝燕麦拿铁",
                        "event_time": "2026-01-10",
                    },
                }
            ],
        )
        self.assertTrue(res1.valid)
        self.assertEqual(len(bank.state), 1)
        self.assertEqual(len(bank.history), 0)
        self.assertEqual(len(bank.records), 1)

        # 2. UPDATE moves old content into History and increments version
        res2 = bank.apply_transaction(
            session_id="S04",
            session_date="2026-04-20",
            raw_dialogue="raw s04",
            actions=[
                {
                    "operation": "UPDATE",
                    "target_id": "M001",
                    "reason": "体检糖分偏高",
                    "memory": {
                        "slot": "preference.coffee",
                        "entity": "林溪",
                        "content": "改喝无糖美式",
                        "event_time": "2026-04-20",
                    },
                }
            ],
        )
        self.assertTrue(res2.valid)
        self.assertEqual(bank.state["M001"].content, "改喝无糖美式")
        self.assertEqual(bank.state["M001"].version, 2)
        self.assertEqual(len(bank.history), 1)
        self.assertEqual(bank.history[0].operation, "UPDATE")
        self.assertEqual(bank.history[0].previous_content, "平时喝燕麦拿铁")

        # 3. DELETE removes from State and archives reason into History
        res3 = bank.apply_transaction(
            session_id="S08",
            session_date="2026-08-19",
            raw_dialogue="raw s08",
            actions=[
                {
                    "operation": "DELETE",
                    "target_id": "M001",
                    "reason": "戒咖啡了",
                    "memory": None,
                }
            ],
        )
        self.assertTrue(res3.valid)
        self.assertEqual(len(bank.state), 0)
        self.assertEqual(len(bank.history), 2)
        self.assertEqual(bank.history[1].operation, "DELETE")
        self.assertEqual(bank.history[1].reason, "戒咖啡了")
        self.assertEqual(len(bank.records), 3)

    def test_validator_rejects_invalid_and_conflicting_transactions(self) -> None:
        bank = ThreeTierMemoryBank()
        bank.apply_transaction(
            session_id="S01",
            session_date="2026-01-10",
            raw_dialogue="raw",
            actions=[
                {
                    "operation": "ADD",
                    "target_id": None,
                    "memory": {
                        "slot": "career.current",
                        "entity": "林溪",
                        "content": "星云科技",
                        "event_time": "2026-01-10",
                    },
                }
            ],
        )

        # Case A: UPDATE + DELETE targeting the same memory_id in one batch -> rejected atomically
        valid, errs = validate_transaction(
            [
                {
                    "operation": "UPDATE",
                    "target_id": "M001",
                    "memory": {
                        "slot": "career.current",
                        "entity": "林溪",
                        "content": "极光智能",
                        "event_time": "2026-06-01",
                    },
                },
                {"operation": "DELETE", "target_id": "M001", "memory": None},
            ],
            bank.state,
        )
        self.assertFalse(valid)
        self.assertTrue(any("conflicting multiple operations" in e for e in errs))

        # Case B: ADD with a target_id -> rejected
        valid, errs = validate_transaction(
            [
                {
                    "operation": "ADD",
                    "target_id": "M001",
                    "memory": {
                        "slot": "x",
                        "entity": "y",
                        "content": "z",
                        "event_time": "2026-01-01",
                    },
                }
            ],
            bank.state,
        )
        self.assertFalse(valid)

        # Case C: DELETE with missing target_id -> rejected & State untouched
        res = bank.apply_transaction(
            session_id="S02",
            session_date="2026-02-01",
            raw_dialogue="bad",
            actions=[{"operation": "DELETE", "target_id": "M999", "memory": None}],
        )
        self.assertFalse(res.valid)
        self.assertEqual(len(bank.state), 1)
        self.assertEqual(bank.records[-1].valid, False)

    def test_top_k_retriever_limits_results_and_surfaces_history(self) -> None:
        bank = ThreeTierMemoryBank(record_history_on_mutation=True)
        bank.apply_transaction(
            session_id="S01",
            session_date="2026-01-10",
            raw_dialogue="s01",
            actions=[
                {
                    "operation": "ADD",
                    "target_id": None,
                    "memory": {
                        "slot": "career.current",
                        "entity": "林溪",
                        "content": "在星云科技担任后端工程师",
                        "event_time": "2026-01-10",
                    },
                },
                {
                    "operation": "ADD",
                    "target_id": None,
                    "memory": {
                        "slot": "health.allergy",
                        "entity": "林溪",
                        "content": "对花生严重过敏",
                        "event_time": "2026-01-10",
                    },
                },
            ],
        )
        bank.apply_transaction(
            session_id="S05",
            session_date="2026-05-15",
            raw_dialogue="s05",
            actions=[
                {
                    "operation": "UPDATE",
                    "target_id": "M001",
                    "reason": "跳槽换工作",
                    "memory": {
                        "slot": "career.current",
                        "entity": "林溪",
                        "content": "2026-06-01 入职极光智能，担任 AI Infra 负责人",
                        "event_time": "2026-06-01",
                    },
                }
            ],
        )
        ctx = bank.retrieve_for_reader("林溪加入极光智能之前曾在哪家公司工作？", ["state", "history"], top_k=2)
        self.assertIn("Top-2", ctx)
        self.assertIn("HISTORY H001", ctx)
        self.assertIn("星云科技", ctx)
        self.assertNotIn("花生", ctx)


class TestGraderAndMockRatchet(unittest.TestCase):
    def test_grader_penalizes_stale_forbidden_terms(self) -> None:
        q03 = next(q for q in QUESTIONS if q.qid == "Q03")
        # Both stale and new coffee present -> must fail
        g_stale = grade_answer(q03, "平时喝燕麦拿铁；后来改喝无糖美式")
        self.assertFalse(g_stale.passed)
        self.assertIn("燕麦拿铁", g_stale.triggered_forbidden)

        # Clean latest coffee only -> passes
        g_clean = grade_answer(q03, "现在日常喝无糖美式。")
        self.assertTrue(g_clean.passed)

    def test_e0_weak_and_ratchet_improves_monotonically(self) -> None:
        backend = MockBackend()
        e0 = make_e0_baseline_policy()
        e0_eval = evaluate_policy(e0, backend)
        self.assertLess(e0_eval.score, 10, "E0 baseline should clearly expose naive memory failures.")

        best_policy = e0
        best_eval = e0_eval
        accepted_count = 0
        rejected_count = 0
        prior = []

        for r in range(1, 6):
            prop = backend.propose_policy_revision(r, best_policy, best_eval, prior)
            cand = best_policy.apply_patch(f"cand_{r}", prop["description"], prop["patch"])
            cand_eval = evaluate_policy(cand, backend)
            if cand_eval.score > best_eval.score:
                best_policy = cand
                best_eval = cand_eval
                accepted_count += 1
            else:
                rejected_count += 1
            prior.append({"round": r, "accepted": cand_eval.score > best_eval.score})

        self.assertGreaterEqual(accepted_count, 3)
        self.assertGreaterEqual(rejected_count, 2, "Mock trajectory must test ratchet rollbacks.")
        self.assertEqual(best_eval.score, 20)


if __name__ == "__main__":
    unittest.main()
