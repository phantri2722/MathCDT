"""Repository behavior against PostgreSQL; no model API is called."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
from threading import Barrier
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg.conninfo import conninfo_to_dict

from server.src.modules.practice import PracticeRepository, PracticeService
from server.src.modules.tutoring.model import (
    TutoringConflict,
    TutoringNotFound,
    TutoringRequest,
)
from server.src.modules.tutoring.repository import TutoringRepository
from server.src.modules.tutoring.context import build_context


ROOT = Path(__file__).resolve().parents[2]


def _test_database_url() -> str:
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
        raise RuntimeError("Repository tests require the dedicated mathcdt_test database")
    return value


class TutoringRepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database_url = _test_database_url()
        with psycopg.connect(cls.database_url, connect_timeout=5, autocommit=True) as connection:
            if connection.execute("select current_database()").fetchone()[0] != "mathcdt_test":
                raise RuntimeError("Refusing to migrate any database except mathcdt_test")
            # Existing practice suites deliberately restore migration 001 only.
            # Add missing migrations, without resetting or deleting other test data.
            for table, filename in [
                ("practice_attempts", "001_create_practice_schema.sql"),
                ("tutoring_exchanges", "002_create_tutoring_exchanges.sql"),
            ]:
                if connection.execute("select to_regclass(%s)", (f"public.{table}",)).fetchone()[0] is None:
                    connection.execute((ROOT / "server/migrations" / filename).read_text(encoding="utf-8"))
            if connection.execute("select 1 from information_schema.columns where table_schema='public' and table_name='accounts' and column_name='email'").fetchone() is None:
                connection.execute((ROOT / "server/migrations/002_add_account_credentials.sql").read_text(encoding="utf-8"))

    def setUp(self):
        self.repository = TutoringRepository(self.database_url)
        self.practice = PracticeService(PracticeRepository(self.database_url))
        self.owners = []
        self.attempts = []
        self.exercise_id = None
        self.addCleanup(self._cleanup)
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            self.owners = [
                connection.execute("insert into accounts (email,password_hash) values (gen_random_uuid()::text || '@example.test','test-hash') returning id").fetchone()[0]
                for _ in range(2)
            ]
            self.exercise_id = connection.execute(
                "insert into exercises (exercise_key, equation_text, reviewed_at) "
                "values (%s, '2(x+3)=10', now()) returning id",
                ("tutor-repository-" + str(uuid4()),),
            ).fetchone()[0]
        self.attempts = [
            self.practice.create_attempt(owner, self.exercise_id, uuid4()).id
            for owner in self.owners
        ]
        self.owner = self.owners[0]
        self.attempt = self.attempts[0]

    def _cleanup(self):
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            # Only remove fixtures owned by this test, child exchanges first.
            for attempt in self.attempts:
                ids = connection.execute(
                    "select id from tutoring_exchanges where attempt_id=%s order by id desc",
                    (attempt,),
                ).fetchall()
                for (exchange_id,) in ids:
                    connection.execute("delete from tutoring_exchanges where id=%s", (exchange_id,))
                connection.execute("delete from practice_checks where attempt_id=%s", (attempt,))
                connection.execute("delete from practice_steps where attempt_id=%s", (attempt,))
                connection.execute("delete from practice_attempts where id=%s", (attempt,))
            if self.exercise_id is not None:
                connection.execute("delete from exercises where id=%s", (self.exercise_id,))
            for owner in self.owners:
                connection.execute("delete from accounts where id=%s", (owner,))

    def _request(self, **changes):
        values = dict(
            selected_step_id=None,
            question="Why is this step wrong?",
            help_level="hint",
            expected_state_version=0,
            client_request_key=uuid4(),
        )
        values.update(changes)
        return TutoringRequest(**values)

    def _reserve(self, request=None, *, check_id=None):
        with self.repository.transaction() as transaction:
            return transaction.reserve_exchange(
                self.owner, self.attempt, request or self._request(),
                check_id=check_id,
                context_manifest={"ancestor_exchange_ids": []},
                model_id="gemini-2.5-flash", prompt_version="a" * 64,
                policy_version="tutoring-v1",
            )

    def _publish(self, exchange_id, **changes):
        values = dict(
            status="published",
            published_response={
                "kind": "answer", "assistance_type": "hint",
                "message": "Inspect the subtraction.", "worked_sequences": [],
            },
            published_assistance="hint",
        )
        values.update(changes)
        with self.repository.transaction() as transaction:
            return transaction.finish_exchange(self.owner, self.attempt, exchange_id, **values)

    def _submit(self, equation="2x+6=10", position=1, version=0):
        return self.practice.submit_step(
            self.owner, self.attempt, position, equation, uuid4(), version,
        )

    def test_round_trip_publication_and_owned_practice_state(self):
        request = self._request(question="  Why?  ", reasoning="  I subtracted six.  ")
        reserved = self._reserve(request)
        self.assertEqual(reserved.status, "pending")
        self.assertEqual(reserved.request, request)
        self.assertEqual((reserved.expires_at - reserved.created_at).total_seconds(), 120)
        published = self._publish(
            reserved.id, returned_model_version="fake-version",
            usage={"prompt_tokens": 30, "output_tokens": 10}, latency_ms=25,
        )
        self.assertEqual(published.status, "published")
        self.assertEqual(published.finished_at, published.published_at)
        self.assertEqual(published.usage["prompt_tokens"], 30)
        self.assertEqual(published.latency_ms, 25)
        self.assertEqual(published.returned_model_version, "fake-version")
        with self.repository.transaction() as transaction:
            self.assertEqual(transaction.get_exchange(self.owner, self.attempt, reserved.id), published)
            self.assertEqual(transaction.list_exchanges(self.owner, self.attempt), (published,))
            state = transaction.load_attempt_state(self.owner, self.attempt)
        self.assertEqual(state, self.practice.resume_attempt(self.owner, self.attempt))
        self.assertEqual(state.state_version, 0)
        self.assertFalse(state.completed)

    def test_owned_saved_path_builds_and_reserves_exact_context(self):
        self._submit()
        self._submit("2x=16", position=2, version=1)
        with self.repository.transaction() as transaction:
            state = transaction.load_attempt_state(self.owner, self.attempt, for_update=True)
            selected = state.current_path.steps[1]
            request = self._request(
                selected_step_id=selected.id, expected_state_version=state.state_version,
            )
            context = build_context(state, request, system_instruction="Explain saved work.")
            saved = transaction.reserve_exchange(
                self.owner, self.attempt, request,
                check_id=state.current_path.checks[1].id,
                context_manifest=context.context_manifest,
                model_id="gemini-2.5-flash", prompt_version="a" * 64,
                policy_version="tutoring-v1",
            )
        self.assertEqual(saved.context_manifest, context.context_manifest)
        self.assertEqual(context.provider_context["work"]["selected_equation"], "2x=16")
        self.assertEqual(context.context.previous_equation, "2x+6=10")
        self.assertEqual(context.context.worked_step_root_source, "predecessor")
        self.assertFalse(context.context.path_to_selected_valid)

    def test_transaction_failure_rolls_back_reservation(self):
        with self.assertRaisesRegex(RuntimeError, "abort fixture"):
            with self.repository.transaction() as transaction:
                transaction.reserve_exchange(
                    self.owner, self.attempt, self._request(), check_id=None,
                    context_manifest={}, model_id="gemini-2.5-flash",
                    prompt_version="a" * 64, policy_version="tutoring-v1",
                )
                raise RuntimeError("abort fixture")
        with self.repository.transaction() as transaction:
            self.assertEqual(transaction.list_exchanges(self.owner, self.attempt), ())

    def test_request_replay_changed_content_and_distinct_pending(self):
        request = self._request()
        original = self._reserve(request)
        self.assertEqual(self._reserve(request), original)
        with self.assertRaises(TutoringConflict):
            self._reserve(replace(request, question="A changed question"))
        with self.assertRaises(TutoringConflict):
            self._reserve(self._request())
        published = self._publish(original.id)
        self.assertEqual(self._reserve(request), published)

    def test_selected_revision_and_check_must_be_current_exact_pair(self):
        state = self._submit()
        step = state.current_path.steps[0]
        check = state.current_path.checks[0]
        request = self._request(selected_step_id=step.id, expected_state_version=1)
        reserved = self._reserve(request, check_id=check.id)
        self.assertEqual((reserved.selected_step_id, reserved.check_id), (step.id, check.id))
        with self.repository.transaction() as transaction:
            transaction.finish_exchange(
                self.owner, self.attempt, reserved.id,
                status="failed", failure_code="provider_timeout",
            )
        corrected = self._submit("x=2", position=1, version=1)
        with self.assertRaises(TutoringConflict):
            self._reserve(self._request(selected_step_id=step.id, expected_state_version=2), check_id=check.id)
        current_step = corrected.current_path.steps[0]
        with self.assertRaises(TutoringConflict):
            self._reserve(self._request(selected_step_id=current_step.id, expected_state_version=2), check_id=check.id)

    def test_terminal_replay_precedes_current_version_validation(self):
        request = self._request()
        published = self._publish(self._reserve(request).id)
        self._submit()
        self.assertEqual(self._reserve(request), published)
        with self.assertRaises(TutoringConflict):
            self._reserve(self._request(expected_state_version=0))
        with self.assertRaises(TutoringConflict):
            self._reserve(replace(request, expected_state_version=1))

    def test_expiry_and_late_finalization_do_not_publish(self):
        request = self._request()
        reserved = self._reserve(request)
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute(
                "update tutoring_exchanges set created_at=clock_timestamp()-interval '180 seconds', "
                "expires_at=clock_timestamp()-interval '60 seconds' where id=%s",
                (reserved.id,),
            )
        with self.repository.transaction() as transaction:
            expired = transaction.expire_pending(self.owner, self.attempt)
        self.assertEqual(len(expired), 1)
        self.assertEqual(expired[0].failure_code, "request_expired")
        self.assertEqual(self._publish(reserved.id), expired[0])
        self.assertEqual(self._reserve(request), expired[0])
        self.assertEqual(self._reserve().status, "pending")

    def test_terminal_records_cannot_be_republished_or_rewritten(self):
        reserved = self._reserve()
        with self.repository.transaction() as transaction:
            failed = transaction.finish_exchange(
                self.owner, self.attempt, reserved.id,
                status="failed", failure_code="provider_timeout", latency_ms=15,
            )
        repeated = self._publish(reserved.id, latency_ms=999)
        self.assertEqual(repeated, failed)
        self.assertIsNone(repeated.published_response)
        self.assertEqual(repeated.latency_ms, 15)

    def test_new_reservation_expires_an_abandoned_pending_request(self):
        reserved = self._reserve()
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute(
                "update tutoring_exchanges set created_at=clock_timestamp()-interval '180 seconds', "
                "expires_at=clock_timestamp()-interval '60 seconds' where id=%s",
                (reserved.id,),
            )
        replacement = self._reserve()
        self.assertEqual(replacement.status, "pending")
        with self.repository.transaction() as transaction:
            expired = transaction.get_exchange(self.owner, self.attempt, reserved.id)
        self.assertEqual((expired.status, expired.failure_code), ("failed", "request_expired"))

    def test_deadline_passing_during_finalization_cannot_publish(self):
        reserved = self._reserve()
        with self.repository.transaction() as transaction:
            original_state = transaction._state

            def expire_after_initial_check(attempt):
                state = original_state(attempt)
                with psycopg.connect(self.database_url, connect_timeout=5) as connection:
                    connection.execute(
                        "update tutoring_exchanges set expires_at=clock_timestamp()+interval '10 milliseconds' "
                        "where id=%s", (reserved.id,),
                    )
                # The transaction's now() remains before this deadline. Only a
                # fresh wall-clock condition in finalization protects this race.
                time.sleep(0.05)
                return state

            with patch.object(transaction, "_state", side_effect=expire_after_initial_check):
                result = transaction.finish_exchange(
                    self.owner, self.attempt, reserved.id, status="published",
                    published_response={
                        "kind": "answer", "assistance_type": "hint",
                        "message": "Must not publish.", "worked_sequences": [],
                    },
                    published_assistance="hint",
                )
        self.assertEqual((result.status, result.failure_code), ("failed", "request_expired"))
        self.assertIsNone(result.published_response)

    def test_published_parent_history_is_same_attempt_and_chronological(self):
        first = self._publish(self._reserve().id)
        second = self._publish(self._reserve(self._request(parent_exchange_id=first.id)).id)
        third = self._reserve(self._request(parent_exchange_id=second.id))
        other_attempt = self.practice.create_attempt(self.owner, self.exercise_id, uuid4()).id
        self.attempts.append(other_attempt)
        with self.repository.transaction() as transaction:
            self.assertEqual(transaction.load_ancestor_exchanges(self.owner, self.attempt, second.id), (first, second))
            self.assertEqual(transaction.load_ancestor_exchanges(self.owner, self.attempt, None), ())
            with self.assertRaises(TutoringConflict):
                transaction.load_ancestor_exchanges(self.owner, self.attempt, third.id)
            self.assertIsNone(transaction.get_exchange(self.owner, other_attempt, first.id))

    def test_all_repository_operations_reject_a_different_owner(self):
        reserved = self._reserve()
        stranger = self.owners[1]
        operations = [
            lambda tx: tx.load_attempt_state(stranger, self.attempt),
            lambda tx: tx.get_exchange(stranger, self.attempt, reserved.id),
            lambda tx: tx.list_exchanges(stranger, self.attempt),
            lambda tx: tx.load_ancestor_exchanges(stranger, self.attempt, reserved.id),
            lambda tx: tx.expire_pending(stranger, self.attempt),
            lambda tx: tx.finish_exchange(stranger, self.attempt, reserved.id, status="failed", failure_code="provider_timeout"),
            lambda tx: tx.reserve_exchange(
                stranger, self.attempt, self._request(), check_id=None,
                context_manifest={}, model_id="gemini-2.5-flash", prompt_version="a" * 64,
                policy_version="tutoring-v1",
            ),
        ]
        for operation in operations:
            with self.subTest(operation=operations.index(operation)):
                with self.assertRaises(TutoringNotFound):
                    with self.repository.transaction() as transaction:
                        operation(transaction)

    def test_practice_edit_during_generation_makes_finalization_stale(self):
        reserved = self._reserve()
        self._submit()
        stale = self._publish(reserved.id)
        self.assertEqual(stale.status, "stale")
        self.assertEqual(stale.failure_code, "stale_context")
        self.assertIsNone(stale.published_response)
        self.assertIsNone(stale.published_assistance)

    def test_new_check_binding_prevents_publication_even_without_version_change(self):
        state = self._submit()
        step, check = state.current_path.steps[0], state.current_path.checks[0]
        reserved = self._reserve(self._request(selected_step_id=step.id, expected_state_version=1), check_id=check.id)
        # Simulate a newly committed check with the same practice version to
        # ensure finalization checks bindings, not just version equality.
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute(
                "insert into practice_checks(attempt_id,step_id,predecessor_step_id,outcome,feedback) "
                "values (%s,%s,%s,'valid','Fresh check')",
                (self.attempt, step.id, check.predecessor_step_id),
            )
        stale = self._publish(reserved.id)
        self.assertEqual(stale.status, "stale")
        self.assertEqual(stale.failure_code, "stale_context")

    def test_concurrent_reservations_replay_same_key_and_reject_different_key(self):
        def reserve(request, barrier):
            barrier.wait(timeout=5)
            try:
                return self._reserve(request).id
            except TutoringConflict:
                return "conflict"

        request = self._request()
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(reserve, request, barrier) for _ in range(2)]
            ids = [future.result(timeout=10) for future in futures]
        self.assertEqual(ids[0], ids[1])
        with self.repository.transaction() as transaction:
            transaction.finish_exchange(self.owner, self.attempt, ids[0], status="failed", failure_code="provider_timeout")
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(reserve, self._request(), barrier) for _ in range(2)]
            results = [future.result(timeout=10) for future in futures]
        self.assertEqual(results.count("conflict"), 1)
        self.assertEqual(sum(isinstance(result, int) for result in results), 1)


if __name__ == "__main__":
    unittest.main()
