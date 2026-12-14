import unittest
from dataclasses import replace
import json
from pathlib import Path
import re
from unittest.mock import Mock

from server.src.modules.practice.model import Exercise
from server.src.modules.recommendations.service import RecommendationService


def exercise(id, key, has_attempt=False, completed=False):
    return Exercise(id, key, f"x={id}", has_attempt, completed)


class RecommendationServiceTests(unittest.TestCase):
    def recommend(self, exercises):
        practice = Mock()
        practice.list_exercises.return_value = tuple(exercises)
        result = RecommendationService(practice).recommend(42)
        practice.list_exercises.assert_called_once_with(42)
        return result

    def test_configured_order_beats_id_order(self):
        result = self.recommend(
            [
                exercise(1, "outside-order"),
                exercise(2, "linear-distribute"),
                exercise(3, "linear-two-step"),
            ]
        )
        self.assertEqual(result.exercise.id, 3)
        self.assertEqual(result.reason_code, "not_attempted")

    def test_attempted_exercises_are_skipped_even_if_incomplete(self):
        result = self.recommend(
            [
                exercise(1, "linear-two-step", has_attempt=True),
                exercise(2, "linear-distribute"),
            ]
        )
        self.assertEqual(result.exercise.id, 2)

    def test_completed_and_incomplete_attempts_are_skipped(self):
        result = self.recommend(
            [
                exercise(1, "linear-two-step", has_attempt=True),
                exercise(2, "linear-distribute", has_attempt=True, completed=True),
                exercise(3, "linear-both-sides"),
            ]
        )
        self.assertEqual(result.exercise.id, 3)
        self.assertEqual(result.reason_code, "not_attempted")

    def test_missing_ordered_keys_fall_back_in_id_order(self):
        result = self.recommend(
            [exercise(1, "custom-a"), exercise(2, "custom-b")]
        )
        self.assertEqual(result.exercise.id, 1)
        self.assertEqual(result.reason_code, "fallback_not_attempted")

    def test_empty_bank_and_all_attempted_are_distinct(self):
        empty = self.recommend([])
        attempted = self.recommend(
            [exercise(1, "custom-a", has_attempt=True)]
        )
        self.assertEqual((empty.exercise, empty.reason_code), (None, "empty_bank"))
        self.assertEqual(
            (attempted.exercise, attempted.reason_code), (None, "all_attempted")
        )

    def test_expanded_seed_bank_recommends_every_unattempted_exercise(self):
        seed = Path(__file__).resolve().parents[5] / "server/seeds/dev_exercises.sql"
        rows = re.findall(r"\('([^']+)',\s*'([^']+)'", seed.read_text(encoding="utf-8"))
        bank = [Exercise(index, key, equation, False, False) for index, (key, equation) in enumerate(rows, start=1)]
        inventory = json.loads(seed.with_name("adaptation_catalog.json").read_text(encoding="utf-8"))
        self.assertEqual({item.exercise_key for item in bank}, set(inventory["exercises"]))
        self.assertEqual(len(bank), len(inventory["exercises"]))
        original_order = ["linear-two-step", "linear-distribute", "linear-both-sides", "linear-fraction"]
        expected_order = original_order + [item.exercise_key for item in bank if item.exercise_key not in original_order]
        for index, key in enumerate(expected_order):
            with self.subTest(exercise=key):
                result = self.recommend(bank)
                self.assertEqual(result.exercise.exercise_key, key)
                self.assertEqual(result.reason_code, "not_attempted" if index < 4 else "fallback_not_attempted")
                bank = [replace(item, has_attempt=True, completed=index % 2 == 0) if item.id == result.exercise.id else item for item in bank]
        result = self.recommend(bank)
        self.assertIsNone(result.exercise)
        self.assertEqual(result.reason_code, "all_attempted")

    def test_storage_error_propagates(self):
        practice = Mock()
        practice.list_exercises.side_effect = RuntimeError("storage unavailable")
        with self.assertRaisesRegex(RuntimeError, "storage unavailable"):
            RecommendationService(practice).recommend(42)
        practice.list_exercises.assert_called_once_with(42)

    def test_unrecognized_invalid_attempt_falls_back_to_same_skill_and_clears_when_corrected(self):
        from datetime import datetime, timezone
        from server.src.modules.adaptation.model import (
            AttemptEvidence, CheckedRevision, EvidenceSnapshot, ExerciseMetadata, RecommendationInputs, Skill,
        )
        from server.src.modules.practice.model import PathCheck, StepRevision

        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        skill = Skill("quadratic-equation", "Phương trình bậc hai")
        meta = ExerciseMetadata(2, (skill,))
        bank = (
            Exercise(1, "linear-two-step", "3*x-5=7", False, False),
            Exercise(2, "quad-peer", "x^2-4=0", False, False),
        )
        invalid_attempt = AttemptEvidence(
            10, 99, "x^2-9=0", now, meta,
            (StepRevision(1, 1, 1, "x=3"),),
            (CheckedRevision(PathCheck(1, 1, None, "invalid", is_terminal=False), now, 1, None),),
        )
        corrected_attempt = AttemptEvidence(
            10, 99, "x^2-9=0", now, meta,
            (StepRevision(1, 1, 1, "x=3"), StepRevision(2, 1, 2, "x=3 or x=-3")),
            (
                CheckedRevision(PathCheck(1, 1, None, "invalid", is_terminal=False), now, 1, None),
                CheckedRevision(PathCheck(2, 2, None, "valid", is_terminal=True), now, 2, None),
            ),
        )

        class StubAdaptation:
            def __init__(self, attempt):
                self.inputs = RecommendationInputs(EvidenceSnapshot(now, (attempt,)), bank, {2: meta})

            def load_recommendation_inputs(self, _owner_id):
                return self.inputs

        decision = RecommendationService(Mock(), StubAdaptation(invalid_attempt), mode="targeted").recommend(42)
        self.assertEqual(decision.reason_code, "invalid_attempt_practice")
        self.assertEqual(decision.exercise.exercise_key, "quad-peer")

        cleared = RecommendationService(Mock(), StubAdaptation(corrected_attempt), mode="targeted").recommend(42)
        self.assertEqual(cleared.reason_code, "not_attempted")
        self.assertEqual(cleared.exercise.exercise_key, "linear-two-step")


if __name__ == "__main__":
    unittest.main()
