"""Deterministic selection from reviewed adaptation evidence."""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from server.src.modules.practice.model import Exercise

from .model import EvidenceSnapshot, ExerciseMetadata, Observation, RecommendationInputs
from .patterns import STRATEGY_KEY, match_strategies, supports_strategy
from .service import build_learner_profile, derive_attempt_facts


POLICY_VERSION = 1
MIN_SUPPORT_EPISODES = 3


@dataclass(frozen=True)
class ExerciseDecision:
    exercise: Exercise
    reason_code: str
    explanation: str


@dataclass(frozen=True)
class TutoringEvidence:
    diagnosis: str | None = None
    strategy: str | None = None
    sources: tuple[Observation, ...] = ()


@dataclass(frozen=True)
class SupportSuggestion:
    help_level: Literal["concept", "hint"]
    label: str
    based_on_history: bool


def _distance(candidate, reference):
    if reference is None:
        return 0, 0
    if candidate is None:
        return 1, 0
    return 0, abs(candidate - reference)


def select_next_exercise(inputs: RecommendationInputs, practice_order: tuple[str, ...], *, use_profile=False):
    stable_order = {key: index for index, key in enumerate(practice_order)}
    candidates = tuple(exercise for exercise in inputs.exercises if not exercise.has_attempt)

    def stable(exercise):
        return stable_order.get(exercise.exercise_key, len(stable_order)), exercise.id

    def metadata(exercise):
        return inputs.metadata.get(exercise.id, ExerciseMetadata())

    def tagged(skill_key):
        return [item for item in candidates if any(skill.key == skill_key for skill in metadata(item).skills)]

    latest = next(
        (facts for attempt in inputs.evidence.attempts if (facts := derive_attempt_facts(attempt)).eligible),
        None,
    )
    source = latest.attempt.metadata if latest else ExerciseMetadata()
    if latest and latest.error:
        matches = tagged(latest.error.skill_key)
        if matches:
            selected = min(matches, key=lambda item: (_distance(metadata(item).difficulty, source.difficulty), stable(item)))
            return ExerciseDecision(
                selected, "recognized_error",
                f"Bước biến đổi trong bài gần nhất có lỗi «{latest.error.label_vi}». "
                "Bài này giúp bạn luyện lại kỹ năng đó.",
            )
    if latest and latest.completed and latest.attempt.help and len(source.skills) == 1 and source.difficulty is not None:
        matches = [item for item in tagged(source.skills[0].key) if metadata(item).difficulty == source.difficulty]
        if matches:
            return ExerciseDecision(
                min(matches, key=stable), "follow_up_after_help",
                "MathCDT đã gửi trợ giúp trong bài vừa hoàn thành. "
                "Bạn có thể luyện lại kỹ năng đó với một bài có cùng độ khó.",
            )
    if not use_profile:
        return None
    profile = build_learner_profile(inputs.evidence)
    eligible = {key: tagged(key) for key, summary in profile.mastery.items() if summary.count >= 3}
    eligible = {key: matches for key, matches in eligible.items() if matches}
    if not eligible:
        return None

    def rank_skill(key):
        performance = profile.performance.get(key)
        rate = performance.without_published_help.rate if performance else None
        return profile.mastery[key].score, rate is None, rate, key

    skill_key = min(eligible, key=rank_skill)
    latest_tagged = next(
        attempt for attempt in inputs.evidence.attempts
        if any(skill.key == skill_key for skill in attempt.metadata.skills)
    )
    reference = latest_tagged.metadata.difficulty
    selected = min(eligible[skill_key], key=lambda item: (_distance(metadata(item).difficulty, reference), stable(item)))
    skill = next(skill for skill in metadata(selected).skills if skill.key == skill_key)
    return ExerciseDecision(
        selected, "skill_practice",
        f"Dựa trên các bài đã lưu, bạn có thể luyện thêm kỹ năng «{skill.name_vi}».",
    )


def select_tutoring_context(
    evidence: EvidenceSnapshot, attempt_id: int, selected_step_id: int | None,
) -> TutoringEvidence:
    attempt = next((row for row in evidence.attempts if row.id == attempt_id), None)
    if attempt is None:
        return TutoringEvidence()
    current = derive_attempt_facts(attempt)
    sources = []
    diagnosis = strategy = None
    if current.error and current.blocking.check.step_id == selected_step_id:
        error = current.error
        diagnosis = f"{error.label_vi[:120]}. {error.explanation_vi[:300]}"
        sources.append(Observation(
            attempt_id, current.blocking.checked_at, current.blocking.check.id,
            pattern_revision=error.revision,
        ))
    if len(attempt.metadata.skills) == 1 and supports_strategy(attempt.original_equation):
        # A prior note is relevant before any valid transformation, or when the
        # current valid prefix already starts with the same reviewed approach.
        if not current.valid_prefix or match_strategies(attempt.original_equation, current.valid_prefix):
            prior = EvidenceSnapshot(evidence.snapshot_at, tuple(
                row for row in evidence.attempts if row.id != attempt_id
            ))
            profile = build_learner_profile(prior)
            summary = profile.strategies.get((attempt.metadata.skills[0].key, STRATEGY_KEY))
            if summary and summary.latest:
                strategy = "Trong bài trước cùng kỹ năng, học sinh đã tách hạng tử chứa ẩn trước."
                sources.append(summary.latest)
    return TutoringEvidence(diagnosis, strategy, tuple(sources))


def select_support_suggestion(evidence: EvidenceSnapshot, attempt_id: int) -> SupportSuggestion | None:
    attempt = next((row for row in evidence.attempts if row.id == attempt_id), None)
    if attempt is None or len(attempt.metadata.skills) != 1 or derive_attempt_facts(attempt).completed:
        return None
    profile = build_learner_profile(evidence)
    rates: dict[str, Fraction] = {}
    for level in ("concept", "hint"):
        item = profile.support.get((attempt.metadata.skills[0].key, level))
        if item and item.follow_ups.eligible.count >= MIN_SUPPORT_EPISODES:
            rate = item.follow_ups.rate
            if rate is not None:
                rates[level] = rate
    if "hint" in rates and ("concept" not in rates or rates["hint"] > rates["concept"]):
        return SupportSuggestion("hint", "Bạn có thể thử một gợi ý.", True)
    return SupportSuggestion("concept", "Bạn có thể xem lại khái niệm.", bool(rates))
