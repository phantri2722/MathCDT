import unittest
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from unittest.mock import patch

from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.app import create_app
from server.src.modules.practice.model import Exercise
from server.src.modules.recommendations.api import build_recommendation_router
from server.src.modules.recommendations.service import Recommendation


class RecommendationApiTests(unittest.TestCase):
    def setUp(self):
        self.resolver = Mock()
        self.resolver.resolve.side_effect = lambda evidence: (
            VerifiedAccount(17) if evidence.session_token == "valid" else None
        )
        self.service = Mock()
        self.service.recommend.return_value = Recommendation(
            Exercise(7, "linear-two-step", "2x=4", False, False),
            "not_attempted",
            "Theo thứ tự luyện tập đã thiết lập, đây là bài tiếp theo bạn chưa bắt đầu.",
        )
        app = FastAPI()
        app.include_router(build_recommendation_router(self.service, self.resolver))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_response_shape_and_verified_owner_ignore_query_identity(self):
        self.client.cookies.set("mathcdt_session", "valid")
        response = self.client.get("/recommendations?owner_id=999")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "exercise": {
                    "id": "7",
                    "exercise_key": "linear-two-step",
                    "equation_text": "2x=4",
                },
                "reason_code": "not_attempted",
                "explanation": "Theo thứ tự luyện tập đã thiết lập, đây là bài tiếp theo bạn chưa bắt đầu.",
            },
        )
        self.service.recommend.assert_called_once_with(17)
        self.resolver.resolve.assert_called_once_with(
            SessionEvidence("valid", None, "GET")
        )

    def test_null_exercise_response(self):
        self.client.cookies.set("mathcdt_session", "valid")
        self.service.recommend.return_value = Recommendation(
            None,
            "empty_bank",
            "Hiện chưa có bài tập khả dụng để đề xuất.",
        )
        response = self.client.get("/recommendations")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["exercise"], None)
        self.assertEqual(response.json()["reason_code"], "empty_bank")

    def test_missing_and_invalid_sessions_are_rejected_before_service_read(self):
        missing = self.client.get("/recommendations")
        self.client.cookies.set("mathcdt_session", "invalid")
        invalid = self.client.get("/recommendations")
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 403)
        self.service.recommend.assert_not_called()

    def test_storage_error_is_503_and_private_response_is_not_cached(self):
        practice_service = Mock()
        practice_service.list_exercises.side_effect = psycopg.OperationalError(
            "database unavailable"
        )
        resolver = Mock()
        resolver.resolve.return_value = VerifiedAccount(17)
        with patch(
            "server.src.app.main.PracticeService", return_value=practice_service
        ):
            app = create_app("unused", b"test-secret-key-" * 2, resolver)
        client = TestClient(app)
        self.addCleanup(client.close)
        client.cookies.set("mathcdt_session", "valid")

        response = client.get("/recommendations")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["cache-control"], "no-store")


if __name__ == "__main__":
    unittest.main()
