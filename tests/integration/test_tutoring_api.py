"""Actual app/router/service/PostgreSQL workflows with a finite offline tutor."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event, Lock
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import psycopg

from server.src.app import create_app
from server.src.modules.accounts import VerifiedAccount
from server.src.modules.tutoring import TutorProviderError, TutoringRepository
from server.src.modules.tutoring.tests.fakes import FakeTutor, candidate_response
from tests.integration.tutoring_support import TutoringDatabaseFixture


class SessionResolver:
    """Controlled session/CSRF verification, never used outside these tests."""

    def __init__(self, owners):
        self.accounts = {"owner-session-secret": owners[0], "other-session-secret": owners[1]}
        self.denied = set()
        self.seen = []
        self.lock = Lock()

    def resolve(self, evidence):
        with self.lock:
            self.seen.append(evidence)
            owner = self.accounts.get(evidence.session_token)
            if owner is None or evidence.session_token in self.denied:
                return None
            if evidence.method != "GET" and evidence.csrf_token != "csrf-secret":
                return None
            return VerifiedAccount(owner)

    def deny(self, token):
        with self.lock:
            self.denied.add(token)


class TutoringApiTests(TutoringDatabaseFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.resolver = SessionResolver(self.owners)
        sdk = self.enterContext(patch(
            "server.src.modules.tutoring.provider.genai.Client",
            side_effect=AssertionError("Live SDK access is forbidden in integration tests"),
        ))
        self.addCleanup(sdk.assert_not_called)

    @property
    def base(self):
        return f"/practice/attempts/{self.attempt}/tutoring/exchanges"

    def client(self, provider, *, token="owner-session-secret"):
        client = TestClient(create_app(self.database_url, self.resolver, tutor_provider=provider))
        self.addCleanup(client.close)
        client.cookies.set("mathcdt_session", token)
        client.headers["X-CSRF-Token"] = "csrf-secret"
        return client

    def body(self, **changes):
        return {"selected_step_id": None, "question": "Tại sao bước này sai?",
                "help_level": "hint", "expected_state_version": "0",
                "client_request_key": str(uuid4()), **changes}

    def submit(self, client, equation, *, position=1, version="0", attempt=None):
        result = client.post(f"/practice/attempts/{attempt or self.attempt}/steps", json={
            "position": position, "equation_text": equation,
            "client_submission_key": str(uuid4()), "expected_state_version": version,
        })
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def create_attempt(self, client):
        result = client.post("/practice/attempts", json={
            "exercise_id": str(self.exercise_id), "client_attempt_key": str(uuid4()),
        })
        self.assertEqual(result.status_code, 201, result.text)
        attempt = int(result.json()["attempt_id"])
        self.attempts.append(attempt)
        return attempt

    def test_select_submit_invalid_step_ask_and_reload_without_mutating_practice(self):
        provider = FakeTutor([candidate_response(message="Kiểm tra phép trừ ở hai vế.")])
        client = self.client(provider)
        attempt = self.create_attempt(client)
        self.submit(client, "2x+6=10", attempt=attempt)
        before = self.submit(client, "2x=16", position=2, version="1", attempt=attempt)
        base = f"/practice/attempts/{attempt}/tutoring/exchanges"
        selected = before["current_path"]["step_ids"][1]
        check = before["current_path"]["check_ids"][1]
        result = client.post(base, json=self.body(selected_step_id=selected, expected_state_version="2"))
        self.assertEqual(result.status_code, 201, result.text)
        data = result.json()
        self.assertEqual((data["selected_step_id"], data["check_id"]), (selected, check))
        self.assertEqual(data["status"], "published")
        self.assertEqual(client.get(base + "/" + data["exchange_id"]).json(), data)
        history = client.get(base).json()
        self.assertEqual(history["exchanges"], [data])
        self.assertTrue(history["has_published_tutoring"])
        self.assertEqual(client.get(f"/practice/attempts/{attempt}").json(), before)
        work = provider.contexts[0].provider_context["work"]
        self.assertEqual(work["selected_equation"], "2x=16")
        self.assertEqual(work["previous_equation"], "2x+6=10")
        self.assertEqual(work["selected_check"]["outcome"], "invalid")
        for private in ("context_manifest", "usage", "model_id", "prompt_version", "latency_ms",
                        "owner-session-secret", "csrf-secret"):
            self.assertNotIn(private, result.text)
            self.assertNotIn(private, provider.contexts[0].serialized_context)
        self.assertEqual(result.headers["Cache-Control"], "no-store")

    def test_all_permissions_examples_and_clarifications_pass_real_http_workflow(self):
        cases = (
            ("concept", "standard", candidate_response("concept")),
            ("hint", "simpler", candidate_response()),
            ("worked_step", "standard", candidate_response("worked_step", root="2(x+3)=10", equations=("2x+6=10",))),
            ("full_solution", "standard", candidate_response("full_solution", root="2(x+3)=10", equations=("x+3=5", "x=2"))),
            ("concept", "example", candidate_response("concept", root="3x=12", equations=("x=4",), target="example")),
            ("hint", "standard", candidate_response("clarification", kind="clarification")),
        )
        for level, presentation, candidate in cases:
            with self.subTest(level=level, presentation=presentation):
                provider = FakeTutor([candidate])
                client = self.client(provider)
                result = client.post(self.base, json=self.body(help_level=level, presentation=presentation))
                self.assertEqual(result.status_code, 201, result.text)
                self.assertIsNone(result.json()["selected_step_id"])
                self.assertIsNone(result.json()["check_id"])
                self.assertEqual(result.json()["published_assistance"], candidate.assistance_type)
                self.assertEqual(provider.contexts[0].context.request.help_level, level)
        self.assertEqual(self.practice.resume_attempt(self.owner, self.attempt).state_version, 0)
        self.assertFalse(self.practice.resume_attempt(self.owner, self.attempt).completed)

    def test_replay_and_resume_survive_new_app_edit_and_missing_provider_key(self):
        provider = FakeTutor([candidate_response()])
        client = self.client(provider)
        body = self.body()
        first = client.post(self.base, json=body)
        self.assertEqual(first.status_code, 201)
        self.submit(client, "2x+6=10")
        with patch.dict("os.environ", {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}):
            resumed = self.client(None)
            replay = resumed.post(self.base, json=body)
            self.assertEqual(replay.status_code, 200, replay.text)
            self.assertTrue(replay.json()["historical"])
            self.assertEqual(replay.json()["exchange_id"], first.json()["exchange_id"])
            self.assertEqual(resumed.get(self.base).json()["exchanges"], [replay.json()])
            changed = resumed.post(self.base, json={**body, "question": "Changed question"})
            self.assertEqual(changed.status_code, 409)
        self.assertEqual(len(provider.contexts), 1)
        self.assertEqual(len(self._rows()), 1)

    def test_auth_owner_csrf_validation_and_decimal_identifiers_block_generation(self):
        provider = FakeTutor([])
        client = self.client(provider)
        client.cookies.clear()
        checks = [client.post(self.base, json=self.body())]
        self.assertEqual(checks[-1].status_code, 401)
        client.cookies.set("mathcdt_session", "owner-session-secret")
        client.headers.pop("X-CSRF-Token")
        checks.append(client.post(self.base, json=self.body()))
        self.assertEqual(checks[-1].status_code, 403)
        client.headers["X-CSRF-Token"] = "wrong"
        self.assertEqual(client.post(self.base, json=self.body()).status_code, 403)
        client.headers["X-CSRF-Token"] = "csrf-secret"
        for extra in ({"owner_id": str(self.owners[1])}, {"equation_text": "x=2"},
                      {"expected_state_version": 0}, {"selected_step_id": "01"},
                      {"parent_exchange_id": "9223372036854775808"},
                      {"help_level": "full_solution", "presentation": "example"}):
            result = client.post(self.base, json=self.body(**extra))
            self.assertEqual(result.status_code, 422, result.text)
            checks.append(result)
        for identifier in ("0", "01", "-1", "9223372036854775808"):
            result = client.get(self.base + "/" + identifier)
            self.assertEqual(result.status_code, 422)
            checks.append(result)
        stranger = self.client(provider, token="other-session-secret")
        self.assertEqual(stranger.post(self.base, json=self.body()).status_code, 404)
        self.assertEqual(stranger.get(self.base).status_code, 404)
        self.assertTrue(all(result.headers["Cache-Control"] == "no-store" for result in checks))
        self.assertEqual(provider.contexts, [])
        self.assertEqual(self._rows(), ())

    def test_parent_history_uses_actual_reply_current_permission_and_historical_work(self):
        provider = FakeTutor([
            candidate_response("full_solution", root="2(x+3)=10", equations=("x=2",)), candidate_response(),
        ])
        client = self.client(provider)
        first = client.post(self.base, json=self.body(help_level="full_solution"))
        self.assertEqual(first.status_code, 201)
        state = self.submit(client, "2x+6=10")
        second = client.post(self.base, json=self.body(
            selected_step_id=state["current_path"]["step_ids"][0], expected_state_version="1",
            parent_exchange_id=first.json()["exchange_id"],
        ))
        self.assertEqual(second.status_code, 201, second.text)
        discussion = provider.contexts[1].provider_context["discussion"]
        self.assertEqual(discussion[0]["response"], first.json()["published_response"])
        self.assertTrue(discussion[0]["historical"])
        self.assertEqual(discussion[0]["help_level"], "full_solution")
        self.assertEqual(provider.contexts[1].context.request.help_level, "hint")
        self.assertEqual(client.get(self.base).json()["exchanges"][0]["historical"], True)

    def test_cross_attempt_parent_unknown_selection_and_superseded_revision_are_rejected(self):
        provider = FakeTutor([candidate_response()])
        client = self.client(provider)
        first = client.post(self.base, json=self.body()).json()
        stranger = self.client(provider, token="other-session-secret")
        self.assertEqual(stranger.get(self.base + "/" + first["exchange_id"]).status_code, 404)
        other = self.create_attempt(client)
        other_base = f"/practice/attempts/{other}/tutoring/exchanges"
        self.assertEqual(client.post(other_base, json=self.body(parent_exchange_id=first["exchange_id"])).status_code, 404)
        self.assertEqual(client.get(other_base + "/" + first["exchange_id"]).status_code, 404)
        self.assertEqual(client.post(self.base, json=self.body(selected_step_id="9223372036854775807")).status_code, 404)
        old = self.submit(client, "2x+3=10")
        self.submit(client, "2x+6=10", version="1")
        result = client.post(self.base, json=self.body(
            selected_step_id=old["current_path"]["step_ids"][0], expected_state_version="2",
        ))
        self.assertEqual(result.status_code, 409)
        self.assertEqual(len(provider.contexts), 1)

    def test_pending_duplicate_and_concurrent_distinct_requests_generate_only_once(self):
        started, release = Event(), Event()
        provider = FakeTutor([candidate_response()], started=started, release=release, wait_timeout=15)
        first_client, second_client = self.client(provider), self.client(provider)
        body = self.body()
        with ThreadPoolExecutor(max_workers=1) as workers:
            pending = workers.submit(first_client.post, self.base, json=body)
            try:
                self.assertTrue(started.wait(timeout=3))
                replay = second_client.post(self.base, json=body)
                self.assertEqual(replay.status_code, 202, replay.text)
                self.assertIsNone(replay.json()["published_response"])
                self.assertEqual(second_client.post(self.base, json=self.body()).status_code, 409)
                self.assertEqual(second_client.post(self.base, json={**body, "question": "Changed"}).status_code, 409)
                independent = self.client(FakeTutor([candidate_response()]))
                other = self.create_attempt(independent)
                other_base = f"/practice/attempts/{other}/tutoring/exchanges"
                self.assertEqual(independent.post(other_base, json=self.body()).status_code, 201)
                self.assertFalse(pending.done())
            finally:
                release.set()
            published = pending.result(timeout=10)
        self.assertEqual(published.status_code, 201, published.text)
        self.assertEqual(published.json()["exchange_id"], replay.json()["exchange_id"])
        self.assertEqual(second_client.post(self.base, json=body).status_code, 200)
        self.assertEqual(len(provider.contexts), 1)
        self.assertEqual(len(self._rows()), 1)

    def test_correction_commits_while_generation_is_paused_and_old_reply_becomes_stale(self):
        before = self._submit()
        before = self._submit("2x=16", position=2, version=1)
        started, release = Event(), Event()
        provider = FakeTutor([candidate_response()], started=started, release=release, wait_timeout=15)
        client, editor = self.client(provider), self.client(provider)
        body = self.body(selected_step_id=str(before.current_path.steps[1].id), expected_state_version="2")
        with ThreadPoolExecutor(max_workers=1) as workers:
            pending = workers.submit(client.post, self.base, json=body)
            try:
                self.assertTrue(started.wait(timeout=3))
                corrected = self.submit(editor, "2x=4", position=2, version="2")
                self.assertEqual(corrected["state_version"], "3")
                self.assertFalse(pending.done())
            finally:
                release.set()
            stale = pending.result(timeout=10)
        self.assertEqual(stale.status_code, 409, stale.text)
        self.assertEqual(stale.json()["detail"]["code"], "stale_context")
        row = self._rows()[0]
        self.assertEqual(row.status, "stale")
        self.assertIsNone(row.published_response)
        self.assertEqual(editor.get(self.base + f"/{row.id}").json()["historical"], True)
        self.assertEqual(editor.get(f"/practice/attempts/{self.attempt}").json(), corrected)

    def test_revoked_session_cannot_receive_generated_reply_or_private_failure_id(self):
        started, release = Event(), Event()
        provider = FakeTutor([candidate_response(message="private generated reply")], started=started, release=release, wait_timeout=15)
        client = self.client(provider)
        with ThreadPoolExecutor(max_workers=1) as workers:
            pending = workers.submit(client.post, self.base, json=self.body())
            try:
                self.assertTrue(started.wait(timeout=3))
                self.resolver.deny("owner-session-secret")
            finally:
                release.set()
            denied = pending.result(timeout=10)
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertNotIn("exchange_id", denied.text)
        self.assertNotIn("private generated reply", denied.text)
        self.assertEqual(client.get(self.base).status_code, 403)
        row = self._rows()[0]
        self.assertEqual((row.status, row.failure_code), ("failed", "access_revoked"))
        self.assertIsNone(row.published_response)

    def test_expired_generation_cannot_publish_and_only_new_key_can_retry(self):
        started, release = Event(), Event()
        provider = FakeTutor([candidate_response(), candidate_response()], started=started, release=release, wait_timeout=15)
        client, reader = self.client(provider), self.client(provider)
        body = self.body()
        with ThreadPoolExecutor(max_workers=1) as workers:
            pending = workers.submit(client.post, self.base, json=body)
            try:
                self.assertTrue(started.wait(timeout=3))
                row = self._rows()[0]
                self._expire(row.id)
                expired = reader.get(self.base + f"/{row.id}")
                self.assertEqual(expired.json()["failure_code"], "request_expired")
                self.assertEqual(reader.post(self.base, json=body).status_code, 200)
                self.assertFalse(pending.done())
            finally:
                release.set()
            late = pending.result(timeout=10)
        self.assertEqual(late.status_code, 409, late.text)
        self.assertEqual(late.json()["detail"]["code"], "request_expired")
        self.assertIsNone(self._rows()[0].published_response)
        retry = reader.post(self.base, json=self.body())
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertEqual(len(provider.contexts), 2)

    def test_provider_faults_and_rejected_candidates_are_safe_saved_and_replayable(self):
        failures = {"quota": (429, "provider_quota"), "timeout": (504, "provider_timeout"),
                    "access": (503, "provider_access"), "provider_error": (503, "provider_unavailable"),
                    "empty": (502, "empty_response"), "blocked": (502, "blocked_response"),
                    "truncated": (502, "truncated_response"), "malformed": (502, "malformed_response")}
        for category, (status, code) in failures.items():
            with self.subTest(category=category):
                provider = FakeTutor([TutorProviderError(category, latency_ms=7)])
                client = self.client(provider)
                body = self.body()
                failed = client.post(self.base, json=body)
                self.assertEqual(failed.status_code, status, failed.text)
                self.assertEqual(failed.json()["detail"]["code"], code)
                self.assertEqual(client.post(self.base, json=body).status_code, 200)
                saved = client.get(self.base + "/" + failed.json()["detail"]["exchange_id"])
                self.assertIsNone(saved.json()["published_response"])
                self.assertEqual(len(provider.contexts), 1)
        provider = FakeTutor([candidate_response("full_solution", message="UNPUBLISHED_SECRET")])
        client = self.client(provider)
        rejected = client.post(self.base, json=self.body())
        self.assertEqual(rejected.status_code, 502)
        self.assertEqual(rejected.json()["detail"]["code"], "policy_rejected")
        self.assertNotIn("UNPUBLISHED_SECRET", rejected.text)
        self.assertNotIn("UNPUBLISHED_SECRET", client.get(self.base).text)
        self.assertIsNone(self._rows()[-1].published_response)
        self.submit(client, "2x+6=10")  # Ordinary practice still works after tutor faults.

    def test_failed_parent_is_not_injected_as_conversation_history(self):
        provider = FakeTutor([TutorProviderError("quota")])
        client = self.client(provider)
        failed = client.post(self.base, json=self.body())
        parent = failed.json()["detail"]["exchange_id"]
        result = client.post(self.base, json=self.body(parent_exchange_id=parent))
        self.assertEqual(result.status_code, 409, result.text)
        self.assertEqual(len(provider.contexts), 1)

    def test_finalization_rollback_returns_503_and_replay_preserves_pending_without_regeneration(self):
        provider = FakeTutor([candidate_response(message="not committed")])
        client = self.client(provider)
        body = self.body()
        original = TutoringRepository.transaction

        @contextmanager
        def fail_before_commit(repository):
            with original(repository) as transaction:
                yield transaction
                published = transaction.cursor.execute(
                    "select exists(select 1 from tutoring_exchanges where attempt_id=%s and status='published')",
                    (self.attempt,),
                ).fetchone()["exists"]
                if published:
                    raise psycopg.OperationalError("private database error")

        with patch.object(TutoringRepository, "transaction", fail_before_commit):
            result = client.post(self.base, json=body)
        self.assertEqual(result.status_code, 503, result.text)
        self.assertEqual(result.json()["detail"]["code"], "storage_unavailable")
        self.assertNotIn("exchange_id", result.text)
        self.assertNotIn("private database error", result.text)
        self.assertEqual(self._rows()[0].status, "pending")
        self.assertEqual(client.post(self.base, json=body).status_code, 202)
        self.assertEqual(len(provider.contexts), 1)

    def test_committed_reply_with_lost_ack_is_recovered_by_same_key_in_new_app(self):
        provider = FakeTutor([candidate_response()])
        client = self.client(provider)
        body = self.body()
        original = TutoringRepository.transaction

        @contextmanager
        def lose_commit_ack(repository):
            with original(repository) as transaction:
                yield transaction
                published = transaction.cursor.execute(
                    "select exists(select 1 from tutoring_exchanges where attempt_id=%s and status='published')",
                    (self.attempt,),
                ).fetchone()["exists"]
            if published:
                raise psycopg.OperationalError("private lost acknowledgement")

        with patch.object(TutoringRepository, "transaction", lose_commit_ack):
            uncertain = client.post(self.base, json=body)
        self.assertEqual(uncertain.status_code, 503, uncertain.text)
        self.assertNotIn("exchange_id", uncertain.text)
        row = self._rows()[0]
        self.assertEqual(row.status, "published")
        restarted_provider = FakeTutor([])
        restarted = self.client(restarted_provider)
        replay = restarted.post(self.base, json=body)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(replay.json()["exchange_id"], str(row.id))
        self.assertEqual(len(provider.contexts), 1)
        self.assertEqual(restarted_provider.contexts, [])

    def test_missing_configuration_does_not_reserve_or_break_practice(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}):
            client = self.client(None)
            result = client.post(self.base, json=self.body())
            self.assertEqual(result.status_code, 503, result.text)
            self.assertEqual(result.json()["detail"]["code"], "provider_configuration")
            self.assertEqual(self._rows(), ())
            completed = self.submit(client, "x=2")
            self.assertTrue(completed["completed"])
            self.assertEqual(client.get(self.base).json()["exchanges"], [])

    def test_published_help_accounting_survives_completion_and_revision(self):
        for candidate, assistance in ((candidate_response(), True),
                                      (candidate_response("clarification", kind="clarification"), False)):
            provider = FakeTutor([candidate])
            client = self.client(provider)
            attempt = self.create_attempt(client)
            base = f"/practice/attempts/{attempt}/tutoring/exchanges"
            self.assertEqual(client.post(base, json=self.body()).status_code, 201)
            self.assertFalse(client.get(f"/practice/attempts/{attempt}").json()["completed"])
            self.submit(client, "x=2", attempt=attempt)
            history = client.get(base).json()
            self.assertEqual(history["has_published_tutoring"], assistance)
            self.assertEqual(history["completed_without_tutoring"], not assistance)
            self.assertTrue(history["exchanges"][0]["historical"])
            self.submit(client, "x=3", version="1", attempt=attempt)
            revised = client.get(base).json()
            self.assertEqual(revised["has_published_tutoring"], assistance)
            self.assertFalse(revised["completed_without_tutoring"])


if __name__ == "__main__":
    unittest.main()
