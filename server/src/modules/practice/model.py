"""Practice domain entities."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from server.src.modules.mathematics import CheckStatus, ProblemKind

ExerciseVisibility = Literal["public", "assigned"]


@dataclass(frozen=True)
class PracticeAttempt:
    id: int
    exercise_id: int
    original_equation: str
    state_version: int
    completed: bool
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False
    # Display-only problem statement; text context is not yet processed or graded by STACK.
    statement: str | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True)
class StepRevision:
    id: int
    position: int
    revision_number: int
    equation_text: str
    removed: bool = False


@dataclass(frozen=True)
class PathCheck:
    id: int
    step_id: int
    predecessor_step_id: int | None
    outcome: CheckStatus
    feedback: str = ""
    is_terminal: bool = False


@dataclass(frozen=True)
class PathEvaluation:
    steps: tuple[StepRevision, ...]
    checks: tuple[PathCheck | None, ...]
    completed: bool


@dataclass(frozen=True)
class AttemptState:
    id: int
    original_equation: str
    state_version: int
    completed: bool
    steps: tuple[StepRevision, ...]
    checks: tuple[PathCheck, ...]
    current_path: PathEvaluation
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False
    # Display-only problem statement; text context is not yet processed or graded by STACK.
    statement: str | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True)
class Exercise:
    id: int
    exercise_key: str
    equation_text: str
    has_attempt: bool
    completed: bool
    author_id: int | None = None
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False
    # Display-only problem statement; text context is not yet processed or graded by STACK.
    statement: str | None = None
    updated_at: datetime | None = None
    visibility: ExerciseVisibility = "public"
    difficulty_rank: int | None = None
    primary_skill_key: str | None = None
    primary_skill_name: str | None = None


@dataclass(frozen=True)
class SkillSummary:
    id: int
    skill_key: str
    name_vi: str
    description_vi: str | None = None


@dataclass(frozen=True)
class ExerciseAssignment:
    id: int
    exercise_id: int
    exercise_key: str
    equation_text: str
    problem_kind: ProblemKind
    assume_pos: bool
    statement: str | None
    visibility: ExerciseVisibility
    student_id: int
    student_email: str
    assigned_by: int | None
    assigned_by_email: str | None
    note: str | None
    due_at: datetime | None
    assigned_at: datetime
    has_attempt: bool
    completed: bool
    open_attempt_id: int | None = None
    completed_attempt_id: int | None = None