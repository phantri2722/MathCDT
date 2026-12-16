"""Raw PostgreSQL guarantees for migrations 001/002; no repository or model calls."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from tests.integration.test_tutoring_repository import _test_database_url


ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = sorted((ROOT / "server/migrations").glob("*.sql"))
TABLES = [
    "accounts", "error_observations", "error_patterns", "exercise_assignments", "exercise_embeddings", "exercise_skills",
    "exercises", "practice_attempts", "practice_checks", "practice_steps", "skills",
    "tutoring_exchanges",
]


class TutoringSchemaTests(unittest.TestCase):
    @classmethod
    def _connect(cls):
        connection = psycopg.connect(cls.database_url, connect_timeout=5, autocommit=True)
        if connection.execute("select current_database()").fetchone()[0] != "mathcdt_test":
            connection.close()
            raise RuntimeError("Refusing schema tests outside mathcdt_test")
        return connection

    @classmethod
    def setUpClass(cls):
        cls.database_url = _test_database_url()
        # Use real migrations in an isolated schema, leaving public data alone.
        cls.schema = "task006_" + uuid4().hex
        cls.addClassCleanup(cls._drop_schema, cls.schema)
        with cls._connect() as connection:
            connection.execute(sql.SQL("create schema {}").format(sql.Identifier(cls.schema)))
            connection.execute(sql.SQL("set search_path to {}").format(sql.Identifier(cls.schema)))
            for migration in MIGRATIONS:
                connection.execute(migration.read_text(encoding="utf-8"))

    @classmethod
    def _drop_schema(cls, schema):
        if not schema.startswith("task006_") or not schema[8:].isalnum():
            raise RuntimeError("Unexpected verification schema")
        with cls._connect() as connection:
            connection.execute(sql.SQL("drop schema if exists {} cascade").format(sql.Identifier(schema)))

    def setUp(self):
        self.connection = self._connect()
        self.addCleanup(self.connection.close)
        self.connection.execute(sql.SQL("set search_path to {}").format(sql.Identifier(self.schema)))
        self.connection.autocommit = False
        self.addCleanup(self.connection.rollback)
        self.now = datetime.now(timezone.utc)
        owners = [self.connection.execute("insert into accounts (email,password_hash) values (gen_random_uuid()::text || '@example.test','test-hash') returning id").fetchone()[0] for _ in range(2)]
        exercise = self.connection.execute(
            "insert into exercises(exercise_key,equation_text) values (%s,'2(x+3)=10') returning id",
            (str(uuid4()),),
        ).fetchone()[0]
        self.attempts = [self.connection.execute(
            "insert into practice_attempts(owner_id,exercise_id,original_equation,client_attempt_key) "
            "values (%s,%s,'2(x+3)=10',%s) returning id", (owner, exercise, uuid4()),
        ).fetchone()[0] for owner in owners]
        self.steps, self.checks = [], []
        for attempt, position in [(self.attempts[0], 1), (self.attempts[0], 2), (self.attempts[1], 1)]:
            step = self.connection.execute(
                "insert into practice_steps(attempt_id,position,revision_number,client_submission_key,equation_text) "
                "values (%s,%s,1,%s,'2x=4') returning id", (attempt, position, uuid4()),
            ).fetchone()[0]
            check = self.connection.execute(
                "insert into practice_checks(attempt_id,step_id,outcome,feedback) "
                "values (%s,%s,'valid','Valid') returning id", (attempt, step),
            ).fetchone()[0]
            self.steps.append(step)
            self.checks.append(check)

    def _insert(self, **changes):
        values = dict(
            attempt_id=self.attempts[0], client_request_key=uuid4(),
            selected_step_id=self.steps[0], check_id=self.checks[0],
            attempt_state_version=0, context_manifest={}, question="Why?", help_level="hint",
            model_id="gemini-2.5-flash", prompt_version="a" * 64, policy_version="tutoring-v1",
            status="failed", failure_code="provider_timeout", created_at=self.now,
            expires_at=self.now + timedelta(seconds=120), finished_at=self.now,
        )
        values.update(changes)
        override = sql.SQL(" overriding system value") if "id" in values else sql.SQL("")
        statement = sql.SQL("insert into tutoring_exchanges ({}){} values ({}) returning id").format(
            sql.SQL(",").join(map(sql.Identifier, values)), override,
            sql.SQL(",").join(sql.Placeholder() for _ in values),
        )
        parameters = [Jsonb(value) if isinstance(value, (dict, list)) else value for value in values.values()]
        return self.connection.execute(statement, parameters).fetchone()[0]

    def _reject(self, error_type, action, constraint=None):
        with self.assertRaises(error_type) as raised:
            with self.connection.transaction():
                action()
        if constraint:
            self.assertEqual(raised.exception.diag.constraint_name, constraint)

    @staticmethod
    def _response(kind="answer", assistance="hint"):
        return {"kind": kind, "assistance_type": assistance, "message": "Inspect the operation.", "worked_sequences": []}

    def _published(self, **changes):
        values = dict(status="published", failure_code=None, published_at=self.now,
                      published_assistance="hint", published_response=self._response())
        values.update(changes)
        return values

    def test_ordered_migrations_create_expected_tables(self):
        tables = self.connection.execute(
            "select tablename from pg_tables where schemaname=%s order by tablename", (self.schema,),
        ).fetchall()
        self.assertEqual([row[0] for row in tables], TABLES)
        columns = self.connection.execute(
            "select count(*) from information_schema.columns where table_schema=%s and table_name='tutoring_exchanges'",
            (self.schema,),
        ).fetchone()[0]
        self.assertEqual(columns, 26)
        target = self.connection.execute(
            "select pg_get_constraintdef(oid) from pg_constraint "
            "where conrelid='practice_checks'::regclass and conname='practice_checks_attempt_step_id_key'",
        ).fetchone()[0]
        self.assertEqual(target, "UNIQUE (attempt_id, step_id, id)")

    def test_original_selection_and_exact_step_check_selection_are_valid(self):
        self._insert(selected_step_id=None, check_id=None)
        self._insert()
        for changes in [dict(selected_step_id=None), dict(check_id=None)]:
            with self.subTest(changes=changes):
                self._reject(psycopg.errors.CheckViolation, lambda: self._insert(**changes),
                             "tutoring_exchanges_selection_pair")

    def test_missing_and_cross_attempt_references_are_rejected(self):
        for changes in [
            dict(attempt_id=9223372036854775807),
            dict(selected_step_id=9223372036854775807, check_id=9223372036854775807),
            dict(check_id=9223372036854775807),
            dict(selected_step_id=self.steps[2], check_id=self.checks[2]),
            dict(check_id=self.checks[2]),
            dict(check_id=self.checks[1]),
            dict(parent_exchange_id=1),
        ]:
            # For a missing parent use a valid earlier numeric ID, so a parent
            # order check cannot hide the actual FK guarantee.
            with self.subTest(changes=changes):
                if "parent_exchange_id" in changes:
                    changes = dict(changes, id=900000000)
                    changes["parent_exchange_id"] = 899999999
                self._reject(psycopg.errors.ForeignKeyViolation, lambda: self._insert(**changes))
        other_parent = self._insert(
            attempt_id=self.attempts[1], selected_step_id=self.steps[2], check_id=self.checks[2],
        )
        self._reject(psycopg.errors.ForeignKeyViolation,
                     lambda: self._insert(parent_exchange_id=other_parent), "tutoring_exchanges_parent_fk")

    def test_parent_order_prevents_self_reference_and_cycles(self):
        self._reject(psycopg.errors.CheckViolation,
                     lambda: self._insert(id=900000001, parent_exchange_id=900000001),
                     "tutoring_exchanges_parent_precedes_child")
        first = self._insert()
        self._insert(parent_exchange_id=first)
        second = self._insert(parent_exchange_id=first)
        self._reject(psycopg.errors.CheckViolation,
                     lambda: self.connection.execute(
                         "update tutoring_exchanges set parent_exchange_id=%s where id=%s", (second, first)),
                     "tutoring_exchanges_parent_precedes_child")

    def test_request_keys_are_unique_within_attempt_not_globally(self):
        key = uuid4()
        self._insert(client_request_key=key)
        self._reject(psycopg.errors.UniqueViolation, lambda: self._insert(client_request_key=key),
                     "tutoring_exchanges_attempt_client_key")
        self._insert(attempt_id=self.attempts[1], selected_step_id=self.steps[2],
                     check_id=self.checks[2], client_request_key=key)

    def test_partial_unique_index_allows_only_one_pending_per_attempt(self):
        self._insert(status="pending", finished_at=None, failure_code=None)
        self._reject(psycopg.errors.UniqueViolation,
                     lambda: self._insert(status="pending", finished_at=None, failure_code=None),
                     "tutoring_exchanges_one_pending_idx")
        self._insert(attempt_id=self.attempts[1], selected_step_id=self.steps[2], check_id=self.checks[2],
                     status="pending", finished_at=None, failure_code=None)
        self._insert()
        self._insert()

    def test_required_fields_and_numeric_bounds(self):
        for name in ["attempt_id", "client_request_key", "attempt_state_version", "context_manifest", "question",
                     "help_level", "presentation", "status", "model_id", "prompt_version", "policy_version",
                     "created_at", "expires_at"]:
            with self.subTest(required=name):
                self._reject(psycopg.errors.NotNullViolation, lambda: self._insert(**{name: None}))
        for changes in [dict(id=0), dict(id=-1), dict(attempt_id=0), dict(selected_step_id=0), dict(check_id=0),
                        dict(parent_exchange_id=0), dict(attempt_state_version=-1), dict(latency_ms=-1)]:
            with self.subTest(bounds=changes):
                self._reject(psycopg.errors.CheckViolation, lambda: self._insert(**changes))

    def test_text_configuration_and_permission_bounds(self):
        for changes in [dict(question=""), dict(question="   "), dict(question="x" * 2001),
                        dict(student_reasoning=""), dict(student_reasoning=" " * 3),
                        dict(student_reasoning="x" * 2001), dict(help_level="answer"),
                        dict(presentation="image"), dict(status="unknown"), dict(model_id=" "),
                        dict(policy_version=""), dict(prompt_version="A" * 64), dict(prompt_version="a" * 63),
                        dict(failure_code=" "), dict(help_level="worked_step", presentation="example"),
                        dict(help_level="full_solution", presentation="example")]:
            with self.subTest(changes=changes):
                self._reject(psycopg.errors.CheckViolation, lambda: self._insert(**changes))
        # PostgreSQL character bounds count Unicode code points, not UTF-8 bytes.
        self._insert(question="ạ" * 2000, student_reasoning="ạ" * 2000)
        self._insert(help_level="concept", presentation="example")
        self._insert(help_level="hint", presentation="example")

    def test_json_fields_reject_arrays_and_json_null(self):
        for field in ["context_manifest", "usage"]:
            for value in [[], Jsonb(None), Jsonb("text")]:
                with self.subTest(field=field, value=value):
                    self._reject(psycopg.errors.CheckViolation, lambda: self._insert(**{field: value}))
        for response in [[], Jsonb(None), Jsonb("text")]:
            with self.subTest(response=response):
                # Multiple checks reject these shapes; don't depend on their order.
                self._reject(psycopg.errors.CheckViolation,
                             lambda: self._insert(**self._published(published_response=response)))

    def test_valid_lifecycle_shapes_and_publication_timestamps(self):
        self._insert(status="pending", failure_code=None, finished_at=None)
        for status in ["failed", "rejected", "stale"]:
            self._insert(status=status)
        self._insert(**self._published())
        self._insert(**self._published(
            published_assistance="clarification", published_response=self._response("clarification", "clarification"),
        ))
        for changes in [dict(status="pending"), dict(status="published"), dict(finished_at=None),
                        dict(failure_code=None), dict(published_at=self.now),
                        dict(published_response=self._response()), dict(published_assistance="hint")]:
            with self.subTest(changes=changes):
                self._reject(psycopg.errors.CheckViolation, lambda: self._insert(**changes))
        for changes in [dict(expires_at=self.now), dict(finished_at=self.now - timedelta(seconds=1)),
                        self._published(published_at=self.now + timedelta(seconds=1)),
                        self._published(published_at=self.now + timedelta(seconds=120),
                                        finished_at=self.now + timedelta(seconds=120))]:
            with self.subTest(times=changes):
                self._reject(psycopg.errors.CheckViolation, lambda: self._insert(**changes))

    def test_published_json_missing_fields_cannot_pass_as_sql_null(self):
        for response in [{}, {"kind": "answer"}, {"assistance_type": "hint"},
                         {"kind": None, "assistance_type": "hint"},
                         {"kind": "answer", "assistance_type": None},
                         {"kind": "answer", "assistance_type": "full_solution"},
                         {"kind": "clarification", "assistance_type": "hint"}]:
            with self.subTest(response=response):
                self._reject(psycopg.errors.CheckViolation,
                             lambda: self._insert(**self._published(published_response=response)),
                             "tutoring_exchanges_published_type_matches")

    def test_all_tutoring_foreign_keys_have_covering_indexes_and_cascade_delete(self):
        references = self.connection.execute(
            "select conkey, confdeltype from pg_constraint "
            "where conrelid='tutoring_exchanges'::regclass and contype='f'",
        ).fetchall()
        self.assertEqual(len(references), 4)
        indexes = self.connection.execute(
            "select indkey::smallint[], indnkeyatts from pg_index "
            "where indrelid='tutoring_exchanges'::regclass and indisvalid and indpred is null",
        ).fetchall()
        for keys, delete_action in references:
            # Migration 004: account deletion cascades through the ownership chain.
            self.assertEqual(delete_action, "c")
            # INCLUDE columns carry data but are not searchable index keys.
            self.assertTrue(any(index[:key_count][:len(keys)] == keys
                                for index, key_count in indexes), keys)
        parent = self._insert()
        child = self._insert(parent_exchange_id=parent)
        other = self._insert(attempt_id=self.attempts[1], selected_step_id=self.steps[2],
                             check_id=self.checks[2])
        self.connection.execute("delete from tutoring_exchanges where id=%s", (parent,))
        self.assertIsNone(self.connection.execute(
            "select 1 from tutoring_exchanges where id=%s", (child,)).fetchone())
        self._insert()
        self.connection.execute("delete from practice_attempts where id=%s", (self.attempts[0],))
        self.assertEqual(self.connection.execute(
            "select array_agg(id) from tutoring_exchanges").fetchone()[0], [other])

    def test_failed_transaction_rolls_back_all_exchange_writes(self):
        with self.assertRaises(psycopg.errors.CheckViolation):
            with self.connection.transaction():
                self._insert()
                self._insert(status="invalid-status")
        self.assertEqual(self.connection.execute("select count(*) from tutoring_exchanges").fetchone()[0], 0)

    def test_migration_002_failure_rolls_back_its_initial_alter_table(self):
        # Force failure after 002's ALTER succeeds, using the actual unchanged
        # migration file. Its BEGIN/COMMIT must roll back the added unique key.
        schema = "task006_" + uuid4().hex
        self.addCleanup(self._drop_schema, schema)
        with self._connect() as connection:
            connection.execute(sql.SQL("create schema {}").format(sql.Identifier(schema)))
            connection.execute(sql.SQL("set search_path to {}").format(sql.Identifier(schema)))
            connection.execute(MIGRATIONS[0].read_text(encoding="utf-8"))
            connection.execute("create table tutoring_exchanges (id integer)")
            with self.assertRaises(psycopg.errors.DuplicateTable):
                connection.execute((ROOT / "server/migrations/002_create_tutoring_exchanges.sql").read_text(encoding="utf-8"))
            connection.execute("rollback")
            self.assertEqual(connection.execute(
                "select count(*) from pg_constraint where conrelid='practice_checks'::regclass "
                "and conname='practice_checks_attempt_step_id_key'",
            ).fetchone()[0], 0)
            self.assertEqual(connection.execute(
                "select column_name from information_schema.columns where table_schema=%s "
                "and table_name='tutoring_exchanges'", (schema,),
            ).fetchall(), [("id",)])


if __name__ == "__main__":
    unittest.main()
