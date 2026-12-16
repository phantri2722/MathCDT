"""Unit and API tests for AI-assisted teacher exercise authoring."""

from contextlib import contextmanager
import unittest

from fastapi.testclient import TestClient

from server.src.app.main import create_app
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.practice import (
    AuthoringAIError,
    PracticeForbidden,
    PracticeService,
)
from server.src.modules.practice.authoring_ai import (
    ClassifiedExerciseCandidate,
    GeneratedExerciseCandidate,
)
from server.src.modules.practice.model import SkillSummary


class _FakeTransaction:
    def __init__(self, skills: tuple[SkillSummary, ...]):
        self._skills = skills

    def list_active_skills(self) -> tuple[SkillSummary, ...]:
        return self._skills


class _FakeRepository:
    def __init__(self, skills: tuple[SkillSummary, ...] | None = None):
        self._skills = skills or (
            SkillSummary(1, "linear-equation-balance", "Thực hiện cùng một phép biến đổi ở hai vế"),
            SkillSummary(2, "polynomial-derivative", "Tính đạo hàm đa thức"),
        )

    @contextmanager
    def transaction(self):
        yield _FakeTransaction(self._skills)


class _StubAuthoringProvider:
    def __init__(self, *, generate_results=None, classify_result=None, error=None):
        self._generate_results = list(generate_results or [])
        self._classify_result = classify_result
        self._error = error
        self.generate_calls: list[dict] = []
        self.classify_calls: list[dict] = []

    def generate_exercise(self, prompt, skills, *, feedback=None):
        self.generate_calls.append({"prompt": prompt, "skills": skills, "feedback": feedback})
        if self._error is not None:
            raise self._error
        return self._generate_results.pop(0)

    def classify_exercise(self, equation_text, statement, skills):
        self.classify_calls.append({"equation_text": equation_text, "statement": statement, "skills": skills})
        if self._error is not None:
            raise self._error
        return self._classify_result


class _StubSessionResolver:
    def __init__(self, account: VerifiedAccount):
        self._account = account

    def resolve(self, evidence: SessionEvidence) -> VerifiedAccount | None:
        return self._account


TEACHER = VerifiedAccount(id=10, role="teacher")
STUDENT = VerifiedAccount(id=20, role="student")


class AuthoringAIServiceTests(unittest.TestCase):
    def test_generate_happy_path_and_sanitization(self):
        provider = _StubAuthoringProvider(
            generate_results=[
                GeneratedExerciseCandidate(
                    equation_text="x^2 + 3*x",
                    problem_kind="derivative",
                    assume_pos=True,  # invalid for non-equation -> forced False
                    statement="  Tính đạo hàm của đa thức.  ",
                    primary_skill_key="non-existent-skill",  # sanitized to None
                    difficulty_rank=9,  # clamped to 5
                )
            ]
        )
        service = PracticeService(_FakeRepository(), authoring_provider=provider)
        result = service.ai_generate_exercise(TEACHER, "  Tạo bài đạo hàm  ")

        self.assertEqual(result["equation_text"], "x^2 + 3*x")
        self.assertEqual(result["problem_kind"], "derivative")
        self.assertFalse(result["assume_pos"])
        self.assertEqual(result["statement"], "Tính đạo hàm của đa thức.")
        self.assertIsNone(result["primary_skill_key"])
        self.assertEqual(result["difficulty_rank"], 5)
        self.assertNotEqual(result["preview"]["status"], "invalid")
        self.assertEqual(len(provider.generate_calls), 1)

    def test_generate_retries_once_when_stack_syntax_invalid(self):
        provider = _StubAuthoringProvider(
            generate_results=[
                GeneratedExerciseCandidate(
                    equation_text="2x = 4",  # missing * -> invalid STACK syntax
                    problem_kind="equation",
                    assume_pos=False,
                    statement=None,
                    primary_skill_key="linear-equation-balance",
                    difficulty_rank=1,
                ),
                GeneratedExerciseCandidate(
                    equation_text="2*x + 2 = 6",  # valid on retry
                    problem_kind="equation",
                    assume_pos=False,
                    statement=None,
                    primary_skill_key="linear-equation-balance",
                    difficulty_rank=1,
                ),
            ]
        )
        service = PracticeService(_FakeRepository(), authoring_provider=provider)
        result = service.ai_generate_exercise(TEACHER, "Phương trình bậc nhất")

        self.assertEqual(len(provider.generate_calls), 2)
        self.assertIsNone(provider.generate_calls[0]["feedback"])
        self.assertIsNotNone(provider.generate_calls[1]["feedback"])
        self.assertEqual(result["equation_text"], "2*x + 2 = 6")
        self.assertEqual(result["primary_skill_key"], "linear-equation-balance")

    def test_generate_forbids_student(self):
        service = PracticeService(_FakeRepository(), authoring_provider=_StubAuthoringProvider())
        with self.assertRaises(PracticeForbidden):
            service.ai_generate_exercise(STUDENT, "Tạo bài")

    def test_classify_happy_path_and_keeps_original_equation_with_warning(self):
        provider = _StubAuthoringProvider(
            classify_result=ClassifiedExerciseCandidate(
                problem_kind="equation",
                assume_pos=False,
                primary_skill_key="linear-equation-balance",
                difficulty_rank=2,
            )
        )
        service = PracticeService(_FakeRepository(), authoring_provider=provider)
        result = service.ai_classify_exercise(TEACHER, "2x + 3 = 7", statement="Giải phương trình")

        self.assertEqual(result["problem_kind"], "equation")
        self.assertEqual(result["primary_skill_key"], "linear-equation-balance")
        self.assertEqual(result["difficulty_rank"], 2)
        self.assertEqual(result["preview"]["status"], "invalid")
        self.assertEqual(provider.classify_calls[0]["equation_text"], "2x + 3 = 7")

    def test_classify_forbids_student(self):
        service = PracticeService(_FakeRepository(), authoring_provider=_StubAuthoringProvider())
        with self.assertRaises(PracticeForbidden):
            service.ai_classify_exercise(STUDENT, "2*x = 4")


class AuthoringAIApiTests(unittest.TestCase):
    def _client(self, account: VerifiedAccount, provider: _StubAuthoringProvider) -> TestClient:
        app = create_app(
            "postgresql://unused:unused@127.0.0.1:5432/unused",
            b"test-secret-key-at-least-32-bytes-long",
            session_resolver=_StubSessionResolver(account),
            authoring_provider=provider,
        )
        return TestClient(app)

    def test_student_gets_403_on_ai_endpoints(self):
        client = self._client(STUDENT, _StubAuthoringProvider())
        cookies = {"mathcdt_session": "stub"}
        res1 = client.post("/api/v1/exercises/ai-generate", json={"prompt": "Tạo bài"}, cookies=cookies)
        res2 = client.post("/api/v1/exercises/ai-classify", json={"equation_text": "2*x=4"}, cookies=cookies)
        self.assertEqual(res1.status_code, 403)
        self.assertEqual(res2.status_code, 403)

    def test_missing_api_key_maps_to_503(self):
        client = self._client(
            TEACHER,
            _StubAuthoringProvider(error=AuthoringAIError("configuration")),
        )
        # Stub repository won't hit DB if list_skills is bypassed; here list_skills uses DB unless mocked,
        # so we only verify the AuthoringAIError handler directly by monkeypatching PracticeService.list_skills.
        from unittest.mock import patch
        with patch.object(PracticeService, "list_skills", return_value=()):
            res = client.post(
                "/api/v1/exercises/ai-generate",
                json={"prompt": "Tạo bài"},
                cookies={"mathcdt_session": "stub"},
            )
        self.assertEqual(res.status_code, 503)
        self.assertIn("GEMINI_API_KEY", res.json()["detail"])
