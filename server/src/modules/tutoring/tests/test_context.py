"""Saved-work context, disclosure boundaries, and deterministic prompt limits."""

import json
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import UUID

from server.src.modules.practice.model import AttemptState, PathCheck, StepRevision
from server.src.modules.practice.path import evaluate_path
from server.src.modules.tutoring.context import (
    MAX_ANCESTOR_EXCHANGES,
    MAX_CONTEXT_CHARS,
    MAX_EARLIER_STEPS,
    TutoringContextTooLarge,
    build_context,
)
from server.src.modules.tutoring.model import (
    TutoringConflict,
    TutoringExchange,
    TutoringNotFound,
    TutoringRequest,
)


REQUEST_KEY = UUID("00000000-0000-0000-0000-000000000001")


def saved_state(equations=("2x+6=10", "2x=16"), outcomes=("valid", "invalid")):
    steps = tuple(StepRevision(101 + i, i + 1, 1, eq) for i, eq in enumerate(equations))
    checks = tuple(
        PathCheck(201 + i, step.id, steps[i - 1].id if i else None, outcome, f"feedback {i}")
        for i, (step, outcome) in enumerate(zip(steps, outcomes))
    )
    path = evaluate_path(steps, checks)
    return AttemptState(34, "2(x+3)=10", len(steps), path.completed, steps, checks, path)


def request_for(state, selected=None, **changes):
    return TutoringRequest(**{
        "selected_step_id": selected,
        "question": "Tại sao bước này lại sai?",
        "reasoning": "Em đã chuyển vế.",
        "help_level": "hint",
        "expected_state_version": state.state_version,
        "client_request_key": REQUEST_KEY,
        **changes,
    })


def exchange(exchange_id, *, parent=None, version=0, **changes):
    now = datetime(2026, 10, 26, tzinfo=timezone.utc)
    return TutoringExchange(**{
        "id": exchange_id,
        "attempt_id": 34,
        "client_request_key": REQUEST_KEY,
        "selected_step_id": None,
        "check_id": None,
        "parent_exchange_id": parent,
        "attempt_state_version": version,
        "context_manifest": {},
        "question": "Hãy gợi ý cho em.",
        "student_reasoning": None,
        "help_level": "hint",
        "presentation": "standard",
        "status": "published",
        "published_response": {
            "kind": "answer",
            "assistance_type": "hint",
            "message": "Hãy thực hiện cùng một phép tính ở hai vế.",
            "worked_sequences": [],
        },
        "published_assistance": "hint",
        "model_id": "private-model",
        "prompt_version": "private-prompt",
        "policy_version": "private-policy",
        "returned_model_version": None,
        "usage": {"private_usage": 99},
        "latency_ms": 12,
        "failure_code": None,
        "created_at": now,
        "expires_at": now + timedelta(minutes=5),
        "finished_at": now,
        "published_at": now,
        **changes,
    })


def build(state, selected=None, *, ancestors=(), instruction="Tutor instructions", **changes):
    return build_context(
        state, request_for(state, selected, **changes), ancestors,
        system_instruction=instruction,
    )


class ContextTests(unittest.TestCase):
    def test_original_selection_has_no_invented_step_or_check(self):
        result = build(saved_state())
        context = result.context
        self.assertEqual(context.selected_equation, "2(x+3)=10")
        self.assertIsNone(context.previous_equation)
        self.assertIsNone(context.selected_check)
        self.assertEqual(context.earlier_steps, ())
        self.assertIsNone(context.path_to_predecessor_valid)
        self.assertIsNone(context.path_to_selected_valid)
        self.assertEqual(context.worked_step_root, context.original_equation)
        self.assertEqual(context.worked_step_root_source, "original")
        for key in ("selected_step_id", "check_id", "predecessor_step_id", "worked_step_root_step_id"):
            self.assertIsNone(result.context_manifest[key])

    def test_invalid_selection_binds_exact_saved_pair_and_predecessor_root(self):
        state = saved_state()
        result = build(state, 102)
        self.assertEqual(result.context.selected_equation, "2x=16")
        self.assertEqual(result.context.previous_equation, "2x+6=10")
        self.assertEqual(result.context.selected_check, state.checks[1])
        self.assertTrue(result.context.path_to_predecessor_valid)
        self.assertFalse(result.context.path_to_selected_valid)
        self.assertEqual(result.context.worked_step_root, "2x+6=10")
        self.assertEqual(result.context.worked_step_root_source, "predecessor")
        manifest = result.context_manifest
        self.assertEqual(manifest["selected_step_id"], "102")
        self.assertEqual(manifest["check_id"], "202")
        self.assertEqual(manifest["predecessor_step_id"], "101")
        self.assertEqual(manifest["worked_step_root_step_id"], "101")
        self.assertEqual(manifest["earlier_steps"], [{"step_id": "101", "check_id": "201"}])
        self.assertEqual(result.provider_context["work"]["selected_check"], {
            "outcome": "invalid", "feedback": "feedback 1",
        })

    def test_valid_selection_uses_selected_root(self):
        result = build(saved_state(("2x+6=10", "2x=4"), ("valid", "valid")), 102)
        self.assertTrue(result.context.path_to_selected_valid)
        self.assertEqual(result.context.worked_step_root, "2x=4")
        self.assertEqual(result.context.worked_step_root_source, "selected")
        self.assertEqual(result.context_manifest["worked_step_root_step_id"], "102")

    def test_invalid_first_step_uses_original_as_predecessor_root(self):
        result = build(saved_state(("2x+3=10",), ("invalid",)), 101)
        self.assertEqual(result.context.previous_equation, "2(x+3)=10")
        self.assertTrue(result.context.path_to_predecessor_valid)
        self.assertEqual(result.context.worked_step_root_source, "predecessor")
        self.assertEqual(result.context.worked_step_root, "2(x+3)=10")
        self.assertIsNone(result.context_manifest["worked_step_root_step_id"])

    def test_unsupported_and_failed_checks_never_supply_worked_root(self):
        for outcome in ("unsupported", "check_failed"):
            with self.subTest(outcome=outcome):
                result = build(saved_state(("2x=4",), (outcome,)), 101)
                self.assertFalse(result.context.path_to_selected_valid)
                self.assertIsNone(result.context.worked_step_root)
                self.assertIsNone(result.context.worked_step_root_source)

    def test_locally_valid_step_after_invalid_prefix_has_no_worked_root(self):
        result = build(saved_state(("2x=16", "x=8"), ("invalid", "valid")), 102)
        self.assertFalse(result.context.path_to_predecessor_valid)
        self.assertFalse(result.context.path_to_selected_valid)
        self.assertIsNone(result.context.worked_step_root)

    def test_version_and_selected_revision_guards(self):
        state = saved_state()
        with self.assertRaises(TutoringConflict):
            build(state, 102, expected_state_version=1)
        with self.assertRaises(TutoringNotFound):
            build(state, 999)
        newer = StepRevision(103, 2, 2, "2x=4")
        steps = state.steps + (newer,)
        updated = replace(state, steps=steps, current_path=evaluate_path(steps, state.checks))
        with self.assertRaises(TutoringConflict):
            build(updated, 102)

    def test_missing_or_wrong_pair_check_is_rejected(self):
        state = saved_state()
        missing = replace(state, checks=state.checks[:1], current_path=evaluate_path(state.steps, state.checks[:1]))
        with self.assertRaises(TutoringConflict):
            build(missing, 102)
        wrong = replace(state.checks[1], predecessor_step_id=None)
        forged_path = replace(state.current_path, checks=(state.checks[0], wrong))
        with self.assertRaises(TutoringConflict):
            build(replace(state, checks=(state.checks[0], wrong), current_path=forged_path), 102)

    def test_path_gap_prevents_worked_root(self):
        state = saved_state(("2x+6=10", "2x=4"), ("valid", "valid"))
        steps = (state.steps[0], replace(state.steps[1], position=3))
        state = replace(state, steps=steps, current_path=evaluate_path(steps, state.checks))
        result = build(state, 102)
        self.assertFalse(result.context.path_to_selected_valid)
        self.assertIsNone(result.context.worked_step_root)

    def test_history_is_parent_ordered_and_current_permission_is_independent(self):
        state = saved_state()
        oldest = exchange(301, version=1, help_level="full_solution")
        latest = exchange(302, parent=301, version=2)
        result = build(state, 102, ancestors=(latest, oldest), parent_exchange_id=302)
        self.assertEqual(result.context_manifest["ancestor_exchange_ids"], ["301", "302"])
        self.assertEqual([item["historical"] for item in result.provider_context["discussion"]], [True, False])
        self.assertEqual(result.provider_context["request"]["help_level"], "hint")
        self.assertEqual(result.provider_context["discussion"][0]["help_level"], "full_solution")

    def test_history_rejects_missing_foreign_unpublished_and_future_parent(self):
        state = saved_state()
        cases = [
            ((), TutoringNotFound),
            ((exchange(301, attempt_id=999),), TutoringNotFound),
            ((exchange(301, status="pending"),), TutoringConflict),
            ((exchange(301, version=3),), TutoringConflict),
            ((exchange(301, parent=300),), TutoringNotFound),
        ]
        for ancestors, error in cases:
            with self.subTest(ancestors=ancestors), self.assertRaises(error):
                build(state, ancestors=ancestors, parent_exchange_id=301)

    def test_history_rejects_unrelated_chain_and_unsolicited_ancestors(self):
        state = saved_state()
        with self.assertRaises(TutoringConflict):
            build(state, ancestors=(exchange(301),))
        with self.assertRaises(TutoringConflict):
            build(state, ancestors=(exchange(301), exchange(302)), parent_exchange_id=301)
        with self.assertRaises(TutoringConflict):
            build(state, ancestors=(exchange(301, parent=302), exchange(302, parent=301)), parent_exchange_id=302)

    def test_provider_history_whitelists_response_and_saved_work_labels(self):
        state = saved_state()
        response = {
            "kind": "answer", "assistance_type": "worked_step", "message": "Gợi ý",
            "worked_sequences": [{"target": "current", "root": "2(x+3)=10", "equations": ["2x+6=10"], "secret": "private-sequence"}],
            "diagnostics": "private-diagnostic",
        }
        ancestor = exchange(301, selected_step_id=101, check_id=201,
                            published_response=response, published_assistance="worked_step")
        result = build(state, ancestors=(ancestor,), parent_exchange_id=301)
        item = result.provider_context["discussion"][0]
        self.assertEqual(item["selected_work"], {
            "kind": "step", "equation": "2x+6=10", "position": 1, "revision_number": 1,
        })
        self.assertEqual(set(item), {"question", "reasoning", "help_level", "presentation", "selected_work", "historical", "response"})
        self.assertEqual(set(item["response"]), {"kind", "assistance_type", "message", "worked_sequences"})
        self.assertEqual(set(item["response"]["worked_sequences"][0]), {"target", "root", "equations"})
        serialized = result.serialized_context
        for private in ("private-model", "private-prompt", "private-policy", "private_usage", "private-diagnostic", "private-sequence", str(REQUEST_KEY)):
            self.assertNotIn(private, serialized)
        self.assertEqual(result.provider_context["evidence"]["cross_attempt_history"], "unavailable")

    def test_nearest_step_and_exchange_caps_count_all_omissions(self):
        state = saved_state(("x=2",) * 12, ("valid",) * 12)
        ancestors = tuple(exchange(301 + i, parent=300 + i if i else None) for i in range(9))
        result = build(state, 112, ancestors=ancestors, parent_exchange_id=309)
        self.assertEqual(len(result.context.earlier_steps), MAX_EARLIER_STEPS)
        self.assertEqual([step.position for step in result.context.earlier_steps], list(range(4, 12)))
        self.assertEqual(len(result.context.ancestor_exchanges), MAX_ANCESTOR_EXCHANGES)
        self.assertEqual(result.context_manifest["ancestor_exchange_ids"], [str(i) for i in range(304, 310)])
        self.assertEqual(result.context.omitted_earlier_step_count, 3)
        self.assertEqual(result.context.omitted_exchange_count, 3)

    def test_prefix_validity_includes_omitted_bad_steps(self):
        state = saved_state(("x=2",) * 12, ("invalid",) + ("valid",) * 11)
        result = build(state, 112)
        self.assertNotIn(state.steps[0], result.context.earlier_steps)
        self.assertFalse(result.context.path_to_predecessor_valid)
        self.assertFalse(result.context.path_to_selected_valid)
        self.assertIsNone(result.context.worked_step_root)

    def test_budget_omits_oldest_history_before_optional_steps(self):
        state = saved_state(("x=2",) * 5, ("valid",) * 5)
        response = {"kind": "answer", "assistance_type": "hint", "message": "a" * 1000, "worked_sequences": []}
        ancestors = (exchange(301, published_response=response), exchange(302, parent=301, published_response=response))
        baseline = build(state, 105, ancestors=ancestors, parent_exchange_id=302, instruction="")
        instruction = "s" * (MAX_CONTEXT_CHARS - len(baseline.serialized_context) + 100)
        result = build(state, 105, ancestors=ancestors, parent_exchange_id=302, instruction=instruction)
        self.assertEqual(result.context_manifest["ancestor_exchange_ids"], ["302"])
        self.assertEqual(result.context.earlier_steps, baseline.context.earlier_steps)
        self.assertEqual(result.context.omitted_exchange_count, 1)
        self.assertLessEqual(len(instruction) + len(result.serialized_context), MAX_CONTEXT_CHARS)

    def test_budget_prunes_optional_steps_but_preserves_predecessor(self):
        state = saved_state(("x=2" + " " * 500,) * 5, ("valid",) * 5)
        baseline = build(state, 105, instruction="")
        instruction = "s" * (MAX_CONTEXT_CHARS - len(baseline.serialized_context) + 100)
        result = build(state, 105, instruction=instruction)
        self.assertEqual(result.context.earlier_steps[-1], state.steps[-2])
        self.assertEqual([step.position for step in result.context.earlier_steps], [2, 3, 4])
        self.assertEqual(result.context.omitted_earlier_step_count, 1)
        self.assertEqual(result.context.previous_equation, state.steps[-2].equation_text)
        self.assertLessEqual(len(instruction) + len(result.serialized_context), MAX_CONTEXT_CHARS)

    def test_unicode_canonical_json_and_exact_mandatory_budget_boundary(self):
        state = saved_state()
        result = build(state, instruction="")
        canonical = json.dumps(result.provider_context, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        self.assertEqual(result.serialized_context, canonical)
        self.assertIn("Tại sao", canonical)
        self.assertGreater(len(canonical.encode("utf-8")), len(canonical))
        instruction = "ấ" * (MAX_CONTEXT_CHARS - len(canonical))
        exact = build(state, instruction=instruction)
        self.assertEqual(len(instruction) + len(exact.serialized_context), MAX_CONTEXT_CHARS)
        with self.assertRaises(TutoringContextTooLarge):
            build(state, instruction=instruction + "ấ")

    def test_mandatory_predecessor_and_feedback_are_never_truncated(self):
        state = saved_state()
        huge_check = replace(state.checks[1], feedback="diagnostic " * 3000)
        checks = (state.checks[0], huge_check)
        state = replace(state, checks=checks, current_path=evaluate_path(state.steps, checks))
        with self.assertRaises(TutoringContextTooLarge):
            build(state, 102)

    def test_malformed_published_history_is_rejected_before_projection(self):
        state = saved_state()
        for response in (
            {"kind": "answer", "assistance_type": "hint", "message": 42, "worked_sequences": []},
            {"kind": "answer", "assistance_type": "hint", "message": "hint", "worked_sequences": "raw"},
            {"kind": "answer", "assistance_type": "hint", "message": "hint", "worked_sequences": [
                {"target": "current", "root": "x=2", "equations": [42]},
            ]},
        ):
            with self.subTest(response=response), self.assertRaises(TutoringConflict):
                build(state, ancestors=(exchange(301, published_response=response),), parent_exchange_id=301)

    def test_retry_uses_latest_check_for_the_exact_selected_pair(self):
        state = saved_state(("2x+6=10", "2x=4"), ("valid", "check_failed"))
        retry = replace(state.checks[1], id=203, outcome="valid", feedback="retry succeeded")
        checks = (retry,) + state.checks  # Input order must not choose the old check.
        state = replace(state, checks=checks, current_path=evaluate_path(state.steps, checks))
        result = build(state, 102)
        self.assertEqual(result.context_manifest["check_id"], "203")
        self.assertEqual(result.context.selected_check.feedback, "retry succeeded")
        self.assertEqual(result.context.worked_step_root, "2x=4")

    def test_corrected_predecessor_requires_rebound_check_and_keeps_old_history(self):
        state = saved_state()
        parent = exchange(301, version=2, selected_step_id=101, check_id=201)
        corrected = StepRevision(103, 1, 2, "x+3=5")
        steps = state.steps + (corrected,)
        first_check = PathCheck(203, 103, None, "valid")
        checks = state.checks + (first_check,)
        updated = replace(state, state_version=3, steps=steps, checks=checks,
                          current_path=evaluate_path(steps, checks))
        with self.assertRaises(TutoringConflict):
            build(updated, 102)
        rebound = PathCheck(204, 102, 103, "invalid", "new predecessor checked")
        checks += (rebound,)
        updated = replace(updated, checks=checks, current_path=evaluate_path(steps, checks))
        result = build(updated, 102, ancestors=(parent,), parent_exchange_id=301)
        self.assertEqual(result.context.previous_equation, "x+3=5")
        self.assertEqual(result.context_manifest["predecessor_step_id"], "103")
        self.assertEqual(result.context_manifest["check_id"], "204")
        self.assertEqual(result.context.worked_step_root, "x+3=5")
        historical = result.provider_context["discussion"][0]
        self.assertTrue(historical["historical"])
        self.assertEqual(historical["selected_work"]["equation"], "2x+6=10")
        self.assertEqual(historical["selected_work"]["revision_number"], 1)

    def test_missing_earlier_check_is_explicit_and_blocks_worked_root(self):
        state = saved_state(("2x+6=10", "2x=4"), ("valid", "valid"))
        checks = state.checks[1:]
        state = replace(state, checks=checks, current_path=evaluate_path(state.steps, checks))
        result = build(state, 102)
        self.assertEqual(result.provider_context["work"]["earlier_steps"][0]["check"], None)
        self.assertEqual(result.context_manifest["earlier_steps"], [{"step_id": "101", "check_id": None}])
        self.assertFalse(result.context.path_to_predecessor_valid)
        self.assertFalse(result.context.path_to_selected_valid)
        self.assertIsNone(result.context.worked_step_root)

    def test_ancestor_scope_and_publication_are_checked_even_before_history_cap(self):
        state = saved_state()
        chain = tuple(exchange(301 + i, parent=300 + i if i else None) for i in range(8))
        for status in ("pending", "failed", "rejected", "stale"):
            bad = replace(chain[0], status=status)
            with self.subTest(status=status), self.assertRaises(TutoringConflict):
                build(state, ancestors=(bad,) + chain[1:], parent_exchange_id=308)
        with self.assertRaises(TutoringNotFound):
            build(state, ancestors=(replace(chain[0], attempt_id=35),) + chain[1:], parent_exchange_id=308)
        with self.assertRaises(TutoringConflict):
            build(state, ancestors=chain + (chain[0],), parent_exchange_id=308)

    def test_provider_projection_excludes_bigint_bindings_and_manifest_metadata(self):
        state = saved_state()
        step_id, check_id, attempt_id, exchange_id = (9_223_372_036_854_775_000 + i for i in range(4))
        step = replace(state.steps[0], id=step_id)
        check = replace(state.checks[0], id=check_id, step_id=step_id)
        state = replace(state, id=attempt_id, steps=(step,), checks=(check,),
                        current_path=evaluate_path((step,), (check,)))
        parent = exchange(exchange_id, attempt_id=attempt_id,
                          context_manifest={"account_email": "private@example.test"})
        result = build(state, step_id, ancestors=(parent,), parent_exchange_id=exchange_id)
        self.assertEqual(result.context_manifest["selected_step_id"], str(step_id))
        self.assertEqual(result.context_manifest["check_id"], str(check_id))
        self.assertEqual(result.context_manifest["ancestor_exchange_ids"], [str(exchange_id)])
        payload = result.provider_context
        self.assertEqual(set(payload), {"request", "work", "discussion", "evidence"})
        self.assertEqual(set(payload["request"]), {"question", "reasoning", "help_level", "presentation"})
        self.assertEqual(payload["work"]["earlier_steps"], [])
        for private in (str(step_id), str(check_id), str(attempt_id), str(exchange_id),
                        str(REQUEST_KEY), "private@example.test", "account_email"):
            self.assertNotIn(private, result.serialized_context)

    def test_selected_check_outcomes_and_feedback_are_preserved_without_diagnosis(self):
        for outcome in ("valid", "invalid", "unsupported", "check_failed"):
            with self.subTest(outcome=outcome):
                state = saved_state(("2x=4",), (outcome,))
                result = build(state, 101)
                self.assertEqual(result.provider_context["work"]["selected_check"], {
                    "outcome": outcome, "feedback": "feedback 0",
                })
                self.assertNotIn("misconception", result.serialized_context)

    def test_budget_can_omit_all_history_then_steps_without_losing_mandatory_work(self):
        state = saved_state(("x=2" + " " * 500,) * 5, ("valid",) * 5)
        without_history = build(state, 105, instruction="")
        instruction = "s" * (MAX_CONTEXT_CHARS - len(without_history.serialized_context) + 100)
        chain = (exchange(301), exchange(302, parent=301))
        result = build(state, 105, ancestors=chain, parent_exchange_id=302, instruction=instruction)
        self.assertEqual(result.context.omitted_exchange_count, 2)
        self.assertEqual(result.context.omitted_earlier_step_count, 1)
        self.assertEqual(result.context_manifest["ancestor_exchange_ids"], [])
        self.assertEqual([step.position for step in result.context.earlier_steps], [2, 3, 4])
        self.assertEqual(result.context.previous_equation, state.steps[3].equation_text)
        self.assertEqual(result.context.selected_equation, state.steps[4].equation_text)
        self.assertEqual(result.context.selected_check, state.checks[4])
        self.assertEqual(result.context.request.question, without_history.context.request.question)
        self.assertEqual(result.context.request.reasoning, without_history.context.request.reasoning)
        self.assertLessEqual(len(instruction) + len(result.serialized_context), MAX_CONTEXT_CHARS)


if __name__ == "__main__":
    unittest.main()
