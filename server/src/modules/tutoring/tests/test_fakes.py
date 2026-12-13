"""Verify deterministic, finite and pausable provider fakes without a model key."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Event
import unittest
from unittest.mock import patch

from server.src.modules.mathematics import StackCheck
from server.src.modules.tutoring import TutorProviderError, validate_candidate
from server.src.modules.tutoring.tests.fakes import FakeTutor, candidate_response
from server.src.modules.tutoring.tests.test_context import build, saved_state


class FakeTutorTests(unittest.TestCase):
    def test_candidates_for_every_level_and_clarification_pass_real_policy(self):
        instruction = "Offline trusted instruction."
        for level, candidate in (
            ("concept", candidate_response("concept")),
            ("hint", candidate_response()),
            ("worked_step", candidate_response("worked_step", root="2x+6=10", equations=("2x=4",))),
            ("full_solution", candidate_response("full_solution", root="2(x+3)=10", equations=("x+3=5", "x=2"))),
            ("hint", candidate_response("clarification", kind="clarification")),
            ("concept", candidate_response("concept", root="3*x=12", equations=("x=4",), target="example")),
        ):
            presentation = "example" if candidate.worked_sequences and candidate.worked_sequences[0].target == "example" else "standard"
            context = build(saved_state(), 102, instruction=instruction, help_level=level,
                            presentation=presentation)
            fake = FakeTutor([candidate], system_instruction=instruction)
            with patch("server.src.modules.tutoring.provider.genai.Client") as client:
                result = fake.generate(context)
            client.assert_not_called()
            with (
                patch("server.src.modules.tutoring.policy.validate_stack_equation"),
                patch(
                    "server.src.modules.tutoring.policy.check_stack_step",
                    side_effect=[StackCheck("invalid"), StackCheck("valid", terminal=True)]
                    if presentation == "example"
                    else [StackCheck("valid", terminal=True)],
                ),
            ):
                self.assertEqual(validate_candidate(result.candidate, context.context), candidate)
            self.assertEqual(fake.contexts, [context])
            self.assertEqual(fake.prompt_version, sha256(instruction.encode("utf-8")).hexdigest())
            self.assertEqual(result.returned_model_version, "offline-fake")

    def test_explicit_errors_and_exhaustion_catch_unexpected_extra_calls(self):
        context = build(saved_state())
        error = TutorProviderError("quota", latency_ms=12)
        fake = FakeTutor([error, candidate_response()])
        with self.assertRaises(TutorProviderError) as caught:
            fake.generate(context)
        self.assertIs(caught.exception, error)
        self.assertEqual(fake.generate(context).candidate.assistance_type, "hint")
        with self.assertRaisesRegex(AssertionError, "unexpected extra tutor call"):
            fake.generate(context)
        self.assertEqual(len(fake.contexts), 3)

    def test_generation_can_pause_for_later_edit_or_session_revocation_tests(self):
        started, release = Event(), Event()
        fake = FakeTutor([candidate_response()], started=started, release=release)
        context = build(saved_state())
        with ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(fake.generate, context)
            try:
                self.assertTrue(started.wait(timeout=2))
                self.assertFalse(pending.done())
                self.assertEqual(fake.contexts, [context])
            finally:
                release.set()
            self.assertEqual(pending.result(timeout=2).candidate.assistance_type, "hint")


if __name__ == "__main__":
    unittest.main()
