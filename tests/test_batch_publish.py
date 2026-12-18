from contextlib import nullcontext
from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from server.src.app import create_app
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.mathematics import StackSolve, StackTechnicalError
from server.src.modules.practice import PracticeValidationError
from server.src.modules.practice import service
from server.src.modules.practice.api import AssignmentResponse, CreateAssignedExerciseRequest
from server.src.modules.practice.batch_model import PublishBatchRequest
from server.src.modules.practice.batch_publish import publish_batch
from server.src.modules.practice.model import ExerciseAssignment


def row(student_id=1, slot=1, **changes):
    return {
        "student_id": str(student_id), "row_id": f"{student_id}:{slot}", "slot": slot,
        "equation_text": "x+17=52", "problem_kind": "equation",
        "primary_skill_key": "linear-equation-balance", "difficulty_rank": 1, **changes,
    }


def payload(rows):
    return {"batch_key": str(uuid4()), "due_at": "2030-01-02T18:00:00+07:00", "rows": rows}


def test_publish_accepts_100_rows_and_legacy_rank_is_unchanged():
    rows = [row(student, slot) for student in range(1, 34) for slot in range(1, 4)] + [row(34)]
    request = PublishBatchRequest.model_validate(payload(rows))
    assert len(request.rows) == 100 and request.due_at.utcoffset().total_seconds() == 7 * 3600
    assert CreateAssignedExerciseRequest(equation_text="x+2=3", difficulty_rank=10).difficulty_rank == 10


@pytest.mark.parametrize("rows", [
    [], [row(), row()], [row(slot) for slot in range(1, 102)],
    [row(1, slot) for slot in range(1, 5)], [row(row_id="2:1")], [row(difficulty_rank=6)],
    [row(problem_kind="evaluate", assume_pos=True)], [row(problem_kind="evaluate", allow_no_solution=True)],
    [row(primary_skill_key="")], [row(problem_kind="unsupported")],
    [row(hint="private")], [row(rationale="private")], [row(evidence={})],
])
def test_publish_rejects_invalid_row_sets(rows):
    with pytest.raises(ValidationError):
        PublishBatchRequest.model_validate(payload(rows))


@pytest.mark.parametrize("change", [
    {"due_at": "2030-01-02T18:00:00"}, {"due_at": 1234567890}, {"batch_key": "invalid"},
    {"chat": []},
])
def test_publish_rejects_invalid_batch_fields(change):
    with pytest.raises(ValidationError):
        PublishBatchRequest.model_validate(payload([row()]) | change)


def test_publish_rejects_variable_renaming_across_students():
    request = PublishBatchRequest.model_validate(payload([row(), row(6, equation_text="y+17=52")]))
    transaction = Mock()
    transaction.load_account_statuses.return_value = {
        9: {"role": "teacher", "verified_at": True},
        1: {"role": "student", "verified_at": True},
        6: {"role": "student", "verified_at": True},
    }
    transaction.find_batch_exercises.return_value = {}
    repository = Mock()
    repository.transaction.return_value = nullcontext(transaction)

    with pytest.raises(PracticeValidationError, match=r"^Ô 6:1 trùng hoặc gần trùng ô khác trong lô\.$"):
        publish_batch(repository, VerifiedAccount(9, "teacher"), request)
    transaction.create_exercise.assert_not_called()


def test_student_assignment_response_omits_draft_metadata(monkeypatch):
    class Resolver:
        def resolve(self, session):
            assert session == SessionEvidence("student-fixture", None, "GET")
            return VerifiedAccount(6, "student")

    class AssignmentWithDraftMetadata(ExerciseAssignment):
        rationale = "private-rationale-fixture"
        evidence = {"reason_code": "private-evidence-fixture"}
        segment = "advanced"

    assignment = AssignmentWithDraftMetadata(
        id=1, exercise_id=2, exercise_key=f"ai-{uuid4()}-6:1", equation_text="x+17=52",
        problem_kind="equation", assume_pos=False, statement="Giải phương trình.", visibility="assigned",
        student_id=6, student_email="student@example.test", assigned_by=9, assigned_by_email="teacher@example.test",
        note="Nộp trước buổi học sau", due_at=None, assigned_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
        has_attempt=False, completed=False,
    )

    def list_assignments(self, actor, **filters):
        assert actor == VerifiedAccount(6, "student")
        return [assignment]

    monkeypatch.setattr(service.PracticeService, "list_assignments", list_assignments)
    client = TestClient(create_app("unused", bytes(32), Resolver()))
    client.cookies.set("mathcdt_session", "student-fixture")
    response = client.get("/api/v1/assignments")

    assert response.status_code == 200
    item, = response.json()
    assert item["student_id"] == "6" and item["note"] == assignment.note
    assert item.keys() == AssignmentResponse.model_fields.keys()
    assert {"rationale", "evidence", "segment"}.isdisjoint(item)
    for private in (assignment.rationale, assignment.evidence["reason_code"], assignment.segment):
        assert private not in response.text


def test_batch_publish_requires_stack_success_and_allows_intentional_no_solution(monkeypatch):
    monkeypatch.delenv("STACK_API_URL", raising=False)
    results = iter([
        StackSolve("ok"), StackSolve("no_real_solution", "no_real_solution"),
        StackSolve("no_real_solution", "no_real_solution"), StackSolve("unsolved", "unsolved"),
        StackSolve("invalid", "unreadable"),
    ])
    monkeypatch.setattr(service, "solve_stack_equation", lambda *args, **kwargs: next(results))
    service._validate_publishable("x+17=52", require_stack=True)
    service._validate_publishable("x+17=x+52", require_stack=True, allow_no_solution=True)
    for _ in range(3):
        with pytest.raises(PracticeValidationError):
            service._validate_publishable("x+17=52", require_stack=True)
    with pytest.raises(PracticeValidationError):
        service._validate_publishable("x=3", require_stack=True)

    def unavailable(*args, **kwargs):
        raise StackTechnicalError("offline")

    monkeypatch.setattr(service, "solve_stack_equation", unavailable)
    with pytest.raises(StackTechnicalError):
        service._validate_publishable("x+17=52", require_stack=True)
    service._validate_publishable("x+17=52")
