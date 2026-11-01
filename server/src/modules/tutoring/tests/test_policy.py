"""Publication-policy checks; no provider, database, or API key."""

from dataclasses import replace
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from server.src.modules.mathematics import CheckResult
from server.src.modules.tutoring import (
    CandidateResponse, TutoringCandidateRejected, validate_candidate,
)
from server.src.modules.tutoring.tests.test_context import build, exchange, saved_state


def reply(level="hint", *, root=None, equations=(), target="current", **changes):
    return {
        "kind": "answer", "assistance_type": level,
        "message": "Inspect the same operation on both sides.",
        "worked_sequences": [] if root is None else [{
            "target": target, "root": root, "equations": list(equations),
        }],
        **changes,
    }


def context(level="hint", selected=102, **changes):
    return build(saved_state(), selected, help_level=level, **changes).context


class PolicyTests(unittest.TestCase):
    def reject(self, candidate, selected_context):
        with self.assertRaises(TutoringCandidateRejected):
            validate_candidate(candidate, selected_context)

    def test_concept_and_hint_allow_prose_without_declared_work(self):
        for level in ("concept", "hint"):
            candidate = reply(level)
            result = validate_candidate(candidate, context(level))
            self.assertIsInstance(result, CandidateResponse)
            self.assertEqual(result.model_dump(mode="json"), candidate)

    def test_permission_is_exact_and_does_not_inherit_or_downgrade(self):
        for requested in ("concept", "hint", "worked_step", "full_solution"):
            for declared in ("concept", "hint", "worked_step", "full_solution", "clarification"):
                if requested != declared:
                    with self.subTest(requested=requested, declared=declared):
                        self.reject(reply(declared), context(requested))

    def test_clarification_is_allowed_at_every_level_without_work(self):
        candidate = reply("clarification", kind="clarification")
        for level in ("concept", "hint", "worked_step", "full_solution"):
            self.assertEqual(validate_candidate(candidate, context(level)).kind, "clarification")
        self.assertEqual(validate_candidate(candidate, context(presentation="example")).kind, "clarification")
        self.reject(reply("hint", kind="clarification"), context())
        self.reject(reply("clarification", kind="clarification", root="x=2", equations=("2=x",)), context())

    def test_non_example_concept_and_hint_reject_every_worked_target(self):
        for level in ("concept", "hint"):
            for target in ("current", "example"):
                self.reject(reply(level, root="2x+6=10", equations=("2x=4",), target=target), context(level))

    def test_invalid_selected_step_is_corrected_from_valid_predecessor(self):
        candidate = reply("worked_step", root="2x+6=10", equations=("2x=4",))
        self.assertEqual(validate_candidate(candidate, context("worked_step")).worked_sequences[0].root, "2x+6=10")
        self.reject(reply("worked_step", root="2x=16", equations=("x=8",)), context("worked_step"))
        self.reject(reply("worked_step", root="2x+6=10", equations=("2x=4", "x=2")), context("worked_step"))
        self.reject(reply("worked_step", root="2x+6=10"), context("worked_step"))

    def test_worked_original_valid_selection_and_terminal_next_step(self):
        for selected, root, next_equation in (
            (None, "2(x+3)=10", "x+3=5"),
            (101, "2x+6=10", "2x=4"),
        ):
            self.assertEqual(validate_candidate(
                reply("worked_step", root=root, equations=(next_equation,)),
                context("worked_step", selected),
            ).assistance_type, "worked_step")
        state = saved_state(("2x=4",), ("valid",))
        terminal_context = build(state, 101, help_level="worked_step").context
        validate_candidate(reply("worked_step", root="2x=4", equations=("x=2",)), terminal_context)

    def test_unverified_prefix_requires_clarification_instead_of_work(self):
        for outcome in ("invalid", "unsupported", "check_failed"):
            state = saved_state(("2x=16", "x=8"), (outcome, "valid"))
            selected_context = build(state, 102, help_level="worked_step").context
            self.reject(reply("worked_step", root="x=8", equations=("8=x",)), selected_context)
            validate_candidate(reply("clarification", kind="clarification"), selected_context)
        for outcome in ("unsupported", "check_failed"):
            state = saved_state(outcomes=("valid", outcome))
            self.reject(
                reply("worked_step", root="2x+6=10", equations=("2x=4",)),
                build(state, 102, help_level="worked_step").context,
            )

    def test_full_solution_uses_original_even_when_selected_work_is_wrong(self):
        candidate = reply("full_solution", root="2(x+3)=10", equations=("x+3=5", "x=2"))
        validate_candidate(candidate, context("full_solution"))
        for root, equations in (
            ("2x=16", ("x=8",)),
            ("2(x+3)=10", ("2x=16", "x=8")),
            ("2(x+3)=10", ("2x=4",)),
            ("2(x+3)=10", ()),
        ):
            self.reject(reply("full_solution", root=root, equations=equations), context("full_solution"))

    def test_zero_transformation_solution_requires_supported_terminal_root(self):
        for root in ("x=-1/2", "0=0", "0=1"):
            state = replace(saved_state(), original_equation=root)
            selected_context = build(state, help_level="full_solution").context
            validate_candidate(reply("full_solution", root=root), selected_context)
        for root in ("2x=4", "x*x=4", "x=1/0"):
            state = replace(saved_state(), original_equation=root)
            selected_context = build(state, help_level="full_solution").context
            self.reject(reply("full_solution", root=root), selected_context)

    def test_examples_need_different_supported_solution_and_valid_path(self):
        for level in ("concept", "hint"):
            selected_context = context(level, presentation="example")
            validate_candidate(reply(level, root="3(x+2)=18", equations=("x+2=6", "x=4"), target="example"), selected_context)
            for root, equations, target in (
                (None, (), "example"),
                ("x=4", (), "example"),
                ("x=2", ("2=x",), "example"),
                ("2x=4", ("x=2",), "example"),
                ("x*x=4", ("x=4",), "example"),
                ("x=4", ("x=5",), "example"),
                ("x=4", ("4=x",), "current"),
            ):
                with self.subTest(root=root, target=target):
                    self.reject(reply(level, root=root, equations=equations, target=target), selected_context)

    def test_negative_fraction_and_zero_operations_use_actual_checker(self):
        for root, equations in (
            ("2x+1=0", ("2x=-1", "x=-1/2")),
            ("0x=0", ("0=0",)),
            ("0x=1", ("0=1",)),
        ):
            state = replace(saved_state(), original_equation=root)
            validate_candidate(reply("full_solution", root=root, equations=equations), build(state, help_level="full_solution").context)
        for equation in ("0=0", "x=4/0", "x*x=4", "x=3"):
            self.reject(reply("worked_step", root="2x+6=10", equations=(equation,)), context("worked_step"))

    def test_checker_failure_rejects_root_transition_and_example_comparison(self):
        selected_context = context("worked_step")
        candidate = reply("worked_step", root="2x+6=10", equations=("2x=4",))
        for status in ("invalid", "unsupported", "check_failed"):
            failure = CheckResult(status, "private feedback", "", "")
            with patch("server.src.modules.tutoring.policy.check_step", return_value=failure):
                self.reject(candidate, selected_context)
            valid = CheckResult("valid", "", "", "")
            with patch("server.src.modules.tutoring.policy.check_step", side_effect=(valid, failure)):
                self.reject(candidate, selected_context)
        for status in ("valid", "unsupported", "check_failed"):
            result = CheckResult(status, "", "", "")
            with patch("server.src.modules.tutoring.policy.check_step", return_value=result):
                self.reject(
                    reply(root="x=4", equations=("4=x",), target="example"),
                    context(presentation="example"),
                )

    def test_exact_text_and_transformation_limits_accept_the_boundary(self):
        validate_candidate(reply(message="a" * 4000), context())
        root = "x=2" + " " * 1021
        selected_context = build(replace(saved_state(), original_equation=root), help_level="full_solution").context
        validate_candidate(reply("full_solution", root=root, equations=("x=2",) * 12), selected_context)
        self.reject(reply("full_solution", root=root, equations=("x=2",) * 13), selected_context)

    def test_schema_rejects_unknown_missing_malformed_or_oversized_fields(self):
        base = reply()
        candidates = [None, "raw text", [], {}, reply(extra="secret"), reply(message=" "),
                      reply(message=2), reply(message="a" * 4001), reply(kind="other"),
                      reply(worked_sequences=None), reply(worked_sequences=[{}, {}])]
        candidates.extend({key: value for key, value in base.items() if key != missing} for missing in base)
        for candidate in candidates:
            with self.subTest(candidate_type=type(candidate).__name__):
                self.reject(candidate, context())
        for sequence in (
            {"target": "current", "root": "x=2", "equations": [], "extra": True},
            {"target": "current", "root": " " , "equations": []},
            {"target": "current", "root": "x=" + "2" * 1023, "equations": []},
            {"target": "current", "root": "x=2", "equations": ["x=2"] * 13},
            {"target": "current", "root": "x=2", "equations": [False]},
            {"target": "current", "root": "x=2", "equations": [" " ]},
        ):
            with self.assertRaises(ValidationError):
                CandidateResponse.model_validate(reply("full_solution", worked_sequences=[sequence]))
            self.reject(reply("full_solution", worked_sequences=[sequence]), context("full_solution"))

    def test_typed_candidates_are_revalidated_and_errors_do_not_echo_content(self):
        candidate = CandidateResponse.model_validate(reply())
        validate_candidate(candidate, context())
        candidate.worked_sequences.append({"secret": "private candidate"})
        with self.assertRaises(TutoringCandidateRejected) as caught:
            validate_candidate(candidate, context())
        self.assertNotIn("private candidate", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    def test_every_later_solution_transition_is_checked_and_rejection_keeps_input_intact(self):
        selected_context = context("full_solution")
        for last in ("x=3", "x*x=4", "x=4/0"):
            candidate = reply("full_solution", root="2(x+3)=10", equations=("x+3=5", last))
            with self.subTest(last=last):
                self.reject(candidate, selected_context)
                self.assertEqual(candidate["worked_sequences"][0]["equations"], ["x+3=5", last])
        valid = CheckResult("valid", "", "", "")
        failed = CheckResult("check_failed", "", "", "")
        with patch("server.src.modules.tutoring.policy.check_step", side_effect=(valid, valid, failed)) as checker:
            self.reject(reply("full_solution", root="2(x+3)=10", equations=("x+3=5", "x=2")), selected_context)
        self.assertEqual(checker.call_args_list[-1].args, ("x+3=5", "x=2"))

    def test_full_solution_remains_available_when_selected_check_is_unverified(self):
        candidate = reply("full_solution", root="2(x+3)=10", equations=("x+3=5", "x=2"))
        for outcome in ("unsupported", "check_failed"):
            selected_context = build(saved_state(outcomes=("valid", outcome)), 102, help_level="full_solution").context
            with self.subTest(outcome=outcome):
                validate_candidate(candidate, selected_context)
        state = replace(saved_state(), original_equation="x*x=4")
        for level, presentation, root, target in (
            ("worked_step", "standard", "x*x=4", "current"),
            ("full_solution", "standard", "x*x=4", "current"),
            ("hint", "example", "x=4", "example"),
        ):
            selected_context = build(state, help_level=level, presentation=presentation).context
            self.reject(reply(level, root=root, equations=("x=4",), target=target), selected_context)

    def test_historical_full_solution_and_presentation_do_not_raise_current_permission(self):
        solution = reply("full_solution", root="2(x+3)=10", equations=("x+3=5", "x=2"))
        parent = exchange(301, help_level="full_solution", published_response=solution,
                          published_assistance="full_solution")
        for presentation in ("standard", "simpler", "different_explanation"):
            selected_context = build(saved_state(), 102, ancestors=(parent,), parent_exchange_id=301,
                                     help_level="hint", presentation=presentation).context
            self.assertEqual(selected_context.ancestor_exchanges[0].help_level, "full_solution")
            self.reject(solution, selected_context)
            self.reject(reply(root="2x+6=10", equations=("2x=4",)), selected_context)
            validate_candidate(reply(), selected_context)

    def test_example_distinction_compares_solution_sets_including_degenerate_equations(self):
        for original, example_root, next_equation, allowed in (
            ("0x=0", "1=1", "2=2", False),
            ("0x=1", "1=2", "3=4", False),
            ("0x=0", "x=4", "4=x", True),
            ("x=2", "0=1", "1=0", True),
        ):
            selected_context = build(replace(saved_state(), original_equation=original),
                                     presentation="example").context
            candidate = reply(root=example_root, equations=(next_equation,), target="example")
            with self.subTest(original=original, example_root=example_root):
                if allowed:
                    validate_candidate(candidate, selected_context)
                else:
                    self.reject(candidate, selected_context)

    def test_schema_requires_nested_fields_and_revalidates_mutated_typed_equations(self):
        sequence = {"target": "current", "root": "2x+6=10", "equations": ["2x=4"]}
        for missing in sequence:
            incomplete = {key: value for key, value in sequence.items() if key != missing}
            with self.subTest(missing=missing), self.assertRaises(ValidationError):
                CandidateResponse.model_validate(reply("worked_step", worked_sequences=[incomplete]))
        typed = CandidateResponse.model_validate(reply("worked_step", worked_sequences=[sequence]))
        typed.worked_sequences[0].equations.append(False)
        self.reject(typed, context("worked_step"))
        for message, allowed in (("\U0001f642" * 4000, True), ("\U0001f642" * 4001, False)):
            if allowed:
                validate_candidate(reply(message=message), context())
            else:
                self.reject(reply(message=message), context())


if __name__ == "__main__":
    unittest.main()
