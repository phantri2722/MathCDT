"""Unit and API tests for practice history updated_at and restore endpoint."""

from contextlib import contextmanager
from datetime import datetime, timezone
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.src.app.main import create_app
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.practice import PracticeNotFound, PracticeService
from server.src.modules.practice.model import PracticeAttempt


class _FakeTransaction:
    def __init__(self, hidden_attempt: PracticeAttempt | None):
        self._hidden = hidden_attempt
        self.restored_ids: list[int] = []

    def get_hidden_attempt(
        self, owner_id: int, attempt_id: int, *, for_update: bool = False
    ) -> PracticeAttempt | None:
        if self._hidden and self._hidden.id == attempt_id:
            return self._hidden
        return None

    def restore_attempt(self, attempt_id: int) -> None:
        self.restored_ids.append(attempt_id)


class _FakeRepository:
    def __init__(self, hidden_attempt: PracticeAttempt | None = None):
        self.tx = _FakeTransaction(hidden_attempt)

    @contextmanager
    def transaction(self):
        yield self.tx


class _StubSessionResolver:
    def __init__(self, account: VerifiedAccount):
        self._account = account

    def resolve(self, evidence: SessionEvidence) -> VerifiedAccount | None:
        if evidence.method != "GET" and evidence.csrf_token != "valid-csrf":
            return None
        return self._account


STUDENT = VerifiedAccount(id=20, role="student")
SAMPLE_UPDATED_AT = datetime(2026, 12, 16, 10, 30, 0, tzinfo=timezone.utc)


class HistoryServiceTests(unittest.TestCase):
    def test_restore_attempt_succeeds_and_raises_when_missing(self):
        attempt = PracticeAttempt(
            id=11,
            exercise_id=1,
            original_equation="2*(x+3)=10",
            state_version=1,
            completed=False,
            updated_at=SAMPLE_UPDATED_AT,
        )
        repo = _FakeRepository(hidden_attempt=attempt)
        service = PracticeService(repo)

        restored = service.restore_attempt(STUDENT.id, 11)
        self.assertEqual(restored.id, 11)
        self.assertEqual(repo.tx.restored_ids, [11])

        with self.assertRaises(PracticeNotFound):
            service.restore_attempt(STUDENT.id, 999)


class HistoryApiTests(unittest.TestCase):
    def _client(self) -> TestClient:
        app = create_app(
            "postgresql://unused:unused@127.0.0.1:5432/unused",
            b"test-secret-key-at-least-32-bytes-long",
            session_resolver=_StubSessionResolver(STUDENT),
        )
        return TestClient(app)

    def test_list_attempts_serializes_updated_at(self):
        client = self._client()
        attempt = PracticeAttempt(
            id=11,
            exercise_id=1,
            original_equation="2*(x+3)=10",
            state_version=1,
            completed=False,
            updated_at=SAMPLE_UPDATED_AT,
        )
        with patch.object(PracticeService, "list_attempts", return_value=(attempt,)):
            res = client.get("/api/v1/attempts", cookies={"mathcdt_session": "stub"})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["id"], "11")
        self.assertEqual(data[0]["updated_at"], "2026-12-16T10:30:00Z")

    def test_restore_attempt_endpoint(self):
        client = self._client()
        attempt = PracticeAttempt(
            id=11,
            exercise_id=1,
            original_equation="2*(x+3)=10",
            state_version=1,
            completed=False,
            updated_at=SAMPLE_UPDATED_AT,
        )

        # Missing CSRF token -> 403
        forbidden = client.post("/api/v1/attempts/11/restore", cookies={"mathcdt_session": "stub"})
        self.assertEqual(forbidden.status_code, 403)

        # Valid CSRF -> 200 with AttemptSummaryResponse
        with patch.object(PracticeService, "restore_attempt", return_value=attempt):
            ok = client.post(
                "/api/v1/attempts/11/restore",
                cookies={"mathcdt_session": "stub"},
                headers={"X-CSRF-Token": "valid-csrf"},
            )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["id"], "11")
        self.assertEqual(ok.json()["updated_at"], "2026-12-16T10:30:00Z")

        # Not found -> 404
        with patch.object(PracticeService, "restore_attempt", side_effect=PracticeNotFound("missing")):
            missing = client.post(
                "/api/v1/attempts/999/restore",
                cookies={"mathcdt_session": "stub"},
                headers={"X-CSRF-Token": "valid-csrf"},
            )
        self.assertEqual(missing.status_code, 404)
