from pathlib import Path
import os
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = sorted((ROOT / "server" / "migrations").glob("*.sql"))
EXPECTED_TABLES = [
    "accounts",
    "error_observations",
    "error_patterns",
    "exercise_assignments",
    "exercise_embeddings",
    "exercise_skills",
    "exercises",
    "practice_attempts",
    "practice_checks",
    "practice_steps",
    "skills",
    "tutoring_exchanges",
]


class PracticeSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.docker = os.environ.get("DOCKER_BIN") or shutil.which("docker")
        if not cls.docker:
            raise RuntimeError("Docker is required for practice schema integration tests")

        database = cls._psql("select current_database();").stdout.strip()
        if database != "mathcdt_test":
            raise RuntimeError(f"refusing to reset unexpected database: {database!r}")

        cls._psql("drop schema public cascade; create schema public;")
        for migration in MIGRATIONS:
            cls._psql(migration.read_text(encoding="utf-8"))

    @classmethod
    def _psql(cls, sql: str, *, check: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [
                cls.docker,
                "compose",
                "exec",
                "-T",
                "postgres-test",
                "psql",
                "-X",
                "-U",
                "mathcdt_test",
                "-d",
                "mathcdt_test",
                "-v",
                "ON_ERROR_STOP=1",
                "-tA",
            ],
            cwd=ROOT,
            input=sql,
            text=True,
            capture_output=True,
            timeout=30,
        )
        if check and result.returncode:
            raise AssertionError(result.stderr or result.stdout)
        return result

    def assert_sql_fails(self, sql: str, constraint: str) -> None:
        result = self._psql(sql, check=False)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(constraint, result.stderr)

    def test_migrations_create_expected_tables(self) -> None:
        result = self._psql(
            "select tablename from pg_tables "
            "where schemaname = 'public' order by tablename;"
        )
        self.assertEqual(result.stdout.splitlines(), EXPECTED_TABLES)

    def test_foreign_keys_reject_missing_parents(self) -> None:
        cases = [
            (
                """
                begin;
                insert into exercises (exercise_key, equation_text)
                values ('fk-exercise', 'x=1');
                insert into practice_attempts (
                    owner_id, exercise_id, original_equation, client_attempt_key
                )
                select 999999, id, equation_text,
                       '10000000-0000-4000-8000-000000000001'::uuid
                from exercises where exercise_key = 'fk-exercise';
                """,
                "practice_attempts_owner_fk",
            ),
            (
                """
                begin;
                insert into practice_steps (
                    attempt_id, position, revision_number,
                    client_submission_key, equation_text
                ) values (
                    999999, 1, 1,
                    '10000000-0000-4000-8000-000000000002'::uuid, 'x=1'
                );
                """,
                "practice_steps_attempt_fk",
            ),
        ]
        for sql, constraint in cases:
            with self.subTest(constraint=constraint):
                self.assert_sql_fails(sql, constraint)

    def test_retry_and_revision_keys_are_unique(self) -> None:
        setup = """
            begin;
            insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash');
            insert into exercises (exercise_key, equation_text)
            values ('unique-exercise', 'x=1');
            insert into practice_attempts (
                owner_id, exercise_id, original_equation, client_attempt_key
            )
            select accounts.id, exercises.id, exercises.equation_text,
                   '20000000-0000-4000-8000-000000000001'::uuid
            from accounts cross join exercises;
        """
        cases = [
            (
                setup
                + """
                insert into practice_attempts (
                    owner_id, exercise_id, original_equation, client_attempt_key
                )
                select owner_id, exercise_id, original_equation, client_attempt_key
                from practice_attempts;
                """,
                "practice_attempts_owner_client_key",
            ),
            (
                setup
                + """
                insert into practice_steps (
                    attempt_id, position, revision_number,
                    client_submission_key, equation_text
                )
                select id, 1, 1,
                       '20000000-0000-4000-8000-000000000002'::uuid, 'x=1'
                from practice_attempts;
                insert into practice_steps (
                    attempt_id, position, revision_number,
                    client_submission_key, equation_text
                )
                select id, 1, 2,
                       '20000000-0000-4000-8000-000000000002'::uuid, '1=x'
                from practice_attempts;
                """,
                "practice_steps_attempt_client_submission_key",
            ),
            (
                setup
                + """
                insert into practice_steps (
                    attempt_id, position, revision_number,
                    client_submission_key, equation_text
                )
                select id, 1, 1,
                       '20000000-0000-4000-8000-000000000003'::uuid, 'x=1'
                from practice_attempts;
                insert into practice_steps (
                    attempt_id, position, revision_number,
                    client_submission_key, equation_text
                )
                select id, 1, 1,
                       '20000000-0000-4000-8000-000000000004'::uuid, '1=x'
                from practice_attempts;
                """,
                "practice_steps_attempt_position_revision_key",
            ),
        ]
        for sql, constraint in cases:
            with self.subTest(constraint=constraint):
                self.assert_sql_fails(sql, constraint)

    def test_checks_cannot_reference_steps_from_another_attempt(self) -> None:
        setup = """
            begin;
            insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash');
            insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash');
            insert into exercises (exercise_key, equation_text)
            values ('cross-attempt-exercise', 'x=1');
            insert into practice_attempts (
                owner_id, exercise_id, original_equation, client_attempt_key
            )
            select accounts.id, exercises.id, exercises.equation_text,
                   case when accounts.id = (select min(id) from accounts)
                       then '30000000-0000-4000-8000-000000000001'::uuid
                       else '30000000-0000-4000-8000-000000000002'::uuid
                   end
            from accounts cross join exercises;
            insert into practice_steps (
                attempt_id, position, revision_number,
                client_submission_key, equation_text
            )
            select id, 1, 1,
                   case when client_attempt_key =
                       '30000000-0000-4000-8000-000000000001'::uuid
                       then '30000000-0000-4000-8000-000000000003'::uuid
                       else '30000000-0000-4000-8000-000000000004'::uuid
                   end,
                   'x=1'
            from practice_attempts;
        """
        cases = [
            (
                setup
                + """
                insert into practice_checks (
                    attempt_id, step_id, outcome, feedback
                )
                select first_attempt.id, second_step.id, 'valid', 'Valid.'
                from practice_attempts first_attempt
                cross join practice_steps second_step
                where first_attempt.client_attempt_key =
                          '30000000-0000-4000-8000-000000000001'::uuid
                  and second_step.client_submission_key =
                          '30000000-0000-4000-8000-000000000004'::uuid;
                """,
                "practice_checks_step_fk",
            ),
            (
                setup
                + """
                insert into practice_checks (
                    attempt_id, step_id, predecessor_step_id, outcome, feedback
                )
                select first_step.attempt_id, first_step.id, second_step.id,
                       'valid', 'Valid.'
                from practice_steps first_step
                cross join practice_steps second_step
                where first_step.client_submission_key =
                          '30000000-0000-4000-8000-000000000003'::uuid
                  and second_step.client_submission_key =
                          '30000000-0000-4000-8000-000000000004'::uuid;
                """,
                "practice_checks_predecessor_fk",
            ),
        ]
        for sql, constraint in cases:
            with self.subTest(constraint=constraint):
                self.assert_sql_fails(sql, constraint)

    def test_failed_transaction_rolls_back_all_rows(self) -> None:
        marker = "rollback-exercise"
        result = self._psql(
            f"""
            begin;
            insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash');
            insert into exercises (exercise_key, equation_text)
            values ('{marker}', 'x=1');
            insert into practice_attempts (
                owner_id, exercise_id, original_equation, client_attempt_key
            )
            select accounts.id, exercises.id, exercises.equation_text,
                   '40000000-0000-4000-8000-000000000001'::uuid
            from accounts cross join exercises;
            insert into practice_steps (
                attempt_id, position, revision_number,
                client_submission_key, equation_text
            )
            select id, 1, 1,
                   '40000000-0000-4000-8000-000000000002'::uuid, 'x=1'
            from practice_attempts;
            insert into practice_checks (
                attempt_id, step_id, outcome, feedback
            )
            select attempt_id, id, 'not_allowed', 'Invalid outcome.'
            from practice_steps;
            commit;
            """,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("practice_checks_outcome_allowed", result.stderr)
        count = self._psql(
            f"select count(*) from exercises where exercise_key = '{marker}';"
        ).stdout.strip()
        self.assertEqual(count, "0")

    def test_assignment_constraints_and_reassignment_after_revoke(self) -> None:
        self.assert_sql_fails(
            """
            begin;
            insert into exercises (exercise_key, equation_text, visibility)
            values ('bad-vis', '2*x=4', 'private');
            """,
            "exercises_visibility_allowed",
        )
        self.assert_sql_fails(
            """
            begin;
            with ex as (
                insert into exercises (exercise_key, equation_text, visibility)
                values ('assign-blank-note', '2*x=4', 'assigned') returning id
            ), stu as (
                insert into accounts (email, password_hash, role)
                values ('stu-note@example.test', 'h', 'student') returning id
            )
            insert into exercise_assignments (exercise_id, student_id, note)
            select ex.id, stu.id, '   ' from ex cross join stu;
            """,
            "exercise_assignments_note_not_blank",
        )
        self.assert_sql_fails(
            """
            begin;
            with ex as (
                insert into exercises (exercise_key, equation_text, visibility)
                values ('assign-dup', '2*x=4', 'assigned') returning id
            ), stu as (
                insert into accounts (email, password_hash, role)
                values ('stu-dup@example.test', 'h', 'student') returning id
            ), first as (
                insert into exercise_assignments (exercise_id, student_id)
                select ex.id, stu.id from ex cross join stu
            )
            insert into exercise_assignments (exercise_id, student_id)
            select ex.id, stu.id from ex cross join stu;
            """,
            "exercise_assignments_active_unique_idx",
        )
        reassigned = self._psql(
            """
            begin;
            with ex as (
                insert into exercises (exercise_key, equation_text, visibility)
                values ('assign-revoke-ok', '2*x=4', 'assigned') returning id
            ), stu as (
                insert into accounts (email, password_hash, role)
                values ('stu-revoke@example.test', 'h', 'student') returning id
            ), revoked as (
                insert into exercise_assignments (exercise_id, student_id, revoked_at)
                select ex.id, stu.id, now() from ex cross join stu returning id
            )
            insert into exercise_assignments (exercise_id, student_id)
            select ex.id, stu.id from ex cross join stu, revoked;
            select count(*) from exercise_assignments ea
            join exercises e on e.id = ea.exercise_id
            where e.exercise_key = 'assign-revoke-ok';
            rollback;
            """
        ).stdout.strip()
        self.assertEqual(reassigned.splitlines()[-2], "2")


if __name__ == "__main__":
    unittest.main()
