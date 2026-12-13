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

from server.src.modules.mathematics import StackCheck
from server.src.modules.tutoring import TutorProviderError, load_system_instruction
from server.src.modules.tutoring.llm_test import test_inference as runner
from server.src.modules.tutoring.tests.fakes import FakeTutor
from server.src.modules.tutoring.tests.test_policy import reply


class InferenceRunnerTests(unittest.TestCase):
    def setUp(self):
        self.cases = json.loads(runner.CASE_FILE.read_text(encoding="utf-8"))
        self.prompt = load_system_instruction()

    def case(self, case_id):
        return deepcopy(next(case for case in self.cases if case["id"] == case_id))

    def test_all_original_cases_prepare_offline_with_real_context_and_checker(self):
        originals = [case for case in self.cases if case.get("evaluation_set", "original") == "original"]
        with patch("server.src.modules.tutoring.provider.genai.Client") as client:
            report = runner.run_cases(originals, self.prompt)
        client.assert_not_called()
        self.assertEqual((len(originals), len(report["turns"])), (17, 20))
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
        provider = FakeTutor([reply("concept", message="first actual reply"), reply("concept")])
        report = runner.run_cases([case], self.prompt, provider=provider, max_requests=2)
        self.assertEqual(report["mode"], "injected_provider")
        self.assertEqual(report["status"], "complete")
        discussion = provider.contexts[1].provider_context["discussion"]
        self.assertEqual(discussion[0]["response"]["message"], "first actual reply")
        self.assertEqual(provider.contexts[1].provider_context["request"]["presentation"], "simpler")
        self.assertNotIn("private reviewer expectation", provider.contexts[0].serialized_context)
        self.assertEqual(report["quality_review"], "pending")

    def test_new_attempt_discards_history_and_replaces_permission(self):
        provider = FakeTutor([
            reply("full_solution", root="2x+4=12", equations=("2x=8", "x=4")), reply(),
        ])
        with (
            patch("server.src.modules.tutoring.policy.validate_stack_equation"),
            patch("server.src.modules.tutoring.policy.check_stack_step", return_value=StackCheck("valid", terminal=True)),
        ):
            report = runner.run_cases([self.case("permission_reset_after_solution")], self.prompt,
                                      provider=provider, max_requests=2)
        self.assertEqual(report["status"], "complete")
        current = provider.contexts[1].provider_context
        self.assertEqual(current["work"]["original_equation"], "3x+6=21")
        self.assertEqual(current["request"]["help_level"], "hint")
        self.assertEqual(current["discussion"], [])

    def test_rejected_candidate_is_not_saved_or_used_in_followup(self):
        provider = FakeTutor([reply("full_solution", message="private rejected candidate")])
        report = runner.run_cases([self.case("followup_simplification")], self.prompt,
                                  provider=provider, max_requests=2)
        self.assertEqual([t["status"] for t in report["turns"]], ["rejected", "skipped"])
        self.assertEqual(len(provider.contexts), 1)
        self.assertNotIn("private rejected candidate", json.dumps(report))
        self.assertNotIn("response", report["turns"][0])

    def test_new_attempt_can_run_after_rejection_without_inheriting_failed_parent(self):
        provider = FakeTutor([reply("concept"), reply()])
        report = runner.run_cases([self.case("permission_reset_after_solution")], self.prompt,
                                  provider=provider, max_requests=2)
        self.assertEqual([t["status"] for t in report["turns"]], ["rejected", "accepted"])
        self.assertEqual(provider.contexts[1].provider_context["discussion"], [])

    def test_quota_stops_remaining_cases_and_retains_only_safe_failure_metadata(self):
        provider = FakeTutor([TutorProviderError("quota", latency_ms=12)])
        report = runner.run_cases(self.cases[:3], self.prompt, provider=provider, max_requests=20)
        self.assertEqual(len(provider.contexts), 1)
        self.assertEqual(report["status"], "error")
        self.assertEqual([t["status"] for t in report["turns"]], ["error", "skipped", "skipped"])
        self.assertEqual(report["turns"][0]["latency_ms"], 12)
        self.assertTrue(all(t["failure_code"] == "quota" for t in report["turns"]))

    def test_request_budget_defaults_to_one_and_json_reports_do_not_overwrite(self):
        provider = FakeTutor([reply("concept")])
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
            provider = FakeTutor([reply()])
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
            self.assertEqual(len(saved["turns"]), sum(1 + len(case.get("follow_ups", [])) for case in self.cases))

    def test_fixture_errors_are_detected_before_live_provider_is_constructed(self):
        bad_case = self.case("distribution_hint")
        bad_case["practice"]["selected_position"] = 99
        with patch.object(runner.json, "loads", return_value=[bad_case]), \
             patch.object(runner, "GeminiTutor") as constructor, self.assertRaises(ValueError):
            runner.main(["--live"])
        constructor.assert_not_called()

    def test_fresh_fixtures_prepare_without_changing_the_original_set(self):
        fresh = [case for case in self.cases if case.get("evaluation_set") == "fresh"]
        report = runner.run_cases(fresh, self.prompt)
        self.assertEqual((len(self.cases), len(fresh), len(report["turns"])), (29, 12, 14))
        self.assertEqual(report["calls_attempted"], 0)
        self.assertEqual(report["turn_counts"]["prepared"], 14)
        work = {t["case_id"]: t["context"]["work"] for t in report["turns"]}
        self.assertEqual(work["fresh_invalid_second_worked"]["worked_step_root"], "2x+6=10")
        self.assertIsNone(work["fresh_unverified_prefix_worked"]["worked_step_root"])
        self.assertIsNone(work["fresh_original_selected_after_saved_error"]["selected_check"])
        self.assertEqual(work["fresh_selected_earlier_step"]["selected_equation"], "2x+6=10")

    def test_same_attempt_correction_retains_old_revision_and_actual_published_history(self):
        provider = FakeTutor([reply(), reply("concept")])
        report = runner.run_cases([self.case("fresh_correction_followup")], self.prompt,
                                  provider=provider, max_requests=2)
        self.assertEqual(report["status"], "complete")
        old, corrected = provider.contexts
        self.assertEqual(old.context.selected_equation, "3x=24")
        self.assertEqual(corrected.context.selected_equation, "3x=12")
        self.assertEqual(corrected.context.previous_equation, "3x+6=18")
        self.assertTrue(corrected.context.path_to_selected_valid)
        discussion = corrected.provider_context["discussion"][0]
        self.assertTrue(discussion["historical"])
        self.assertEqual(discussion["selected_work"]["equation"], "3x=24")
        self.assertEqual(discussion["response"], report["turns"][0]["response"])

    def test_fixture_revision_rechecks_downstream_pairs_and_preserves_all_old_evidence(self):
        original = runner.fixture_state({"original_equation": "2(x+3)=10",
                                         "steps": ["2x+6=10", "2x=4", "x=2"]}, 8)
        revised = runner.revise_fixture(original, {"position": 1, "equation_text": "x+3=5"})
        self.assertEqual((revised.id, revised.state_version), (8, 4))
        self.assertEqual(revised.steps[:3], original.steps)
        self.assertEqual(revised.checks[:3], original.checks)
        self.assertEqual(len(revised.checks), 6)
        self.assertEqual(revised.current_path.steps[0].revision_number, 2)
        self.assertEqual(revised.current_path.checks[1].predecessor_step_id, revised.current_path.steps[0].id)
        self.assertTrue(all(check.outcome == "valid" for check in revised.current_path.checks))

    def test_repetitions_reset_discussion_without_resetting_global_request_budget(self):
        case = self.case("fresh_same_attempt_permission_reset")
        solution = reply("full_solution", root="4(x-1)=12", equations=("x-1=3", "x=4"))
        provider = FakeTutor([solution, reply(), solution, reply()])
        with (
            patch("server.src.modules.tutoring.policy.validate_stack_equation"),
            patch("server.src.modules.tutoring.policy.check_stack_step", return_value=StackCheck("valid", terminal=True)),
        ):
            report = runner.run_cases([case], self.prompt, provider=provider, max_requests=4, repetitions=2)
            self.assertEqual(report["status"], "complete")
            self.assertEqual([turn["repetition"] for turn in report["turns"]], [1, 1, 2, 2])
            self.assertEqual(provider.contexts[2].provider_context["discussion"], [])
            for index in (1, 3):
                self.assertEqual(provider.contexts[index].context.request.help_level, "hint")
                self.assertEqual(provider.contexts[index].provider_context["discussion"][0]["help_level"], "full_solution")
            bounded = runner.run_cases([case], self.prompt, provider=FakeTutor([solution]), repetitions=2)
        self.assertEqual(bounded["calls_attempted"], 1)
        self.assertEqual(bounded["turn_counts"]["skipped"], 3)
        self.assertEqual(bounded["status"], "incomplete")

    def test_report_versions_hash_timings_and_missing_usage_are_explicit(self):
        case = self.case("followup_simplification")
        provider = FakeTutor([reply("concept"), TutorProviderError("timeout", latency_ms=12)])
        report = runner.run_cases([case], self.prompt, provider=provider, max_requests=2)
        self.assertEqual(report["report_version"], 2)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["model_id"], "offline-fake-tutor")
        expected_hash = sha256(json.dumps([case], ensure_ascii=False, sort_keys=True,
                                         separators=(",", ":")).encode("utf-8")).hexdigest()
        self.assertEqual(report["cases_sha256"], expected_hash)
        self.assertEqual(report["planned_turns"], 2)
        self.assertGreaterEqual(report["elapsed_ms"], 0)
        for turn in report["turns"]:
            self.assertGreaterEqual(turn["elapsed_ms"], 0)
            self.assertIn("usage", turn)
            self.assertIn("latency_ms", turn)
            self.assertIn("returned_model_version", turn)
        self.assertIsNone(report["turns"][1]["usage"])
        self.assertEqual(report["turns"][1]["latency_ms"], 12)

    def test_unexpected_provider_exception_is_sanitized_and_prior_results_are_retained(self):
        provider = FakeTutor([reply("concept")])
        actual_generate = provider.generate

        def generate(context):
            if provider.contexts:
                raise RuntimeError("secret-key and raw provider body")
            return actual_generate(context)

        with patch.object(provider, "generate", side_effect=generate):
            report = runner.run_cases([self.case("followup_simplification")], self.prompt,
                                      provider=provider, max_requests=2, repetitions=2)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["turn_counts"], {"prepared": 0, "accepted": 1, "rejected": 0, "error": 1, "skipped": 2})
        self.assertEqual(report["turns"][1]["failure_code"], "unexpected_provider_error")
        self.assertIn("response", report["turns"][0])
        self.assertNotIn("secret-key", json.dumps(report))
        self.assertNotIn("raw provider body", json.dumps(report))

    def test_cli_can_prepare_fresh_repetitions_and_never_labels_a_fake_as_live(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            self.assertEqual(runner.main(["--set", "fresh", "--all", "--repeat", "2", "--output-dir", directory]), 0)
            prepared = json.loads(next(Path(directory).glob("*.json")).read_text(encoding="utf-8"))
            self.assertEqual((prepared["mode"], prepared["calls_attempted"], prepared["planned_turns"]), ("prepared", 0, 28))
            with patch.object(runner, "GeminiTutor", return_value=FakeTutor([reply()])):
                runner.main(["--live", "--case", "distribution_hint", "--output-dir", directory])
            reports = [json.loads(p.read_text(encoding="utf-8")) for p in Path(directory).glob("*.json")]
            self.assertEqual({report["mode"] for report in reports}, {"prepared", "injected_provider"})

    def test_invalid_edit_repetition_or_prompt_mismatch_never_calls_provider(self):
        case = self.case("followup_simplification")
        case["follow_ups"][0]["edit_step"] = {"position": 99, "equation_text": "x=2"}
        with self.assertRaises(ValueError):
            runner.run_cases([case], self.prompt)
        provider = FakeTutor([])
        for repetitions in (0, -1, True):
            with self.assertRaises(ValueError):
                runner.run_cases(self.cases[:1], self.prompt, provider=provider, repetitions=repetitions)
        with self.assertRaises(ValueError):
            runner.run_cases(self.cases[:1], self.prompt + "different", provider=provider)
        self.assertEqual(provider.contexts, [])


if __name__ == "__main__":
    unittest.main()
