"""Request and response contracts for client-owned AI assignment drafts."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, BeforeValidator, Field, StringConstraints, model_validator

from server.src.modules.adaptation.digest import Confidence, LearnerSegment, ProposalEvidence
from server.src.modules.mathematics import ProblemKind

from .api import PositiveId, PreviewExerciseResponse, RequestModel
from .learner_digest import ExcludedLearner

MAX_DRAFT_ROWS = 100
MAX_BATCH_STUDENTS = 5
MAX_STUDENT_ROWS = 3
MAX_BATCH_ROWS = MAX_BATCH_STUDENTS * MAX_STUDENT_ROWS
Rank = Annotated[int, Field(strict=True, ge=1, le=5)]
Count = Annotated[int, Field(strict=True, ge=1, le=MAX_STUDENT_ROWS)]
SkillKey = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Intent = Annotated[str, StringConstraints(max_length=2000)]


class PlanBatchRequest(RequestModel):
    student_ids: list[PositiveId] = Field(min_length=1, max_length=MAX_DRAFT_ROWS)
    count_per_student: Count = 1
    intent: Intent = ""
    skill_key: SkillKey | None = None
    problem_kind: ProblemKind | None = None
    target_difficulty: Rank | None = None


class DraftRow(RequestModel):
    student_id: PositiveId
    slot: Count
    row_id: str = Field(max_length=21)

    @model_validator(mode="after")
    def check_row_id(self):
        if self.row_id != f"{self.student_id}:{self.slot}":
            raise ValueError("row_id must match student_id and slot")
        return self


class BatchRowSpec(DraftRow):
    skill_key: SkillKey
    problem_kind: ProblemKind
    target_difficulty: Rank
    assume_pos: bool = False
    allow_no_solution: bool = False


class PlanRow(BaseModel):
    spec: BatchRowSpec
    has_difficulty_anchor: bool
    confidence: Confidence
    rationale: str
    evidence: ProposalEvidence


class StudentPlan(BaseModel):
    student_id: PositiveId
    segment: LearnerSegment
    skill_key: SkillKey
    problem_kind: ProblemKind
    target_difficulty: Rank
    count: Count
    confidence: Confidence
    rationale: str
    evidence: ProposalEvidence
    rows: list[PlanRow]


class ExcludedStudent(BaseModel):
    student_id: PositiveId
    exclusion: ExcludedLearner


class PlanBatchResponse(BaseModel):
    intent: Intent
    specs: list[StudentPlan]
    excluded: list[ExcludedStudent]


class GenerateRow(BatchRowSpec):
    hint: Intent = ""


class ExistingDraftRow(DraftRow):
    equation_text: str | None = Field(default=None, max_length=1024)
    problem_kind: ProblemKind
    assume_pos: bool = False


class GenerateBatchRequest(RequestModel):
    rows: list[GenerateRow] = Field(min_length=1, max_length=MAX_BATCH_ROWS)
    draft_rows: list[ExistingDraftRow] = Field(default_factory=list, max_length=MAX_DRAFT_ROWS)
    intent: Intent = ""

    @model_validator(mode="after")
    def check_limits(self):
        new = {row.row_id for row in self.rows}
        existing = {row.row_id for row in self.draft_rows}
        if len(new) != len(self.rows) or len(existing) != len(self.draft_rows):
            raise ValueError("Không được lặp ô trong cùng danh sách.")
        if len({row.student_id for row in self.rows}) > MAX_BATCH_STUDENTS:
            raise ValueError("Mỗi lô sinh tối đa 5 học sinh.")
        if len(new | existing) > MAX_DRAFT_ROWS:
            raise ValueError("Một bản nháp tối đa 100 ô.")
        return self


class BatchExercise(BaseModel):
    equation_text: str
    problem_kind: ProblemKind
    assume_pos: bool
    statement: str | None
    primary_skill_key: str
    target_difficulty: Rank
    difficulty_rank: Rank
    estimated_difficulty: Rank
    anchored_difficulty: Rank | None
    has_difficulty_anchor: bool
    preview: PreviewExerciseResponse


class ReadyRow(BaseModel):
    row_id: str
    status: Literal["ready"] = "ready"
    exercise: BatchExercise


class FailedRow(BaseModel):
    row_id: str
    status: Literal["error"] = "error"
    code: str
    reason: str
    retryable: bool


class GenerateBatchResponse(BaseModel):
    rows: list[Annotated[ReadyRow | FailedRow, Field(discriminator="status")]]


def _parse_due_at(value):
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    if not isinstance(value, datetime):
        raise ValueError("due_at must be an ISO 8601 datetime with a time zone")
    return value


class PublishRow(DraftRow):
    equation_text: str = Field(min_length=1, max_length=1024)
    problem_kind: ProblemKind
    assume_pos: bool = False
    allow_no_solution: bool = False
    statement: str | None = Field(default=None, max_length=2000)
    primary_skill_key: SkillKey
    difficulty_rank: Rank

    @model_validator(mode="after")
    def check_kind(self):
        if self.problem_kind != "equation" and (self.assume_pos or self.allow_no_solution):
            raise ValueError("Các tùy chọn giả thiết dương và vô nghiệm chỉ dùng cho phương trình.")
        return self


class PublishBatchRequest(RequestModel):
    batch_key: UUID
    rows: list[PublishRow] = Field(min_length=1, max_length=MAX_DRAFT_ROWS)
    due_at: Annotated[AwareDatetime, BeforeValidator(_parse_due_at)]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def check_limits(self):
        # Unique row IDs tied to slots 1–3 also enforce the per-student limit.
        if len({row.row_id for row in self.rows}) != len(self.rows):
            raise ValueError("Không được lặp ô khi giao bài.")
        return self
