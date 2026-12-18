from uuid import uuid4

from pydantic import ValidationError
import pytest

from server.src.modules.mathematics import StackSolve, StackTechnicalError
from server.src.modules.practice import PracticeValidationError
from server.src.modules.practice import service
from server.src.modules.practice.api import CreateAssignedExerciseRequest
from server.src.modules.practice.batch_model import PublishBatchRequest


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
