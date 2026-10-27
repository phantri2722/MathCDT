"""Offline adapter checks: fake SDK responses and a real SDK with mock HTTP."""

from hashlib import sha256
import json
import unittest
from unittest.mock import MagicMock, patch

from google.genai import errors, types
import httpx
import httpx2

from server.src.modules.tutoring import GeminiTutor, TutorProviderError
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
        self.assertEqual(call["model"], "gemini-2.5-flash")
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


if __name__ == "__main__":
    unittest.main()
