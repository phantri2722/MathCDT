"""The refine request, checked patch and strict interpretation schema."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from server.src.modules.adaptation.digest import LearnerSegment
from server.src.modules.mathematics import ProblemKind
from server.src.modules.mathematics.stack_v1 import MAX_STACK_EQUATION_CHARS

from .api import PositiveId, RequestModel
from .batch_model import MAX_DRAFT_ROWS, BatchRowSpec, Count, GenerateRow, PlanRow, Rank, SkillKey

MAX_REFINE_BODY_BYTES = 65_536
MAX_CHAT_TURNS = 6
Instruction = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Revision = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
RowId = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,18}:[1-3]$")]


class AllScope(RequestModel):
    type: Literal["all"]


class StudentScope(RequestModel):
    type: Literal["student_ids"]
    student_ids: list[PositiveId] = Field(min_length=1, max_length=MAX_DRAFT_ROWS)


class RowScope(RequestModel):
    type: Literal["row_ids"]
    row_ids: list[RowId] = Field(min_length=1, max_length=MAX_DRAFT_ROWS)


RefineScope = Annotated[AllScope | StudentScope | RowScope, Field(discriminator="type")]


class RefineDraftRow(BatchRowSpec):
    segment: LearnerSegment
    equation_text: str | None = Field(default=None, max_length=MAX_STACK_EQUATION_CHARS)


class RefineInstruction(RequestModel):
    instruction: Instruction
    scope: RefineScope


TurnCount = Annotated[int, Field(strict=True, ge=0, le=MAX_DRAFT_ROWS)]


class RefineTurnOutcome(RequestModel):
    regenerated: TurnCount
    added: TurnCount
    removed: TurnCount
    failed: TurnCount


class RefineChatTurn(RefineInstruction):
    outcome: RefineTurnOutcome | None = None


class RefineBatchRequest(RefineInstruction):
    draft: list[RefineDraftRow] = Field(min_length=1, max_length=MAX_DRAFT_ROWS)
    draft_revision: Revision
    history: list[RefineChatTurn] = Field(default_factory=list, max_length=MAX_CHAT_TURNS)

    @model_validator(mode="after")
    def check_draft(self):
        if len({row.row_id for row in self.draft}) != len(self.draft):
            raise ValueError("Không được lặp ô trong bản nháp.")
        segments = {}
        for row in self.draft:
            if segments.setdefault(row.student_id, row.segment) != row.segment:
                raise ValueError("Các ô của một học sinh phải có cùng nhóm.")
        return self


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Alias = Annotated[str, StringConstraints(min_length=1, max_length=24)]
Hint = Annotated[str, StringConstraints(max_length=300)]


class SelectAll(StrictModel):
    type: Literal["all"]


class SelectStudents(StrictModel):
    type: Literal["students"]
    aliases: list[Alias] = Field(min_length=1, max_length=MAX_DRAFT_ROWS)


class SelectRows(StrictModel):
    type: Literal["rows"]
    aliases: list[Alias] = Field(min_length=1, max_length=MAX_DRAFT_ROWS)


class SelectSegment(StrictModel):
    type: Literal["segment"]
    segment: LearnerSegment


Selector = Annotated[SelectAll | SelectStudents | SelectRows | SelectSegment, Field(discriminator="type")]
StudentSelector = Annotated[SelectAll | SelectStudents | SelectSegment, Field(discriminator="type")]


class Keep(StrictModel):
    op: Literal["keep"]
    selector: Selector


class Remove(StrictModel):
    op: Literal["remove"]
    selector: Selector


class GenerateOptions(StrictModel):
    skill_key: SkillKey | None = None
    kind: ProblemKind | None = None
    target_difficulty: Rank | None = None
    hint: Hint = ""


class Regenerate(GenerateOptions):
    op: Literal["regenerate"]
    selector: Selector
    difficulty_delta: Annotated[int, Field(ge=-4, le=4)] | None = None

    @model_validator(mode="after")
    def check_difficulty(self):
        if self.target_difficulty is not None and self.difficulty_delta is not None:
            raise ValueError("Chỉ được chọn mức đích hoặc số mức thay đổi.")
        return self


class Add(GenerateOptions):
    op: Literal["add"]
    selector: StudentSelector
    count: Count


InterpretationOperation = Annotated[Keep | Remove | Regenerate | Add, Field(discriminator="op")]


class BatchInterpretation(StrictModel):
    operations: list[InterpretationOperation] = Field(max_length=2 * MAX_DRAFT_ROWS)


class RefineExistingRow(BaseModel):
    op: Literal["keep", "remove"]
    row_id: RowId


class RefineGenerateRow(PlanRow):
    op: Literal["regenerate", "add"]
    spec: GenerateRow


class RefineBatchResponse(BaseModel):
    draft_revision: Revision
    operations: list[Annotated[RefineExistingRow | RefineGenerateRow, Field(discriminator="op")]]
    history_turn: RefineChatTurn
