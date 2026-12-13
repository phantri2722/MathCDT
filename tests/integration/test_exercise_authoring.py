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


class ExerciseAuthoringApiTests(unittest.TestCase):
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

    def _create_user(self, email: str, role: str = "student") -> tuple[int, str, str]:
        response = self.client.post("/auth/register", json={"email": email, "password": "password123"})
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

        login_res = self.client.post("/auth/login", json={"email": email, "password": "password123"})
        self.assertEqual(login_res.status_code, 200)
        cookie = login_res.cookies["mathcdt_session"]
        csrf = login_res.json()["csrf_token"]
        return user_id, cookie, csrf

    def _auth(self, cookie: str, csrf: str | None = None) -> dict[str, str]:
        headers = {"Cookie": f"mathcdt_session={cookie}"}
        if csrf is not None:
            headers["X-CSRF-Token"] = csrf
        return headers

    def test_post_exercises_validation_and_permissions(self) -> None:
        s_id, s_cookie, s_csrf = self._create_user("student@example.com", role="student")
        t_id, t_cookie, t_csrf = self._create_user("teacher@example.com", role="teacher")

        student_headers = self._auth(s_cookie, s_csrf)
        teacher_headers = self._auth(t_cookie, t_csrf)

        # Student cannot create exercise (403)
        res_s = self.client.post(
            "/exercises",
            json={"exercise_key": "ex-1", "equation_text": "2(x+3)=10"},
            headers=student_headers,
        )
        self.assertEqual(res_s.status_code, 403)
        self.assertEqual(res_s.json()["detail"], "Role not permitted")

        # Blank key -> 422
        res_blank = self.client.post(
            "/exercises",
            json={"exercise_key": "   ", "equation_text": "2*(x+3)=10"},
            headers=teacher_headers,
        )
        self.assertEqual(res_blank.status_code, 422)

        # Equation without variables (e.g. 1=1) -> 422
        res_no_var = self.client.post(
            "/exercises",
            json={"exercise_key": "ex-no-var", "equation_text": "1=1"},
            headers=teacher_headers,
        )
        self.assertEqual(res_no_var.status_code, 422)

        # Unsupported equation (implicit multiplication / unsafe identifier) -> 422
        res_unsupp = self.client.post(
            "/exercises",
            json={"exercise_key": "ex-unsupp", "equation_text": "system(1)=1"},
            headers=teacher_headers,
        )
        self.assertEqual(res_unsupp.status_code, 422)

        # Valid creation -> 201
        res_created = self.client.post(
            "/exercises",
            json={"exercise_key": "ex-linear", "equation_text": "2*(x+3)=10"},
            headers=teacher_headers,
        )
        self.assertEqual(res_created.status_code, 201)
        data = res_created.json()
        self.assertEqual(data["exercise_key"], "ex-linear")
        self.assertEqual(data["equation_text"], "2*(x+3)=10")
        self.assertEqual(data["author_id"], str(t_id))
        self.assertFalse(data["has_attempt"])
        self.assertFalse(data["completed"])

        # Duplicate key -> 409
        res_dup = self.client.post(
            "/exercises",
            json={"exercise_key": "ex-linear", "equation_text": "3*x=9"},
            headers=teacher_headers,
        )
        self.assertEqual(res_dup.status_code, 409)

        # Appears in GET /exercises with author_id
        res_list = self.client.get("/exercises", headers=self._auth(t_cookie))
        self.assertEqual(res_list.status_code, 200)
        items = res_list.json()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["author_id"], str(t_id))

    def test_patch_and_delete_exercises_author_and_admin_rules(self) -> None:
        t1_id, t1_cookie, t1_csrf = self._create_user("teacher1@example.com", role="teacher")
        t2_id, t2_cookie, t2_csrf = self._create_user("teacher2@example.com", role="teacher")
        a_id, a_cookie, a_csrf = self._create_user("admin@example.com", role="admin")
        s_id, s_cookie, s_csrf = self._create_user("student@example.com", role="student")

        t1_headers = self._auth(t1_cookie, t1_csrf)
        t2_headers = self._auth(t2_cookie, t2_csrf)
        admin_headers = self._auth(a_cookie, a_csrf)
        student_headers = self._auth(s_cookie, s_csrf)

        # Teacher 1 creates exercise
        res_create = self.client.post(
            "/exercises",
            json={"exercise_key": "patchable", "equation_text": "2*x+4=8"},
            headers=t1_headers,
        )
        self.assertEqual(res_create.status_code, 201)
        ex_id = res_create.json()["id"]

        # Student calling PATCH -> 403
        res_s_patch = self.client.patch(
            f"/exercises/{ex_id}",
            json={"equation_text": "2*x+4=10"},
            headers=student_headers,
        )
        self.assertEqual(res_s_patch.status_code, 403)

        # Teacher 2 (not author) calling PATCH -> 403
        res_t2_patch = self.client.patch(
            f"/exercises/{ex_id}",
            json={"equation_text": "2*x+4=10"},
            headers=t2_headers,
        )
        self.assertEqual(res_t2_patch.status_code, 403)

        # Teacher 1 (author) PATCH before any attempt -> 200
        res_t1_patch = self.client.patch(
            f"/exercises/{ex_id}",
            json={"equation_text": "2*x+4=10"},
            headers=t1_headers,
        )
        self.assertEqual(res_t1_patch.status_code, 200)
        self.assertEqual(res_t1_patch.json()["equation_text"], "2*x+4=10")

        # Student starts attempt
        res_attempt = self.client.post(
            "/attempts",
            json={"exercise_id": ex_id, "client_attempt_key": str(uuid4())},
            headers=student_headers,
        )
        self.assertEqual(res_attempt.status_code, 201)
        attempt_id = res_attempt.json()["id"]

        # Now PATCH fails with 409 because an attempt exists
        res_conflict = self.client.patch(
            f"/exercises/{ex_id}",
            json={"equation_text": "2x+4=12"},
            headers=t1_headers,
        )
        self.assertEqual(res_conflict.status_code, 409)

        # Student hides attempt
        res_hide = self.client.delete(f"/attempts/{attempt_id}", headers=student_headers)
        self.assertEqual(res_hide.status_code, 204)

        # Even with attempt hidden, PATCH still returns 409
        res_conflict_hidden = self.client.patch(
            f"/exercises/{ex_id}",
            json={"equation_text": "2x+4=12"},
            headers=t1_headers,
        )
        self.assertEqual(res_conflict_hidden.status_code, 409)

        # Admin calling DELETE on missing exercise -> 404
        res_del_missing = self.client.delete("/exercises/999999", headers=admin_headers)
        self.assertEqual(res_del_missing.status_code, 404)

        # Teacher 2 calling DELETE on Teacher 1's exercise -> 403
        res_t2_del = self.client.delete(f"/exercises/{ex_id}", headers=t2_headers)
        self.assertEqual(res_t2_del.status_code, 403)

        # Admin calling DELETE on Teacher 1's exercise -> 204
        res_admin_del = self.client.delete(f"/exercises/{ex_id}", headers=admin_headers)
        self.assertEqual(res_admin_del.status_code, 204)

        # Exercise no longer in GET /exercises
        res_list = self.client.get("/exercises", headers=self._auth(s_cookie))
        self.assertEqual(res_list.status_code, 200)
        self.assertEqual(len(res_list.json()), 0)

        # Deleting already retired exercise -> 404
        res_del_again = self.client.delete(f"/exercises/{ex_id}", headers=admin_headers)
        self.assertEqual(res_del_again.status_code, 404)

        # Existing attempt remains viewable via GET /attempts/{id}
        # Note: hidden attempts are not returned to the student via resume_attempt,
        # but let's test with a non-hidden attempt on a second exercise!
        res_ex2 = self.client.post(
            "/exercises",
            json={"exercise_key": "ex-stay-readable", "equation_text": "3*x+3=9"},
            headers=t1_headers,
        )
        self.assertEqual(res_ex2.status_code, 201)
        ex2_id = res_ex2.json()["id"]

        res_att2 = self.client.post(
            "/attempts",
            json={"exercise_id": ex2_id, "client_attempt_key": str(uuid4())},
            headers=student_headers,
        )
        self.assertEqual(res_att2.status_code, 201)
        att2_id = res_att2.json()["id"]

        # Teacher 1 deletes ex2
        res_del_ex2 = self.client.delete(f"/exercises/{ex2_id}", headers=t1_headers)
        self.assertEqual(res_del_ex2.status_code, 204)

        # Attempt 2 remains readable via GET /attempts/{id}
        res_read_att2 = self.client.get(f"/attempts/{att2_id}", headers=self._auth(s_cookie))
        self.assertEqual(res_read_att2.status_code, 200)
        self.assertEqual(res_read_att2.json()["original_equation"], "3*x+3=9")

    def test_owner_id_parameter_rules(self) -> None:
        s1_id, s1_cookie, s1_csrf = self._create_user("student1@example.com", role="student")
        s2_id, s2_cookie, s2_csrf = self._create_user("student2@example.com", role="student")
        t_id, t_cookie, t_csrf = self._create_user("teacher@example.com", role="teacher")
        a_id, a_cookie, a_csrf = self._create_user("admin@example.com", role="admin")

        # Create exercise as admin
        res_ex = self.client.post(
            "/exercises",
            json={"exercise_key": "owner-test-ex", "equation_text": "5*x=10"},
            headers=self._auth(a_cookie, a_csrf),
        )
        self.assertEqual(res_ex.status_code, 201)
        ex_id = res_ex.json()["id"]

        # Student 1 creates attempt
        res_att = self.client.post(
            "/attempts",
            json={"exercise_id": ex_id, "client_attempt_key": str(uuid4())},
            headers=self._auth(s1_cookie, s1_csrf),
        )
        self.assertEqual(res_att.status_code, 201)
        att1_id = res_att.json()["id"]

        # Student 1 calling GET /attempts with owner_id -> 403 (even naming own id)
        res_s_own = self.client.get(f"/attempts?owner_id={s1_id}", headers=self._auth(s1_cookie))
        self.assertEqual(res_s_own.status_code, 403)
        self.assertEqual(res_s_own.json()["detail"], "Role not permitted")

        # Student 1 calling GET /attempts/{id} with owner_id -> 403
        res_s_att = self.client.get(f"/attempts/{att1_id}?owner_id={s1_id}", headers=self._auth(s1_cookie))
        self.assertEqual(res_s_att.status_code, 403)
        self.assertEqual(res_s_att.json()["detail"], "Role not permitted")

        # Teacher reads student 1 attempt list via owner_id
        res_t_list = self.client.get(f"/attempts?owner_id={s1_id}", headers=self._auth(t_cookie))
        self.assertEqual(res_t_list.status_code, 200)
        self.assertEqual(len(res_t_list.json()), 1)
        self.assertEqual(res_t_list.json()[0]["id"], str(att1_id))

        # Teacher reads student 1 attempt detail via owner_id
        res_t_detail = self.client.get(f"/attempts/{att1_id}?owner_id={s1_id}", headers=self._auth(t_cookie))
        self.assertEqual(res_t_detail.status_code, 200)
        self.assertEqual(res_t_detail.json()["id"], str(att1_id))

        # Admin reads student 1 attempt detail via owner_id
        res_a_detail = self.client.get(f"/attempts/{att1_id}?owner_id={s1_id}", headers=self._auth(a_cookie))
        self.assertEqual(res_a_detail.status_code, 200)
        self.assertEqual(res_a_detail.json()["id"], str(att1_id))

        # If owner_id does not own the attempt -> 404
        res_wrong_owner = self.client.get(f"/attempts/{att1_id}?owner_id={s2_id}", headers=self._auth(t_cookie))
        self.assertEqual(res_wrong_owner.status_code, 404)

        # If student 1 hides attempt -> excluded from list and detail
        res_hide = self.client.delete(f"/attempts/{att1_id}", headers=self._auth(s1_cookie, s1_csrf))
        self.assertEqual(res_hide.status_code, 204)

        res_t_list_hidden = self.client.get(f"/attempts?owner_id={s1_id}", headers=self._auth(t_cookie))
        self.assertEqual(res_t_list_hidden.status_code, 200)
        self.assertEqual(len(res_t_list_hidden.json()), 0)

        res_t_detail_hidden = self.client.get(f"/attempts/{att1_id}?owner_id={s1_id}", headers=self._auth(t_cookie))
        self.assertEqual(res_t_detail_hidden.status_code, 404)


if __name__ == "__main__":
    unittest.main()
