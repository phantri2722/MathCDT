from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import psycopg

from server.src.app import create_app
from server.src.modules.mathematics import StackCheck
from server.src.modules.tutoring.tests.fakes import FakeTutor, candidate_response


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


class AccountsApiTests(unittest.TestCase):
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
            self.exercise_id = connection.execute(
                """
                insert into exercises (exercise_key, equation_text, reviewed_at)
                values ('linear-one', '2(x+3)=10', now())
                returning id
                """
            ).fetchone()[0]
        self.client = TestClient(create_app(self.database_url, b"k" * 32), base_url="http://testserver/api/v1")
        self.addCleanup(self.client.close)
        self.mails = []
        patcher = patch(
            "server.src.modules.accounts.service.send_email",
            side_effect=lambda to, subject, body: self.mails.append((to, subject, body)),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _register_and_verify(self, email: str, password: str) -> None:
        response = self.client.post("/auth/register", json={"email": email, "password": password})
        self.assertEqual(response.status_code, 202)
        token = re.search(r"token=(\S+)", self.mails[-1][2]).group(1)
        verify_response = self.client.get(f"/auth/verify?token={token}")
        self.assertEqual(verify_response.status_code, 200)

    def _login(self, email: str, password: str) -> tuple[str, str]:
        response = self.client.post("/auth/login", json={"email": email, "password": password})
        self.assertEqual(response.status_code, 200)
        cookie = response.cookies["mathcdt_session"]
        csrf = response.json()["csrf_token"]
        self.client.cookies.clear()
        return cookie, csrf

    def _auth(self, cookie: str, csrf: str | None = None) -> dict[str, str]:
        headers = {"Cookie": f"mathcdt_session={cookie}"}
        if csrf is not None:
            headers["X-CSRF-Token"] = csrf
        return headers

    def test_recommendations_require_a_live_verified_session(self) -> None:
        missing = self.client.get("/recommendations")
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(missing.headers["cache-control"], "no-store")

        self._register_and_verify("recommendation@example.test", "password123")
        cookie, csrf = self._login("recommendation@example.test", "password123")
        recommended = self.client.get("/recommendations", headers=self._auth(cookie))
        self.assertEqual(recommended.status_code, 200, recommended.text)
        self.assertEqual(recommended.headers["cache-control"], "no-store")
        self.assertEqual(recommended.json()["exercise"]["id"], str(self.exercise_id))

        logout = self.client.post("/auth/logout", headers=self._auth(cookie, csrf))
        self.assertEqual(logout.status_code, 204, logout.text)
        revoked = self.client.get("/recommendations", headers=self._auth(cookie))
        self.assertEqual(revoked.status_code, 403)
        self.assertEqual(revoked.headers["cache-control"], "no-store")

    def test_register_normalizes_email_and_ignores_duplicate(self) -> None:
        response = self.client.post(
            "/auth/register",
            json={"email": " An@Example.TEST ", "password": "password123"},
        )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(len(self.mails), 1)
        self.assertEqual(self.mails[0][0], "an@example.test")

        duplicate = self.client.post(
            "/auth/register",
            json={"email": " An@Example.TEST ", "password": "password123"},
        )
        self.assertEqual(duplicate.status_code, 202)
        self.assertEqual(duplicate.json(), response.json())
        self.assertEqual(len(self.mails), 1)

    def test_all_five_modules_complete_a_signed_session_workflow(self) -> None:
        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            connection.execute(
                "update exercises set exercise_key='linear-two-step' where id=%s",
                (self.exercise_id,),
            )
            next_exercise_id = connection.execute(
                "insert into exercises (exercise_key,equation_text,reviewed_at) "
                "values ('linear-distribute','3(x+1)=12',now()) returning id"
            ).fetchone()[0]
        provider = FakeTutor([candidate_response()])
        client = TestClient(create_app(self.database_url, b"k" * 32, tutor_provider=provider), base_url="http://testserver/api/v1")
        self.addCleanup(client.close)
        self._register_and_verify("pipeline@example.test", "password123")
        cookie, csrf = self._login("pipeline@example.test", "password123")
        headers = self._auth(cookie, csrf)
        with (
            patch("server.src.modules.tutoring.provider.genai.Client",
                  side_effect=AssertionError("Live Gemini access is forbidden")) as sdk,
            patch("server.src.modules.practice.service.check_stack_step",
                  side_effect=[StackCheck("invalid"), StackCheck("valid", True)]),
        ):
            exercises = client.get("/exercises", headers=headers)
            self.assertEqual(exercises.status_code, 200)
            self.assertEqual(exercises.json()[0]["id"], str(self.exercise_id))
            recommended = client.get("/recommendations", headers=headers)
            self.assertEqual(recommended.status_code, 200, recommended.text)
            self.assertEqual(recommended.json()["reason_code"], "not_attempted")
            self.assertEqual(recommended.json()["exercise"]["id"], str(self.exercise_id))
            created = client.post("/attempts", headers=headers, json={
                "exercise_id": recommended.json()["exercise"]["id"],
                "client_attempt_key": str(uuid4()),
            })
            self.assertEqual(created.status_code, 201, created.text)
            attempt = created.json()["id"]
            recommendation = client.get("/recommendations", headers=headers)
            self.assertEqual(recommendation.status_code, 200, recommendation.text)
            self.assertEqual(recommendation.json()["reason_code"], "not_attempted")
            self.assertEqual(recommendation.json()["exercise"]["id"], str(next_exercise_id))
            self.assertEqual(recommendation.headers["Cache-Control"], "no-store")
            submitted = client.post(f"/attempts/{attempt}/steps", headers=headers, json={
                "position": 1, "equation_text": "2x+6=16",
                "client_submission_key": str(uuid4()), "expected_state_version": "0",
            })
            self.assertEqual(submitted.status_code, 201, submitted.text)
            state = submitted.json()
            self.assertEqual(state["checks"][0]["outcome"], "invalid")
            base = f"/practice/attempts/{attempt}/tutoring/exchanges"
            body = {"selected_step_id": state["current_path"]["step_ids"][0],
                    "question": "Why is this step wrong?", "help_level": "hint",
                    "expected_state_version": state["state_version"],
                    "client_request_key": str(uuid4())}
            denied = client.post(base, headers=self._auth(cookie), json=body)
            self.assertEqual(denied.status_code, 403)
            self.assertEqual(len(provider.contexts), 0)
            reply = client.post(base, headers=headers, json=body)
            self.assertEqual(reply.status_code, 201, reply.text)
            self.assertEqual(reply.json()["status"], "published")
            self.assertEqual(len(provider.contexts), 1)
            work = provider.contexts[0].provider_context["work"]
            self.assertEqual(work["previous_equation"], "2(x+3)=10")
            self.assertEqual(work["selected_equation"], "2x+6=16")
            self.assertEqual(work["selected_check"]["outcome"], "invalid")
            self.assertEqual(client.get(f"/attempts/{attempt}", headers=headers).json(), state)
            history = client.get(base, headers=headers)
            self.assertEqual(history.status_code, 200)
            self.assertEqual(history.json()["exchanges"], [reply.json()])
            self.assertEqual(reply.headers["Cache-Control"], "no-store")

            corrected = client.post(f"/attempts/{attempt}/steps", headers=headers, json={
                "position": 1, "equation_text": "x=2",
                "client_submission_key": str(uuid4()),
                "expected_state_version": state["state_version"],
            })
            self.assertEqual(corrected.status_code, 201, corrected.text)
            completed = corrected.json()
            self.assertTrue(completed["completed"])
            self.assertEqual(completed["state_version"], "2")
            current_check = next(check for check in completed["checks"]
                                 if check["id"] == completed["current_path"]["check_ids"][0])
            self.assertEqual(current_check["outcome"], "valid")
            self.assertEqual(len(completed["steps"]), 2)
            progress = client.get("/exercises", headers=headers).json()
            first = next(item for item in progress if item["id"] == str(self.exercise_id))
            self.assertTrue(first["has_attempt"])
            self.assertTrue(first["completed"])

            reopened = TestClient(
                create_app(self.database_url, b"k" * 32, tutor_provider=FakeTutor([])),
                base_url="http://testserver/api/v1",
            )
            self.addCleanup(reopened.close)
            self.assertEqual(reopened.get(f"/attempts/{attempt}", headers=headers).json(), completed)
            saved_reply = reopened.get(base + "/" + reply.json()["exchange_id"], headers=headers)
            self.assertEqual(saved_reply.status_code, 200, saved_reply.text)
            self.assertEqual(saved_reply.json()["published_response"], reply.json()["published_response"])
            self.assertEqual(reopened.get("/recommendations", headers=headers).json()["exercise"]["id"],
                             str(next_exercise_id))

            self._register_and_verify("other-pipeline@example.test", "password123")
            other_cookie, other_csrf = self._login("other-pipeline@example.test", "password123")
            other_headers = self._auth(other_cookie, other_csrf)
            other_recommendation = client.get("/recommendations", headers=other_headers)
            self.assertEqual(other_recommendation.status_code, 200, other_recommendation.text)
            self.assertEqual(other_recommendation.json()["exercise"]["id"], str(self.exercise_id))
            self.assertEqual(client.get(f"/attempts/{attempt}", headers=other_headers).status_code, 404)
            self.assertEqual(client.get(base, headers=other_headers).status_code, 404)
            self.assertEqual(client.post(base, headers=other_headers, json=body).status_code, 404)
            self.assertEqual(len(provider.contexts), 1)
            self.assertEqual(client.post("/auth/logout", headers=headers).status_code, 204)
            self.assertEqual(client.get(f"/attempts/{attempt}", headers=headers).status_code, 403)
            self.assertEqual(client.get(base, headers=headers).status_code, 403)
            self.assertEqual(client.get("/recommendations", headers=headers).status_code, 403)
            self.assertEqual(client.post(base, headers=headers, json=body).status_code, 403)
            self.assertEqual(len(provider.contexts), 1)
        sdk.assert_not_called()

    def test_register_validates_password_length_and_email_format(self) -> None:
        short = self.client.post(
            "/auth/register",
            json={"email": "user@example.test", "password": "short"},
        )
        self.assertEqual(short.status_code, 422)

        no_at = self.client.post(
            "/auth/register",
            json={"email": "no-at", "password": "password123"},
        )
        self.assertEqual(no_at.status_code, 422)

    def test_unverified_login_forbidden_resends_mail_and_unauthorized_practice(self) -> None:
        self.client.post(
            "/auth/register",
            json={"email": "user@example.test", "password": "password123"},
        )
        self.assertEqual(len(self.mails), 1)

        login = self.client.post(
            "/auth/login",
            json={"email": "user@example.test", "password": "password123"},
        )
        self.assertEqual(login.status_code, 403)
        self.assertEqual(len(self.mails), 2)

        attempt = self.client.post(
            "/attempts",
            json={
                "exercise_id": str(self.exercise_id),
                "client_attempt_key": str(uuid4()),
            },
        )
        self.assertEqual(attempt.status_code, 401)

    def test_wrong_password_and_unknown_email_return_identical_401(self) -> None:
        self._register_and_verify("user@example.test", "password123")
        wrong_password = self.client.post(
            "/auth/login",
            json={"email": "user@example.test", "password": "wrongpassword123"},
        )
        unknown_email = self.client.post(
            "/auth/login",
            json={"email": "unknown@example.test", "password": "password123"},
        )
        self.assertEqual(wrong_password.status_code, 401)
        self.assertEqual(unknown_email.status_code, 401)
        self.assertEqual(wrong_password.json(), unknown_email.json())

    def test_tampered_verify_token_fails_and_real_token_is_idempotent(self) -> None:
        self.client.post(
            "/auth/register",
            json={"email": "user@example.test", "password": "password123"},
        )
        token = re.search(r"token=(\S+)", self.mails[-1][2]).group(1)
        flipped_last = "0" if token[-1] != "0" else "1"
        tampered = token[:-1] + flipped_last

        tampered_resp = self.client.get(f"/auth/verify?token={tampered}")
        self.assertEqual(tampered_resp.status_code, 400)

        first_resp = self.client.get(f"/auth/verify?token={token}")
        self.assertEqual(first_resp.status_code, 200)

        second_resp = self.client.get(f"/auth/verify?token={token}")
        self.assertEqual(second_resp.status_code, 200)

    def test_me_endpoint_and_practice_attempts_csrf_enforcement(self) -> None:
        self._register_and_verify("an@example.test", "password123")
        cookie, csrf = self._login("an@example.test", "password123")

        me = self.client.get("/auth/me", headers=self._auth(cookie))
        self.assertEqual(me.status_code, 200)
        data = me.json()
        self.assertIn("account_id", data)
        self.assertEqual(data["email"], "an@example.test")
        self.assertEqual(data["csrf_token"], csrf)

        valid_attempt = self.client.post(
            "/attempts",
            headers=self._auth(cookie, csrf),
            json={
                "exercise_id": str(self.exercise_id),
                "client_attempt_key": str(uuid4()),
            },
        )
        self.assertEqual(valid_attempt.status_code, 201)

        no_csrf_attempt = self.client.post(
            "/attempts",
            headers=self._auth(cookie),
            json={
                "exercise_id": str(self.exercise_id),
                "client_attempt_key": str(uuid4()),
            },
        )
        self.assertEqual(no_csrf_attempt.status_code, 403)

        wrong_csrf_attempt = self.client.post(
            "/attempts",
            headers=self._auth(cookie, "wrong-csrf-token"),
            json={
                "exercise_id": str(self.exercise_id),
                "client_attempt_key": str(uuid4()),
            },
        )
        self.assertEqual(wrong_csrf_attempt.status_code, 403)

    def test_login_cookie_attributes_and_me_cache_control(self) -> None:
        self._register_and_verify("user@example.test", "password123")
        login = self.client.post(
            "/auth/login",
            json={"email": "user@example.test", "password": "password123"},
        )
        self.assertEqual(login.status_code, 200)
        set_cookie = login.headers.get("set-cookie", "")
        lower_cookie = set_cookie.lower()
        self.assertIn("httponly", lower_cookie)
        self.assertIn("secure", lower_cookie)
        self.assertIn("samesite=lax", lower_cookie)
        self.assertNotIn("max-age", lower_cookie)
        self.assertNotIn("expires", lower_cookie)

        cookie = login.cookies["mathcdt_session"]
        me = self.client.get("/auth/me", headers=self._auth(cookie))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.headers.get("cache-control"), "no-store")

    def test_forged_and_malformed_session_cookie_rejected(self) -> None:
        self._register_and_verify("user@example.test", "password123")
        cookie, _ = self._login("user@example.test", "password123")

        forged = re.sub(r"^\d+", "999", cookie)
        forged_resp = self.client.get("/auth/me", headers=self._auth(forged))
        self.assertEqual(forged_resp.status_code, 403)

        malformed_resp = self.client.get("/auth/me", headers=self._auth("x.y.z"))
        self.assertEqual(malformed_resp.status_code, 403)

    def test_session_cookie_expiration_boundary(self) -> None:
        self._register_and_verify("boundary@example.test", "password123")
        cookie, _ = self._login("boundary@example.test", "password123")
        issued = int(cookie.split(".")[2])

        with patch("server.src.modules.accounts.service._now", return_value=issued + 12 * 3600):
            expired_resp = self.client.get("/auth/me", headers=self._auth(cookie))
            self.assertEqual(expired_resp.status_code, 403)

        with patch("server.src.modules.accounts.service._now", return_value=issued + 12 * 3600 - 1):
            valid_resp = self.client.get("/auth/me", headers=self._auth(cookie))
            self.assertEqual(valid_resp.status_code, 200)

    def test_logout_invalidates_all_sessions_and_requires_csrf(self) -> None:
        self._register_and_verify("user@example.test", "password123")
        cookie1, csrf1 = self._login("user@example.test", "password123")

        attempt_resp = self.client.post(
            "/attempts",
            headers=self._auth(cookie1, csrf1),
            json={
                "exercise_id": str(self.exercise_id),
                "client_attempt_key": str(uuid4()),
            },
        )
        self.assertEqual(attempt_resp.status_code, 201)
        attempt_id = attempt_resp.json()["id"]

        cookie2, _ = self._login("user@example.test", "password123")

        logout_no_csrf = self.client.post("/auth/logout", headers=self._auth(cookie1))
        self.assertEqual(logout_no_csrf.status_code, 403)

        logout_with_csrf = self.client.post(
            "/auth/logout", headers=self._auth(cookie1, csrf1)
        )
        self.assertEqual(logout_with_csrf.status_code, 204)
        self.client.cookies.clear()

        me_resp1 = self.client.get("/auth/me", headers=self._auth(cookie1))
        self.assertEqual(me_resp1.status_code, 403)

        attempt_get = self.client.get(
            f"/attempts/{attempt_id}", headers=self._auth(cookie1)
        )
        self.assertEqual(attempt_get.status_code, 403)

        me_resp2 = self.client.get("/auth/me", headers=self._auth(cookie2))
        self.assertEqual(me_resp2.status_code, 403)

    def test_forgot_password_enumeration_defense_and_unverified_account(self) -> None:
        self._register_and_verify("real@example.test", "password123")
        mail_count = len(self.mails)

        real_resp = self.client.post("/auth/forgot", json={"email": "real@example.test"})
        self.assertEqual(real_resp.status_code, 202)
        self.assertEqual(len(self.mails), mail_count + 1)
        expected_body = real_resp.json()

        mail_count = len(self.mails)
        nobody_resp = self.client.post(
            "/auth/forgot", json={"email": "nobody@example.test"}
        )
        self.assertEqual(nobody_resp.status_code, 202)
        self.assertEqual(nobody_resp.json(), expected_body)
        self.assertEqual(len(self.mails), mail_count)

        invalid_resp = self.client.post("/auth/forgot", json={"email": "not an email"})
        self.assertEqual(invalid_resp.status_code, 202)
        self.assertEqual(invalid_resp.json(), expected_body)
        self.assertEqual(len(self.mails), mail_count)

        self.client.post(
            "/auth/register",
            json={"email": "unverified@example.test", "password": "password123"},
        )
        self.mails.clear()
        unverified_resp = self.client.post(
            "/auth/forgot", json={"email": "unverified@example.test"}
        )
        self.assertEqual(unverified_resp.status_code, 202)
        self.assertEqual(unverified_resp.json(), expected_body)
        self.assertEqual(len(self.mails), 0)

    def test_reset_password_happy_path_and_session_invalidation(self) -> None:
        self._register_and_verify("reset_happy@example.test", "oldpassword1")
        cookie, _ = self._login("reset_happy@example.test", "oldpassword1")

        forgot_resp = self.client.post(
            "/auth/forgot", json={"email": "reset_happy@example.test"}
        )
        self.assertEqual(forgot_resp.status_code, 202)
        token = re.search(r": (\S+)$", self.mails[-1][2]).group(1)

        reset_resp = self.client.post(
            "/auth/reset", json={"token": token, "new_password": "newpassword1"}
        )
        self.assertEqual(reset_resp.status_code, 204)

        self.assertIn("đã thay đổi", self.mails[-1][1])

        old_login = self.client.post(
            "/auth/login",
            json={"email": "reset_happy@example.test", "password": "oldpassword1"},
        )
        self.assertEqual(old_login.status_code, 401)

        new_login = self.client.post(
            "/auth/login",
            json={"email": "reset_happy@example.test", "password": "newpassword1"},
        )
        self.assertEqual(new_login.status_code, 200)

        me_resp = self.client.get("/auth/me", headers=self._auth(cookie))
        self.assertEqual(me_resp.status_code, 403)

    def test_reset_password_replay_and_expiration(self) -> None:
        self._register_and_verify("replay@example.test", "oldpassword1")
        self.client.post("/auth/forgot", json={"email": "replay@example.test"})
        token = re.search(r": (\S+)$", self.mails[-1][2]).group(1)

        first_reset = self.client.post(
            "/auth/reset", json={"token": token, "new_password": "newpassword1"}
        )
        self.assertEqual(first_reset.status_code, 204)

        second_reset = self.client.post(
            "/auth/reset", json={"token": token, "new_password": "newpassword2"}
        )
        self.assertEqual(second_reset.status_code, 400)

        self._register_and_verify("expired_token@example.test", "oldpassword2")
        self.client.post("/auth/forgot", json={"email": "expired_token@example.test"})
        fresh_token = re.search(r": (\S+)$", self.mails[-1][2]).group(1)
        issued = int(fresh_token.split(".")[1])

        with patch("server.src.modules.accounts.service._now", return_value=issued + 30 * 60):
            expired_reset = self.client.post(
                "/auth/reset",
                json={"token": fresh_token, "new_password": "newpassword3"},
            )
            self.assertEqual(expired_reset.status_code, 400)

        login_resp = self.client.post(
            "/auth/login",
            json={"email": "expired_token@example.test", "password": "oldpassword2"},
        )
        self.assertEqual(login_resp.status_code, 200)

    def test_concurrent_reset_password_race_condition(self) -> None:
        self._register_and_verify("concurrent@example.test", "oldpassword1")
        self.client.post("/auth/forgot", json={"email": "concurrent@example.test"})
        token = re.search(r": (\S+)$", self.mails[-1][2]).group(1)

        barrier = threading.Barrier(2)

        def worker(new_password: str) -> int:
            with TestClient(create_app(self.database_url, b"k" * 32), base_url="http://testserver/api/v1") as client:
                barrier.wait()
                response = client.post(
                    "/auth/reset",
                    json={"token": token, "new_password": new_password},
                )
                return response.status_code

        passwords = ["newpassword_a", "newpassword_b"]
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(worker, pwd) for pwd in passwords]
            status_codes = [f.result() for f in futures]

        self.assertEqual(sorted(status_codes), [204, 400])

    def test_passwords_are_scrypt_hashed_in_database(self) -> None:
        plaintext_reg = "initial_plain_password"
        plaintext_reset = "updated_plain_password"

        self._register_and_verify("storage@example.test", plaintext_reg)
        self.client.post("/auth/forgot", json={"email": "storage@example.test"})
        token = re.search(r": (\S+)$", self.mails[-1][2]).group(1)

        reset_resp = self.client.post(
            "/auth/reset", json={"token": token, "new_password": plaintext_reset}
        )
        self.assertEqual(reset_resp.status_code, 204)

        with psycopg.connect(self.database_url, connect_timeout=5) as connection:
            rows = connection.execute(
                "select email, password_hash from accounts"
            ).fetchall()

        self.assertTrue(len(rows) > 0)
        for row in rows:
            email, password_hash = row
            self.assertTrue(password_hash.startswith("scrypt$"))
            self.assertNotIn(plaintext_reg, str(row))
            self.assertNotIn(plaintext_reset, str(row))
