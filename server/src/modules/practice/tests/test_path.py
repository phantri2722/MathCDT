"""Tests for deriving the current practice path and completion."""

import unittest

from server.src.modules.practice import PathCheck, StepRevision, evaluate_path


class PathEvaluationTests(unittest.TestCase):
    def test_complete_valid_path_to_terminal_answer(self):
        steps = [
            StepRevision(1, 1, 1, "2x + 6 = 10"),
            StepRevision(2, 2, 1, "2x = 4"),
            StepRevision(3, 3, 1, "x = 2"),
        ]
        checks = [
            PathCheck(1, 1, None, "valid"),
            PathCheck(2, 2, 1, "valid"),
            PathCheck(3, 3, 2, "valid", is_terminal=True),
        ]

        result = evaluate_path(steps, checks)

        self.assertTrue(result.completed)
        self.assertEqual([step.id for step in result.steps], [1, 2, 3])
        self.assertEqual([check.id for check in result.checks], [1, 2, 3])

    def test_valid_intermediate_equation_is_not_complete(self):
        result = evaluate_path(
            [StepRevision(1, 1, 1, "2x = 4")],
            [PathCheck(1, 1, None, "valid")],
        )

        self.assertFalse(result.completed)

    def test_invalid_earlier_step_blocks_completion(self):
        result = evaluate_path(
            [
                StepRevision(1, 1, 1, "2x + 3 = 10"),
                StepRevision(2, 2, 1, "x = 7/2"),
            ],
            [
                PathCheck(1, 1, None, "invalid"),
                PathCheck(2, 2, 1, "valid"),
            ],
        )

        self.assertFalse(result.completed)

    def test_latest_revision_and_its_exact_pair_are_current(self):
        steps = [
            StepRevision(10, 1, 1, "2x + 3 = 10"),
            StepRevision(11, 1, 2, "2x + 6 = 10"),
            StepRevision(20, 2, 1, "x = 2"),
        ]
        checks = [
            PathCheck(1, 10, None, "invalid"),
            PathCheck(2, 11, None, "valid"),
            PathCheck(3, 20, 10, "valid", is_terminal=True),
            PathCheck(4, 20, 11, "valid", is_terminal=True),
        ]

        result = evaluate_path(steps, checks)

        self.assertTrue(result.completed)
        self.assertEqual([step.id for step in result.steps], [11, 20])
        self.assertEqual([check.id for check in result.checks], [2, 4])

    def test_stale_missing_or_failed_current_check_blocks_completion(self):
        steps = [
            StepRevision(1, 1, 1, "2x = 4"),
            StepRevision(2, 2, 1, "x = 2"),
        ]
        cases = (
            [PathCheck(1, 1, None, "valid"), PathCheck(2, 2, 99, "valid")],
            [PathCheck(1, 1, None, "valid")],
            [PathCheck(1, 1, None, "valid"), PathCheck(2, 2, 1, "check_failed")],
        )

        for checks in cases:
            with self.subTest(checks=checks):
                self.assertFalse(evaluate_path(steps, checks).completed)

    def test_newest_check_for_an_exact_pair_wins(self):
        steps = [StepRevision(1, 1, 1, "x = 2")]
        checks = [
            PathCheck(1, 1, None, "check_failed"),
            PathCheck(2, 1, None, "valid", is_terminal=True),
        ]

        result = evaluate_path(steps, checks)

        self.assertTrue(result.completed)
        self.assertEqual(result.checks[0].id, 2)

    def test_empty_or_noncontiguous_path_is_not_complete(self):
        self.assertFalse(evaluate_path([], []).completed)
        self.assertFalse(
            evaluate_path(
                [StepRevision(2, 2, 1, "x = 2")],
                [PathCheck(1, 2, None, "valid")],
            ).completed
        )

    def test_removed_latest_revision_excluded_from_path(self):
        steps = [
            StepRevision(1, 1, 1, "2x + 6 = 10"),
            StepRevision(2, 2, 1, "2x = 4"),
            StepRevision(3, 3, 1, "x = 2"),
            StepRevision(4, 3, 2, "x = 2", removed=True),
        ]
        checks = [
            PathCheck(1, 1, None, "valid"),
            PathCheck(2, 2, 1, "valid"),
            PathCheck(3, 3, 2, "valid", is_terminal=True),
        ]

        result = evaluate_path(steps, checks)

        self.assertFalse(result.completed)
        self.assertEqual([step.id for step in result.steps], [1, 2])
        self.assertEqual([check.id for check in result.checks], [1, 2])


if __name__ == "__main__":
    unittest.main()
