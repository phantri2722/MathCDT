"""Service workflows against dedicated PostgreSQL with finite offline tutors."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
import os
from threading import Event
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg

from server.src.modules.tutoring.model import (
    TutoringAccessDenied, TutoringConflict, TutoringFailure, TutoringNotFound,
)
from server.src.modules.tutoring.provider import GeminiTutor, TutorProviderError
from server.src.modules.tutoring.service import TutoringService
from server.src.modules.tutoring.tests.fakes import FakeTutor, candidate_response


from tests.integration.tutoring_support import TutoringDatabaseFixture


class TutoringServiceTests(TutoringDatabaseFixture, unittest.TestCase):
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

    def test_committed_publication_with_lost_acknowledgment_replays_without_generation(self):
        original_transaction = self.repository.transaction
        request = self._request()

        @contextmanager
        def lose_publication_acknowledgment():
            with original_transaction() as transaction:
                yield transaction
                published = any(row.status == "published" for row in
                                transaction.list_exchanges(self.owner, self.attempt))
            # Raising outside the transaction models a committed write whose
            # acknowledgment never reached the caller.
            if published:
                raise psycopg.OperationalError("private lost acknowledgment")

        with patch.object(self.repository, "transaction", lose_publication_acknowledgment):
            with self.assertRaises(TutoringFailure) as raised:
                self._ask(request)
        self.assertEqual(raised.exception.code, "storage_unavailable")
        self.assertIsNone(raised.exception.exchange_id)
        self.assertNotIn("private lost acknowledgment", str(raised.exception))
        row, = self._rows()
        self.assertEqual(row.status, "published")
        self.assertIsNotNone(row.published_response)
        self.assertIsNotNone(row.published_at)
        replay = self._ask(request)
        self.assertTrue(replay.replayed)
        self.assertEqual(replay.exchange.exchange, row)
        self.assertTrue(replay.has_published_tutoring)
        self.assertEqual(self._rows(), (row,))
        self.assertEqual(len(self.provider.contexts), 1)

    def test_expiry_during_generation_cannot_publish_even_after_retrieval(self):
        for retrieve in (False, True):
            with self.subTest(retrieve=retrieve):
                started, release = Event(), Event()
                provider = FakeTutor([candidate_response()], started=started, release=release)
                service = TutoringService(self.repository, provider)
                request = self._request()
                with ThreadPoolExecutor(max_workers=1) as workers:
                    pending = workers.submit(self._ask, request, service=service)
                    try:
                        self.assertTrue(started.wait(timeout=5))
                        row = self._rows()[-1]
                        self.assertEqual(row.status, "pending")
                        self._expire(row.id)
                        if retrieve:
                            expired = service.get_exchange(
                                self.owner, self.attempt, row.id, reauthorize=lambda: True,
                            ).exchange
                            self.assertEqual((expired.status, expired.failure_code),
                                             ("failed", "request_expired"))
                    finally:
                        release.set()
                    with self.assertRaises(TutoringFailure) as raised:
                        pending.result(timeout=10)
                self.assertEqual(raised.exception.code, "request_expired")
                self.assertEqual(raised.exception.exchange_id, row.id)
                finished = self._rows()[-1]
                self.assertEqual((finished.status, finished.failure_code), ("failed", "request_expired"))
                self.assertIsNone(finished.published_response)
                self.assertIsNone(finished.published_assistance)
                self.assertIsNone(finished.published_at)
                replay = self._ask(request, service=service)
                self.assertTrue(replay.replayed)
                self.assertEqual(replay.exchange.exchange, finished)
                self.assertFalse(replay.has_published_tutoring)
                self.assertEqual(len(provider.contexts), 1)

    def test_authorization_exception_after_generation_commits_safe_access_failure(self):
        started, release = Event(), Event()
        provider = FakeTutor([candidate_response()], started=started, release=release)
        service = TutoringService(self.repository, provider)

        def reauthorize():
            if started.is_set():
                raise RuntimeError("private session lookup failure")
            return True

        with ThreadPoolExecutor(max_workers=1) as workers:
            pending = workers.submit(self._ask, service=service, reauthorize=reauthorize)
            try:
                self.assertTrue(started.wait(timeout=5))
            finally:
                release.set()
            with self.assertRaises(TutoringAccessDenied) as raised:
                pending.result(timeout=10)
        self.assertNotIn("private session lookup failure", str(raised.exception))
        row, = self._rows()
        self.assertEqual((row.status, row.failure_code), ("failed", "access_revoked"))
        self.assertIsNone(row.published_response)
        self.assertIsNone(row.published_assistance)
        self.assertIsNone(row.published_at)
        self.assertFalse(self._history(service=service).has_published_tutoring)
        self.assertEqual(len(provider.contexts), 1)

    def test_published_assistance_remains_counted_after_completion_and_revision(self):
        published = self._ask().exchange.exchange
        completed = self._submit("x=2")
        self.assertTrue(completed.completed)
        history = self._history()
        self.assertTrue(history.completed)
        self.assertTrue(history.has_published_tutoring)
        self.assertFalse(history.completed_without_tutoring)
        self.assertTrue(history.exchanges[0].historical)
        revised = self._submit("2x+6=10", version=1)
        self.assertFalse(revised.completed)
        history = self._history()
        self.assertFalse(history.completed)
        self.assertTrue(history.has_published_tutoring)
        self.assertFalse(history.completed_without_tutoring)
        self.assertEqual(history.exchanges[0].exchange, published)
        self.assertTrue(history.exchanges[0].historical)
        self.assertEqual(len(self.provider.contexts), 1)

    def test_reservation_commit_failure_rolls_back_before_generation(self):
        original_transaction = self.repository.transaction

        @contextmanager
        def fail_reservation_commit():
            with original_transaction() as transaction:
                yield transaction
                self.assertEqual(len(transaction.list_exchanges(self.owner, self.attempt)), 1)
                raise psycopg.OperationalError("private reservation failure")

        with patch.object(self.repository, "transaction", fail_reservation_commit):
            with self.assertRaises(TutoringFailure) as raised:
                self._ask()
        self.assertEqual(raised.exception.code, "storage_unavailable")
        self.assertIsNone(raised.exception.exchange_id)
        self.assertNotIn("private reservation failure", str(raised.exception))
        self.assertEqual(self._rows(), ())
        self.assertEqual(self.provider.contexts, [])

    def test_superseded_selection_and_unpublished_parent_fail_before_generation(self):
        original_step = self._submit().current_path.steps[0]
        self._submit("x+3=5", version=1)
        with self.assertRaises(TutoringConflict):
            self._ask(self._request(selected_step_id=original_step.id, expected_state_version=2))
        self.assertEqual(self._rows(), ())
        self.assertEqual(self.provider.contexts, [])
        provider = FakeTutor([TutorProviderError("timeout")])
        service = TutoringService(self.repository, provider)
        with self.assertRaises(TutoringFailure):
            self._ask(self._request(expected_state_version=2), service=service)
        parent, = self._rows()
        self.assertEqual(parent.status, "failed")
        with self.assertRaises(TutoringConflict):
            self._ask(self._request(parent_exchange_id=parent.id, expected_state_version=2), service=service)
        self.assertEqual(self._rows(), (parent,))
        self.assertEqual(len(provider.contexts), 1)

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
