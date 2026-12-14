import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import psycopg

from server.src.app import create_app
from tests.integration.tutoring_support import _test_database_url


ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = sorted((ROOT / "server" / "migrations").glob("*.sql"))


class TeacherAssignmentsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.docker = os.environ.get("DOCKER_BIN") or shutil.which("docker")
        if not cls.docker:
            raise RuntimeError("Docker is required for integration tests")
        cls.database_url = _test_database_url()

        database = cls._psql("select current_database();").stdout.strip()
        if database != "mathcdt_test":
            raise RuntimeError(f"refusing to reset unexpected database: {database!r}")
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
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute(
                "truncate exercise_assignments, tutoring_exchanges, practice_checks, "
                "practice_steps, practice_attempts, exercise_skills, skills, "
                "exercises, accounts restart identity cascade"
            )
            connection.execute(
                "insert into skills (skill_key, name_vi) values "
                "('linear-balance', 'Chuyển vế và cân bằng phương trình')"
            )
        self.app = create_app(self.database_url, b"k" * 32)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.mails = []
        patcher = patch(
            "server.src.modules.accounts.service.send_email",
            side_effect=lambda to, subject, body: self.mails.append((to, subject, body)),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _create_user(
        self, email: str, role: str = "student", *, verified: bool = True
    ) -> tuple[int, str, str]:
        response = self.client.post(
            "/auth/register", json={"email": email, "password": "password123"}
        )
        self.assertEqual(response.status_code, 202)
        if verified:
            token = re.search(r"token=(\S+)", self.mails[-1][2]).group(1)
            verify_response = self.client.get(f"/auth/verify?token={token}")
            self.assertEqual(verify_response.status_code, 200)

        with psycopg.connect(self.database_url, connect_timeout=5) as conn:
            cur = conn.cursor()
            cur.execute(
                "select id from accounts where email = %s", (email.strip().lower(),)
            )
            user_id = cur.fetchone()[0]
            if role != "student":
                cur.execute("update accounts set role = %s where id = %s", (role, user_id))
            conn.commit()

        if not verified:
            return user_id, "", ""

        login_res = self.client.post(
            "/auth/login", json={"email": email, "password": "password123"}
        )
        self.assertEqual(login_res.status_code, 200)
        return user_id, login_res.cookies["mathcdt_session"], login_res.json()["csrf_token"]

    def _auth(self, cookie: str, csrf: str | None = None) -> dict[str, str]:
        headers = {"Cookie": f"mathcdt_session={cookie}"}
        if csrf is not None:
            headers["X-CSRF-Token"] = csrf
        return headers

    def test_private_assignment_isolation_and_revocation(self) -> None:
        s1_id, s1_cookie, s1_csrf = self._create_user("s1@example.com")
        s2_id, s2_cookie, s2_csrf = self._create_user("s2@example.com")
        t_id, t_cookie, t_csrf = self._create_user("teacher@example.com", role="teacher")

        teacher_headers = self._auth(t_cookie, t_csrf)
        s1_headers = self._auth(s1_cookie, s1_csrf)
        s2_headers = self._auth(s2_cookie, s2_csrf)

        # Teacher creates a private exercise and assigns it to Student 1 (omitting exercise_key -> auto-generated)
        res_assign = self.client.post(
            "/api/v1/assignments",
            json={
                "student_ids": [str(s1_id)],
                "exercise": {
                    "equation_text": "2*x+6=14",
                    "problem_kind": "equation",
                    "statement": "Tìm x",
                    "visibility": "assigned",
                    "difficulty_rank": 2,
                    "primary_skill_key": "linear-balance",
                },
                "note": "Làm kỹ từng bước nhé",
                "due_at": "2027-01-15T10:00:00Z",
            },
            headers=teacher_headers,
        )
        self.assertEqual(res_assign.status_code, 201, res_assign.text)
        assignments = res_assign.json()
        self.assertEqual(len(assignments), 1)
        assignment = assignments[0]
        ex_id = assignment["exercise_id"]
        assignment_id = assignment["id"]
        self.assertTrue(assignment["exercise_key"].startswith("custom-equation-"))
        self.assertEqual(assignment["visibility"], "assigned")
        self.assertEqual(assignment["note"], "Làm kỹ từng bước nhé")

        # Student 1 sees it in /exercises and /assignments, with skill metadata
        s1_exercises = self.client.get("/api/v1/exercises", headers=self._auth(s1_cookie)).json()
        self.assertEqual(len(s1_exercises), 1)
        self.assertEqual(s1_exercises[0]["visibility"], "assigned")
        self.assertEqual(s1_exercises[0]["primary_skill_key"], "linear-balance")
        self.assertEqual(s1_exercises[0]["difficulty_rank"], 2)

        s1_assignments = self.client.get("/api/v1/assignments", headers=self._auth(s1_cookie)).json()
        self.assertEqual(len(s1_assignments), 1)
        self.assertEqual(s1_assignments[0]["id"], assignment_id)

        # Student 2 cannot see it or start an attempt on it
        self.assertEqual(self.client.get("/api/v1/exercises", headers=self._auth(s2_cookie)).json(), [])
        self.assertEqual(self.client.get("/api/v1/assignments", headers=self._auth(s2_cookie)).json(), [])
        s2_attempt = self.client.post(
            "/api/v1/attempts",
            json={"exercise_id": ex_id, "client_attempt_key": str(uuid4())},
            headers=s2_headers,
        )
        self.assertEqual(s2_attempt.status_code, 404)

        # Student 1 starts an attempt
        s1_attempt = self.client.post(
            "/api/v1/attempts",
            json={"exercise_id": ex_id, "client_attempt_key": str(uuid4())},
            headers=s1_headers,
        )
        self.assertEqual(s1_attempt.status_code, 201)
        att_id = s1_attempt.json()["id"]

        # Teacher updates assignment note
        res_patch = self.client.patch(
            f"/api/v1/assignments/{assignment_id}",
            json={"note": "Ghi chú mới", "due_at": None},
            headers=teacher_headers,
        )
        self.assertEqual(res_patch.status_code, 200)
        self.assertEqual(res_patch.json()["note"], "Ghi chú mới")
        self.assertIsNone(res_patch.json()["due_at"])

        # Duplicate active assignment -> 409
        res_dup = self.client.post(
            "/api/v1/assignments",
            json={"student_ids": [str(s1_id)], "exercise_id": ex_id},
            headers=teacher_headers,
        )
        self.assertEqual(res_dup.status_code, 409)

        # Revoke assignment -> hidden from /assignments, preserves existing attempt, blocks new attempts
        res_rev = self.client.delete(f"/api/v1/assignments/{assignment_id}", headers=teacher_headers)
        self.assertEqual(res_rev.status_code, 204)
        self.assertEqual(self.client.get("/api/v1/assignments", headers=self._auth(s1_cookie)).json(), [])
        self.assertEqual(self.client.get(f"/api/v1/attempts/{att_id}", headers=self._auth(s1_cookie)).status_code, 200)
        s1_new_attempt = self.client.post(
            "/api/v1/attempts",
            json={"exercise_id": ex_id, "client_attempt_key": str(uuid4())},
            headers=s1_headers,
        )
        self.assertEqual(s1_new_attempt.status_code, 404)

        # Re-assigning the same exercise after revocation succeeds
        res_reassign = self.client.post(
            "/api/v1/assignments",
            json={"student_ids": [str(s1_id)], "exercise_id": ex_id},
            headers=teacher_headers,
        )
        self.assertEqual(res_reassign.status_code, 201)

    def test_public_assignment_and_validation_guards(self) -> None:
        s1_id, s1_cookie, s1_csrf = self._create_user("pub1@example.com")
        s2_id, s2_cookie, s2_csrf = self._create_user("pub2@example.com")
        unverified_id, _, _ = self._create_user("unverified@example.com", verified=False)
        t_id, t_cookie, t_csrf = self._create_user("t1@example.com", role="teacher")
        t2_id, t2_cookie, t2_csrf = self._create_user("t2@example.com", role="teacher")
        a_id, a_cookie, a_csrf = self._create_user("admin@example.com", role="admin")

        teacher_headers = self._auth(t_cookie, t_csrf)
        student_headers = self._auth(s1_cookie, s1_csrf)

        # Student cannot list skills or create assignments
        self.assertEqual(self.client.get("/api/v1/skills", headers=self._auth(s1_cookie)).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/v1/assignments",
                json={"student_ids": [str(s1_id)], "exercise": {"equation_text": "2*x=4"}},
                headers=student_headers,
            ).status_code,
            403,
        )

        # Teacher can list active skills
        skills_res = self.client.get("/api/v1/skills", headers=self._auth(t_cookie))
        self.assertEqual(skills_res.status_code, 200)
        self.assertEqual(skills_res.json()[0]["skill_key"], "linear-balance")

        # SPEC26: already-solved forms rejected
        for kind, eq in [("equation", "x=4"), ("equation", "x>=2"), ("prime_factor", "2^3*3")]:
            res = self.client.post(
                "/api/v1/exercises",
                json={"equation_text": eq, "problem_kind": kind},
                headers=teacher_headers,
            )
            self.assertEqual(res.status_code, 422, f"Expected 422 for {kind}:{eq}")

        # Invalid skill key -> 422
        res_bad_skill = self.client.post(
            "/api/v1/exercises",
            json={"equation_text": "2*x=8", "primary_skill_key": "nonexistent-skill"},
            headers=teacher_headers,
        )
        self.assertEqual(res_bad_skill.status_code, 422)

        # Assigning to non-student or unverified student -> 422
        for bad_target in (t2_id, a_id, unverified_id, 999999):
            res_bad = self.client.post(
                "/api/v1/assignments",
                json={
                    "student_ids": [str(bad_target)],
                    "exercise": {"equation_text": "2*x=8"},
                },
                headers=teacher_headers,
            )
            self.assertEqual(res_bad.status_code, 422)

        # Public exercise assigned to Student 1 is visible to both in /exercises, only Student 1 in /assignments
        res_pub = self.client.post(
            "/api/v1/assignments",
            json={
                "student_ids": [str(s1_id)],
                "exercise": {"equation_text": "4*x=12", "visibility": "public"},
            },
            headers=teacher_headers,
        )
        self.assertEqual(res_pub.status_code, 201)
        self.assertEqual(len(self.client.get("/api/v1/exercises", headers=self._auth(s2_cookie)).json()), 1)
        self.assertEqual(len(self.client.get("/api/v1/assignments", headers=self._auth(s2_cookie)).json()), 0)
        self.assertEqual(len(self.client.get("/api/v1/assignments", headers=self._auth(s1_cookie)).json()), 1)

        # SPEC27: Teacher cannot read attempts of another teacher or admin (404)
        self.assertEqual(
            self.client.get(f"/api/v1/attempts?owner_id={t2_id}", headers=self._auth(t_cookie)).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/attempts?owner_id={a_id}", headers=self._auth(t_cookie)).status_code,
            404,
        )
        # Teacher CAN read student attempts
        self.assertEqual(
            self.client.get(f"/api/v1/attempts?owner_id={s1_id}", headers=self._auth(t_cookie)).status_code,
            200,
        )


if __name__ == "__main__":
    unittest.main()
