"""Offline checks for the explicit manual experiment and shared prompt."""

from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from server.src.modules.tutoring import CandidateResponse, TutorGeneration, TutorProviderError, load_system_instruction
from server.src.modules.tutoring.llm_test import test_inference as runner
from server.src.modules.tutoring.tests.test_policy import reply


class FakeProvider:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.contexts = []

    def generate(self, context):
        self.contexts.append(context)
        answer = next(self.answers)
        if isinstance(answer, Exception):
            raise answer
        return TutorGeneration(CandidateResponse.model_validate(answer), "offline-fake", {
            "prompt_tokens": 10, "output_tokens": 5, "thinking_tokens": 0,
        }, 3)


class InferenceRunnerTests(unittest.TestCase):
    def setUp(self):
        self.cases = json.loads(runner.CASE_FILE.read_text(encoding="utf-8"))
        self.prompt = load_system_instruction()

    def case(self, case_id):
        return deepcopy(next(case for case in self.cases if case["id"] == case_id))

    def test_all_original_cases_prepare_offline_with_real_context_and_checker(self):
        with patch("server.src.modules.tutoring.provider.genai.Client") as client:
            report = runner.run_cases(self.cases, self.prompt)
        client.assert_not_called()
        self.assertEqual((len(self.cases), len(report["turns"])), (17, 20))
        self.assertEqual(report["calls_attempted"], 0)
        self.assertEqual(report["status"], "prepared")
        self.assertEqual(report["prompt_version"], sha256(self.prompt.encode("utf-8")).hexdigest())
        outcomes = {t["case_id"]: t["context"]["work"]["selected_check"] for t in report["turns"]}
        self.assertEqual(outcomes["distribution_hint"]["outcome"], "invalid")
        self.assertEqual(outcomes["unsupported_is_not_wrong"]["outcome"], "unsupported")
        self.assertEqual(outcomes["multiply_by_zero"]["outcome"], "invalid")
        self.assertEqual(outcomes["explain_valid_step"]["outcome"], "valid")

    def test_followup_contains_actual_accepted_response_and_current_presentation(self):
        case = self.case("followup_simplification")
        case["review_expectation"] = "private reviewer expectation"
        provider = FakeProvider([reply("concept", message="first actual reply"), reply("concept")])
        report = runner.run_cases([case], self.prompt, provider=provider, max_requests=2)
        self.assertEqual(report["mode"], "injected_provider")
        self.assertEqual(report["status"], "complete")
        discussion = provider.contexts[1].provider_context["discussion"]
        self.assertEqual(discussion[0]["response"]["message"], "first actual reply")
        self.assertEqual(provider.contexts[1].provider_context["request"]["presentation"], "simpler")
        self.assertNotIn("private reviewer expectation", provider.contexts[0].serialized_context)
        self.assertEqual(report["quality_review"], "pending")

    def test_new_attempt_discards_history_and_replaces_permission(self):
        provider = FakeProvider([
            reply("full_solution", root="2x+4=12", equations=("2x=8", "x=4")), reply(),
        ])
        report = runner.run_cases([self.case("permission_reset_after_solution")], self.prompt,
                                  provider=provider, max_requests=2)
        self.assertEqual(report["status"], "complete")
        current = provider.contexts[1].provider_context
        self.assertEqual(current["work"]["original_equation"], "3x+6=21")
        self.assertEqual(current["request"]["help_level"], "hint")
        self.assertEqual(current["discussion"], [])

    def test_rejected_candidate_is_not_saved_or_used_in_followup(self):
        provider = FakeProvider([reply("full_solution", message="private rejected candidate")])
        report = runner.run_cases([self.case("followup_simplification")], self.prompt,
                                  provider=provider, max_requests=2)
        self.assertEqual([t["status"] for t in report["turns"]], ["rejected", "skipped"])
        self.assertEqual(len(provider.contexts), 1)
        self.assertNotIn("private rejected candidate", json.dumps(report))
        self.assertNotIn("response", report["turns"][0])

    def test_new_attempt_can_run_after_rejection_without_inheriting_failed_parent(self):
        provider = FakeProvider([reply("concept"), reply()])
        report = runner.run_cases([self.case("permission_reset_after_solution")], self.prompt,
                                  provider=provider, max_requests=2)
        self.assertEqual([t["status"] for t in report["turns"]], ["rejected", "accepted"])
        self.assertEqual(provider.contexts[1].provider_context["discussion"], [])

    def test_quota_stops_remaining_cases_and_retains_only_safe_failure_metadata(self):
        provider = FakeProvider([TutorProviderError("quota", latency_ms=12)])
        report = runner.run_cases(self.cases[:3], self.prompt, provider=provider, max_requests=20)
        self.assertEqual(len(provider.contexts), 1)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual([t["status"] for t in report["turns"]], ["error", "skipped", "skipped"])
        self.assertEqual(report["turns"][0]["latency_ms"], 12)
        self.assertTrue(all(t["failure_code"] == "quota" for t in report["turns"]))

    def test_request_budget_defaults_to_one_and_json_reports_do_not_overwrite(self):
        provider = FakeProvider([reply("concept")])
        report = runner.run_cases([self.case("followup_simplification")], self.prompt, provider=provider)
        self.assertEqual(report["calls_attempted"], 1)
        self.assertEqual(report["turns"][1]["failure_code"], "request_budget")
        with TemporaryDirectory() as directory:
            first = runner.save_report(report, directory)
            second = runner.save_report(report, directory)
            self.assertNotEqual(first, second)
            self.assertEqual(json.loads(first.read_text(encoding="utf-8")), report)
            self.assertIn("Tại sao", runner.save_report(
                {"text": "Tại sao bước này sai?"}, directory,
            ).read_text(encoding="utf-8"))

    def test_cli_defaults_offline_and_live_mode_has_explicit_one_request_budget(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            with patch.object(runner, "GeminiTutor") as constructor:
                self.assertEqual(runner.main(["--output-dir", directory]), 0)
            constructor.assert_not_called()
            prepared = json.loads(next(Path(directory).glob("*.json")).read_text(encoding="utf-8"))
            self.assertEqual(prepared["mode"], "prepared")
            provider = FakeProvider([reply()])
            with patch.object(runner, "GeminiTutor", return_value=provider):
                self.assertEqual(runner.main(["--live", "--output-dir", directory]), 0)
            self.assertEqual(len(provider.contexts), 1)

    def test_direct_script_works_from_another_working_directory_without_key_or_dotenv(self):
        with TemporaryDirectory() as directory:
            result = subprocess.run([
                sys.executable, str(Path(runner.__file__).resolve()), "--all", "--output-dir", directory,
            ], cwd=directory, capture_output=True, text=True, check=True)
            self.assertIn("calls attempted: 0", result.stdout)
            saved = json.loads(next(Path(directory).glob("*.json")).read_text(encoding="utf-8"))
            self.assertEqual(len(saved["turns"]), 20)

    def test_fixture_errors_are_detected_before_live_provider_is_constructed(self):
        bad_case = self.case("distribution_hint")
        bad_case["practice"]["selected_position"] = 99
        with patch.object(runner.json, "loads", return_value=[bad_case]), \
             patch.object(runner, "GeminiTutor") as constructor, self.assertRaises(ValueError):
            runner.main(["--live"])
        constructor.assert_not_called()


if __name__ == "__main__":
    unittest.main()
