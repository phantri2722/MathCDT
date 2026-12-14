"""Shared fixtures confined to mathcdt_test; no test methods or public-schema reset."""

import os
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg.conninfo import conninfo_to_dict

from server.src.modules.mathematics import StackCheck
from server.src.modules.practice import PracticeRepository, PracticeService
from server.src.modules.tutoring.model import TutoringRequest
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


def ensure_test_schema(database_url):
    with psycopg.connect(database_url, connect_timeout=5, autocommit=True) as connection:
        if connection.execute("select current_database()").fetchone()[0] != "mathcdt_test":
            raise RuntimeError("Refusing to migrate any database except mathcdt_test")
        for table, filename in [
            ("practice_attempts", "001_create_practice_schema.sql"),
            ("tutoring_exchanges", "002_create_tutoring_exchanges.sql"),
        ]:
            if connection.execute("select to_regclass(%s)", (f"public.{table}",)).fetchone()[0] is None:
                connection.execute((ROOT / "server/migrations" / filename).read_text(encoding="utf-8"))
        for table, column, filename in [
            ("accounts", "email", "002_add_account_credentials.sql"),
            ("practice_attempts", "hidden_at", "003_add_attempt_hiding_and_step_removal.sql"),
            ("accounts", "role", "004_add_roles_and_authorship.sql"),
            ("practice_checks", "is_terminal", "005_add_check_is_terminal.sql"),
            ("exercises", "difficulty_rank", "006_add_adaptation_metadata.sql"),
            ("practice_checks", "recorded_state_version", "007_add_check_evidence_order.sql"),
            ("exercises", "problem_kind", "008_add_exercise_problem_kind.sql"),
        ]:
            if connection.execute(
                "select 1 from information_schema.columns "
                "where table_schema='public' and table_name=%s and column_name=%s",
                (table, column),
            ).fetchone() is None:
                connection.execute((ROOT / "server/migrations" / filename).read_text(encoding="utf-8"))
        if connection.execute(
            "select 1 from pg_constraint where conrelid = 'public.exercises'::regclass "
            "and conname = 'exercises_problem_kind_allowed' "
            "and position('derivative' in pg_get_constraintdef(oid)) = 0"
        ).fetchone():
            connection.execute((ROOT / "server/migrations/009_add_algebraic_problem_kinds.sql").read_text(encoding="utf-8"))
        if connection.execute(
            "select 1 from information_schema.columns where table_schema='public' "
            "and table_name='exercise_skills' and column_name='is_primary'"
        ).fetchone() is None:
            connection.execute((ROOT / "server/migrations/010_add_primary_exercise_skill.sql").read_text(encoding="utf-8"))


class TutoringDatabaseFixture:
    @classmethod
    def setUpClass(cls):
        cls.database_url = _test_database_url()
        ensure_test_schema(cls.database_url)

    def setUp(self):
        self.repository = TutoringRepository(self.database_url)
        self.practice = PracticeService(PracticeRepository(self.database_url))
        self.owners, self.attempts = [], []
        self.exercise_id = None
        self.addCleanup(self._cleanup)
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            self.owners = [connection.execute("insert into accounts (email,password_hash) values (gen_random_uuid()::text || '@example.test','test-hash') returning id").fetchone()[0]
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

        def _fake_check(problem, prior, cur, **_kwargs):
            c = cur.replace(" ", "")
            p = problem.replace(" ", "")
            if "x^2" in c or "x*x" in c:
                return StackCheck("unsupported", False)
            if p != "3x=12" and c in ("3x=12", "2x+3=10", "2x=16", "x=8", "x=3", "x=5"):
                return StackCheck("invalid", False)
            if prior and prior[-1].replace(" ", "") in ("2x+3=10", "2x=16"):
                return StackCheck("invalid", False)
            return StackCheck("valid", terminal=c in ("x=2", "x=4"))

        for target in (
            patch("server.src.modules.practice.service.check_stack_step", side_effect=_fake_check),
            patch("server.src.modules.tutoring.policy.check_stack_step", side_effect=_fake_check),
            patch("server.src.modules.tutoring.policy.validate_stack_equation"),
        ):
            target.start()
            self.addCleanup(target.stop)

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
