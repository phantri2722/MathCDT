"""Authenticated tutor HTTP boundary, registered by the application factory."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from server.src.api_contract import ValidationIssue, error_response
from server.src.modules.accounts import SessionEvidence, VerifiedSessionResolver
from server.src.modules.practice.api import PositiveId, StateVersion

from .context import TutoringContextTooLarge
from .model import (
    MAX_BIGINT, AssistanceType, CandidateResponse, ExchangeStatus, HelpLevel, Presentation,
    TutoringAccessDenied, TutoringConflict, TutoringExchangeView, TutoringFailure,
    TutoringNotFound, TutoringRequest,
)
from .service import TutoringService


class CreateExchangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_step_id: PositiveId | None
    question: str = Field(min_length=1, max_length=2000)
    reasoning: str | None = Field(default=None, max_length=2000)
    help_level: HelpLevel
    presentation: Presentation = "standard"
    parent_exchange_id: PositiveId | None = None
    expected_state_version: StateVersion
    client_request_key: UUID

    @field_validator("question", "reasoning", mode="before")
    @classmethod
    def normalize_text(cls, value, info):
        if isinstance(value, str):
            value = value.strip()
            if info.field_name == "reasoning" and not value:
                return None
        return value

    @model_validator(mode="after")
    def validate_permission(self):
        self.to_domain()
        return self

    def to_domain(self) -> TutoringRequest:
        return TutoringRequest(
            selected_step_id=int(self.selected_step_id) if self.selected_step_id is not None else None,
            question=self.question, reasoning=self.reasoning, help_level=self.help_level,
            presentation=self.presentation,
            parent_exchange_id=int(self.parent_exchange_id) if self.parent_exchange_id is not None else None,
            expected_state_version=int(self.expected_state_version), client_request_key=self.client_request_key,
        )


class ExchangeResponse(BaseModel):
    exchange_id: str
    attempt_id: str
    client_request_key: UUID
    selected_step_id: str | None
    check_id: str | None
    parent_exchange_id: str | None
    attempt_state_version: str
    question: str
    reasoning: str | None
    help_level: HelpLevel
    presentation: Presentation
    status: ExchangeStatus
    historical: bool
    published_response: CandidateResponse | None
    published_assistance: AssistanceType | None
    failure_code: str | None
    created_at: datetime
    expires_at: datetime
    finished_at: datetime | None
    published_at: datetime | None


class SupportSuggestionResponse(BaseModel):
    help_level: Literal["concept", "hint"]
    label: str
    attempt_state_version: str


class ExchangeHistoryResponse(BaseModel):
    attempt_id: str
    has_published_tutoring: bool
    completed_without_tutoring: bool
    exchanges: list[ExchangeResponse]
    support_suggestion: SupportSuggestionResponse | None = None


class TutoringErrorDetail(BaseModel):
    code: str
    message: str
    exchange_id: str | None = None
    status: ExchangeStatus | None = None


class TutoringErrorResponse(BaseModel):
    detail: TutoringErrorDetail


class TutoringValidationResponse(BaseModel):
    detail: TutoringErrorDetail | list[ValidationIssue]


TUTORING_ERRORS = {
    401: error_response("Session cookie is missing.", TutoringErrorResponse),
    403: error_response("Session or CSRF verification failed, or access was revoked.", TutoringErrorResponse),
    404: error_response("Owned attempt or exchange was not found.", TutoringErrorResponse),
    503: error_response("Session, storage, or tutoring provider is unavailable.", TutoringErrorResponse),
}


_FAILURE_HTTP = {
    "provider_quota": 429, "provider_timeout": 504,
    "stale_context": 409, "request_expired": 409,
    "provider_configuration": 503, "provider_access": 503,
    "provider_unavailable": 503, "storage_unavailable": 503,
    "empty_response": 502, "blocked_response": 502, "truncated_response": 502,
    "malformed_response": 502, "policy_rejected": 502, "access_revoked": 403,
}


def _http_error(status_code, code, message, **metadata):
    return HTTPException(
        status_code=status_code, detail={"code": code, "message": message, **metadata},
        headers={"Cache-Control": "no-store"},
    )


def _business_http_error(error):
    """One safe mapping for the standalone router and application handlers."""
    if isinstance(error, TutoringAccessDenied):
        return _http_error(403, "access_revoked", "Phiên truy cập không còn hợp lệ.")
    if isinstance(error, TutoringNotFound):
        return _http_error(404, "tutoring_not_found", "Không tìm thấy dữ liệu gia sư.")
    if isinstance(error, TutoringConflict):
        return _http_error(409, "tutoring_conflict", "Yêu cầu xung đột với trạng thái đã lưu.")
    if isinstance(error, TutoringContextTooLarge):
        return _http_error(422, "context_too_large", "Ngữ cảnh vượt giới hạn cho phép.")
    if isinstance(error, TutoringFailure):
        code = error.code if error.code in _FAILURE_HTTP else "provider_unavailable"
        metadata = {}
        if error.exchange_id is not None and error.status is not None:
            metadata = {"exchange_id": str(error.exchange_id), "status": error.status}
        return _http_error(
            _FAILURE_HTTP[code], code,
            "Chưa thể trả lời. Vui lòng kiểm tra trạng thái hoặc thử lại sau.", **metadata,
        )
    return _http_error(503, "provider_unavailable", "Chưa thể trả lời yêu cầu gia sư.")


async def tutoring_exception_handler(_request: Request, error: Exception) -> JSONResponse:
    mapped = _business_http_error(error)
    return JSONResponse(status_code=mapped.status_code, content={"detail": mapped.detail}, headers=mapped.headers)


def _call_service(operation):
    """Keep independently mounted routers safe without requiring app handlers."""
    try:
        return operation()
    except (TutoringAccessDenied, TutoringNotFound, TutoringConflict, TutoringContextTooLarge, TutoringFailure) as error:
        raise _business_http_error(error) from None


def _exchange_response(view: TutoringExchangeView) -> ExchangeResponse:
    row = view.exchange
    def identifier(value):
        return None if value is None else str(value)

    published = row.status == "published"
    return ExchangeResponse(
        exchange_id=str(row.id), attempt_id=str(row.attempt_id), client_request_key=row.client_request_key,
        selected_step_id=identifier(row.selected_step_id), check_id=identifier(row.check_id),
        parent_exchange_id=identifier(row.parent_exchange_id), attempt_state_version=str(row.attempt_state_version),
        question=row.question, reasoning=row.student_reasoning, help_level=row.help_level,
        presentation=row.presentation, status=row.status, historical=view.historical,
        published_response=CandidateResponse.model_validate(row.published_response) if published else None,
        published_assistance=row.published_assistance if published else None,
        failure_code=row.failure_code, created_at=row.created_at, expires_at=row.expires_at,
        finished_at=row.finished_at, published_at=row.published_at,
    )


SessionBinding = tuple[int, Callable[[], bool]]


def build_tutoring_router(service: TutoringService, session_resolver: VerifiedSessionResolver) -> APIRouter:
    router = APIRouter(
        prefix="/practice/attempts/{attempt_id}/tutoring/exchanges",
        tags=["tutoring"],
        responses=TUTORING_ERRORS,
    )

    def bind_session(method, session_token, csrf_token) -> SessionBinding:
        if not session_token:
            raise _http_error(401, "authentication_required", "Vui lòng đăng nhập.")
        if method == "POST" and not csrf_token:
            raise _http_error(403, "verified_session_required", "Yêu cầu xác thực phiên và CSRF hợp lệ.")
        evidence = SessionEvidence(session_token, csrf_token, method)
        try:
            account = session_resolver.resolve(evidence)
        except Exception:
            raise _http_error(503, "session_unavailable", "Chưa thể xác thực phiên truy cập.") from None
        if account is None or type(account.id) is not int or not 1 <= account.id <= MAX_BIGINT:
            raise _http_error(403, "verified_session_required", "Yêu cầu phiên truy cập đã xác thực.")
        owner_id = account.id

        def reauthorize():
            try:
                current = session_resolver.resolve(evidence)
                return current is not None and type(current.id) is int and current.id == owner_id
            except Exception:
                return False

        return owner_id, reauthorize

    def write_session(
        session_token: Annotated[str | None, Cookie(alias="mathcdt_session")] = None,
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> SessionBinding:
        return bind_session("POST", session_token, csrf_token)

    def read_session(
        session_token: Annotated[str | None, Cookie(alias="mathcdt_session")] = None,
    ) -> SessionBinding:
        return bind_session("GET", session_token, None)

    @router.post("", response_model=ExchangeResponse, status_code=201, responses={
        200: {"model": ExchangeResponse, "description": "Previously saved terminal exchange."},
        201: {"description": "Newly published exchange."},
        202: {"model": ExchangeResponse, "description": "Replay of a pending exchange."},
        409: error_response("Request key, context, or exchange state conflicts.", TutoringErrorResponse),
        422: error_response("Request fields or tutoring context failed validation.", TutoringValidationResponse),
        429: error_response("Tutoring provider quota was exceeded.", TutoringErrorResponse),
        502: error_response("Tutoring provider output could not be published.", TutoringErrorResponse),
        504: error_response("Tutoring provider timed out.", TutoringErrorResponse),
    })
    def create_exchange(
        attempt_id: PositiveId, request: CreateExchangeRequest, response: Response,
        session: Annotated[SessionBinding, Depends(write_session)],
    ):
        owner_id, reauthorize = session
        result = _call_service(lambda: service.ask(
            owner_id, int(attempt_id), request.to_domain(), reauthorize=reauthorize,
        ))
        response.status_code = 202 if result.exchange.exchange.status == "pending" else 200 if result.replayed else 201
        response.headers["Cache-Control"] = "no-store"
        return _exchange_response(result.exchange)

    @router.get("", response_model=ExchangeHistoryResponse, response_model_exclude_unset=True)
    def list_exchanges(
        attempt_id: PositiveId, response: Response,
        session: Annotated[SessionBinding, Depends(read_session)],
    ):
        owner_id, reauthorize = session
        history = _call_service(lambda: service.list_exchanges(
            owner_id, int(attempt_id), reauthorize=reauthorize,
        ))
        response.headers["Cache-Control"] = "no-store"
        suggestion = {}
        if history.support_suggestion:
            help_level, label = history.support_suggestion
            suggestion["support_suggestion"] = SupportSuggestionResponse(
                help_level=help_level, label=label, attempt_state_version=str(history.state_version),
            )
        return ExchangeHistoryResponse(
            attempt_id=str(history.attempt_id), has_published_tutoring=history.has_published_tutoring,
            completed_without_tutoring=history.completed_without_tutoring,
            exchanges=[_exchange_response(view) for view in history.exchanges],
            **suggestion,
        )

    @router.get("/{exchange_id}", response_model=ExchangeResponse)
    def get_exchange(
        attempt_id: PositiveId, exchange_id: PositiveId, response: Response,
        session: Annotated[SessionBinding, Depends(read_session)],
    ):
        owner_id, reauthorize = session
        view = _call_service(lambda: service.get_exchange(
            owner_id, int(attempt_id), int(exchange_id), reauthorize=reauthorize,
        ))
        response.headers["Cache-Control"] = "no-store"
        return _exchange_response(view)

    return router
