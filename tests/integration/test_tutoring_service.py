"""Service workflows against dedicated PostgreSQL with finite offline tutors."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
import os
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg.conninfo import conninfo_to_dict

from server.src.modules.practice import PracticeRepository, PracticeService
from server.src.modules.tutoring.model import (
    TutoringAccessDenied, TutoringConflict, TutoringFailure, TutoringNotFound,
    TutoringRequest,
)
from server.src.modules.tutoring.provider import GeminiTutor, TutorProviderError
from server.src.modules.tutoring.repository import TutoringRepository
from server.src.modules.tutoring.service import TutoringService
from server.src.modules.tutoring.tests.fakes import FakeTutor, candidate_response


ROOT = Path(__file__).resolve().parents[2]


def _test_database_url():
    value = os.environ.get("TEST_DATABASE_URL")
    if not value:
        path = ROOT / ".env"
        if path.exists():
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                key, separator, candidate = line.partition("=")
                if separator and key.strip() == "TEST_DATABASE_URL":
                    value = candidate.strip()
                    break
    if not value or conninfo_to_dict(value).get("dbname") != "mathcdt_test":
        raise RuntimeError("Service tests require the dedicated mathcdt_test database")
    return value


class TutoringServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database_url = _test_database_url()
        with psycopg.connect(cls.database_url, connect_timeout=5, autocommit=True) as connection:
            if connection.execute("select current_database()").fetchone()[0] != "mathcdt_test":
                raise RuntimeError("Refusing to migrate any database except mathcdt_test")
            for table, filename in [
                ("practice_attempts", "001_create_practice_schema.sql"),
                ("tutoring_exchanges", "002_create_tutoring_exchanges.sql"),
            ]:
                if connection.execute("select to_regclass(%s)", (f"public.{table}",)).fetchone()[0] is None:
                    connection.execute((ROOT / "server/migrations" / filename).read_text(encoding="utf-8"))

    def setUp(self):
        self.repository = TutoringRepository(self.database_url)
        self.practice = PracticeService(PracticeRepository(self.database_url))
        self.owners, self.attempts = [], []
        self.exercise_id = None
        self.addCleanup(self._cleanup)
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            self.owners = [connection.execute("insert into accounts default values returning id").fetchone()[0]
                           for _ in range(2)]
            self.exercise_id = connection.execute(
                "insert into exercises (exercise_key,equation_text,reviewed_at) "
                "values (%s,'2(x+3)=10',now()) returning id",
                ("tutor-service-" + str(uuid4()),),
            ).fetchone()[0]
        self.attempts = [self.practice.create_attempt(owner, self.exercise_id, uuid4()).id
                         for owner in self.owners]
        self.owner, self.attempt = self.owners[0], self.attempts[0]
        self.provider = FakeTutor([candidate_response()])
        self.service = TutoringService(self.repository, self.provider)

    def _cleanup(self):
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            for attempt in self.attempts:
                ids = connection.execute(
                    "select id from tutoring_exchanges where attempt_id=%s order by id desc", (attempt,),
                ).fetchall()
                for (exchange_id,) in ids:
                    connection.execute("delete from tutoring_exchanges where id=%s", (exchange_id,))
                for table in ("practice_checks", "practice_steps", "practice_attempts"):
                    column = "id" if table == "practice_attempts" else "attempt_id"
                    connection.execute(f"delete from {table} where {column}=%s", (attempt,))
            if self.exercise_id is not None:
                connection.execute("delete from exercises where id=%s", (self.exercise_id,))
            for owner in self.owners:
                connection.execute("delete from accounts where id=%s", (owner,))

    def _request(self, **changes):
        values = dict(selected_step_id=None, question="Why is this step wrong?", help_level="hint",
                      expected_state_version=0, client_request_key=uuid4())
        values.update(changes)
        return TutoringRequest(**values)

    def _ask(self, request=None, *, service=None, reauthorize=lambda: True):
        return (service or self.service).ask(
            self.owner, self.attempt, request or self._request(), reauthorize=reauthorize,
        )

    def _history(self, *, service=None):
        return (service or self.service).list_exchanges(self.owner, self.attempt, reauthorize=lambda: True)

    def _rows(self):
        with self.repository.transaction() as transaction:
            return transaction.list_exchanges(self.owner, self.attempt)

    def _submit(self, equation="2x+6=10", position=1, version=0):
        return self.practice.submit_step(self.owner, self.attempt, position, equation, uuid4(), version)

    def _expire(self, exchange_id):
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute(
                "update tutoring_exchanges set created_at=clock_timestamp()-interval '180 seconds', "
                "expires_at=clock_timestamp()-interval '60 seconds' where id=%s", (exchange_id,),
            )

    def test_original_publication_is_committed_without_changing_practice(self):
        before = self.practice.resume_attempt(self.owner, self.attempt)
        result = self._ask()
        exchange = result.exchange.exchange
        self.assertFalse(result.replayed)
        self.assertFalse(result.exchange.historical)
        self.assertTrue(result.has_published_tutoring)
        self.assertFalse(result.completed_without_tutoring)
        self.assertEqual(exchange.status, "published")
        self.assertEqual(exchange.published_assistance, "hint")
        self.assertEqual(exchange.returned_model_version, "offline-fake")
        self.assertEqual(exchange.usage["prompt_tokens"], 10)
        self.assertEqual(self._rows(), (exchange,))
        self.assertEqual(self.practice.resume_attempt(self.owner, self.attempt), before)
        self.assertEqual(len(self.provider.contexts), 1)
        self.assertEqual(self.provider.contexts[0].provider_context["work"]["selected_equation"], "2(x+3)=10")

    def test_invalid_saved_step_uses_exact_committed_check_and_leaves_it_unchanged(self):
        self._submit()
        before = self._submit("2x=16", position=2, version=1)
        step, check = before.current_path.steps[1], before.current_path.checks[1]
        result = self._ask(self._request(selected_step_id=step.id, expected_state_version=2))
        self.assertEqual(result.exchange.exchange.check_id, check.id)
        context = self.provider.contexts[0]
        self.assertEqual(context.context.previous_equation, "2x+6=10")
        self.assertFalse(context.context.path_to_selected_valid)
        self.assertEqual(self.practice.resume_attempt(self.owner, self.attempt), before)

    def test_absent_provider_and_missing_key_fail_before_reservation(self):
        for provider in (None, GeminiTutor("Offline configuration test.", api_key="")):
            with self.subTest(provider=type(provider).__name__):
                with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
                    with self.assertRaises(TutoringFailure) as raised:
                        self._ask(service=TutoringService(self.repository, provider))
                self.assertEqual(raised.exception.code, "provider_configuration")
                self.assertIsNone(raised.exception.exchange_id)
                self.assertEqual(self._rows(), ())

    def test_terminal_replay_survives_edit_and_configuration_loss(self):
        request = self._request()
        first = self._ask(request)
        self._submit()
        unavailable = TutoringService(self.repository)
        replay = self._ask(request, service=unavailable)
        self.assertTrue(replay.replayed)
        self.assertTrue(replay.exchange.historical)
        self.assertEqual(replay.exchange.exchange, first.exchange.exchange)
        self.assertEqual(len(self.provider.contexts), 1)
        with self.assertRaises(TutoringConflict):
            self._ask(replace(request, question="Changed question"), service=unavailable)

    def test_provider_failures_are_committed_safe_and_replayable_without_generation(self):
        failures = {
            "quota": ("failed", "provider_quota"), "timeout": ("failed", "provider_timeout"),
            "access": ("failed", "provider_access"), "configuration": ("failed", "provider_configuration"),
            "provider_error": ("failed", "provider_unavailable"),
            "empty": ("rejected", "empty_response"), "blocked": ("rejected", "blocked_response"),
            "truncated": ("rejected", "truncated_response"), "malformed": ("rejected", "malformed_response"),
        }
        for provider_code, expected in failures.items():
            with self.subTest(provider_code=provider_code):
                provider = FakeTutor([TutorProviderError(provider_code, latency_ms=7)])
                service = TutoringService(self.repository, provider)
                request = self._request()
                with self.assertRaises(TutoringFailure) as raised:
                    self._ask(request, service=service)
                self.assertEqual(raised.exception.code, expected[1])
                row = self._rows()[-1]
                self.assertEqual((row.status, row.failure_code), expected)
                self.assertEqual(raised.exception.exchange_id, row.id)
                self.assertEqual(raised.exception.status, row.status)
                self.assertIsNone(row.published_response)
                self.assertIsNone(row.published_assistance)
                replay = self._ask(request, service=service)
                self.assertTrue(replay.replayed)
                self.assertEqual(replay.exchange.exchange, row)
                self.assertFalse(replay.has_published_tutoring)
                self.assertEqual(len(provider.contexts), 1)
        self.assertEqual(self._ask().exchange.exchange.status, "published")

    def test_policy_rejection_publishes_no_partial_response_and_allows_new_key(self):
        provider = FakeTutor([candidate_response("full_solution", root="2(x+3)=10", equations=("x=2",))])
        service = TutoringService(self.repository, provider)
        request = self._request()
        with self.assertRaises(TutoringFailure) as raised:
            self._ask(request, service=service)
        self.assertEqual(raised.exception.code, "policy_rejected")
        row = self._rows()[0]
        self.assertEqual(row.status, "rejected")
        self.assertIsNone(row.published_response)
        self.assertTrue(self._ask(request, service=service).replayed)
        self.assertEqual(len(provider.contexts), 1)
        self.assertEqual(self._ask().exchange.exchange.status, "published")

    def test_pending_duplicate_replays_and_distinct_request_conflicts_during_generation(self):
        started, release = Event(), Event()
        provider = FakeTutor([candidate_response()], started=started, release=release)
        service = TutoringService(self.repository, provider)
        request = self._request()
        with ThreadPoolExecutor(max_workers=1) as workers:
            future = workers.submit(self._ask, request, service=service)
            try:
                self.assertTrue(started.wait(timeout=5))
                replay = self._ask(request, service=service)
                self.assertTrue(replay.replayed)
                self.assertEqual(replay.exchange.exchange.status, "pending")
                with self.assertRaises(TutoringConflict):
                    self._ask(service=service)
                with self.assertRaises(TutoringConflict):
                    self._ask(replace(request, question="Changed"), service=service)
                self.assertEqual(len(provider.contexts), 1)
            finally:
                release.set()
            published = future.result(timeout=10)
        self.assertEqual(published.exchange.exchange.id, replay.exchange.exchange.id)
        self.assertEqual(published.exchange.exchange.status, "published")

    def test_practice_edit_during_generation_commits_stale_without_response(self):
        started, release = Event(), Event()
        provider = FakeTutor([candidate_response()], started=started, release=release)
        service = TutoringService(self.repository, provider)
        with ThreadPoolExecutor(max_workers=1) as workers:
            future = workers.submit(self._ask, service=service)
            try:
                self.assertTrue(started.wait(timeout=5))
                edited = self._submit()
            finally:
                release.set()
            with self.assertRaises(TutoringFailure) as raised:
                future.result(timeout=10)
        self.assertEqual(raised.exception.code, "stale_context")
        row = self._rows()[0]
        self.assertEqual(row.status, "stale")
        self.assertIsNone(row.published_response)
        self.assertEqual(self.practice.resume_attempt(self.owner, self.attempt), edited)

    def test_revocation_during_generation_commits_access_failure_then_denies(self):
        started, release, revoked = Event(), Event(), Event()
        provider = FakeTutor([candidate_response()], started=started, release=release)
        service = TutoringService(self.repository, provider)
        with ThreadPoolExecutor(max_workers=1) as workers:
            future = workers.submit(self._ask, service=service, reauthorize=lambda: not revoked.is_set())
            try:
                self.assertTrue(started.wait(timeout=5))
                revoked.set()
            finally:
                release.set()
            with self.assertRaises(TutoringAccessDenied):
                future.result(timeout=10)
        row = self._rows()[0]
        self.assertEqual((row.status, row.failure_code), ("failed", "access_revoked"))
        self.assertIsNone(row.published_response)

    def test_denied_callbacks_block_all_entry_points_without_provider_call(self):
        for operation in (
            lambda: self._ask(reauthorize=lambda: False),
            lambda: self.service.list_exchanges(self.owner, self.attempt, reauthorize=lambda: False),
            lambda: self.service.get_exchange(self.owner, self.attempt, 1, reauthorize=lambda: False),
        ):
            with self.assertRaises(TutoringAccessDenied):
                operation()
        self.assertEqual(self._rows(), ())
        self.assertEqual(self.provider.contexts, [])

    def test_revocation_takes_precedence_when_work_changes_during_generation(self):
        started, release, revoked = Event(), Event(), Event()
        provider = FakeTutor([candidate_response()], started=started, release=release)
        service = TutoringService(self.repository, provider)
        with ThreadPoolExecutor(max_workers=1) as workers:
            pending = workers.submit(self._ask, service=service, reauthorize=lambda: not revoked.is_set())
            try:
                self.assertTrue(started.wait(timeout=5))
                self._submit()
                revoked.set()
            finally:
                release.set()
            with self.assertRaises(TutoringAccessDenied):
                pending.result(timeout=10)
        row = self._rows()[0]
        self.assertEqual((row.status, row.failure_code), ("failed", "access_revoked"))
        self.assertIsNone(row.published_response)

    def test_finalization_storage_failure_never_acknowledges_publication(self):
        original_transaction = self.repository.transaction

        @contextmanager
        def fail_before_publication_commit():
            with original_transaction() as transaction:
                yield transaction
                if transaction.cursor.execute(
                    "select exists(select 1 from tutoring_exchanges "
                    "where attempt_id=%s and status='published')", (self.attempt,),
                ).fetchone()["exists"]:
                    raise psycopg.OperationalError("private database diagnostic")

        with patch.object(self.repository, "transaction", fail_before_publication_commit):
            with self.assertRaises(TutoringFailure) as raised:
                self._ask()
        self.assertEqual(raised.exception.code, "storage_unavailable")
        self.assertIsNone(raised.exception.exchange_id)
        self.assertNotIn("private database diagnostic", str(raised.exception))
        row = self._rows()[0]
        self.assertEqual(row.status, "pending")
        self.assertIsNone(row.published_response)
        self.assertIsNone(row.published_at)
        self.assertEqual(len(self.provider.contexts), 1)

    def test_get_expires_abandoned_pending_and_history_reports_committed_state(self):
        request = self._request()
        with self.repository.transaction() as transaction:
            reserved = transaction.reserve_exchange(
                self.owner, self.attempt, request, check_id=None, context_manifest={},
                model_id="offline-fake-tutor", prompt_version="a" * 64, policy_version="tutoring-v1",
            )
        self._expire(reserved.id)
        view = self.service.get_exchange(self.owner, self.attempt, reserved.id, reauthorize=lambda: True)
        self.assertEqual((view.exchange.status, view.exchange.failure_code), ("failed", "request_expired"))
        history = self._history()
        self.assertEqual(history.attempt_id, self.attempt)
        self.assertEqual(history.state_version, 0)
        self.assertFalse(history.completed)
        self.assertEqual(history.exchanges, (view,))
        self.assertTrue(self._ask(request).replayed)
        self.assertEqual(self.provider.contexts, [])

    def test_foreign_owner_and_cross_attempt_parent_cannot_access_saved_exchange(self):
        first = self._ask().exchange.exchange
        stranger = self.owners[1]
        for operation in (
            lambda: self.service.ask(stranger, self.attempt, self._request(), reauthorize=lambda: True),
            lambda: self.service.get_exchange(stranger, self.attempt, first.id, reauthorize=lambda: True),
            lambda: self.service.list_exchanges(stranger, self.attempt, reauthorize=lambda: True),
        ):
            with self.assertRaises(TutoringNotFound):
                operation()
        other = self.practice.create_attempt(self.owner, self.exercise_id, uuid4()).id
        self.attempts.append(other)
        with self.assertRaises(TutoringNotFound):
            self.service.get_exchange(self.owner, other, first.id, reauthorize=lambda: True)
        with self.assertRaises(TutoringNotFound):
            self.service.ask(self.owner, other, self._request(parent_exchange_id=first.id), reauthorize=lambda: True)
        self.assertEqual(len(self.provider.contexts), 1)

    def test_parent_history_is_bound_and_historical_after_practice_edit(self):
        provider = FakeTutor([candidate_response(), candidate_response()])
        service = TutoringService(self.repository, provider)
        first = self._ask(service=service).exchange.exchange
        second = self._ask(self._request(parent_exchange_id=first.id), service=service).exchange.exchange
        self.assertEqual(second.parent_exchange_id, first.id)
        self.assertEqual(provider.contexts[1].context.ancestor_exchanges, (first,))
        self._submit()
        history = self._history(service=service)
        self.assertEqual(tuple(view.exchange.id for view in history.exchanges), (first.id, second.id))
        self.assertTrue(all(view.historical for view in history.exchanges))
        self.assertTrue(history.has_published_tutoring)

    def test_clarification_does_not_count_as_assistance_after_completion(self):
        provider = FakeTutor([candidate_response("clarification", kind="clarification")])
        service = TutoringService(self.repository, provider)
        result = self._ask(service=service)
        self.assertEqual(result.exchange.exchange.status, "published")
        self.assertFalse(result.has_published_tutoring)
        self.assertFalse(result.completed_without_tutoring)
        completed = self._submit("x=2")
        self.assertTrue(completed.completed)
        history = self._history(service=service)
        self.assertTrue(history.completed)
        self.assertFalse(history.has_published_tutoring)
        self.assertTrue(history.completed_without_tutoring)
        self.assertTrue(history.exchanges[0].historical)

    def test_all_four_help_levels_publish_with_exact_requested_assistance(self):
        before = self.practice.resume_attempt(self.owner, self.attempt)
        for level, candidate in (
            ("concept", candidate_response("concept")),
            ("hint", candidate_response()),
            ("worked_step", candidate_response("worked_step", root="2(x+3)=10", equations=("2x+6=10",))),
            ("full_solution", candidate_response("full_solution", root="2(x+3)=10", equations=("x+3=5", "x=2"))),
        ):
            with self.subTest(level=level):
                provider = FakeTutor([candidate])
                service = TutoringService(self.repository, provider)
                result = self._ask(self._request(help_level=level), service=service)
                self.assertEqual(result.exchange.exchange.published_assistance, level)
                self.assertTrue(result.has_published_tutoring)
                self.assertEqual(len(provider.contexts), 1)
        self.assertEqual(self.practice.resume_attempt(self.owner, self.attempt), before)


if __name__ == "__main__":
    unittest.main()
