"""Evidence summaries for staff choosing practice for a learner."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from typing import Literal

from server.src.modules.mathematics import ProblemKind

from .model import (
    AttemptEvidence, AttemptFacts, EvidenceSnapshot, LearnerProfile, MasterySummary, Samples, TEACHING_ASSISTANCE,
)
from .policy import latest_helped_attempt, support_dependent_skills
from .service import build_learner_profile, derive_attempt_facts


DIGEST_WINDOW = timedelta(days=30)
LAPSED_AFTER = timedelta(days=14)
WEAK_MIN_INDEPENDENT_ATTEMPTS = 4
WEAK_MAX_COMPLETION_RATE = Fraction(40, 100)
ADVANCED_MIN_COMPLETED_ATTEMPTS = 6
ADVANCED_MIN_DIFFICULTY = 2
ADVANCED_MIN_COMPLETION_RATE = Fraction(85, 100)
ADVANCED_MIN_SUCCESSFUL_SKILLS = 2
MEDIUM_MIN_CONSISTENT_ATTEMPTS = 2
HIGH_MIN_CONSISTENT_ATTEMPTS = 5

LearnerSegment = Literal["cold_start", "lapsed", "support_dependent", "weak", "advanced", "developing"]
Confidence = Literal["low", "medium", "high"]
DifficultyAnchor = Literal["weak", "indirect", "direct"]


@dataclass(frozen=True)
class AttemptSummary:
    exercise_id: int
    problem_kind: ProblemKind
    difficulty: int | None
    assume_pos: bool
    skill_key: str | None
    at: datetime


@dataclass(frozen=True)
class AssignmentDeadline:
    assignment_id: int
    exercise_id: int
    equation_text: str
    due_at: datetime


@dataclass(frozen=True)
class CompletionStats:
    eligible: int
    completed: int

    @property
    def rate(self) -> Fraction | None:
        return Fraction(self.completed, self.eligible) if self.eligible else None


@dataclass(frozen=True)
class ErrorDigest:
    code: str
    label: str
    sample_count: int
    latest_at: datetime


@dataclass(frozen=True)
class SkillDigest:
    key: str
    name_vi: str
    mastery: MasterySummary
    errors: tuple[ErrorDigest, ...]
    latest_at: datetime | None


@dataclass(frozen=True)
class SupportDigest:
    reference: AttemptSummary
    offered_count: int
    sample_count: int


@dataclass(frozen=True)
class LearnerDigest:
    as_of: datetime
    segment: LearnerSegment
    latest_attempt: AttemptSummary | None
    attempt_count: int
    recent_attempt_count: int
    without_published_help: CompletionStats
    with_published_help: CompletionStats
    skills: tuple[SkillDigest, ...]
    support: SupportDigest | None
    overdue: tuple[AssignmentDeadline, ...]


def _summarize_attempt(attempt: AttemptEvidence) -> AttemptSummary:
    primary = attempt.metadata.primary_skill
    return AttemptSummary(
        attempt.exercise_id, attempt.problem_kind, attempt.metadata.difficulty, attempt.assume_pos,
        primary.key if primary else None, attempt.updated_at.astimezone(timezone.utc),
    )


def _select_segment(
    latest: AttemptSummary | None, as_of: datetime, support: SupportDigest | None,
    independent: CompletionStats, has_errors: bool, advanced_completions: int, successful_skills: int,
) -> LearnerSegment:
    if latest is None:
        return "cold_start"
    if as_of - latest.at > LAPSED_AFTER:
        return "lapsed"
    if support is not None:
        return "support_dependent"
    if (independent.eligible >= WEAK_MIN_INDEPENDENT_ATTEMPTS
            and independent.rate <= WEAK_MAX_COMPLETION_RATE and has_errors):
        return "weak"
    if (advanced_completions >= ADVANCED_MIN_COMPLETED_ATTEMPTS
            and independent.rate >= ADVANCED_MIN_COMPLETION_RATE
            and successful_skills >= ADVANCED_MIN_SUCCESSFUL_SKILLS):
        return "advanced"
    return "developing"


def _skill_digests(
    profile: LearnerProfile, facts: tuple[AttemptFacts, ...], recent: tuple[AttemptFacts, ...],
    start: datetime, as_of: datetime,
) -> tuple[SkillDigest, ...]:
    def in_window(samples):
        return Samples(tuple(row for row in samples.sources if start <= row.at <= as_of))

    recent_keys = {skill.key for row in recent for skill in row.attempt.metadata.skills}
    errors = defaultdict(list)
    matches = {
        (row.attempt.id, row.blocking.check.id): row.error
        for row in facts if row.error is not None
    }
    error_attempts = defaultdict(set)
    for (key, code), summary in profile.errors.items():
        samples = in_window(summary)
        latest = samples.latest
        if latest is not None:
            match = matches[latest.attempt_id, latest.check_id]
            errors[key].append(ErrorDigest(code, match.label_vi, samples.count, latest.at))
            error_attempts[key].update(row.attempt_id for row in samples.sources)

    observed = {skill.key: skill.name_vi for row in facts for skill in row.attempt.metadata.skills}
    skills = []
    for key in recent_keys | errors.keys() | profile.mastery.keys():
        mastery = profile.mastery.get(key, MasterySummary(Samples(()), Samples(())))
        mastery = MasterySummary(in_window(mastery.positive), in_window(mastery.negative))
        if key not in recent_keys and not errors[key] and not mastery.count:
            continue
        latest = max(
            [item.latest_at for item in errors[key]] + ([mastery.latest.at] if mastery.latest else []),
            default=None,
        )
        skills.append(SkillDigest(
            key, observed[key], mastery,
            tuple(sorted(errors[key], key=lambda item: (-item.sample_count, item.code))),
            latest,
        ))
    return tuple(sorted(skills, key=lambda skill: (
        -len(error_attempts[skill.key]), skill.mastery.score,
        skill.latest_at is None, as_of - skill.latest_at if skill.latest_at else timedelta(), skill.key,
    )))


def build_learner_digest(
    evidence: EvidenceSnapshot, deadlines: tuple[AssignmentDeadline, ...] = (),
) -> LearnerDigest:
    as_of = evidence.snapshot_at.astimezone(timezone.utc)
    start = as_of - DIGEST_WINDOW
    facts = tuple(derive_attempt_facts(attempt) for attempt in evidence.attempts)
    recent = tuple(row for row in facts if start <= row.attempt.updated_at <= as_of)
    latest = max(evidence.attempts, key=lambda attempt: (attempt.updated_at, attempt.id), default=None)
    latest = _summarize_attempt(latest) if latest is not None else None

    independent, assisted = [], []
    for row in recent:
        if row.eligible:
            helped = any(item.assistance in TEACHING_ASSISTANCE for item in row.attempt.help)
            (assisted if helped else independent).append(row)
    independent_stats = CompletionStats(len(independent), sum(row.completed for row in independent))
    assisted_stats = CompletionStats(len(assisted), sum(row.completed for row in assisted))
    advanced = [row.attempt for row in independent if row.completed
                and row.attempt.metadata.difficulty is not None
                and row.attempt.metadata.difficulty >= ADVANCED_MIN_DIFFICULTY]
    successful_skills = {skill.key for attempt in advanced if (skill := attempt.metadata.primary_skill)}

    profile = build_learner_profile(evidence)
    skills = _skill_digests(profile, facts, recent, start, as_of)
    support = None
    candidates = support_dependent_skills(profile)
    if candidates:
        key = min(candidates, key=lambda skill_key: (-candidates[skill_key], skill_key))
        reference = latest_helped_attempt(evidence.attempts, key)
        assert reference is not None
        samples = {
            row.attempt_id for (skill_key, assistance), summary in profile.support.items()
            if skill_key == key and assistance in TEACHING_ASSISTANCE for row in summary.offered.sources
        }
        support = SupportDigest(_summarize_attempt(reference), candidates[key], len(samples))

    completed = {row.attempt.exercise_id for row in facts if row.completed}
    overdue = tuple(sorted(
        (AssignmentDeadline(row.assignment_id, row.exercise_id, row.equation_text,
                            row.due_at.astimezone(timezone.utc)) for row in deadlines
         if row.due_at < as_of and row.exercise_id not in completed),
        key=lambda row: (row.due_at, row.assignment_id),
    ))
    segment = _select_segment(
        latest, as_of, support, independent_stats, any(skill.errors for skill in skills),
        len(advanced), len(successful_skills),
    )
    return LearnerDigest(
        as_of, segment, latest, len(facts), len(recent), independent_stats, assisted_stats,
        skills, support, overdue,
    )


@dataclass(frozen=True)
class ProposalEvidence:
    skill_key: str | None
    sample_count: int
    reason_code: str
    error_code: str | None = None
    error_label: str | None = None


@dataclass(frozen=True)
class ProposalAssessment:
    confidence: Confidence
    evidence: ProposalEvidence
    rationale: str


def assess_proposal(
    digest: LearnerDigest,
    *,
    skill_key: str | None,
    signal: Literal["diagnostic", "error", "mastery", "support"],
    anchor: DifficultyAnchor = "weak",
    error_code: str | None = None,
) -> ProposalAssessment:
    skill = next((item for item in digest.skills if item.key == skill_key), None)
    error = next((item for item in skill.errors if item.code == error_code), None) if skill else None
    support = digest.support
    if signal == "error" and error:
        evidence = ProposalEvidence(skill_key, error.sample_count, "current_error", error.code, error.label)
        observation = f"Ghi nhận lỗi «{error.label}» trong {error.sample_count} lượt làm."
    elif signal == "mastery" and skill and skill.mastery.positive.count:
        count = skill.mastery.positive.count
        evidence = ProposalEvidence(skill_key, count, "independent_completion")
        observation = (
            f"Ghi nhận {count} lượt hoàn thành ở kỹ năng «{skill.name_vi}» "
            "mà hệ thống chưa ghi nhận trợ giúp đã gửi."
        )
    elif signal == "support" and support and support.reference.skill_key == skill_key:
        evidence = ProposalEvidence(skill_key, support.sample_count, "published_help")
        observation = (
            f"MathCDT đã gửi {support.offered_count} lượt trợ giúp giảng dạy "
            f"trong {support.sample_count} lượt làm ở kỹ năng này."
        )
    else:
        if digest.segment == "cold_start":
            evidence = ProposalEvidence(skill_key, 0, "cold_start")
            observation = "Chưa ghi nhận lượt làm nào. Có thể bắt đầu bằng bài chẩn đoán."
        else:
            evidence = ProposalEvidence(skill_key, 0, "insufficient_skill_evidence")
            observation = "Chưa đủ dữ liệu ở kỹ năng này. Có thể bổ sung một bài chẩn đoán."
        return ProposalAssessment("low", evidence, observation)

    if anchor == "weak" or evidence.sample_count < MEDIUM_MIN_CONSISTENT_ATTEMPTS:
        return ProposalAssessment("low", evidence, f"{observation} Đề xuất mang tính thăm dò.")
    if anchor == "direct" and evidence.sample_count >= HIGH_MIN_CONSISTENT_ATTEMPTS:
        return ProposalAssessment("high", evidence, f"{observation} Có nhiều lượt làm nhất quán và có mốc độ khó trực tiếp.")
    return ProposalAssessment("medium", evidence, f"{observation} Có thể dùng tín hiệu này để chọn bài luyện tiếp theo.")
