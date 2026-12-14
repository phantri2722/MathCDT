"""Integration tests for stack_v1 exercise authoring, preview, step checking, and retry-check."""

import os
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import psycopg

from server.src.app import create_app
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.mathematics import StackCheck, StackSolve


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


class _SessionResolver:
    def __init__(self):
        self.sessions: dict[str, tuple[VerifiedAccount, str]] = {}

    def add(self, token: str, account_id: int, csrf_token: str, role: str) -> None:
        self.sessions[token] = (VerifiedAccount(account_id, role=role), csrf_token)

    def resolve(self, evidence: SessionEvidence) -> VerifiedAccount | None:
        entry = self.sessions.get(evidence.session_token)
        if entry is None:
            return None
        account, csrf_token = entry
        if evidence.method != "GET" and evidence.csrf_token != csrf_token:
            return None
        return account


class StackPracticeIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.docker = os.environ.get("DOCKER_BIN") or shutil.which("docker")
        if not cls.docker:
            raise RuntimeError("Docker is required for integration tests")
        cls.database_url = os.environ.get("TEST_DATABASE_URL") or _local_env("TEST_DATABASE_URL")
        if not cls.database_url:
            raise RuntimeError("TEST_DATABASE_URL is required")
        cls._psql("drop schema public cascade; create schema public;")
        for migration in MIGRATIONS:
            cls._psql(migration.read_text(encoding="utf-8"))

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
        with psycopg.connect(self.database_url, connect_timeout=5) as conn:
            conn.execute(
                "truncate practice_checks, practice_steps, practice_attempts, "
                "exercises, accounts restart identity cascade"
            )
            self.teacher_id = conn.execute(
                "insert into accounts (email, password_hash, role) values ('teacher@test.local', 'h', 'teacher') returning id"
            ).fetchone()[0]
            self.student_id = conn.execute(
                "insert into accounts (email, password_hash, role) values ('student@test.local', 'h', 'student') returning id"
            ).fetchone()[0]
        self.resolver = _SessionResolver()
        self.resolver.add("teacher-tok", self.teacher_id, "teacher-csrf", "teacher")
        self.resolver.add("student-tok", self.student_id, "student-csrf", "student")
        self.client = TestClient(create_app(self.database_url, b"test-secret-key-" * 2, self.resolver))
        self.addCleanup(self.client.close)

    def test_teacher_preview_create_and_student_stack_flow_with_retry(self):
        # 1. Teacher previews a stack_v1 equation.
        with patch(
            "server.src.modules.practice.service.solve_stack_equation",
            return_value=StackSolve("ok", None, "[x = -sqrt(2), x = sqrt(2)]"),
        ):
            preview = self.client.post(
                "/exercises/preview",
                cookies={"mathcdt_session": "teacher-tok"},
                headers={"X-CSRF-Token": "teacher-csrf"},
                json={"equation_text": "x^2 - 2 = 0"},
            )
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["status"], "ok")
        self.assertEqual(preview.json()["solution"], "[x = -sqrt(2), x = sqrt(2)]")

        # 2. Teacher creates the stack_v1 exercise.
        created = self.client.post(
            "/exercises",
            cookies={"mathcdt_session": "teacher-tok"},
            headers={"X-CSRF-Token": "teacher-csrf"},
            json={
                "exercise_key": "quad-irrational",
                "equation_text": "x^2 - 2 = 0",
            },
        )
        self.assertEqual(created.status_code, 201)
        exercise = created.json()

        # 3. Student starts an attempt.
        attempt_res = self.client.post(
            "/attempts",
            cookies={"mathcdt_session": "student-tok"},
            headers={"X-CSRF-Token": "student-csrf"},
            json={
                "exercise_id": exercise["id"],
                "client_attempt_key": "20000000-0000-4000-8000-000000000001",
            },
        )
        self.assertEqual(attempt_res.status_code, 201)
        attempt = attempt_res.json()

        # 4. Step 1: STACK outage -> check_failed (step is still saved).
        with patch(
            "server.src.modules.practice.service.check_stack_step",
            side_effect=__import__("server.src.modules.mathematics", fromlist=["StackTechnicalError"]).StackTechnicalError("down"),
        ):
            step1_res = self.client.post(
                f"/attempts/{attempt['id']}/steps",
                cookies={"mathcdt_session": "student-tok"},
                headers={"X-CSRF-Token": "student-csrf"},
                json={
                    "position": 1,
                    "equation_text": "x^2 = 2",
                    "client_submission_key": "20000000-0000-4000-8000-000000000002",
                    "expected_state_version": attempt["state_version"],
                },
            )
        self.assertEqual(step1_res.status_code, 201)
        step1_attempt = step1_res.json()
        self.assertEqual(step1_attempt["checks"][0]["outcome"], "check_failed")
        self.assertFalse(step1_attempt["completed"])

        # 5. Student retries the failed check once STACK is back.
        step1_id = step1_attempt["steps"][0]["id"]
        with patch(
            "server.src.modules.practice.service.check_stack_step",
            return_value=StackCheck("valid", terminal=False),
        ):
            retry_res = self.client.post(
                f"/attempts/{attempt['id']}/steps/{step1_id}/retry-check",
                cookies={"mathcdt_session": "student-tok"},
                headers={"X-CSRF-Token": "student-csrf"},
                json={"expected_state_version": step1_attempt["state_version"]},
            )
        self.assertEqual(retry_res.status_code, 200)
        retried = retry_res.json()
        self.assertEqual(retried["checks"][-1]["outcome"], "valid")
        self.assertFalse(retried["completed"])

        # 6. Step 2: terminal answer completes the attempt.
        with patch(
            "server.src.modules.practice.service.check_stack_step",
            return_value=StackCheck("valid", terminal=True),
        ) as mock_check:
            step2_res = self.client.post(
                f"/attempts/{attempt['id']}/steps",
                cookies={"mathcdt_session": "student-tok"},
                headers={"X-CSRF-Token": "student-csrf"},
                json={
                    "position": 2,
                    "equation_text": "x = sqrt(2) or x = -sqrt(2)",
                    "client_submission_key": "20000000-0000-4000-8000-000000000003",
                    "expected_state_version": retried["state_version"],
                },
            )
        self.assertEqual(step2_res.status_code, 201)
        mock_check.assert_called_once_with(
            "x^2 - 2 = 0", ["x^2 = 2"], "x = sqrt(2) or x = -sqrt(2)"
        )
        self.assertTrue(step2_res.json()["completed"])

    def test_step_limit_feedback_is_available_when_resuming_an_attempt(self):
        exercise = self.client.post(
            "/exercises",
            cookies={"mathcdt_session": "teacher-tok"},
            headers={"X-CSRF-Token": "teacher-csrf"},
            json={"exercise_key": "step-limit-example", "equation_text": "x+1=3"},
        )
        self.assertEqual(exercise.status_code, 201, exercise.text)
        cookies = {"mathcdt_session": "student-tok"}
        headers = {"X-CSRF-Token": "student-csrf"}
        attempt = self.client.post(
            "/attempts", cookies=cookies, headers=headers,
            json={"exercise_id": exercise.json()["id"], "client_attempt_key": str(uuid4())},
        )
        self.assertEqual(attempt.status_code, 201, attempt.text)
        path = f"/attempts/{attempt.json()['id']}"
        version = attempt.json()["state_version"]
        payload = {
            "isgradable": True,
            "prtresults": {"prt1": {"prtanswernotes": ["chain-valid", "continue-working"]}},
        }
        with patch("server.src.modules.mathematics.stack_v1._post_stack", return_value=payload) as grade:
            for position in range(1, 16):
                submitted = self.client.post(
                    f"{path}/steps", cookies=cookies, headers=headers,
                    json={
                        "position": position, "equation_text": "x+1=3",
                        "client_submission_key": str(uuid4()), "expected_state_version": version,
                    },
                )
                self.assertEqual(submitted.status_code, 201, submitted.text)
                version = submitted.json()["state_version"]
        self.assertEqual(grade.call_count, 14)

        resumed = self.client.get(path, cookies=cookies)
        self.assertEqual(resumed.status_code, 200, resumed.text)
        state = resumed.json()
        check = next(item for item in state["checks"] if item["id"] == state["current_path"]["check_ids"][-1])
        self.assertEqual(check["outcome"], "unsupported")
        self.assertIn("14 bước", check["feedback"])
        self.assertFalse(state["completed"])

    def test_problem_kind_assume_pos_and_statement_snapshot(self):
        # Create an `evaluate` exercise with a display-only statement, and an `equation` with `assume_pos=True`.
        eval_res = self.client.post(
            "/exercises",
            cookies={"mathcdt_session": "teacher-tok"},
            headers={"X-CSRF-Token": "teacher-csrf"},
            json={
                "exercise_key": "circle-area",
                "equation_text": "S = pi*5^2",
                "problem_kind": "evaluate",
                "statement": "Hình tròn bán kính 5, tính diện tích S.",
            },
        )
        self.assertEqual(eval_res.status_code, 201, eval_res.text)
        eval_ex = eval_res.json()
        self.assertEqual(eval_ex["problem_kind"], "evaluate")
        self.assertFalse(eval_ex["assume_pos"])
        self.assertEqual(eval_ex["statement"], "Hình tròn bán kính 5, tính diện tích S.")

        # Reject assume_pos=True on non-equation kinds
        bad_res = self.client.post(
            "/exercises",
            cookies={"mathcdt_session": "teacher-tok"},
            headers={"X-CSRF-Token": "teacher-csrf"},
            json={
                "exercise_key": "bad-pos",
                "equation_text": "360",
                "problem_kind": "prime_factor",
                "assume_pos": True,
            },
        )
        self.assertEqual(bad_res.status_code, 422, bad_res.text)

        # Create attempt and submit a step: check_stack_step receives kind='evaluate'
        att_res = self.client.post(
            "/attempts",
            cookies={"mathcdt_session": "student-tok"},
            headers={"X-CSRF-Token": "student-csrf"},
            json={
                "exercise_id": eval_ex["id"],
                "client_attempt_key": "30000000-0000-4000-8000-000000000001",
            },
        )
        self.assertEqual(att_res.status_code, 201, att_res.text)
        att = att_res.json()
        self.assertEqual(att["problem_kind"], "evaluate")
        self.assertEqual(att["statement"], "Hình tròn bán kính 5, tính diện tích S.")

        with patch(
            "server.src.modules.practice.service.check_stack_step",
            return_value=StackCheck("valid", terminal=True),
        ) as mock_check:
            step_res = self.client.post(
                f"/attempts/{att['id']}/steps",
                cookies={"mathcdt_session": "student-tok"},
                headers={"X-CSRF-Token": "student-csrf"},
                json={
                    "position": 1,
                    "equation_text": "S = 25*pi",
                    "client_submission_key": "30000000-0000-4000-8000-000000000002",
                    "expected_state_version": "0",
                },
            )
        self.assertEqual(step_res.status_code, 201, step_res.text)
        mock_check.assert_called_once_with(
            "S = pi*5^2", [], "S = 25*pi", kind="evaluate", assume_pos=False
        )
        self.assertTrue(step_res.json()["completed"])
