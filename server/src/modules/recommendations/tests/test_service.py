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

    def test_profile_continue_mode_validation_skill_practice_and_fallback(self):
        from datetime import datetime, timedelta, timezone
        from server.src.modules.adaptation.model import (
            AttemptEvidence, CheckedRevision, EvidenceSnapshot, ExerciseMetadata, RecommendationInputs, Skill,
        )
        from server.src.modules.practice.model import PathCheck, StepRevision

        for invalid_mode in ("embedding", "unknown"):
            with self.assertRaises(ValueError):
                RecommendationService(Mock(), Mock(), mode=invalid_mode)
        with self.assertRaises(ValueError):
            RecommendationService(Mock(), None, mode="profile_continue")

        now = datetime(2026, 12, 16, tzinfo=timezone.utc)
        skill = Skill("quadratic-equation", "Phương trình bậc hai")
        meta = ExerciseMetadata(2, (skill,))
        bank = (
            Exercise(1, "linear-two-step", "3*x-5=7", False, False),
            Exercise(2, "quad-peer", "x^2-4=0", False, False),
        )
        attempts = tuple(
            AttemptEvidence(
                idx,
                90 + idx,
                "x^2-9=0",
                now + timedelta(seconds=idx),
                meta,
                (StepRevision(idx, 1, 1, "x=3 or x=-3"),),
                (CheckedRevision(PathCheck(idx, idx, None, "valid", is_terminal=True), now + timedelta(seconds=idx), 1, None),),
            )
            for idx in (3, 2, 1)
        )

        class StubAdaptation:
            def __init__(self, history):
                self.inputs = RecommendationInputs(EvidenceSnapshot(now, history), bank, {2: meta})

            def load_recommendation_inputs(self, _owner_id):
                return self.inputs

        # 3 mastery observations -> Tier 1 skill_practice still runs in profile_continue
        skill_practice = RecommendationService(Mock(), StubAdaptation(attempts), mode="profile_continue").recommend(42)
        self.assertEqual(skill_practice.reason_code, "skill_practice")
        self.assertEqual(skill_practice.exercise.exercise_key, "quad-peer")

        # 1 completed attempt -> Tier 2b continue_recent_skill
        continued = RecommendationService(Mock(), StubAdaptation(attempts[:1]), mode="profile_continue").recommend(42)
        self.assertEqual(continued.reason_code, "continue_recent_skill")
        self.assertEqual(continued.exercise.exercise_key, "quad-peer")

        # Empty history -> falls back cleanly to _baseline
        baseline_fallback = RecommendationService(Mock(), StubAdaptation(()), mode="profile_continue").recommend(42)
        self.assertEqual(baseline_fallback.reason_code, "not_attempted")
        self.assertEqual(baseline_fallback.exercise.exercise_key, "linear-two-step")

    def test_profile_continue_achieves_37_of_37_on_heldout_short_history_and_weaker_skill(self):
        from datetime import datetime, timedelta, timezone
        from server.seed_adaptation_catalog import read_catalog
        from server.src.modules.adaptation.model import (
            AttemptEvidence, CheckedRevision, ErrorMatch, EvidenceSnapshot, ExerciseMetadata, RecommendationInputs, Skill,
        )
        from server.src.modules.practice.model import PathCheck, StepRevision

        root = Path(__file__).resolve().parents[5]
        catalog = read_catalog()
        heldout = json.loads((root / "evaluation/adaptation/heldout_cases.json").read_text(encoding="utf-8"))
        now = datetime(2026, 12, 16, tzinfo=timezone.utc)

        exercises = tuple(
            Exercise(
                idx,
                key,
                row["equation_text"],
                False,
                False,
                problem_kind=row["problem_kind"],
                assume_pos=row["assume_pos"],
            )
            for idx, (key, row) in enumerate(catalog["exercises"].items(), start=1)
        )
        metadata = {
            ex.id: ExerciseMetadata(
                catalog["exercises"][ex.exercise_key]["difficulty_rank"],
                (Skill(
                    catalog["exercises"][ex.exercise_key]["primary_skill_key"],
                    catalog["skills"][catalog["exercises"][ex.exercise_key]["primary_skill_key"]],
                ),),
            )
            for ex in exercises
        }

        class StubAdaptation:
            def __init__(self, history):
                self.inputs = RecommendationInputs(EvidenceSnapshot(now, history), exercises, metadata)

            def load_recommendation_inputs(self, _owner_id):
                return self.inputs

        def make_attempt(case_row, attempt_id, exercise_id, meta, *, outcome="valid"):
            ts = now + timedelta(seconds=attempt_id)
            match = ErrorMatch(case_row["skill"], "test-err", 1, "Lỗi", "Giải thích") if outcome == "invalid" else None
            return AttemptEvidence(
                attempt_id,
                exercise_id,
                case_row["original"],
                ts,
                meta,
                (StepRevision(attempt_id, 1, 1, case_row["correct"]),),
                (CheckedRevision(PathCheck(attempt_id, attempt_id, None, outcome, is_terminal=(outcome == "valid")), ts, 1, match),),
                (),
                case_row["kind"],
                case_row.get("assume_pos", False),
            )

        short_history_hits = 0
        weaker_skill_hits = 0
        for idx, row in enumerate(heldout):
            skill_key = row["skill"]
            skill_meta = ExerciseMetadata(2, (Skill(skill_key, catalog["skills"][skill_key]),))
            other_row = heldout[(idx + 1) % len(heldout)]
            other_key = other_row["skill"]
            other_meta = ExerciseMetadata(2, (Skill(other_key, catalog["skills"][other_key]),))

            # 1) correction_without_help (1 valid attempt)
            single = (make_attempt(row, 1, -(idx + 1), skill_meta),)
            decision_short = RecommendationService(Mock(), StubAdaptation(single), mode="profile_continue").recommend(1)
            picked_meta = metadata[decision_short.exercise.id]
            if (
                picked_meta.primary_skill.key == skill_key
                and decision_short.exercise.problem_kind == row["kind"]
                and decision_short.exercise.assume_pos == row.get("assume_pos", False)
            ):
                short_history_hits += 1

            # 2) weaker_skill_is_not_latest (4 recent completions on other_skill, 2 valid + 1 invalid on target skill)
            other_history = tuple(make_attempt(other_row, n, -(100 + idx), other_meta) for n in (12, 11, 10, 9))
            weaker_history = (
                make_attempt(row, 8, -(idx + 1), skill_meta, outcome="valid"),
                make_attempt(row, 7, -(idx + 1), skill_meta, outcome="valid"),
                make_attempt(row, 6, -(idx + 1), skill_meta, outcome="invalid"),
            )
            decision_weaker = RecommendationService(
                Mock(),
                StubAdaptation(other_history + weaker_history),
                mode="profile_continue",
            ).recommend(1)
            picked_weaker = metadata[decision_weaker.exercise.id]
            if picked_weaker.primary_skill.key == skill_key:
                weaker_skill_hits += 1

        self.assertEqual(short_history_hits, 37)
        self.assertEqual(weaker_skill_hits, 37)


if __name__ == "__main__":
    unittest.main()
