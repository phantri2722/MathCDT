"""Private inputs and outputs for the adaptation engine."""

from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction

from server.src.modules.mathematics import ProblemKind
from server.src.modules.practice.model import Exercise, PathCheck, StepRevision


TEACHING_ASSISTANCE = ("concept", "hint", "worked_step", "full_solution")


@dataclass(frozen=True)
class Skill:
    key: str
    name_vi: str


@dataclass(frozen=True)
class ExerciseMetadata:
    difficulty: int | None = None
    skills: tuple[Skill, ...] = ()
    primary_key: str | None = None

    @property
    def primary_skill(self) -> Skill | None:
        if len(self.skills) == 1:
            return self.skills[0]
        return next((skill for skill in self.skills if skill.key == self.primary_key), None)


@dataclass(frozen=True)
class ErrorMatch:
    skill_key: str
    pattern_key: str
    revision: int
    label_vi: str
    explanation_vi: str


@dataclass(frozen=True)
class CheckedRevision:
    check: PathCheck
    checked_at: datetime
    state_version: int | None
    error: ErrorMatch | None = None


@dataclass(frozen=True)
class PublishedHelp:
    id: int
    assistance: str
    published_at: datetime
    state_version: int
    selected_step_id: int | None
    selected_check_id: int | None


@dataclass(frozen=True)
class AttemptEvidence:
    id: int
    exercise_id: int
    original_equation: str
    updated_at: datetime
    metadata: ExerciseMetadata
    steps: tuple[StepRevision, ...] = ()
    checks: tuple[CheckedRevision, ...] = ()
    help: tuple[PublishedHelp, ...] = ()
    problem_kind: ProblemKind = "equation"
    assume_pos: bool = False


@dataclass(frozen=True)
class EvidenceSnapshot:
    snapshot_at: datetime
    attempts: tuple[AttemptEvidence, ...]


@dataclass(frozen=True)
class RecommendationInputs:
    evidence: EvidenceSnapshot
    exercises: tuple[Exercise, ...]
    metadata: dict[int, ExerciseMetadata]


@dataclass(frozen=True)
class AttemptFacts:
    attempt: AttemptEvidence
    completed: bool
    eligible: bool
    valid_prefix: tuple[tuple[StepRevision, PathCheck], ...]
    blocking: CheckedRevision | None
    error: ErrorMatch | None


@dataclass(frozen=True)
class Observation:
    attempt_id: int
    at: datetime
    check_id: int | None = None
    exchange_id: int | None = None
    pattern_revision: int | None = None


@dataclass(frozen=True)
class Samples:
    sources: tuple[Observation, ...]

    @property
    def count(self) -> int:
        return len(self.sources)

    @property
    def latest(self) -> Observation | None:
        return max(self.sources, key=lambda row: (
            row.at, row.check_id or 0, row.exchange_id or 0, row.attempt_id,
        ), default=None)


@dataclass(frozen=True)
class MasterySummary:
    positive: Samples
    negative: Samples

    @property
    def count(self) -> int:
        return self.positive.count + self.negative.count

    @property
    def score(self) -> Fraction:
        return Fraction(1 + self.positive.count, 2 + self.count)

    @property
    def latest(self) -> Observation | None:
        return Samples(self.positive.sources + self.negative.sources).latest


@dataclass(frozen=True)
class ErrorSummary(Samples):
    pass


@dataclass(frozen=True)
class StrategySummary(Samples):
    pass


@dataclass(frozen=True)
class OutcomeSummary:
    eligible: Samples
    successful: Samples

    @property
    def rate(self) -> Fraction | None:
        return Fraction(self.successful.count, self.eligible.count) if self.eligible.count else None


@dataclass(frozen=True)
class PerformanceSummary:
    without_published_help: OutcomeSummary
    with_published_help: OutcomeSummary


@dataclass(frozen=True)
class SupportSummary:
    offered: Samples
    follow_ups: OutcomeSummary


@dataclass(frozen=True)
class LearnerProfile:
    snapshot_at: datetime
    mastery: dict[str, MasterySummary]
    errors: dict[tuple[str, str], ErrorSummary]
    strategies: dict[tuple[str, str], StrategySummary]
    performance: dict[str, PerformanceSummary]
    support: dict[tuple[str, str], SupportSummary]
    model_version: int = 1
