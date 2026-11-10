from concurrent.futures import ThreadPoolExecutor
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
from server.src.modules.tutoring.model import TutoringRequest
from server.src.modules.tutoring.repository import TutoringRepository
from server.src.modules.tutoring.service import TutoringService
from server.src.modules.tutoring.tests.fakes import FakeTutor, candidate_response
from tests.integration.tutoring_support import _test_database_url


ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = sorted((ROOT / "server" / "migrations").glob("*.sql"))


class AccountManagementApiTests(unittest.TestCase):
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

        with psycopg.connect(cls.database_url, connect_timeout=5) as connection:
            db_name = connection.execute("select current_database()").fetchone()[0]
            if db_name != "mathcdt_test":
                raise RuntimeError(f"refusing to use unexpected database: {db_name!r}")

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
                "truncate tutoring_exchanges, practice_checks, practice_steps, "
                "practice_attempts, exercises, accounts restart identity cascade"
            )
        self.provider = FakeTutor([candidate_response()])
        self.app = create_app(self.database_url, b"k" * 32, tutor_provider=self.provider)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.mails = []
        patcher = patch(
            "server.src.modules.accounts.service.send_email",
            side_effect=lambda to, subject, body: self.mails.append((to, subject, body)),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _create_user(self, email: str, password: str = "password123", role: str = "student") -> tuple[int, str, str]:
        response = self.client.post("/auth/register", json={"email": email, "password": password})
        self.assertEqual(response.status_code, 202)
        token = re.search(r"token=(\S+)", self.mails[-1][2]).group(1)
        verify_response = self.client.get(f"/auth/verify?token={token}")
        self.assertEqual(verify_response.status_code, 200)

        with psycopg.connect(self.database_url, connect_timeout=5) as conn:
            cur = conn.cursor()
            cur.execute("select id from accounts where email = %s", (email.strip().lower(),))
            user_id = cur.fetchone()[0]
            if role != "student":
                cur.execute("update accounts set role = %s where id = %s", (role, user_id))
            conn.commit()

        login_res = self.client.post("/auth/login", json={"email": email, "password": password})
        self.assertEqual(login_res.status_code, 200)
        cookie = login_res.cookies["mathcdt_session"]
        csrf = login_res.json()["csrf_token"]
        return user_id, cookie, csrf

    def _auth(self, cookie: str, csrf: str | None = None) -> dict[str, str]:
        headers = {"Cookie": f"mathcdt_session={cookie}"}
        if csrf is not None:
            headers["X-CSRF-Token"] = csrf
        return headers

    def test_auth_me_returns_role(self) -> None:
        _, s_cookie, _ = self._create_user("student@example.com", role="student")
        _, t_cookie, _ = self._create_user("teacher@example.com", role="teacher")
        _, a_cookie, _ = self._create_user("admin@example.com", role="admin")

        res_s = self.client.get("/auth/me", headers=self._auth(s_cookie))
        self.assertEqual(res_s.status_code, 200)
        self.assertEqual(res_s.json()["role"], "student")

        res_t = self.client.get("/auth/me", headers=self._auth(t_cookie))
        self.assertEqual(res_t.status_code, 200)
        self.assertEqual(res_t.json()["role"], "teacher")

        res_a = self.client.get("/auth/me", headers=self._auth(a_cookie))
        self.assertEqual(res_a.status_code, 200)
        self.assertEqual(res_a.json()["role"], "admin")

    def test_student_forbidden_everywhere_on_accounts(self) -> None:
        s_id, s_cookie, s_csrf = self._create_user("student@example.com", role="student")
        headers_get = self._auth(s_cookie)
        headers_post = self._auth(s_cookie, s_csrf)

        res_list = self.client.get("/accounts", headers=headers_get)
        self.assertEqual(res_list.status_code, 403)
        self.assertEqual(res_list.json()["detail"], "Role not permitted")

        res_get = self.client.get(f"/accounts/{s_id}", headers=headers_get)
        self.assertEqual(res_get.status_code, 403)
        self.assertEqual(res_get.json()["detail"], "Role not permitted")

        res_patch = self.client.patch(f"/accounts/{s_id}", json={"role": "teacher"}, headers=headers_post)
        self.assertEqual(res_patch.status_code, 403)
        self.assertEqual(res_patch.json()["detail"], "Role not permitted")

        res_del = self.client.delete(f"/accounts/{s_id}", headers=headers_post)
        self.assertEqual(res_del.status_code, 403)
        self.assertEqual(res_del.json()["detail"], "Role not permitted")

    def test_teacher_sees_only_students_and_cannot_request_other_roles(self) -> None:
        s_id, _, _ = self._create_user("student1@example.com", role="student")
        t_id, t_cookie, _ = self._create_user("teacher1@example.com", role="teacher")
        a_id, _, _ = self._create_user("admin1@example.com", role="admin")

        headers = self._auth(t_cookie)

        # Teacher listing accounts: gets only students
        res_default = self.client.get("/accounts", headers=headers)
        self.assertEqual(res_default.status_code, 200)
        items = res_default.json()["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], str(s_id))
        self.assertEqual(items[0]["role"], "student")
        self.assertEqual(res_default.json()["total"], 1)

        # Teacher passing role=student: OK
        res_student = self.client.get("/accounts?role=student", headers=headers)
        self.assertEqual(res_student.status_code, 200)
        self.assertEqual(len(res_student.json()["items"]), 1)

        # Teacher passing role=teacher: 403
        res_teacher = self.client.get("/accounts?role=teacher", headers=headers)
        self.assertEqual(res_teacher.status_code, 403)
        self.assertEqual(res_teacher.json()["detail"], "Role not permitted")

        # Teacher passing role=admin: 403
        res_admin = self.client.get("/accounts?role=admin", headers=headers)
        self.assertEqual(res_admin.status_code, 403)
        self.assertEqual(res_admin.json()["detail"], "Role not permitted")

        # Teacher viewing student account: OK
        res_view_student = self.client.get(f"/accounts/{s_id}", headers=headers)
        self.assertEqual(res_view_student.status_code, 200)
        self.assertEqual(res_view_student.json()["id"], str(s_id))

        # Teacher viewing teacher account: 404
        res_view_teacher = self.client.get(f"/accounts/{t_id}", headers=headers)
        self.assertEqual(res_view_teacher.status_code, 404)
        self.assertEqual(res_view_teacher.json()["detail"], "Account not found")

        # Teacher viewing admin account: 404
        res_view_admin = self.client.get(f"/accounts/{a_id}", headers=headers)
        self.assertEqual(res_view_admin.status_code, 404)
        self.assertEqual(res_view_admin.json()["detail"], "Account not found")

    def test_admin_filters_paging_q_total(self) -> None:
        _, a_cookie, _ = self._create_user("admin@example.com", role="admin")
        self._create_user("alice@school.test", role="student")
        self._create_user("bob@school.test", role="student")
        self._create_user("charlie%test@school.test", role="student")
        self._create_user("david_test@school.test", role="teacher")
        self._create_user("eve\\special@school.test", role="teacher")

        headers = self._auth(a_cookie)

        # Total accounts = 6 (1 admin + 3 students + 2 teachers)
        res_all = self.client.get("/accounts", headers=headers)
        self.assertEqual(res_all.status_code, 200)
        self.assertEqual(res_all.json()["total"], 6)

        # Filter role=teacher
        res_teachers = self.client.get("/accounts?role=teacher", headers=headers)
        self.assertEqual(res_teachers.status_code, 200)
        self.assertEqual(res_teachers.json()["total"], 2)

        # Filter role=student
        res_students = self.client.get("/accounts?role=student", headers=headers)
        self.assertEqual(res_students.status_code, 200)
        self.assertEqual(res_students.json()["total"], 3)

        # Case-insensitive substring search
        res_q = self.client.get("/accounts?q=ALICE", headers=headers)
        self.assertEqual(res_q.status_code, 200)
        self.assertEqual(res_q.json()["total"], 1)
        self.assertEqual(res_q.json()["items"][0]["email"], "alice@school.test")

        # Wildcard escaping: %
        res_pct = self.client.get("/accounts?q=%", headers=headers)
        self.assertEqual(res_pct.status_code, 200)
        self.assertEqual(res_pct.json()["total"], 1)
        self.assertEqual(res_pct.json()["items"][0]["email"], "charlie%test@school.test")

        # Wildcard escaping: _
        res_under = self.client.get("/accounts?q=_", headers=headers)
        self.assertEqual(res_under.status_code, 200)
        self.assertEqual(res_under.json()["total"], 1)
        self.assertEqual(res_under.json()["items"][0]["email"], "david_test@school.test")

        # Wildcard escaping: \
        res_slash = self.client.get("/accounts?q=\\", headers=headers)
        self.assertEqual(res_slash.status_code, 200)
        self.assertEqual(res_slash.json()["total"], 1)
        self.assertEqual(res_slash.json()["items"][0]["email"], "eve\\special@school.test")

        # Paging: limit and offset
        res_p1 = self.client.get("/accounts?limit=2&offset=0", headers=headers)
        self.assertEqual(res_p1.status_code, 200)
        self.assertEqual(len(res_p1.json()["items"]), 2)
        self.assertEqual(res_p1.json()["total"], 6)

        res_p2 = self.client.get("/accounts?limit=2&offset=2", headers=headers)
        self.assertEqual(res_p2.status_code, 200)
        self.assertEqual(len(res_p2.json()["items"]), 2)
        self.assertNotEqual(res_p1.json()["items"][0]["id"], res_p2.json()["items"][0]["id"])

    def test_patch_role_rules_and_session_invalidation(self) -> None:
        a_id, a_cookie, a_csrf = self._create_user("admin@example.com", role="admin")
        s_id, s_cookie, _ = self._create_user("target@example.com", role="student")
        other_admin_id, _, _ = self._create_user("admin2@example.com", role="admin")

        admin_headers = self._auth(a_cookie, a_csrf)

        # PATCH role "admin" is rejected with 422
        res_admin_role = self.client.patch(f"/accounts/{s_id}", json={"role": "admin"}, headers=admin_headers)
        self.assertEqual(res_admin_role.status_code, 422)

        # PATCH to admin target returns 409
        res_target_admin = self.client.patch(f"/accounts/{other_admin_id}", json={"role": "teacher"}, headers=admin_headers)
        self.assertEqual(res_target_admin.status_code, 409)

        # PATCH to self (admin) returns 409
        res_self = self.client.patch(f"/accounts/{a_id}", json={"role": "student"}, headers=admin_headers)
        self.assertEqual(res_self.status_code, 409)

        # Valid PATCH: change student to teacher
        res_ok = self.client.patch(f"/accounts/{s_id}", json={"role": "teacher"}, headers=admin_headers)
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.json()["role"], "teacher")

        # Old session of target account is now invalidated (403)
        res_old_sess = self.client.get("/auth/me", headers=self._auth(s_cookie))
        self.assertEqual(res_old_sess.status_code, 403)

        # Target logs in again: sees new role teacher
        res_new_login = self.client.post("/auth/login", json={"email": "target@example.com", "password": "password123"})
        self.assertEqual(res_new_login.status_code, 200)
        new_cookie = res_new_login.cookies["mathcdt_session"]
        res_new_me = self.client.get("/auth/me", headers=self._auth(new_cookie))
        self.assertEqual(res_new_me.status_code, 200)
        self.assertEqual(res_new_me.json()["role"], "teacher")

        # PATCH with same role is a no-op (old session remains valid)
        res_noop = self.client.patch(f"/accounts/{s_id}", json={"role": "teacher"}, headers=admin_headers)
        self.assertEqual(res_noop.status_code, 200)
        res_still_valid = self.client.get("/auth/me", headers=self._auth(new_cookie))
        self.assertEqual(res_still_valid.status_code, 200)

    def test_delete_account_and_cascades(self) -> None:
        a_id, a_cookie, a_csrf = self._create_user("admin@example.com", role="admin")
        s1_id, _, _ = self._create_user("delete_me@example.com", role="student")
        s2_id, _, _ = self._create_user("keep_me@example.com", role="student")
        other_admin_id, _, _ = self._create_user("admin2@example.com", role="admin")

        admin_headers = self._auth(a_cookie, a_csrf)

        # DELETE self -> 409
        res_del_self = self.client.delete(f"/accounts/{a_id}", headers=admin_headers)
        self.assertEqual(res_del_self.status_code, 409)

        # DELETE other admin -> 409
        res_del_admin = self.client.delete(f"/accounts/{other_admin_id}", headers=admin_headers)
        self.assertEqual(res_del_admin.status_code, 409)

        # DELETE missing -> 404
        res_del_missing = self.client.delete("/accounts/999999", headers=admin_headers)
        self.assertEqual(res_del_missing.status_code, 404)

        # Set up practice and tutoring rows for s1 and s2
        with psycopg.connect(self.database_url, connect_timeout=5) as conn:
            cur = conn.cursor()
            # Author an exercise by s1
            cur.execute(
                "insert into exercises (exercise_key, equation_text, reviewed_at, author_id) "
                "values ('s1-authored', '2x+6=10', now(), %s) returning id",
                (s1_id,),
            )
            ex1_id = cur.fetchone()[0]

            # Another exercise
            cur.execute(
                "insert into exercises (exercise_key, equation_text, reviewed_at, author_id) "
                "values ('ex-shared', '3x=9', now(), %s) returning id",
                (a_id,),
            )
            ex_shared_id = cur.fetchone()[0]
            conn.commit()

        # Create attempts for both
        with psycopg.connect(self.database_url, connect_timeout=5) as conn:
            cur = conn.cursor()
            cur.execute(
                "insert into practice_attempts (owner_id, exercise_id, original_equation, client_attempt_key) "
                "values (%s, %s, '2x+6=10', %s) returning id",
                (s1_id, ex1_id, uuid4()),
            )
            att1_id = cur.fetchone()[0]

            cur.execute(
                "insert into practice_steps (attempt_id, position, revision_number, client_submission_key, equation_text) "
                "values (%s, 1, 1, %s, '2x=4') returning id",
                (att1_id, uuid4()),
            )
            step1_id = cur.fetchone()[0]

            cur.execute(
                "insert into practice_checks (attempt_id, step_id, outcome, feedback) "
                "values (%s, %s, 'valid', 'Good') returning id",
                (att1_id, step1_id),
            )
            check1_id = cur.fetchone()[0]
            conn.commit()

        # Tutoring exchange for att1
        tutor_repo = TutoringRepository(self.database_url)
        tutor_service = TutoringService(tutor_repo, self.provider)
        tutor_service.ask(
            s1_id,
            att1_id,
            TutoringRequest(
                selected_step_id=step1_id,
                question="Help me please",
                help_level="hint",
                expected_state_version=0,
                client_request_key=uuid4(),
            ),
            reauthorize=lambda: True,
        )

        with psycopg.connect(self.database_url, connect_timeout=5) as conn:
            cur = conn.cursor()

            # Create attempt and step for s2
            cur.execute(
                "insert into practice_attempts (owner_id, exercise_id, original_equation, client_attempt_key) "
                "values (%s, %s, '3x=9', %s) returning id",
                (s2_id, ex_shared_id, uuid4()),
            )
            att2_id = cur.fetchone()[0]

            cur.execute(
                "insert into practice_steps (attempt_id, position, revision_number, client_submission_key, equation_text) "
                "values (%s, 1, 1, %s, 'x=3') returning id",
                (att2_id, uuid4()),
            )
            step2_id = cur.fetchone()[0]
            cur.execute(
                "insert into practice_checks (attempt_id, step_id, outcome, feedback) "
                "values (%s, %s, 'valid', 'Good')",
                (att2_id, step2_id),
            )
            conn.commit()

        # DELETE s1
        res_del = self.client.delete(f"/accounts/{s1_id}", headers=admin_headers)
        self.assertEqual(res_del.status_code, 204)

        # Verify database state
        with psycopg.connect(self.database_url, connect_timeout=5) as conn:
            cur = conn.cursor()
            # s1 account is deleted
            cur.execute("select count(*) from accounts where id = %s", (s1_id,))
            self.assertEqual(cur.fetchone()[0], 0)

            # s1 attempt, step, check, tutoring exchange are cascade deleted
            cur.execute("select count(*) from practice_attempts where id = %s", (att1_id,))
            self.assertEqual(cur.fetchone()[0], 0)
            cur.execute("select count(*) from practice_steps where attempt_id = %s", (att1_id,))
            self.assertEqual(cur.fetchone()[0], 0)
            cur.execute("select count(*) from practice_checks where attempt_id = %s", (att1_id,))
            self.assertEqual(cur.fetchone()[0], 0)
            cur.execute("select count(*) from tutoring_exchanges where attempt_id = %s", (att1_id,))
            self.assertEqual(cur.fetchone()[0], 0)

            # Authored exercise ex1 still exists, but author_id is null
            cur.execute("select author_id from exercises where id = %s", (ex1_id,))
            row = cur.fetchone()
            self.assertIsNotNone(row)
            self.assertIsNone(row[0])

            # s2 account and its attempt/step/check are untouched
            cur.execute("select count(*) from accounts where id = %s", (s2_id,))
            self.assertEqual(cur.fetchone()[0], 1)
            cur.execute("select count(*) from practice_attempts where id = %s", (att2_id,))
            self.assertEqual(cur.fetchone()[0], 1)
            cur.execute("select count(*) from practice_steps where attempt_id = %s", (att2_id,))
            self.assertEqual(cur.fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
