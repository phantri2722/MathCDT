"""Main-application wiring checks; repositories/providers are controlled offline."""

from dataclasses import replace
import unittest
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import psycopg

from server.src.app import create_app
from server.src.modules.tutoring import (
    TutoringAccessDenied, TutoringConflict, TutoringContextTooLarge,
    TutoringFailure, TutoringNotFound,
)
from server.src.modules.tutoring.tests.fakes import FakeTutor, candidate_response
from server.src.modules.tutoring.tests.test_api import BASE, Resolver, ServiceDouble
from server.src.modules.tutoring.tests.test_context import exchange, saved_state


class TutoringAppTests(unittest.TestCase):
    def setUp(self):
        self.resolver = Resolver()
        self.body = {
            "selected_step_id": None, "question": "Why?", "help_level": "hint",
            "expected_state_version": "2", "client_request_key": str(uuid4()),
        }

    def client(self, app):
        client = TestClient(app)
        self.addCleanup(client.close)
        client.cookies.set("mathcdt_session", "test-session")
        client.headers["X-CSRF-Token"] = "test-csrf"
        return client

    def repository_double(self):
        repository = MagicMock()
        transaction = repository.transaction.return_value.__enter__.return_value
        transaction.load_attempt_state.return_value = saved_state()
        transaction.find_exchange_by_key.return_value = None
        transaction.list_exchanges.return_value = ()
        transaction.load_ancestor_exchanges.return_value = ()
        return repository, transaction

    def test_factory_registers_all_modules_without_duplicates_or_sdk_access(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "offline-key"}), \
             patch("server.src.modules.tutoring.provider.genai.Client") as sdk:
            app = create_app("unused", b"k" * 32, self.resolver)
            schema = self.client(app).get("/openapi.json").json()
        sdk.assert_not_called()
        operations = [(route.path, method) for route in app.routes for method in getattr(route, "methods", ())]
        self.assertEqual(len(operations), len(set(operations)))
        paths = schema["paths"]
        self.assertIn("/api/v1/auth/login", paths)
        self.assertIn("/api/v1/recommendations", paths)
        self.assertIn("/api/v1/attempts", paths)
        self.assertIn("/api/v1/attempts/{attempt_id}", paths)
        self.assertIn("/api/v1/attempts/{attempt_id}/steps", paths)
        self.assertIn("/api/v1/exercises", paths)
        self.assertNotIn("/api/v1/attempts/{attempt_id}/checks/{check_id}/retry", paths)
        tutor = paths["/api/v1/practice/attempts/{attempt_id}/tutoring/exchanges"]
        self.assertEqual(set(tutor), {"post", "get"})
        self.assertIn("get", paths["/api/v1/practice/attempts/{attempt_id}/tutoring/exchanges/{exchange_id}"])

    def test_session_errors_and_no_store_match_on_versioned_and_legacy_routes(self):
        with TestClient(create_app("unused", b"k" * 32)) as client:
            versioned = client.get("/api/v1/auth/me")
            legacy = client.get("/auth/me")
            self.assertEqual(versioned.status_code, 401)
            self.assertEqual(versioned.json(), legacy.json())
            self.assertEqual(versioned.headers["Cache-Control"], "no-store")
            self.assertEqual(legacy.headers["Cache-Control"], "no-store")
            self.assertEqual(client.get("/api/v2/auth/me").status_code, 404)

    def test_injected_provider_is_used_by_actual_service_and_router(self):
        provider = FakeTutor([candidate_response()])
        repository, transaction = self.repository_double()
        pending = replace(exchange(301, version=2), status="pending", published_response=None,
                          published_assistance=None, client_request_key=UUID(self.body["client_request_key"]))
        transaction.reserve_exchange.return_value = pending
        published = replace(pending, status="published", published_response=candidate_response().model_dump(),
                            published_assistance="hint")
        transaction.finish_exchange.return_value = published
        transaction.list_exchanges.return_value = (published,)
        with patch("server.src.app.main.TutoringRepository", return_value=repository), \
             patch("server.src.modules.tutoring.provider.genai.Client") as sdk:
            client = self.client(create_app("unused", b"k" * 32, self.resolver, tutor_provider=provider))
            result = client.post(BASE, json=self.body)
        sdk.assert_not_called()
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["client_request_key"], self.body["client_request_key"])
        self.assertEqual(result.json()["published_response"]["message"], "Offline test response.")
        self.assertEqual(len(provider.contexts), 1)
        self.assertEqual(transaction.reserve_exchange.call_args.kwargs["model_id"], provider.model_id)
        self.assertEqual(result.headers["Cache-Control"], "no-store")

    def test_missing_key_returns_503_before_reservation_while_practice_and_history_work(self):
        repository, transaction = self.repository_double()
        practice = MagicMock()
        practice.resume_attempt.return_value = saved_state()
        with patch.dict("os.environ", {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}), \
             patch("server.src.app.main.TutoringRepository", return_value=repository), \
             patch("server.src.app.main.PracticeService", return_value=practice), \
             patch("server.src.modules.tutoring.provider.genai.Client") as sdk:
            client = self.client(create_app("unused", b"k" * 32, self.resolver))
            result = client.post(BASE, json=self.body)
            self.assertEqual(result.status_code, 503)
            self.assertEqual(result.json()["detail"]["code"], "provider_configuration")
            self.assertNotIn("exchange_id", result.text)
            self.assertEqual(client.get("/attempts/34").status_code, 200)
            history = client.get(BASE)
            self.assertEqual(history.status_code, 200)
            self.assertEqual(history.json()["exchanges"], [])
        transaction.reserve_exchange.assert_not_called()
        sdk.assert_not_called()

    def test_application_middleware_covers_success_auth_validation_and_not_found(self):
        with patch("server.src.app.main.TutoringService", return_value=ServiceDouble(self.resolver)):
            client = self.client(create_app("unused", b"k" * 32, self.resolver, tutor_provider=FakeTutor([])))
        responses = [client.get(BASE), client.post(BASE, json=self.body),
                     client.post(BASE, json={**self.body, "owner_id": "8"}),
                     client.get(BASE.replace("/34/", "/0/")), client.get("/practice/not-a-route")]
        client.cookies.clear()
        responses.append(client.get(BASE))
        self.assertEqual([r.status_code for r in responses], [200, 201, 422, 422, 404, 401])
        self.assertTrue(all(r.headers["Cache-Control"] == "no-store" for r in responses))

    def test_global_tutor_handlers_sanitize_domain_errors_outside_router_wrapper(self):
        app = create_app("unused", b"k" * 32, self.resolver, tutor_provider=FakeTutor([]))

        def endpoint(error):
            def fail():
                raise error
            return fail

        cases = (
            (TutoringAccessDenied("private session"), 403, "access_revoked"),
            (TutoringNotFound("private id"), 404, "tutoring_not_found"),
            (TutoringConflict("private state"), 409, "tutoring_conflict"),
            (TutoringContextTooLarge("private context"), 422, "context_too_large"),
            (TutoringFailure("provider_quota", exchange_id=301, status="failed"), 429, "provider_quota"),
        )
        for index, (error, _, _) in enumerate(cases):
            app.get(f"/practice/error-probe/{index}")(endpoint(error))
        client = self.client(app)
        for index, (_, status, code) in enumerate(cases):
            result = client.get(f"/practice/error-probe/{index}")
            self.assertEqual(result.status_code, status)
            self.assertEqual(result.json()["detail"]["code"], code)
            self.assertNotIn("private", result.text)
            self.assertEqual(result.headers["Cache-Control"], "no-store")

    def test_database_handler_uses_safe_tutor_error_and_preserves_practice_behavior(self):
        app = create_app("unused", b"k" * 32, self.resolver, tutor_provider=FakeTutor([]))

        def fail():
            raise psycopg.OperationalError("private connection string")

        app.get(BASE + "/storage/probe")(fail)
        app.get("/practice/storage-probe")(fail)
        client = self.client(app)
        tutor = client.get(BASE + "/storage/probe")
        self.assertEqual(tutor.status_code, 503)
        self.assertEqual(tutor.json()["detail"]["code"], "storage_unavailable")
        self.assertNotIn("private", tutor.text)
        self.assertEqual(tutor.headers["Cache-Control"], "no-store")
        practice = client.get("/practice/storage-probe")
        self.assertEqual(practice.status_code, 503)
        self.assertEqual(practice.json()["detail"], "Practice storage is temporarily unavailable")


if __name__ == "__main__":
    unittest.main()
