from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
import shutil
import subprocess
from threading import Barrier, Event
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import psycopg

from server.src.app import create_app
from server.src.modules.mathematics import StackCheck
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.practice import (
    PracticeConflict,
    PracticeNotFound,
    PracticeRepository,
    PracticeService,
    PracticeValidationError,
)


ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = sorted((ROOT / "server" / "migrations").glob("*.sql"))


def _local_env(name: str) -> str | None:
    path = ROOT / ".env"
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if separator and key == name:
            return value
    return None


class TestSessionResolver:
    __test__ = False

    def __init__(self):
        self.sessions: dict[str, tuple[int, str]] = {}
        self.denied_tokens: set[str] = set()
        self.seen: list[SessionEvidence] = []

    def add(self, token: str, account_id: int, csrf_token: str) -> None:
        self.sessions[token] = (account_id, csrf_token)

    def resolve(self, evidence: SessionEvidence) -> VerifiedAccount | None:
        self.seen.append(evidence)
        if evidence.session_token in self.denied_tokens:
            return None
        session = self.sessions.get(evidence.session_token)
        if session is None:
            return None
        account_id, csrf_token = session
        if evidence.method != "GET" and evidence.csrf_token != csrf_token:
            return None
        return VerifiedAccount(account_id)


class PracticeServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.docker = os.environ.get("DOCKER_BIN") or shutil.which("docker")
        if not cls.docker:
            raise RuntimeError("Docker is required for practice service integration tests")
        cls.database_url = os.environ.get("TEST_DATABASE_URL") or _local_env(
            "TEST_DATABASE_URL"
        )
        if not cls.database_url:
            raise RuntimeError("TEST_DATABASE_URL is required")

        database = cls._psql("select current_database();").stdout.strip()
        if database != "mathcdt_test":
            raise RuntimeError(f"refusing to reset unexpected database: {database!r}")
        cls._psql("drop schema public cascade; create schema public;")
        for migration in MIGRATIONS:
            cls._psql(migration.read_text(encoding="utf-8"))

        with psycopg.connect(cls.database_url, connect_timeout=5) as connection:
            database = connection.execute("select current_database()").fetchone()[0]
            if database != "mathcdt_test":
                raise RuntimeError(f"refusing to use unexpected database: {database!r}")

    @classmethod
    def _psql(cls, sql: str) -> subprocess.CompletedProcess[str]:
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
        if result.returncode:
            raise AssertionError(result.stderr or result.stdout)
        return result

    def setUp(self) -> None:
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute(
                "truncate practice_checks, practice_steps, practice_attempts, "
                "exercises, accounts restart identity cascade"
            )
            self.owner_id = connection.execute(
                "insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash') returning id"
            ).fetchone()[0]
            self.exercise_id = connection.execute(
                """
                insert into exercises (exercise_key, equation_text, reviewed_at)
                values ('linear-one', '2(x+3)=10', now())
                returning id
                """
            ).fetchone()[0]
        self.service = PracticeService(PracticeRepository(self.database_url))
        self.session_resolver = TestSessionResolver()
        self.session_resolver.add("owner-session", self.owner_id, "owner-csrf")
        self.client = TestClient(create_app(self.database_url, b"test-secret-key-" * 2, self.session_resolver), base_url="http://testserver/api/v1")
        self.addCleanup(self.client.close)
        self._stack_patch = patch(
            "server.src.modules.practice.service.check_stack_step",
            side_effect=lambda _prob, prior, cur: (
                StackCheck("unsupported", False)
                if "x^2" in cur.replace(" ", "") or "x*x" in cur.replace(" ", "")
                else StackCheck("invalid", False)
                if cur.replace(" ", "") in ("2x+3=10", "x=3", "2x=16", "x=8", "x=5")
                or (prior and prior[-1].replace(" ", "") in ("2x+3=10", "x=3", "2x=16"))
                else StackCheck("valid", terminal=cur.replace(" ", "") in ("x=2", "x=4"))
            ),
        )
        self._stack_patch.start()
        self.addCleanup(self._stack_patch.stop)

    def test_create_is_idempotent_and_a_fresh_service_can_resume(self):
        key = "10000000-0000-4000-8000-000000000001"

        created = self.service.create_attempt(self.owner_id, self.exercise_id, key)
        repeated = self.service.create_attempt(self.owner_id, self.exercise_id, key)
        resumed = PracticeService(PracticeRepository(self.database_url)).resume_attempt(
            self.owner_id, created.id
        )

        self.assertEqual(created.id, repeated.id)
        self.assertEqual(created, resumed)
        self.assertEqual(created.state_version, 0)
        self.assertFalse(created.completed)

        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            other_exercise_id = connection.execute(
                """
                insert into exercises (exercise_key, equation_text, reviewed_at)
                values ('linear-two', 'x=3', now())
                returning id
                """
            ).fetchone()[0]
        with self.assertRaises(PracticeConflict):
            self.service.create_attempt(self.owner_id, other_exercise_id, key)

    def test_only_reviewed_available_exercises_can_start_attempts(self):
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            unreviewed_id = connection.execute(
                """
                insert into exercises (exercise_key, equation_text)
                values ('unreviewed', 'x=4')
                returning id
                """
            ).fetchone()[0]
            retired_id = connection.execute(
                """
                insert into exercises (
                    exercise_key, equation_text, reviewed_at, retired_at
                ) values ('retired', 'x=5', now(), now())
                returning id
                """
            ).fetchone()[0]

        for exercise_id in (unreviewed_id, retired_id, 999999):
            with self.subTest(exercise_id=exercise_id):
                with self.assertRaises(PracticeNotFound):
                    self.service.create_attempt(
                        self.owner_id,
                        exercise_id,
                        f"a0000000-0000-4000-8000-{exercise_id:012d}",
                    )

    def test_idempotent_create_reads_one_consistent_attempt_state(self):
        attempt = self._create_attempt()
        read_paused = Event()
        release_read = Event()
        mutation_started = Event()
        separator = "&" if "?" in self.database_url else "?"
        writer_url = f"{self.database_url}{separator}application_name=task011_writer"

        class PausingReadRepository(PracticeRepository):
            @contextmanager
            def transaction(self):
                with super().transaction() as transaction:
                    load_steps = transaction.load_steps

                    def pausing_load_steps(attempt_id):
                        read_paused.set()
                        if not release_read.wait(timeout=5):
                            raise TimeoutError("test did not release attempt read")
                        return load_steps(attempt_id)

                    transaction.load_steps = pausing_load_steps
                    yield transaction

        class SignalingMutationRepository(PracticeRepository):
            @contextmanager
            def transaction(self):
                with super().transaction() as transaction:
                    get_attempt = transaction.get_attempt

                    def signaling_get_attempt(owner_id, attempt_id, *, for_update=False):
                        if for_update:
                            mutation_started.set()
                        return get_attempt(owner_id, attempt_id, for_update=for_update)

                    transaction.get_attempt = signaling_get_attempt
                    yield transaction

        with ThreadPoolExecutor(max_workers=2) as executor:
            read_future = executor.submit(
                PracticeService(PausingReadRepository(self.database_url)).create_attempt,
                self.owner_id,
                self.exercise_id,
                "00000000-0000-4000-8000-000000000001",
            )
            self.assertTrue(read_paused.wait(timeout=5))
            mutation_future = executor.submit(
                PracticeService(SignalingMutationRepository(writer_url)).submit_step,
                self.owner_id,
                attempt.id,
                1,
                "x=2",
                "10000000-0000-4000-8000-000000000002",
                0,
            )
            self.assertTrue(mutation_started.wait(timeout=5))
            try:
                deadline = time.monotonic() + 5
                writer_is_blocked = False
                with psycopg.connect(
                    self.database_url, connect_timeout=5
                ) as observer:
                    while time.monotonic() < deadline:
                        wait = observer.execute(
                            """
                            select wait_event_type
                            from pg_stat_activity
                            where application_name = 'task011_writer'
                            """
                        ).fetchone()
                        if wait and wait[0] == "Lock":
                            writer_is_blocked = True
                            break
                        if mutation_future.done():
                            break
                        time.sleep(0.02)
                self.assertTrue(writer_is_blocked)
            finally:
                release_read.set()
            read_state = read_future.result(timeout=10)
            mutated_state = mutation_future.result(timeout=10)

        self.assertEqual(read_state.state_version, 0)
        self.assertEqual(read_state.steps, ())
        self.assertEqual(read_state.checks, ())
        self.assertEqual(mutated_state.state_version, 1)

    def test_enter_and_earlier_correction_recheck_the_current_path(self):
        attempt = self._create_attempt()
        state = self.service.submit_step(
            self.owner_id,
            attempt.id,
            1,
            "2x + 3 = 10",
            "20000000-0000-4000-8000-000000000001",
            0,
        )
        self.assertFalse(state.completed)
        self.assertEqual(state.current_path.checks[0].outcome, "invalid")

        state = self.service.submit_step(
            self.owner_id,
            attempt.id,
            1,
            "2x + 6 = 10",
            "20000000-0000-4000-8000-000000000002",
            state.state_version,
        )
        state = self.service.submit_step(
            self.owner_id,
            attempt.id,
            2,
            "2x = 4",
            "20000000-0000-4000-8000-000000000003",
            state.state_version,
        )
        state = self.service.submit_step(
            self.owner_id,
            attempt.id,
            3,
            "x = 2",
            "20000000-0000-4000-8000-000000000004",
            state.state_version,
        )
        self.assertTrue(state.completed)

        revised = self.service.submit_step(
            self.owner_id,
            attempt.id,
            1,
            "2x + 3 = 10",
            "20000000-0000-4000-8000-000000000005",
            state.state_version,
        )

        self.assertFalse(revised.completed)
        self.assertEqual(revised.state_version, 5)
        self.assertEqual(len(revised.steps), 5)
        self.assertEqual(len(revised.checks), 7)
        self.assertEqual([step.id for step in revised.current_path.steps], [5, 3, 4])
        self.assertEqual(
            [check.outcome for check in revised.current_path.checks],
            ["invalid", "invalid", "valid"],
        )
        self.assertEqual(
            revised,
            PracticeService(PracticeRepository(self.database_url)).resume_attempt(
                self.owner_id, attempt.id
            ),
        )

    def test_submission_retry_is_safe_and_stale_new_work_is_rejected(self):
        attempt = self._create_attempt()
        key = "30000000-0000-4000-8000-000000000001"
        saved = self.service.submit_step(
            self.owner_id, attempt.id, 1, "x = 2", key, 0
        )
        replayed = self.service.submit_step(
            self.owner_id, attempt.id, 1, "x = 2", key, 0
        )

        self.assertEqual(replayed.state_version, 1)
        self.assertEqual(len(replayed.steps), 1)
        with self.assertRaises(PracticeConflict):
            self.service.submit_step(
                self.owner_id, attempt.id, 1, "2x = 4", key, 1
            )
        with self.assertRaises(PracticeConflict):
            self.service.submit_step(
                self.owner_id,
                attempt.id,
                2,
                "2 = x",
                "30000000-0000-4000-8000-000000000002",
                0,
            )
        self.assertEqual(saved, self.service.resume_attempt(self.owner_id, attempt.id))

    def test_old_submission_retry_returns_latest_state_without_duplicate(self):
        attempt = self._create_attempt()
        first_key = "31000000-0000-4000-8000-000000000001"
        first = self.service.submit_step(
            self.owner_id, attempt.id, 1, "2x = 4", first_key, 0
        )
        latest = self.service.submit_step(
            self.owner_id,
            attempt.id,
            2,
            "x = 2",
            "31000000-0000-4000-8000-000000000002",
            first.state_version,
        )

        replayed = self.service.submit_step(
            self.owner_id, attempt.id, 1, "2x = 4", first_key, 0
        )

        self.assertEqual(replayed, latest)
        self.assertEqual(replayed.state_version, 2)
        self.assertEqual(len(replayed.steps), 2)
        self.assertEqual(len(replayed.checks), 2)

    def test_failed_current_check_can_be_retried_without_another_step(self):
        attempt = self._create_attempt()
        failure = StackCheck("check_failed", terminal=False)
        with patch(
            "server.src.modules.practice.service.check_stack_step", return_value=failure
        ):
            failed = self.service.submit_step(
                self.owner_id,
                attempt.id,
                1,
                "x=2",
                "40000000-0000-4000-8000-000000000001",
                0,
            )

        with self.assertRaises(PracticeConflict):
            self.service.retry_check(
                self.owner_id,
                attempt.id,
                failed.current_path.checks[0].step_id,
                0,
            )
        retried = self.service.retry_check(
            self.owner_id,
            attempt.id,
            failed.current_path.checks[0].step_id,
            failed.state_version,
        )

        self.assertTrue(retried.completed)
        self.assertEqual(retried.state_version, 2)
        self.assertEqual(len(retried.steps), 1)
        self.assertEqual(len(retried.checks), 2)
        with self.assertRaises(PracticeConflict):
            self.service.retry_check(
                self.owner_id,
                attempt.id,
                failed.current_path.checks[0].step_id,
                retried.state_version,
            )

    def test_noncontiguous_new_position_is_rejected(self):
        attempt = self._create_attempt()
        with self.assertRaises(PracticeValidationError):
            self.service.submit_step(
                self.owner_id,
                attempt.id,
                2,
                "x=2",
                "50000000-0000-4000-8000-000000000001",
                0,
            )

    def test_storage_rejection_rolls_back_the_entire_enter(self):
        attempt = self._create_attempt()

        with patch(
            "server.src.modules.practice.service._run_check",
            return_value=("database_reject", "Rejected by storage.", False),
        ):
            with self.assertRaises(psycopg.errors.CheckViolation):
                self.service.submit_step(
                    self.owner_id,
                    attempt.id,
                    1,
                    "x=2",
                    "60000000-0000-4000-8000-000000000001",
                    0,
                )

        resumed = self.service.resume_attempt(self.owner_id, attempt.id)
        self.assertEqual(resumed.state_version, 0)
        self.assertFalse(resumed.completed)
        self.assertEqual(resumed.steps, ())
        self.assertEqual(resumed.checks, ())

    def test_concurrent_edits_allow_only_one_state_version_winner(self):
        attempt = self._create_attempt()
        barrier = Barrier(2)

        def submit(equation, key):
            barrier.wait(timeout=5)
            return self.service.submit_step(
                self.owner_id, attempt.id, 1, equation, key, 0
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    submit,
                    "2x + 6 = 10",
                    "70000000-0000-4000-8000-000000000001",
                ),
                executor.submit(
                    submit,
                    "x = 2",
                    "70000000-0000-4000-8000-000000000002",
                ),
            ]
            results = []
            conflicts = []
            for future in futures:
                try:
                    results.append(future.result(timeout=10))
                except PracticeConflict as error:
                    conflicts.append(error)

        self.assertEqual(len(results), 1)
        self.assertEqual(len(conflicts), 1)
        resumed = self.service.resume_attempt(self.owner_id, attempt.id)
        self.assertEqual(resumed.state_version, 1)
        self.assertEqual(len(resumed.steps), 1)
        self.assertEqual(len(resumed.checks), 1)

    def test_concurrent_duplicate_enter_creates_one_revision(self):
        attempt = self._create_attempt()
        barrier = Barrier(2)
        key = "80000000-0000-4000-8000-000000000001"

        def submit():
            barrier.wait(timeout=5)
            return self.service.submit_step(
                self.owner_id, attempt.id, 1, "x=2", key, 0
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(submit)
            second = executor.submit(submit)
            states = [first.result(timeout=10), second.result(timeout=10)]

        self.assertEqual([state.state_version for state in states], [1, 1])
        resumed = self.service.resume_attempt(self.owner_id, attempt.id)
        self.assertEqual(len(resumed.steps), 1)
        self.assertEqual(len(resumed.checks), 1)

    def test_attempt_operations_are_isolated_by_owner(self):
        attempt = self._create_attempt()
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            other_owner_id = connection.execute(
                "insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash') returning id"
            ).fetchone()[0]

        with self.assertRaises(PracticeNotFound):
            self.service.resume_attempt(other_owner_id, attempt.id)
        with self.assertRaises(PracticeNotFound):
            self.service.submit_step(
                other_owner_id,
                attempt.id,
                1,
                "x=2",
                "90000000-0000-4000-8000-000000000001",
                0,
            )
        with self.assertRaises(PracticeNotFound):
            self.service.retry_check(other_owner_id, attempt.id, 1, 0)

        other_attempt = self.service.create_attempt(
            other_owner_id,
            self.exercise_id,
            "00000000-0000-4000-8000-000000000001",
        )
        self.assertNotEqual(attempt.id, other_attempt.id)
        self.assertEqual(
            self.service.resume_attempt(self.owner_id, attempt.id).steps, ()
        )

    def test_api_exposes_versioned_routes(self):
        paths = self.client.app.openapi()["paths"]
        practice_paths = {
            path for path, operations in paths.items()
            if any("practice" in operation.get("tags", []) for operation in operations.values())
        }
        self.assertEqual(
            practice_paths,
            {
                "/api/v1/assignments",
                "/api/v1/assignments/batch",
                "/api/v1/assignments/{assignment_id}",
                "/api/v1/attempts",
                "/api/v1/attempts/{attempt_id}/restore",
                "/api/v1/attempts/{attempt_id}/steps",
                "/api/v1/attempts/{attempt_id}/steps/{step_id}/retry-check",
                "/api/v1/attempts/{attempt_id}/steps/remove-last",
                "/api/v1/attempts/{attempt_id}",
                "/api/v1/exercises",
                "/api/v1/exercises/ai-classify",
                "/api/v1/exercises/ai-generate",
                "/api/v1/exercises/ai-generate-batch",
                "/api/v1/exercises/ai-plan-batch",
                "/api/v1/exercises/ai-refine-batch",
                "/api/v1/exercises/preview",
                "/api/v1/exercises/{exercise_id}",
                "/api/v1/skills",
            },
        )
        self.assertEqual(set(paths["/api/v1/assignments/batch"]), {"post"})
        self.assertEqual(set(paths["/api/v1/attempts"]), {"get", "post"})
        self.assertEqual(set(paths["/api/v1/exercises"]), {"get", "post"})
        self.assertEqual(set(paths["/api/v1/exercises/{exercise_id}"]), {"patch", "delete"})
        self.assertEqual(set(paths["/api/v1/attempts/{attempt_id}"]), {"get", "delete"})
        self.assertEqual(self.client.get("/practice/attempts/1").status_code, 404)
        self.assertEqual(
            self.client.post(
                "/attempts/1/checks/1/retry",
                headers=self._api_headers(),
                json={"expected_state_version": "0"},
            ).status_code,
            404,
        )

    def test_api_requires_verified_session_and_csrf(self):
        missing = self.client.get("/attempts/1")
        invalid = self.client.get(
            "/attempts/1",
            headers={"Cookie": "mathcdt_session=invalid"},
        )
        self.session_resolver.denied_tokens.add("expired-session")
        expired = self.client.get(
            "/attempts/1",
            headers={"Cookie": "mathcdt_session=expired-session"},
        )
        missing_csrf = self.client.post(
            "/attempts",
            headers={"Cookie": "mathcdt_session=owner-session"},
            json={
                "exercise_id": str(self.exercise_id),
                "client_attempt_key": "a1000000-0000-4000-8000-000000000001",
            },
        )
        authorized = self.client.get(
            "/attempts/999999", headers=self._api_headers(write=False)
        )

        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 403)
        self.assertEqual(expired.status_code, 403)
        self.assertEqual(missing_csrf.status_code, 403)
        self.assertEqual(authorized.status_code, 404)
        self.assertIn(
            SessionEvidence("owner-session", None, "POST"),
            self.session_resolver.seen,
        )
        for response in (missing, invalid, expired, missing_csrf, authorized):
            self.assertEqual(response.headers["cache-control"], "no-store")

    def test_api_select_enter_and_resume(self):
        selected = self.client.post(
            "/attempts",
            headers=self._api_headers(),
            json={
                "exercise_id": str(self.exercise_id),
                "client_attempt_key": "a2000000-0000-4000-8000-000000000001",
            },
        )
        self.assertEqual(selected.status_code, 201, selected.text)
        attempt = selected.json()
        self.assertEqual(attempt["state_version"], "0")
        self.assertEqual(attempt["steps"], [])

        entered = self.client.post(
            f"/attempts/{attempt['id']}/steps",
            headers=self._api_headers(),
            json={
                "position": 1,
                "equation_text": "x=2",
                "client_submission_key": "a2000000-0000-4000-8000-000000000002",
                "expected_state_version": "0",
            },
        )
        self.assertEqual(entered.status_code, 201, entered.text)
        saved = entered.json()
        self.assertEqual(saved["state_version"], "1")
        self.assertTrue(saved["completed"])
        self.assertEqual(saved["checks"][0]["outcome"], "valid")
        self.assertIsInstance(saved["steps"][0]["id"], str)

        resumed = self.client.get(
            f"/attempts/{attempt['id']}",
            headers=self._api_headers(write=False),
        )
        self.assertEqual(resumed.status_code, 200, resumed.text)
        self.assertEqual(resumed.json(), saved)

    def test_api_retries_and_version_conflicts(self):
        attempt_id = self._api_create_attempt("a3000000-0000-4000-8000-000000000001")
        key = "a3000000-0000-4000-8000-000000000002"
        body = {
            "position": 1,
            "equation_text": "x=2",
            "client_submission_key": key,
            "expected_state_version": "0",
        }
        url = f"/attempts/{attempt_id}/steps"

        saved = self.client.post(url, headers=self._api_headers(), json=body)
        replayed = self.client.post(url, headers=self._api_headers(), json=body)
        changed_key = self.client.post(
            url,
            headers=self._api_headers(),
            json={**body, "equation_text": "2x=4", "expected_state_version": "1"},
        )
        stale = self.client.post(
            url,
            headers=self._api_headers(),
            json={
                **body,
                "position": 2,
                "client_submission_key": "a3000000-0000-4000-8000-000000000003",
            },
        )

        self.assertEqual(saved.status_code, 201, saved.text)
        self.assertEqual(replayed.status_code, 201, replayed.text)
        self.assertEqual(replayed.json(), saved.json())
        self.assertEqual(changed_key.status_code, 409)
        self.assertEqual(stale.status_code, 409)

    def test_api_hides_attempts_from_other_accounts(self):
        attempt_id = self._api_create_attempt("a5000000-0000-4000-8000-000000000001")
        entered = self.client.post(
            f"/attempts/{attempt_id}/steps",
            headers=self._api_headers(),
            json={
                "position": 1,
                "equation_text": "x=2",
                "client_submission_key": "a5000000-0000-4000-8000-000000000002",
                "expected_state_version": "0",
            },
        )
        self.assertEqual(entered.status_code, 201, entered.text)
        step_id = entered.json()["steps"][0]["id"]
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            other_owner_id = connection.execute(
                "insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash') returning id"
            ).fetchone()[0]
        self.session_resolver.add("other-session", other_owner_id, "other-csrf")
        other_headers = {
            "Cookie": "mathcdt_session=other-session",
            "X-CSRF-Token": "other-csrf",
        }

        read = self.client.get(
            f"/attempts/{attempt_id}",
            headers={"Cookie": "mathcdt_session=other-session"},
        )
        write = self.client.post(
            f"/attempts/{attempt_id}/steps",
            headers=other_headers,
            json={
                "position": 1,
                "equation_text": "x=2",
                "client_submission_key": "a5000000-0000-4000-8000-000000000003",
                "expected_state_version": "0",
            },
        )
        retry = self.client.post(
            f"/practice/attempts/{attempt_id}/checks",
            headers=other_headers,
            json={"step_id": step_id, "expected_state_version": "1"},
        )

        self.assertEqual(read.status_code, 404)
        self.assertEqual(write.status_code, 404)

    def test_api_rejects_client_supplied_owner_and_invalid_identifiers(self):
        supplied_owner = self.client.post(
            "/attempts",
            headers=self._api_headers(),
            json={
                "owner_id": "999999",
                "exercise_id": str(self.exercise_id),
                "client_attempt_key": "a6000000-0000-4000-8000-000000000001",
            },
        )
        invalid_path = self.client.get(
            "/attempts/0", headers=self._api_headers(write=False)
        )
        oversized_path = self.client.get(
            "/attempts/9223372036854775808",
            headers=self._api_headers(write=False),
        )
        overlong_path = self.client.get(
            "/attempts/" + "9" * 100,
            headers=self._api_headers(write=False),
        )
        oversized_version = self.client.post(
            "/attempts/1/steps",
            headers=self._api_headers(),
            json={
                "position": 1,
                "equation_text": "x=2",
                "client_submission_key": "a6000000-0000-4000-8000-000000000002",
                "expected_state_version": "9223372036854775808",
            },
        )
        overlong_equation = self.client.post(
            "/attempts/1/steps",
            headers=self._api_headers(),
            json={
                "position": 1,
                "equation_text": "x" * 1025,
                "client_submission_key": "a6000000-0000-4000-8000-000000000003",
                "expected_state_version": "0",
            },
        )

        self.assertEqual(supplied_owner.status_code, 422)
        self.assertEqual(invalid_path.status_code, 422)
        self.assertEqual(oversized_path.status_code, 422)
        self.assertEqual(overlong_path.status_code, 422)
        self.assertEqual(oversized_version.status_code, 422)
        self.assertEqual(overlong_equation.status_code, 422)

    def test_api_lists_only_available_exercises(self):
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute(
                """
                insert into exercises (
                    exercise_key, equation_text, reviewed_at, retired_at
                )
                values
                    ('unreviewed', 'x=4', null, null),
                    ('retired', 'x=5', now(), now())
                """
            )

        response = self.client.get(
            "/exercises",
            headers=self._api_headers(write=False),
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json(),
            [{
                "id": str(self.exercise_id),
                "exercise_key": "linear-one",
                "equation_text": "2(x+3)=10",
                "problem_kind": "equation",
                "assume_pos": False,
                "statement": None,
                "author_id": None,
                "visibility": "public",
                "difficulty_rank": None,
                "primary_skill_key": None,
                "primary_skill_name": None,
                "has_attempt": False,
                "completed": False,
            }],
        )

    def test_api_exercise_progress_belongs_to_current_account(self):
        attempt = self._create_attempt()
        self.service.submit_step(
            self.owner_id,
            attempt.id,
            1,
            "x=2",
            "b1000000-0000-4000-8000-000000000001",
            0,
        )

        response = self.client.get(
            "/exercises",
            headers=self._api_headers(write=False),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()[0]["has_attempt"])
        self.assertTrue(response.json()[0]["completed"])

        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            other_owner_id = connection.execute(
                "insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash') returning id"
            ).fetchone()[0]

        self.session_resolver.add("other-session", other_owner_id, "other-csrf")
        response = self.client.get(
            "/exercises",
            headers={"Cookie": "mathcdt_session=other-session"},
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(response.json()[0]["has_attempt"])
        self.assertFalse(response.json()[0]["completed"])

    def test_recommendation_get_then_attempt_skips_suggested_exercise(self):
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            ordered_id = connection.execute(
                """
                insert into exercises (exercise_key, equation_text, reviewed_at)
                values ('linear-two-step', '3x-5=7', now()) returning id
                """
            ).fetchone()[0]
            connection.execute(
                """
                insert into exercises (
                    exercise_key, equation_text, reviewed_at, retired_at
                ) values
                    ('linear-distribute', '2(x+1)=6', null, null),
                    ('linear-both-sides', '2x+1=x+4', now(), now())
                """
            )

        first = self.client.get(
            "/recommendations", headers=self._api_headers(write=False)
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.headers["cache-control"], "no-store")
        self.assertEqual(first.json()["exercise"]["id"], str(ordered_id))
        self.assertEqual(first.json()["reason_code"], "not_attempted")
        self.assertEqual(
            self.client.get("/attempts", headers=self._api_headers(write=False)).json(),
            [],
        )

        body = {
            "exercise_id": str(ordered_id),
            "client_attempt_key": "a7000000-0000-4000-8000-000000000001",
        }
        headers = self._api_headers()
        started = self.client.post("/attempts", headers=headers, json=body)
        repeated = self.client.post("/attempts", headers=headers, json=body)
        self.assertEqual(started.status_code, 201, started.text)
        self.assertEqual(repeated.status_code, 201, repeated.text)
        self.assertEqual(started.json()["id"], repeated.json()["id"])

        next_recommendation = self.client.get(
            "/recommendations", headers=self._api_headers(write=False)
        )
        self.assertEqual(next_recommendation.status_code, 200, next_recommendation.text)
        self.assertEqual(
            next_recommendation.json()["exercise"]["id"], str(self.exercise_id)
        )
        self.assertEqual(
            next_recommendation.json()["reason_code"], "fallback_not_attempted"
        )

        self._create_attempt()
        all_attempted = self.client.get(
            "/recommendations", headers=self._api_headers(write=False)
        )
        self.assertEqual(all_attempted.status_code, 200, all_attempted.text)
        self.assertIsNone(all_attempted.json()["exercise"])
        self.assertEqual(all_attempted.json()["reason_code"], "all_attempted")

        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute("update exercises set retired_at = now()")
        empty_bank = self.client.get(
            "/recommendations", headers=self._api_headers(write=False)
        )
        self.assertEqual(empty_bank.status_code, 200, empty_bank.text)
        self.assertIsNone(empty_bank.json()["exercise"])
        self.assertEqual(empty_bank.json()["reason_code"], "empty_bank")

    def test_recommendations_use_only_the_verified_accounts_attempts(self):
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            ordered_id = connection.execute(
                """
                insert into exercises (exercise_key, equation_text, reviewed_at)
                values ('linear-two-step', '3x-5=7', now()) returning id
                """
            ).fetchone()[0]
            other_owner_id = connection.execute(
                "insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash') returning id"
            ).fetchone()[0]
        self.session_resolver.add("other-session", other_owner_id, "other-csrf")

        self.service.create_attempt(
            self.owner_id,
            ordered_id,
            "a8000000-0000-4000-8000-000000000001",
        )
        owner_result = self.client.get(
            "/recommendations?owner_id=" + str(other_owner_id),
            headers=self._api_headers(write=False),
        )
        other_result = self.client.get(
            "/recommendations",
            headers={"Cookie": "mathcdt_session=other-session"},
        )

        self.assertEqual(owner_result.status_code, 200, owner_result.text)
        self.assertEqual(owner_result.json()["exercise"]["id"], str(self.exercise_id))
        self.assertEqual(other_result.status_code, 200, other_result.text)
        self.assertEqual(other_result.json()["exercise"]["id"], str(ordered_id))

    def test_api_lists_only_current_account_attempts(self):
        attempt = self._create_attempt()

        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            other_owner_id = connection.execute(
                "insert into accounts (email, password_hash) values (gen_random_uuid()::text || '@example.test', 'test-hash') returning id"
            ).fetchone()[0]

        self.service.create_attempt(
            other_owner_id,
            self.exercise_id,
            "b2000000-0000-4000-8000-000000000001",
        )

        response = self.client.get(
            "/attempts",
            headers=self._api_headers(write=False),
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json(),
            [{
                "id": str(attempt.id),
                "exercise_id": str(self.exercise_id),
                "original_equation": "2(x+3)=10",
                "problem_kind": "equation",
                "assume_pos": False,
                "statement": None,
                "state_version": "0",
                "completed": False,
            }],
        )

    def test_api_new_lists_return_empty_when_no_data(self):
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute("delete from exercises")

        for url in ("/exercises", "/attempts"):
            with self.subTest(url=url):
                response = self.client.get(
                    url,
                    headers=self._api_headers(write=False),
                )
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json(), [])

    def test_api_new_lists_require_verified_session(self):
        for url in ("/exercises", "/attempts"):
            with self.subTest(url=url):
                missing = self.client.get(url)
                self.assertEqual(missing.status_code, 401, missing.text)

                invalid = self.client.get(
                    url,
                    headers={"Cookie": "mathcdt_session=invalid-session"},
                )
                self.assertEqual(invalid.status_code, 403, invalid.text)

    def test_remove_last_step_tombstone_lifecycle_and_replay(self):
        attempt = self._create_attempt()
        s1 = self.service.submit_step(
            self.owner_id,
            attempt.id,
            1,
            "2x+6=10",
            "10000000-0000-4000-8000-000000000002",
            0,
        )
        s2 = self.service.submit_step(
            self.owner_id,
            attempt.id,
            2,
            "2x=4",
            "10000000-0000-4000-8000-000000000003",
            s1.state_version,
        )
        self.assertEqual(len(s2.current_path.steps), 2)

        remove_key = "10000000-0000-4000-8000-000000000004"
        with self.assertRaises(PracticeConflict):
            self.service.remove_last_step(
                self.owner_id,
                attempt.id,
                remove_key,
                expected_state_version=s1.state_version,
            )

        removed = self.service.remove_last_step(
            self.owner_id,
            attempt.id,
            remove_key,
            expected_state_version=s2.state_version,
        )
        self.assertEqual(len(removed.current_path.steps), 1)
        self.assertEqual(removed.current_path.steps[0].position, 1)

        tombstones = [s for s in removed.steps if s.removed]
        self.assertEqual(len(tombstones), 1)
        self.assertTrue(tombstones[0].removed)
        self.assertEqual(tombstones[0].position, 2)
        self.assertEqual(removed.state_version, s2.state_version + 1)

        step_count_before = len(removed.steps)
        replayed = self.service.remove_last_step(
            self.owner_id,
            attempt.id,
            remove_key,
            expected_state_version=removed.state_version,
        )
        self.assertEqual(replayed, removed)
        self.assertEqual(len(replayed.steps), step_count_before)

        resubmitted = self.service.submit_step(
            self.owner_id,
            attempt.id,
            2,
            "2x=4",
            "10000000-0000-4000-8000-000000000005",
            removed.state_version,
        )
        self.assertEqual(len(resubmitted.current_path.steps), 2)
        self.assertEqual(resubmitted.state_version, removed.state_version + 1)

    def test_remove_last_step_of_completed_attempt_clears_completion(self):
        attempt = self._create_attempt()
        s1 = self.service.submit_step(
            self.owner_id,
            attempt.id,
            1,
            "x=2",
            "20000000-0000-4000-8000-000000000002",
            0,
        )
        self.assertTrue(s1.completed)

        removed = self.service.remove_last_step(
            self.owner_id,
            attempt.id,
            "20000000-0000-4000-8000-000000000003",
            s1.state_version,
        )
        self.assertFalse(removed.completed)

    def test_remove_last_step_on_attempt_with_no_steps_raises_conflict(self):
        attempt = self._create_attempt()
        with self.assertRaises(PracticeConflict):
            self.service.remove_last_step(
                self.owner_id,
                attempt.id,
                "30000000-0000-4000-8000-000000000002",
                expected_state_version=0,
            )

    def test_hide_attempt_lifecycle(self):
        attempt = self._create_attempt()
        attempts_before = self.service.list_attempts(self.owner_id)
        self.assertIn(attempt.id, [a.id for a in attempts_before])

        exercises_before = self.service.list_exercises(self.owner_id)
        ex_before = next(e for e in exercises_before if e.id == self.exercise_id)
        self.assertTrue(ex_before.has_attempt)

        other_owner_id = self.owner_id + 9999
        with self.assertRaises(PracticeNotFound):
            self.service.hide_attempt(other_owner_id, attempt.id)

        self.service.hide_attempt(self.owner_id, attempt.id)

        attempts_after = self.service.list_attempts(self.owner_id)
        self.assertNotIn(attempt.id, [a.id for a in attempts_after])

        with self.assertRaises(PracticeNotFound):
            self.service.resume_attempt(self.owner_id, attempt.id)

        exercises_after = self.service.list_exercises(self.owner_id)
        ex_after = next(e for e in exercises_after if e.id == self.exercise_id)
        self.assertFalse(ex_after.has_attempt)

        with self.assertRaises(PracticeNotFound):
            self.service.hide_attempt(self.owner_id, attempt.id)

        with self.assertRaises(PracticeNotFound):
            self.service.restore_attempt(other_owner_id, attempt.id)

        restored = self.service.restore_attempt(self.owner_id, attempt.id)
        self.assertEqual(restored.id, attempt.id)
        self.assertIn(attempt.id, [a.id for a in self.service.list_attempts(self.owner_id)])

        exercises_restored = self.service.list_exercises(self.owner_id)
        ex_restored = next(e for e in exercises_restored if e.id == self.exercise_id)
        self.assertTrue(ex_restored.has_attempt)

        with self.assertRaises(PracticeNotFound):
            self.service.restore_attempt(self.owner_id, attempt.id)

    def test_api_delete_attempt_and_remove_last_step(self):
        attempt_id = self._api_create_attempt("a6000000-0000-4000-8000-000000000001")

        s1 = self.client.post(
            f"/attempts/{attempt_id}/steps",
            headers=self._api_headers(),
            json={
                "position": 1,
                "equation_text": "2x+6=10",
                "client_submission_key": "a6000000-0000-4000-8000-000000000002",
                "expected_state_version": "0",
            },
        )
        self.assertEqual(s1.status_code, 201)
        step1_id = s1.json()["steps"][0]["id"]

        s2 = self.client.post(
            f"/attempts/{attempt_id}/steps",
            headers=self._api_headers(),
            json={
                "position": 2,
                "equation_text": "x=2",
                "client_submission_key": "a6000000-0000-4000-8000-000000000003",
                "expected_state_version": s1.json()["state_version"],
            },
        )
        self.assertEqual(s2.status_code, 201)
        self.assertEqual(len(s2.json()["current_path"]["step_ids"]), 2)

        removed = self.client.post(
            f"/attempts/{attempt_id}/steps/remove-last",
            headers=self._api_headers(),
            json={
                "client_submission_key": "a6000000-0000-4000-8000-000000000004",
                "expected_state_version": s2.json()["state_version"],
            },
        )
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertEqual(removed.json()["current_path"]["step_ids"], [step1_id])

        no_csrf = self.client.delete(
            f"/attempts/{attempt_id}",
            headers={"Cookie": "mathcdt_session=owner-session"},
        )
        self.assertEqual(no_csrf.status_code, 403)

        deleted = self.client.delete(
            f"/attempts/{attempt_id}",
            headers=self._api_headers(),
        )
        self.assertEqual(deleted.status_code, 204)

        resumed = self.client.get(
            f"/attempts/{attempt_id}",
            headers=self._api_headers(write=False),
        )
        self.assertEqual(resumed.status_code, 404)

    def _api_headers(self, *, write: bool = True):
        headers = {"Cookie": "mathcdt_session=owner-session"}
        if write:
            headers["X-CSRF-Token"] = "owner-csrf"
        return headers

    def _api_create_attempt(self, key: str) -> str:
        response = self.client.post(
            "/attempts",
            headers=self._api_headers(),
            json={"exercise_id": str(self.exercise_id), "client_attempt_key": key},
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def _create_attempt(self):
        return self.service.create_attempt(
            self.owner_id,
            self.exercise_id,
            "00000000-0000-4000-8000-000000000001",
        )


if __name__ == "__main__":
    unittest.main()
