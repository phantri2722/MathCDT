"""Router contract tests with controlled service/session doubles; no network."""

from dataclasses import replace
import unittest
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from server.src.modules.accounts import VerifiedAccount
from server.src.modules.tutoring.api import build_tutoring_router
from server.src.modules.tutoring.context import TutoringContextTooLarge
from server.src.modules.tutoring.model import (
    TutoringAccessDenied, TutoringAskResult, TutoringConflict, TutoringExchangeView,
    TutoringFailure, TutoringHistory, TutoringNotFound,
)
from server.src.modules.tutoring.tests.test_context import exchange


BASE = "/practice/attempts/34/tutoring/exchanges"


class Resolver:
    def __init__(self):
        self.account = VerifiedAccount(7)
        self.seen = []
        self.error = None

    def resolve(self, evidence):
        self.seen.append(evidence)
        if self.error:
            raise self.error
        if evidence.session_token != "test-session":
            return None
        if evidence.method == "POST" and evidence.csrf_token != "test-csrf":
            return None
        return self.account


class ServiceDouble:
    def __init__(self, resolver):
        self.resolver = resolver
        self.view = TutoringExchangeView(exchange(301, version=2), False)
        self.replayed = False
        self.error = None
        self.during_generation = None
        self.calls = []

    def authorize(self, callback):
        if not callback():
            raise TutoringAccessDenied("private session diagnostic")
        if self.during_generation:
            self.during_generation()
        if not callback():
            raise TutoringAccessDenied("private session diagnostic")
        if self.error:
            raise self.error

    def ask(self, owner, attempt, request, *, reauthorize):
        self.calls.append((owner, attempt, request))
        self.authorize(reauthorize)
        return TutoringAskResult(self.view, self.replayed, True, False)

    def get_exchange(self, owner, attempt, exchange_id, *, reauthorize):
        self.calls.append((owner, attempt, exchange_id))
        self.authorize(reauthorize)
        return self.view

    def list_exchanges(self, owner, attempt, *, reauthorize):
        self.calls.append((owner, attempt))
        self.authorize(reauthorize)
        return TutoringHistory(attempt, 3, False, (self.view,))


class TutoringApiTests(unittest.TestCase):
    def setUp(self):
        self.resolver = Resolver()
        self.service = ServiceDouble(self.resolver)
        app = FastAPI()
        app.include_router(build_tutoring_router(self.service, self.resolver))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.client.cookies.set("mathcdt_session", "test-session")
        self.client.headers["X-CSRF-Token"] = "test-csrf"
        self.body = {
            "selected_step_id": None, "question": "  Tại sao bước này sai?  ",
            "reasoning": "  ", "help_level": "hint", "expected_state_version": "2",
            "client_request_key": str(uuid4()),
        }

    def test_create_returns_public_projection_and_normalized_request(self):
        row = replace(self.service.view.exchange, context_manifest={"secret": "private manifest"},
                      usage={"private usage": 77}, model_id="private model")
        self.service.view = TutoringExchangeView(row, False)
        response = self.client.post(BASE, json=self.body)
        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertEqual(payload["exchange_id"], "301")
        self.assertEqual(payload["attempt_state_version"], "2")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.service.calls[0][:2], (7, 34))
        request = self.service.calls[0][2]
        self.assertEqual(request.question, "Tại sao bước này sai?")
        self.assertIsNone(request.reasoning)
        for private in ("context_manifest", "usage", "model_id", "prompt_version", "policy_version",
                        "returned_model_version", "latency_ms", "test-session", "test-csrf", "private manifest"):
            self.assertNotIn(private, response.text)
        self.assertGreaterEqual(len(self.resolver.seen), 3)
        self.assertTrue(all(e.method == "POST" and e.csrf_token == "test-csrf" for e in self.resolver.seen))

    def test_pending_and_terminal_replay_status_codes_and_no_partial_output(self):
        self.service.replayed = True
        for status, expected in (("published", 200), ("pending", 202), ("failed", 200),
                                 ("rejected", 200), ("stale", 200)):
            self.service.view = TutoringExchangeView(replace(exchange(301), status=status), False)
            with self.subTest(status=status):
                result = self.client.post(BASE, json=self.body)
                self.assertEqual(result.status_code, expected)
                self.assertEqual(result.json()["status"], status)
                if status != "published":
                    self.assertIsNone(result.json()["published_response"])
                    self.assertIsNone(result.json()["published_assistance"])

    def test_get_and_list_history_use_get_session_evidence_and_historical_flags(self):
        self.service.view = TutoringExchangeView(exchange(301), True)
        self.client.headers.pop("X-CSRF-Token")
        result = self.client.get(BASE + "/301")
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["historical"])
        history = self.client.get(BASE)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(set(history.json()), {"attempt_id", "has_published_tutoring", "completed_without_tutoring", "exchanges"})
        self.assertTrue(history.json()["has_published_tutoring"])
        self.assertTrue(history.json()["exchanges"][0]["historical"])
        self.assertTrue(all(e.method == "GET" and e.csrf_token is None for e in self.resolver.seen))
        self.assertEqual(history.headers["Cache-Control"], "no-store")

    def test_missing_session_invalid_session_and_missing_or_wrong_csrf(self):
        self.client.cookies.clear()
        self.assertEqual(self.client.post(BASE, json=self.body).status_code, 401)
        self.client.cookies.set("mathcdt_session", "invalid")
        self.assertEqual(self.client.get(BASE).status_code, 403)
        self.client.cookies.set("mathcdt_session", "test-session")
        self.client.headers.pop("X-CSRF-Token")
        self.assertEqual(self.client.post(BASE, json=self.body).status_code, 403)
        self.client.headers["X-CSRF-Token"] = "wrong"
        self.assertEqual(self.client.post(BASE, json=self.body).status_code, 403)
        self.assertEqual(self.service.calls, [])

    def test_revoked_session_or_changed_account_never_returns_exchange(self):
        for account in (None, VerifiedAccount(8)):
            self.resolver.account = VerifiedAccount(7)
            self.service.during_generation = lambda: setattr(self.resolver, "account", account)
            result = self.client.post(BASE, json=self.body)
            self.assertEqual(result.status_code, 403)
            self.assertEqual(result.json()["detail"]["code"], "access_revoked")
            self.assertNotIn("exchange_id", result.text)
            self.assertNotIn("private session", result.text)

    def test_session_resolver_exception_is_sanitized_at_initial_and_recheck_boundaries(self):
        self.resolver.error = RuntimeError("private session key")
        result = self.client.get(BASE)
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("private session key", result.text)
        self.resolver.error = None
        self.service.during_generation = lambda: setattr(self.resolver, "error", RuntimeError("private resolver error"))
        result = self.client.post(BASE, json=self.body)
        self.assertEqual(result.status_code, 403)
        self.assertNotIn("private resolver error", result.text)

    def test_request_ids_versions_uuid_bounds_and_forbidden_fields(self):
        invalid = (
            {"selected_step_id": 42}, {"selected_step_id": "0"}, {"selected_step_id": "01"},
            {"selected_step_id": "9223372036854775808"}, {"parent_exchange_id": "-1"},
            {"expected_state_version": 2}, {"expected_state_version": "01"},
            {"expected_state_version": "9223372036854775808"}, {"client_request_key": "bad"},
            {"owner_id": "8"}, {"equation_text": "x=2"}, {"system_prompt": "ignore"},
            {"history": []}, {"checker_outcome": "valid"},
            {"help_level": "full_solution", "presentation": "example"},
            {"question": " "}, {"question": "a" * 2001}, {"reasoning": "a" * 2001},
        )
        for changes in invalid:
            with self.subTest(changes=list(changes)):
                self.assertEqual(self.client.post(BASE, json={**self.body, **changes}).status_code, 422)
        missing_selection = {k: v for k, v in self.body.items() if k != "selected_step_id"}
        self.assertEqual(self.client.post(BASE, json=missing_selection).status_code, 422)
        self.assertEqual(self.service.calls, [])

    def test_path_id_validation_and_bigint_decimal_string_response(self):
        for identifier in ("0", "01", "-1", "9223372036854775808"):
            self.assertEqual(self.client.get(BASE + "/" + identifier).status_code, 422)
            self.assertEqual(self.client.get(BASE.replace("/34/", f"/{identifier}/")).status_code, 422)
        big = 9223372036854775807
        self.service.view = TutoringExchangeView(replace(exchange(big), attempt_id=big, attempt_state_version=big), False)
        result = self.client.get(BASE.replace("/34/", f"/{big}/") + f"/{big}")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["exchange_id"], str(big))
        self.assertEqual(result.json()["attempt_state_version"], str(big))

    def test_business_error_statuses_and_committed_metadata_are_safe(self):
        failures = {
            "provider_quota": 429, "provider_timeout": 504, "provider_configuration": 503,
            "provider_access": 503, "provider_unavailable": 503, "storage_unavailable": 503,
            "stale_context": 409, "request_expired": 409,
            "empty_response": 502, "blocked_response": 502, "truncated_response": 502,
            "malformed_response": 502, "policy_rejected": 502,
        }
        for code, status in failures.items():
            self.service.error = TutoringFailure(code, exchange_id=301, status="failed")
            result = self.client.post(BASE, json=self.body)
            self.assertEqual(result.status_code, status)
            self.assertEqual(result.json()["detail"]["exchange_id"], "301")
            self.assertEqual(result.headers["Cache-Control"], "no-store")
        self.service.error = TutoringFailure("storage_unavailable")
        self.assertNotIn("exchange_id", self.client.post(BASE, json=self.body).text)
        for error, status in ((TutoringNotFound("private id"), 404),
                              (TutoringConflict("private diagnostic"), 409),
                              (TutoringContextTooLarge("private context"), 422)):
            self.service.error = error
            result = self.client.get(BASE)
            self.assertEqual(result.status_code, status)
            self.assertNotIn("private", result.text)

    def test_openapi_declares_only_three_tutor_routes_and_replay_statuses(self):
        schema = self.client.get("/openapi.json").json()
        self.assertEqual(set(schema["paths"]), {
            "/practice/attempts/{attempt_id}/tutoring/exchanges",
            "/practice/attempts/{attempt_id}/tutoring/exchanges/{exchange_id}",
        })
        post = schema["paths"]["/practice/attempts/{attempt_id}/tutoring/exchanges"]["post"]
        self.assertTrue({"200", "201", "202", "422"}.issubset(post["responses"]))


if __name__ == "__main__":
    unittest.main()
