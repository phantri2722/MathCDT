"""Offline adapter checks: fake SDK responses and a real SDK with mock HTTP."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from google.genai import errors, types
import httpx
import httpx2

from server.src.modules.tutoring import GeminiTutor, TutorProviderError, load_system_instruction
from server.src.modules.tutoring.llm_test import test_inference as runner
from server.src.modules.tutoring.context import TutoringContextTooLarge
from server.src.modules.tutoring.model import CandidateResponse
from server.src.modules.tutoring.tests.test_context import build, saved_state, REQUEST_KEY
from server.src.modules.tutoring.tests.test_policy import reply


PROMPT = "Trusted instructions for the tutor."
FAKE_KEY = "offline-test-key"


def response(*, text=None, finish="STOP", parts=None, **changes):
    return types.GenerateContentResponse.model_validate({
        "candidates": [{"finish_reason": finish, "content": {
            "role": "model", "parts": parts if parts is not None else [
                {"text": json.dumps(reply()) if text is None else text},
            ],
        }}],
        "model_version": "gemini-2.5-flash-test",
        "usage_metadata": {"prompt_token_count": 30, "candidates_token_count": 10,
                           "thoughts_token_count": 0, "total_token_count": 40},
        **changes,
    })


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.context = build(saved_state(), instruction=PROMPT)
        self.tutor = GeminiTutor(PROMPT, api_key=FAKE_KEY)
        self.client = MagicMock()
        self.client.__enter__.return_value = self.client
        self.client.models.generate_content.return_value = response()
        self.factory = self.enterContext(patch(
            "server.src.modules.tutoring.provider.genai.Client", return_value=self.client,
        ))

    def failure(self, expected):
        with self.assertRaises(TutorProviderError) as caught:
            self.tutor.generate(self.context)
        self.assertEqual(caught.exception.code, expected)
        self.assertNotIn(FAKE_KEY, str(caught.exception))
        self.assertIsNone(caught.exception.__context__)
        return caught.exception

    def test_request_settings_prompt_separation_and_allowed_metadata(self):
        with patch("server.src.modules.tutoring.provider.monotonic", side_effect=(0, 0.1, 0.2)):
            result = self.tutor.generate(self.context)
        self.assertEqual(result.candidate.model_dump(), reply())
        self.assertEqual(result.latency_ms, 200)
        self.assertEqual(result.usage, {"prompt_tokens": 30, "output_tokens": 10,
                                     "thinking_tokens": 0, "total_tokens": 40})
        self.assertEqual(result.returned_model_version, "gemini-2.5-flash-test")
        self.assertEqual(self.tutor.prompt_version, sha256(PROMPT.encode("utf-8")).hexdigest())
        options = self.factory.call_args.kwargs
        self.assertEqual(options["http_options"].timeout, 60_000)
        self.assertEqual(options["http_options"].retry_options.attempts, 1)
        self.assertFalse(options["vertexai"])
        self.assertFalse(options["enterprise"])
        call = self.client.models.generate_content.call_args.kwargs
        self.assertEqual(call["model"], "gemini-3.5-flash-lite")
        self.assertEqual(call["contents"], self.context.serialized_context)
        config = call["config"]
        self.assertEqual(config.system_instruction, PROMPT)
        self.assertEqual(config.max_output_tokens, 2048)
        self.assertEqual(config.temperature, 0.7)
        self.assertEqual(config.response_modalities, ["TEXT"])
        self.assertEqual(config.response_mime_type, "application/json")
        self.assertEqual(config.response_json_schema, CandidateResponse.model_json_schema())
        self.assertTrue(config.automatic_function_calling.disable)
        for private in (FAKE_KEY, str(REQUEST_KEY), "context_manifest"):
            self.assertNotIn(private, call["contents"])
            self.assertNotIn(private, repr(result))
        self.client.models.generate_content.assert_called_once()
        self.client.__exit__.assert_called_once()

    def test_constructor_does_not_create_client_and_environment_key_is_explicit(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": FAKE_KEY, "GOOGLE_API_KEY": "ignored"}):
            tutor = GeminiTutor(PROMPT)
            tutor.ensure_configured()
            self.factory.assert_not_called()
            tutor.generate(self.context)
        self.assertEqual(self.factory.call_args.kwargs["api_key"], FAKE_KEY)

    def test_missing_key_and_oversized_context_fail_before_sdk_access(self):
        for key in ("", " ", "change_me"):
            with self.subTest(key=key), self.assertRaises(TutorProviderError) as caught:
                GeminiTutor(PROMPT, api_key=key).generate(self.context)
            self.assertEqual(caught.exception.code, "configuration")
        with patch.dict("os.environ", {}, clear=True), self.assertRaises(TutorProviderError):
            GeminiTutor(PROMPT).generate(self.context)
        with self.assertRaises(TutoringContextTooLarge):
            GeminiTutor("s" * 24_000, api_key=FAKE_KEY).generate(self.context)
        self.factory.assert_not_called()

    def test_thinking_is_excluded_and_text_parts_are_joined(self):
        text = json.dumps(reply())
        self.client.models.generate_content.return_value = response(parts=[
            {"thought": True, "text": "private thinking, not JSON"},
            {"text": text[:20]}, {"text": text[20:]},
        ])
        result = self.tutor.generate(self.context)
        self.assertEqual(result.candidate.model_dump(), reply())
        self.assertNotIn("private thinking", repr(result))

    def test_empty_blocked_and_truncated_are_distinct_even_with_parseable_text(self):
        for raw, expected in (
            (response(candidates=[]), "empty"),
            (response(parts=[]), "empty"),
            (response(text=" "), "empty"),
            (response(parts=[{"thought": True, "text": "private"}]), "empty"),
            (response(prompt_feedback={"block_reason": "SAFETY"}), "blocked"),
            (response(finish="SAFETY"), "blocked"),
            (response(finish="MAX_TOKENS"), "truncated"),
            (response(finish="OTHER"), "provider_error"),
        ):
            with self.subTest(expected=expected):
                self.client.models.generate_content.return_value = raw
                error = self.failure(expected)
                self.assertEqual(error.usage["thinking_tokens"], 0)
                self.assertIsInstance(error.latency_ms, int)

    def test_malformed_json_schema_duplicate_fields_and_nontext_are_rejected(self):
        for raw in (
            response(text="not json"), response(text="[]"), response(text="{}"),
            response(text=json.dumps(reply(extra="not allowed"))),
            response(text='{"kind":"answer","kind":"clarification"}'),
            response(parts=[{"function_call": {"name": "unexpected", "args": {}}}]),
            response(parts=[{"inline_data": {"mime_type": "image/png", "data": ""}}]),
        ):
            self.client.models.generate_content.return_value = raw
            self.failure("malformed")

    def test_sdk_errors_are_categorized_without_retry_or_raw_exception_retention(self):
        for status, expected in ((408, "timeout"), (504, "timeout"), (429, "quota"),
                                 (401, "access"), (403, "access"), (404, "access"),
                                 (400, "provider_error"), (500, "provider_error")):
            with self.subTest(status=status):
                self.client.models.generate_content.reset_mock()
                self.client.models.generate_content.side_effect = errors.APIError(
                    status, {"error": {"message": FAKE_KEY + " private body"}},
                )
                error = self.failure(expected)
                self.assertIsNone(error.usage)
                self.assertNotIn("private body", str(error))
                self.client.models.generate_content.assert_called_once()

    def test_transport_timeouts_unknown_sdk_response_and_unexpected_errors_are_safe(self):
        for error, expected in (
            (httpx.ReadTimeout(FAKE_KEY), "timeout"),
            (httpx2.ReadTimeout(FAKE_KEY), "timeout"),
            (TimeoutError(FAKE_KEY), "timeout"),
            (errors.UnknownApiResponseError(FAKE_KEY), "malformed"),
            (RuntimeError(FAKE_KEY), "provider_error"),
        ):
            with self.subTest(error=type(error).__name__):
                self.client.models.generate_content.side_effect = error
                self.failure(expected)

    def test_late_return_does_not_deliver_candidate(self):
        with patch("server.src.modules.tutoring.provider.monotonic", side_effect=(0, 60, 60.1)):
            error = self.failure("timeout")
        self.assertEqual(error.latency_ms, 60100)

    def test_generation_does_not_apply_policy_or_publish(self):
        # Schema-valid but unauthorized content remains a candidate for policy.
        self.client.models.generate_content.return_value = response(text=json.dumps(
            reply("full_solution", root="2(x+3)=10", equations=("x=8",)),
        ))
        result = self.tutor.generate(self.context)
        self.assertEqual(result.candidate.assistance_type, "full_solution")
        self.assertEqual(result.candidate.worked_sequences[0].equations, ["x=8"])

    def test_real_sdk_mock_transport_serializes_schema_and_never_retries_quota(self):
        # Exercise SDK request transformation offline instead of mocking it away.
        from google.genai.client import Client
        requests = []
        status = 200

        def handler(request):
            requests.append(request)
            if status == 429:
                return httpx.Response(429, json={"error": {"code": 429, "message": "quota"}})
            return httpx.Response(200, json=response().model_dump(mode="json", by_alias=True, exclude_none=True))

        def factory(**kwargs):
            options = kwargs["http_options"].model_copy(update={
                "client_args": {"transport": httpx.MockTransport(handler), "trust_env": False},
            })
            return Client(**{**kwargs, "http_options": options})

        self.factory.side_effect = factory
        with patch.dict("os.environ", {"GOOGLE_GENAI_HTTP_CLIENT": "httpx"}):
            self.tutor.generate(self.context)
            sent = json.loads(requests[0].content)
            self.assertEqual(sent["generationConfig"]["responseMimeType"], "application/json")
            self.assertEqual(sent["generationConfig"]["responseJsonSchema"]["additionalProperties"], False)
            self.assertEqual(sent["systemInstruction"]["parts"][0]["text"], PROMPT)
            self.assertEqual(sent["contents"][0]["parts"][0]["text"], self.context.serialized_context)
            requests.clear()
            status = 429
            self.failure("quota")
            self.assertEqual(len(requests), 1)

    def test_all_finish_categories_and_unspecified_finish_are_not_accepted(self):
        blocked = ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII",
                   "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT", "IMAGE_RECITATION")
        for reason in (*blocked, None, "FINISH_REASON_UNSPECIFIED", "LANGUAGE",
                       "MALFORMED_FUNCTION_CALL", "UNEXPECTED_TOOL_CALL", "CONTINUATION"):
            with self.subTest(reason=reason):
                self.client.models.generate_content.return_value = response(finish=reason)
                self.failure("blocked" if reason in blocked else "provider_error")

    def test_multiple_candidates_missing_content_and_untrusted_parsed_shortcut(self):
        raw = response()
        cases = (
            (response(candidates=raw.candidates * 2), "malformed"),
            (response(candidates=[{"finish_reason": "STOP"}]), "empty"),
            (response(parts=[{}]), "malformed"),
            (response(text="bad raw JSON", parsed=CandidateResponse.model_validate(reply())), "malformed"),
        )
        for raw, category in cases:
            with self.subTest(category=category):
                self.client.models.generate_content.return_value = raw
                self.failure(category)

    def test_usage_metadata_retains_missing_zero_and_thinking_counts_distinctly(self):
        for metadata, expected in (
            (None, None),
            ({}, {}),
            ({"thoughts_token_count": 7, "candidates_token_count": 0,
              "cached_content_token_count": 99}, {"thinking_tokens": 7, "output_tokens": 0}),
            ({"prompt_token_count": -1, "total_token_count": 12}, {"total_tokens": 12}),
        ):
            with self.subTest(metadata=metadata):
                self.client.models.generate_content.return_value = response(
                    usage_metadata=metadata, model_version=None,
                )
                result = self.tutor.generate(self.context)
                self.assertEqual(result.usage, expected)
                self.assertIsNone(result.returned_model_version)
                self.assertGreaterEqual(result.latency_ms, 0)

    def test_client_creation_and_failed_request_do_not_leak_errors_and_close_transports(self):
        self.factory.side_effect = ValueError(FAKE_KEY + " private configuration")
        error = self.failure("provider_error")
        self.assertNotIn("private configuration", str(error))
        self.client.models.generate_content.assert_not_called()
        self.factory.side_effect = None
        self.client.models.generate_content.side_effect = errors.APIError(
            503, {"error": {"message": FAKE_KEY + " private request"}},
        )
        self.failure("provider_error")
        self.client.models.generate_content.assert_called_once()
        self.client.__exit__.assert_called_once()

    def test_real_sdk_does_not_retry_server_errors_or_transport_timeouts(self):
        from google.genai.client import Client
        requests = []
        outcome = 500

        def handler(request):
            requests.append(request)
            if outcome == "timeout":
                raise httpx.ReadTimeout(FAKE_KEY, request=request)
            return httpx.Response(outcome, json={"error": {"code": outcome, "message": FAKE_KEY}})

        def factory(**kwargs):
            options = kwargs["http_options"].model_copy(update={
                "client_args": {"transport": httpx.MockTransport(handler), "trust_env": False},
            })
            return Client(**{**kwargs, "http_options": options})

        self.factory.side_effect = factory
        with patch.dict("os.environ", {"GOOGLE_GENAI_HTTP_CLIENT": "httpx"}):
            for outcome, category in ((500, "provider_error"), (503, "provider_error"),
                                      (403, "access"), ("timeout", "timeout")):
                with self.subTest(outcome=outcome):
                    requests.clear()
                    self.failure(category)
                    self.assertEqual(len(requests), 1)

    def test_shared_prompt_real_adapter_runner_and_saved_report_without_private_metadata(self):
        from google.genai.client import Client
        requests = []
        quota = False
        instruction = load_system_instruction()
        tutor = GeminiTutor(instruction, api_key=FAKE_KEY)
        cases = json.loads(runner.CASE_FILE.read_text(encoding="utf-8"))[:1]
        good_response = response(parts=[
            {"thought": True, "text": "private thinking"}, {"text": json.dumps(reply())},
        ], usage_metadata={"thoughts_token_count": 6, "candidates_token_count": 4,
                          "prompt_token_count": 20, "total_token_count": 30},
            sdk_http_response={"headers": {"secret-header": FAKE_KEY}})

        def handler(request):
            requests.append(request)
            if quota:
                return httpx.Response(429, json={"error": {
                    "code": 429, "message": FAKE_KEY + " private SDK body",
                }})
            return httpx.Response(200, json=good_response.model_dump(
                mode="json", by_alias=True, exclude_none=True,
            ))

        def factory(**kwargs):
            return Client(**{**kwargs, "http_options": kwargs["http_options"].model_copy(update={
                "client_args": {"transport": httpx.MockTransport(handler), "trust_env": False},
            })})

        self.factory.side_effect = factory
        with patch.dict("os.environ", {"GOOGLE_GENAI_HTTP_CLIENT": "httpx"}), TemporaryDirectory() as directory:
            with patch.object(runner, "uuid4", return_value=REQUEST_KEY):
                report = runner.run_cases(cases, instruction, provider=tutor)
            self.assertEqual(report["status"], "complete")
            self.assertEqual(report["mode"], "injected_provider")
            self.assertEqual(report["turns"][0]["usage"]["thinking_tokens"], 6)
            sent = json.loads(requests[0].content)
            self.assertEqual(sent["systemInstruction"]["parts"][0]["text"], instruction)
            context = json.loads(sent["contents"][0]["parts"][0]["text"])
            self.assertEqual(context["request"]["help_level"], "hint")
            self.assertEqual(context["work"]["selected_check"]["outcome"], "invalid")
            first = runner.save_report(report, directory)
            quota = True
            with patch.object(runner, "uuid4", return_value=REQUEST_KEY):
                failed = runner.run_cases(cases, instruction, provider=tutor)
            self.assertEqual(failed["turns"][0]["failure_code"], "quota")
            self.assertNotIn("response", failed["turns"][0])
            second = runner.save_report(failed, directory)
            self.assertNotEqual(first, second)
            for path in Path(directory).glob("*.json"):
                saved = path.read_text(encoding="utf-8")
                for private in (FAKE_KEY, str(REQUEST_KEY), "private SDK body", "private thinking",
                                "secret-header", "sdk_http_response", "context_manifest"):
                    self.assertNotIn(private, saved)


if __name__ == "__main__":
    unittest.main()
