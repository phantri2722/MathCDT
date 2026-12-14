"""Publication-policy checks; no provider, database, or API key."""

from dataclasses import replace
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from server.src.modules.mathematics import StackCheck, StackTechnicalError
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


def _fake_stack_check(problem, prior, current, **_kwargs):
    # Minimal deterministic stub for policy unit tests (real STACK is tested in integration).
    chain = [problem, *prior, current]
    last = chain[-1].replace(" ", "")
    if "x=3" in last or "x=8" in last or "x=5" in last or "2*x=16" in " ".join(chain):
        return StackCheck("invalid", terminal=False)
    terminal = last in ("x=2", "x=-1/2", "x=4", "4=x", "2=x")
    return StackCheck("valid", terminal=terminal)


class PolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._stack_patch = patch(
            "server.src.modules.tutoring.policy.check_stack_step",
            side_effect=_fake_stack_check,
        )
        self._stack_patch.start()
        self.addCleanup(self._stack_patch.stop)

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
                self.reject(reply(level, root="2*x+6=10", equations=("2*x=4",), target=target), context(level))

    def test_invalid_selected_step_is_corrected_from_valid_predecessor(self):
        candidate = reply("worked_step", root="2x+6=10", equations=("2*x=4",))
        with patch("server.src.modules.tutoring.policy.validate_stack_equation"):
            self.assertEqual(validate_candidate(candidate, context("worked_step")).worked_sequences[0].root, "2x+6=10")
        self.reject(reply("worked_step", root="2*x=16", equations=("x=8",)), context("worked_step"))
        self.reject(reply("worked_step", root="2x+6=10", equations=("2*x=4", "x=2")), context("worked_step"))
        self.reject(reply("worked_step", root="2x+6=10"), context("worked_step"))

    def test_worked_original_valid_selection_and_terminal_next_step(self):
        with patch("server.src.modules.tutoring.policy.validate_stack_equation"):
            for selected, root, next_equation in (
                (None, "2(x+3)=10", "x+3=5"),
                (101, "2x+6=10", "2*x=4"),
            ):
                self.assertEqual(validate_candidate(
                    reply("worked_step", root=root, equations=(next_equation,)),
                    context("worked_step", selected),
                ).assistance_type, "worked_step")
        state = saved_state(("2*x=4",), ("valid",))
        terminal_context = build(state, 101, help_level="worked_step").context
        validate_candidate(reply("worked_step", root="2*x=4", equations=("x=2",)), terminal_context)

    def test_unverified_prefix_requires_clarification_instead_of_work(self):
        for outcome in ("invalid", "unsupported", "check_failed"):
            state = saved_state(("2*x=16", "x=8"), (outcome, "valid"))
            selected_context = build(state, 102, help_level="worked_step").context
            self.reject(reply("worked_step", root="x=8", equations=("8=x",)), selected_context)
            validate_candidate(reply("clarification", kind="clarification"), selected_context)
        for outcome in ("unsupported", "check_failed"):
            state = saved_state(outcomes=("valid", outcome))
            self.reject(
                reply("worked_step", root="2*x+6=10", equations=("2*x=4",)),
                build(state, 102, help_level="worked_step").context,
            )

    def test_full_solution_uses_original_even_when_selected_work_is_wrong(self):
        with patch("server.src.modules.tutoring.policy.validate_stack_equation"):
            candidate = reply("full_solution", root="2(x+3)=10", equations=("x+3=5", "x=2"))
            validate_candidate(candidate, context("full_solution"))
            for root, equations in (
                ("2*x=16", ("x=8",)),
                ("2(x+3)=10", ("2*x=16", "x=8")),
                ("2(x+3)=10", ("2*x=4",)),
                ("2(x+3)=10", ()),
            ):
                self.reject(reply("full_solution", root=root, equations=equations), context("full_solution"))

    def test_zero_transformation_solution_requires_supported_terminal_root(self):
        for root in ("x=-1/2",):
            state = replace(saved_state(), original_equation=root)
            selected_context = build(state, help_level="full_solution").context
            validate_candidate(reply("full_solution", root=root), selected_context)
        for root in ("2*x=4", "x=1/0", "1=1"):
            state = replace(saved_state(), original_equation=root)
            selected_context = build(state, help_level="full_solution").context
            self.reject(reply("full_solution", root=root), selected_context)

    def test_examples_need_different_supported_solution_and_valid_path(self):
        for level in ("concept", "hint"):
            selected_context = context(level, presentation="example")
            with patch(
                "server.src.modules.tutoring.policy.check_stack_step",
                side_effect=[StackCheck("invalid"), StackCheck("valid", terminal=True)],
            ):
                validate_candidate(reply(level, root="3*(x+2)=18", equations=("x+2=6", "x=4"), target="example"), selected_context)
            for root, equations, target in (
                (None, (), "example"),
                ("x=4", (), "example"),
                ("x=4", ("x=5",), "example"),
                ("x=4", ("4=x",), "current"),
            ):
                with self.subTest(root=root, target=target):
                    self.reject(reply(level, root=root, equations=equations, target=target), selected_context)

    def test_checker_failure_rejects_root_transition_and_example_comparison(self):
        selected_context = context("worked_step")
        candidate = reply("worked_step", root="2*x+6=10", equations=("2*x=4",))
        with patch("server.src.modules.tutoring.policy.validate_stack_equation"):
            for status in ("invalid", "unsupported", "check_failed"):
                with patch("server.src.modules.tutoring.policy.check_stack_step", return_value=StackCheck(status)):
                    self.reject(candidate, selected_context)
            with patch("server.src.modules.tutoring.policy.check_stack_step", side_effect=StackTechnicalError("down")):
                self.reject(candidate, selected_context)
            for status in ("valid", "unsupported", "check_failed"):
                with patch("server.src.modules.tutoring.policy.check_stack_step", return_value=StackCheck(status)):
                    self.reject(
                        reply(root="x=4", equations=("4=x",), target="example"),
                        context(presentation="example"),
                    )

    def test_exact_text_and_transformation_limits_accept_the_boundary(self):
        validate_candidate(reply(message="a" * 4000), context())
        root = "x=2" + " " * 197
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
            {"target": "current", "root": " ", "equations": []},
            {"target": "current", "root": "x=" + "2" * 1023, "equations": []},
            {"target": "current", "root": "x=2", "equations": ["x=2"] * 13},
            {"target": "current", "root": "x=2", "equations": [False]},
            {"target": "current", "root": "x=2", "equations": [" "]},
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
        with patch("server.src.modules.tutoring.policy.validate_stack_equation"):
            for last in ("x=3", "x=4/0"):
                candidate = reply("full_solution", root="2(x+3)=10", equations=("x+3=5", last))
                with self.subTest(last=last):
                    if last == "x=4/0":
                        with patch("server.src.modules.tutoring.policy.check_stack_step", return_value=StackCheck("unsupported")):
                            self.reject(candidate, selected_context)
                    else:
                        self.reject(candidate, selected_context)
                    self.assertEqual(candidate["worked_sequences"][0]["equations"], ["x+3=5", last])
            with patch(
                "server.src.modules.tutoring.policy.check_stack_step",
                return_value=StackCheck("check_failed"),
            ) as checker:
                self.reject(reply("full_solution", root="2(x+3)=10", equations=("x+3=5", "x=2")), selected_context)
            self.assertEqual(checker.call_args_list[-1].args, ("2(x+3)=10", ["x+3=5"], "x=2"))

    def test_prime_factor_intermediate_worked_step_validates_against_original_integer(self):
        from server.src.modules.practice.model import AttemptState, PathCheck, PathEvaluation, StepRevision
        step = StepRevision(101, 1, 1, "4*63")
        check = PathCheck(201, 101, None, "valid", "ok", is_terminal=False)
        state = AttemptState(
            35, "252", 1, False, (step,), (check,), PathEvaluation((step,), (check,), False),
            problem_kind="prime_factor",
        )
        pf_context = build(state, 101, help_level="worked_step").context
        candidate = reply("worked_step", root="4*63", equations=("2^2*63",))
        with (
            patch("server.src.modules.tutoring.policy.validate_stack_equation") as validate_eq,
            patch(
                "server.src.modules.tutoring.policy.check_stack_step",
                return_value=StackCheck("valid", terminal=False),
            ) as checker,
        ):
            accepted = validate_candidate(candidate, pf_context)
        self.assertEqual(accepted.worked_sequences[0].equations, ["2^2*63"])
        validate_eq.assert_called_once_with("252", kind="prime_factor", assume_pos=False)
        checker.assert_called_once_with(
            "252", ["4*63"], "2^2*63", kind="prime_factor", assume_pos=False
        )
