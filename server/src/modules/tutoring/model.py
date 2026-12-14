"""Domain values for saved tutoring requests, exchanges, and selected work."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal, get_args
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from server.src.modules.mathematics import MAX_STACK_LINE_CHARS, ProblemKind
from server.src.modules.practice.model import PathCheck, StepRevision


MAX_BIGINT = 9_223_372_036_854_775_807
MAX_REQUEST_TEXT = 2000

HelpLevel = Literal["concept", "hint", "worked_step", "full_solution"]
Presentation = Literal["standard", "simpler", "different_explanation", "example"]
ExchangeStatus = Literal["pending", "published", "failed", "rejected", "stale"]
AssistanceType = HelpLevel | Literal["clarification"]
RootSource = Literal["original", "selected", "predecessor"]
JsonObject = dict[str, Any]

MAX_RESPONSE_TEXT = 4000
MAX_TRANSFORMATIONS = 12


def _nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("text must not be blank")
    return value


EquationText = Annotated[
    str, Field(min_length=1, max_length=MAX_STACK_LINE_CHARS), AfterValidator(_nonblank),
]


class WorkedSequence(BaseModel):
    """Declared equations; mathematical validity is checked by the policy."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, revalidate_instances="always")

    target: Literal["current", "example"]
    root: EquationText
    equations: Annotated[list[EquationText], Field(max_length=MAX_TRANSFORMATIONS)]


class CandidateResponse(BaseModel):
    """Strict text-only provider schema; parsing alone never authorizes publication."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, revalidate_instances="always")

    kind: Literal["answer", "clarification"]
    assistance_type: AssistanceType
    message: Annotated[str, Field(min_length=1, max_length=MAX_RESPONSE_TEXT), AfterValidator(_nonblank)]
    worked_sequences: Annotated[list[WorkedSequence], Field(max_length=1)]


class TutoringNotFound(LookupError):
    """The owned attempt, revision, or exchange does not exist."""


class TutoringConflict(ValueError):
    """The request conflicts with committed tutoring or practice state."""


class TutoringAccessDenied(PermissionError):
    """The initiating session is no longer authorized; return no private data."""


class TutoringFailure(RuntimeError):
    """Safe workflow failure; exchange metadata is included only after commit."""

    def __init__(self, code: str, *, exchange_id: int | None = None, status: ExchangeStatus | None = None):
        super().__init__("Chưa thể trả lời yêu cầu gia sư. Vui lòng kiểm tra trạng thái hoặc thử lại sau.")
        self.code = code
        self.exchange_id = exchange_id
        self.status = status


def _valid_number(value: int, name: str, minimum: int) -> None:
    if type(value) is not int or not minimum <= value <= MAX_BIGINT:
        raise ValueError(f"{name} must be an integer from {minimum} to {MAX_BIGINT}")


@dataclass(frozen=True)
class TutoringRequest:
    """Normalized request values; equality includes the expected practice version."""

    selected_step_id: int | None
    question: str
    help_level: HelpLevel
    expected_state_version: int
    client_request_key: UUID | str
    reasoning: str | None = None
    presentation: Presentation = "standard"
    parent_exchange_id: int | None = None

    def __post_init__(self) -> None:
        if self.selected_step_id is not None:
            _valid_number(self.selected_step_id, "selected_step_id", 1)
        if self.parent_exchange_id is not None:
            _valid_number(self.parent_exchange_id, "parent_exchange_id", 1)
        _valid_number(self.expected_state_version, "expected_state_version", 0)

        if not isinstance(self.question, str):
            raise ValueError("question must be text")
        question = self.question.strip()
        if not 1 <= len(question) <= MAX_REQUEST_TEXT:
            raise ValueError("question must contain 1 to 2000 characters")

        reasoning = self.reasoning
        if reasoning is not None:
            if not isinstance(reasoning, str):
                raise ValueError("reasoning must be text or null")
            reasoning = reasoning.strip() or None
            if reasoning is not None and len(reasoning) > MAX_REQUEST_TEXT:
                raise ValueError("reasoning must contain at most 2000 characters")

        if self.help_level not in get_args(HelpLevel):
            raise ValueError("unknown help level")
        if self.presentation not in get_args(Presentation):
            raise ValueError("unknown presentation")
        if self.presentation == "example" and self.help_level not in ("concept", "hint"):
            raise ValueError("example presentation requires concept or hint permission")
        if not isinstance(self.client_request_key, (UUID, str)):
            raise ValueError("client_request_key must be a UUID")
        try:
            key = UUID(str(self.client_request_key))
        except ValueError as error:
            raise ValueError("client_request_key must be a UUID") from error

        object.__setattr__(self, "question", question)
        object.__setattr__(self, "reasoning", reasoning)
        object.__setattr__(self, "client_request_key", key)


@dataclass(frozen=True)
class TutoringExchange:
    """One persisted exchange; field names match migration 002's columns."""

    id: int
    attempt_id: int
    client_request_key: UUID
    selected_step_id: int | None
    check_id: int | None
    parent_exchange_id: int | None
    attempt_state_version: int
    context_manifest: JsonObject
    question: str
    student_reasoning: str | None
    help_level: HelpLevel
    presentation: Presentation
    status: ExchangeStatus
    published_response: JsonObject | None
    published_assistance: AssistanceType | None
    model_id: str
    prompt_version: str
    policy_version: str
    returned_model_version: str | None
    usage: JsonObject | None
    latency_ms: int | None
    failure_code: str | None
    created_at: datetime
    expires_at: datetime
    finished_at: datetime | None
    published_at: datetime | None

    @property
    def request(self) -> TutoringRequest:
        return TutoringRequest(
            selected_step_id=self.selected_step_id,
            question=self.question,
            help_level=self.help_level,
            expected_state_version=self.attempt_state_version,
            client_request_key=self.client_request_key,
            reasoning=self.student_reasoning,
            presentation=self.presentation,
            parent_exchange_id=self.parent_exchange_id,
        )


@dataclass(frozen=True)
class TutoringContext:
    """Internal saved-work DTO, not a provider payload or context-building policy."""

    request: TutoringRequest
    original_equation: str
    selected_equation: str
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False
    # Display-only problem statement; text context is not yet processed or verified by STACK.
    statement: str | None = None
    previous_equation: str | None = None
    selected_check: PathCheck | None = None
    earlier_steps: tuple[StepRevision, ...] = ()
    earlier_checks: tuple[PathCheck | None, ...] = ()
    path_to_predecessor_valid: bool | None = None
    path_to_selected_valid: bool | None = None
    worked_step_root: str | None = None
    worked_step_root_source: RootSource | None = None
    ancestor_exchanges: tuple[TutoringExchange, ...] = ()
    omitted_earlier_step_count: int = 0
    omitted_exchange_count: int = 0


@dataclass(frozen=True)
class TutoringExchangeView:
    """Internal read model; the API must project public fields explicitly."""

    exchange: TutoringExchange
    historical: bool


@dataclass(frozen=True)
class TutoringHistory:
    attempt_id: int
    state_version: int
    completed: bool
    exchanges: tuple[TutoringExchangeView, ...]
    support_suggestion: tuple[Literal["concept", "hint"], str] | None = None

    @property
    def has_published_tutoring(self) -> bool:
        return any(
            view.exchange.status == "published"
            and view.exchange.published_assistance not in (None, "clarification")
            for view in self.exchanges
        )

    @property
    def completed_without_tutoring(self) -> bool:
        return self.completed and not self.has_published_tutoring


@dataclass(frozen=True)
class TutoringAskResult:
    exchange: TutoringExchangeView
    replayed: bool
    has_published_tutoring: bool
    completed_without_tutoring: bool
