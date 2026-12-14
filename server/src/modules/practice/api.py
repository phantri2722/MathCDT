"""Authenticated HTTP routes for saved practice work."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Query, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from server.src.api_contract import SESSION_ERRORS, STORAGE_ERROR, ValidationResponse, error_response
from server.src.modules.accounts import SessionEvidence, VerifiedAccount, VerifiedSessionResolver
from server.src.modules.mathematics import ProblemKind

from .model import AttemptState, Exercise, PathCheck, PracticeAttempt, StepRevision
from .service import PracticeService


MAX_BIGINT = 9_223_372_036_854_775_807


def _valid_bigint(value: str) -> str:
    if int(value) > MAX_BIGINT:
        raise ValueError("value exceeds PostgreSQL BIGINT")
    return value


PositiveId = Annotated[
    str,
    StringConstraints(pattern=r"^[1-9][0-9]*$", max_length=19),
    AfterValidator(_valid_bigint),
]
StateVersion = Annotated[
    str,
    StringConstraints(pattern=r"^(0|[1-9][0-9]*)$", max_length=19),
    AfterValidator(_valid_bigint),
]
StepPosition = Annotated[int, Field(ge=1, le=2_147_483_647)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateAttemptRequest(RequestModel):
    exercise_id: PositiveId
    client_attempt_key: UUID


class SubmitStepRequest(RequestModel):
    position: StepPosition
    equation_text: Annotated[str, StringConstraints(max_length=1024)]
    client_submission_key: UUID
    expected_state_version: StateVersion


class RemoveLastStepRequest(RequestModel):
    client_submission_key: UUID
    expected_state_version: StateVersion


class RetryCheckRequest(RequestModel):
    expected_state_version: StateVersion


class CreateExerciseRequest(RequestModel):
    exercise_key: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    equation_text: Annotated[str, StringConstraints(min_length=1, max_length=1024)]
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False
    statement: Annotated[str, StringConstraints(max_length=2000)] | None = None


class UpdateExerciseRequest(RequestModel):
    equation_text: Annotated[str, StringConstraints(min_length=1, max_length=1024)]
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False
    statement: Annotated[str, StringConstraints(max_length=2000)] | None = None


class PreviewExerciseRequest(RequestModel):
    equation_text: Annotated[str, StringConstraints(min_length=1, max_length=1024)]
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False


class PreviewExerciseResponse(BaseModel):
    status: str
    reason: str | None = None
    message: str | None = None
    params: dict[str, str | int] = Field(default_factory=dict)
    solution: str | None = None


class StepResponse(BaseModel):
    id: str
    position: int
    revision_number: int
    equation_text: str
    removed: bool


class CheckResponse(BaseModel):
    id: str
    step_id: str
    predecessor_step_id: str | None
    outcome: str
    feedback: str


class CurrentPathResponse(BaseModel):
    step_ids: list[str]
    check_ids: list[str | None]


class AttemptResponse(BaseModel):
    id: str
    original_equation: str
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False
    statement: str | None = None
    state_version: str
    completed: bool
    steps: list[StepResponse]
    checks: list[CheckResponse]
    current_path: CurrentPathResponse

class ExerciseResponse(BaseModel):
    id: str
    exercise_key: str
    equation_text: str
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False
    statement: str | None = None
    author_id: str | None = None
    has_attempt: bool
    completed: bool


class AttemptSummaryResponse(BaseModel):
    id: str
    exercise_id: str
    original_equation: str
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False
    statement: str | None = None
    state_version: str
    completed: bool


RESOURCE_MISSING = error_response("Exercise or owned, visible attempt was not found.")
STATE_CONFLICT = error_response("The request key or current attempt state conflicts with this operation.")


def build_practice_router(
    service: PracticeService, session_resolver: VerifiedSessionResolver
) -> APIRouter:
    router = APIRouter(tags=["practice"], responses={**SESSION_ERRORS, 503: STORAGE_ERROR})

    def require_account(
        method: str,
        session_token: str | None,
        csrf_token: str | None,
    ) -> VerifiedAccount:
        if session_token is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        account = session_resolver.resolve(
            SessionEvidence(session_token, csrf_token, method)
        )
        if account is None or account.id < 1:
            raise HTTPException(status_code=403, detail="Verified session required")
        return account

    def read_account(
        session_token: Annotated[
            str | None, Cookie(alias="mathcdt_session")
        ] = None,
    ) -> int:
        return require_account("GET", session_token, None).id

    def write_account(
        session_token: Annotated[
            str | None, Cookie(alias="mathcdt_session")
        ] = None,
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> int:
        return require_account("POST", session_token, csrf_token).id

    def read_caller(
        session_token: Annotated[
            str | None, Cookie(alias="mathcdt_session")
        ] = None,
    ) -> VerifiedAccount:
        return require_account("GET", session_token, None)

    def write_caller(
        session_token: Annotated[
            str | None, Cookie(alias="mathcdt_session")
        ] = None,
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> VerifiedAccount:
        # The method only selects the CSRF check, so PATCH and DELETE share it.
        return require_account("POST", session_token, csrf_token)

    def read_owner(
        caller: Annotated[VerifiedAccount, Depends(read_caller)],
        owner_id: Annotated[PositiveId | None, Query()] = None,
    ) -> int:
        if owner_id is None:
            return caller.id
        if caller.role not in ("teacher", "admin"):
            raise HTTPException(status_code=403, detail="Role not permitted")
        return int(owner_id)

    @router.post("/attempts", response_model=AttemptResponse, status_code=201,
                 responses={404: RESOURCE_MISSING, 409: STATE_CONFLICT})
    def create_attempt(
        request: CreateAttemptRequest,
        owner_id: Annotated[int, Depends(write_account)],
    ) -> AttemptResponse:
        return _attempt_response(
            service.create_attempt(owner_id, int(request.exercise_id), request.client_attempt_key)
        )

    @router.post(
        "/attempts/{attempt_id}/steps",
        response_model=AttemptResponse,
        status_code=201,
        responses={
            404: RESOURCE_MISSING,
            409: STATE_CONFLICT,
            422: error_response("Step fields or position failed validation.", ValidationResponse),
        },
    )
    def submit_step(
        attempt_id: PositiveId,
        request: SubmitStepRequest,
        owner_id: Annotated[int, Depends(write_account)],
    ) -> AttemptResponse:
        return _attempt_response(
            service.submit_step(
                owner_id,
                int(attempt_id),
                request.position,
                request.equation_text,
                request.client_submission_key,
                int(request.expected_state_version),
            )
        )

    @router.post(
        "/attempts/{attempt_id}/steps/{step_id}/retry-check",
        response_model=AttemptResponse,
        status_code=200,
    )
    def retry_check(
        attempt_id: PositiveId,
        step_id: PositiveId,
        request: RetryCheckRequest,
        owner_id: Annotated[int, Depends(write_account)],
    ) -> AttemptResponse:
        return _attempt_response(
            service.retry_check(
                owner_id,
                int(attempt_id),
                int(step_id),
                int(request.expected_state_version),
            )
        )

    @router.post(
        "/attempts/{attempt_id}/steps/remove-last",
        response_model=AttemptResponse,
        responses={404: RESOURCE_MISSING, 409: STATE_CONFLICT},
    )
    def remove_last_step(
        attempt_id: PositiveId,
        request: RemoveLastStepRequest,
        owner_id: Annotated[int, Depends(write_account)],
    ) -> AttemptResponse:
        return _attempt_response(
            service.remove_last_step(
                owner_id,
                int(attempt_id),
                request.client_submission_key,
                int(request.expected_state_version),
            )
        )

    @router.delete("/attempts/{attempt_id}", status_code=204,
                   responses={404: RESOURCE_MISSING, 409: STATE_CONFLICT})
    def hide_attempt(
        attempt_id: PositiveId,
        owner_id: Annotated[int, Depends(write_account)],
    ) -> Response:
        service.hide_attempt(owner_id, int(attempt_id))
        return Response(status_code=204)

    @router.get("/attempts/{attempt_id}", response_model=AttemptResponse,
                responses={404: RESOURCE_MISSING})
    def resume_attempt(
        attempt_id: PositiveId,
        owner_id: Annotated[int, Depends(read_owner)],
    ) -> AttemptResponse:
        return _attempt_response(service.resume_attempt(owner_id, int(attempt_id)))

    @router.get("/exercises", response_model=list[ExerciseResponse])
    def list_exercises(
        owner_id: Annotated[int, Depends(read_account)],
    ) -> list[ExerciseResponse]:
        return [
            _exercise_response(exercise)
            for exercise in service.list_exercises(owner_id)
        ]

    @router.post("/exercises/preview", response_model=PreviewExerciseResponse)
    def preview_exercise(
        request: PreviewExerciseRequest,
        actor: Annotated[VerifiedAccount, Depends(write_caller)],
    ) -> PreviewExerciseResponse:
        return PreviewExerciseResponse(
            **service.preview_exercise(
                actor,
                request.equation_text,
                problem_kind=request.problem_kind,
                assume_pos=request.assume_pos,
            )
        )

    @router.post("/exercises", response_model=ExerciseResponse, status_code=201)
    def create_exercise(
        request: CreateExerciseRequest,
        actor: Annotated[VerifiedAccount, Depends(write_caller)],
    ) -> ExerciseResponse:
        return _exercise_response(
            service.create_exercise(
                actor,
                request.exercise_key,
                request.equation_text,
                problem_kind=request.problem_kind,
                assume_pos=request.assume_pos,
                statement=request.statement,
            )
        )

    @router.patch("/exercises/{exercise_id}", response_model=ExerciseResponse)
    def update_exercise(
        exercise_id: PositiveId,
        request: UpdateExerciseRequest,
        actor: Annotated[VerifiedAccount, Depends(write_caller)],
    ) -> ExerciseResponse:
        return _exercise_response(
            service.update_exercise(
                actor,
                int(exercise_id),
                request.equation_text,
                problem_kind=request.problem_kind,
                assume_pos=request.assume_pos,
                statement=request.statement,
            )
        )

    @router.delete("/exercises/{exercise_id}", status_code=204)
    def delete_exercise(
        exercise_id: PositiveId,
        actor: Annotated[VerifiedAccount, Depends(write_caller)],
    ) -> Response:
        service.delete_exercise(actor, int(exercise_id))
        return Response(status_code=204)

    @router.get("/attempts", response_model=list[AttemptSummaryResponse])
    def list_attempts(
        owner_id: Annotated[int, Depends(read_owner)],
    ) -> list[AttemptSummaryResponse]:
        return [
            _attempt_summary_response(attempt)
            for attempt in service.list_attempts(owner_id)
        ]
    return router

def _step_response(step: StepRevision) -> StepResponse:
    return StepResponse(
        id=str(step.id),
        position=step.position,
        revision_number=step.revision_number,
        equation_text=step.equation_text,
        removed=step.removed,
    )


def _check_response(check: PathCheck) -> CheckResponse:
    return CheckResponse(
        id=str(check.id),
        step_id=str(check.step_id),
        predecessor_step_id=(
            str(check.predecessor_step_id)
            if check.predecessor_step_id is not None
            else None
        ),
        outcome=check.outcome,
        feedback=check.feedback,
    )


def _attempt_response(state: AttemptState) -> AttemptResponse:
    return AttemptResponse(
        id=str(state.id),
        original_equation=state.original_equation,
        problem_kind=state.problem_kind,
        assume_pos=state.assume_pos,
        statement=state.statement,
        state_version=str(state.state_version),
        completed=state.completed,
        steps=[_step_response(step) for step in state.steps],
        checks=[_check_response(check) for check in state.checks],
        current_path=CurrentPathResponse(
            step_ids=[str(step.id) for step in state.current_path.steps],
            check_ids=[str(check.id) if check else None for check in state.current_path.checks],
        ),
    )

def _exercise_response(exercise: Exercise) -> ExerciseResponse:
    return ExerciseResponse(
        id=str(exercise.id),
        exercise_key=exercise.exercise_key,
        equation_text=exercise.equation_text,
        problem_kind=exercise.problem_kind,
        assume_pos=exercise.assume_pos,
        statement=exercise.statement,
        author_id=str(exercise.author_id) if exercise.author_id is not None else None,
        has_attempt=exercise.has_attempt,
        completed=exercise.completed,
    )


def _attempt_summary_response(
    attempt: PracticeAttempt,
) -> AttemptSummaryResponse:
    return AttemptSummaryResponse(
        id=str(attempt.id),
        exercise_id=str(attempt.exercise_id),
        original_equation=attempt.original_equation,
        problem_kind=attempt.problem_kind,
        assume_pos=attempt.assume_pos,
        statement=attempt.statement,
        state_version=str(attempt.state_version),
        completed=attempt.completed,
    )
