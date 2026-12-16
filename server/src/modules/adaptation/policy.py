"""Deterministic selection from reviewed adaptation evidence."""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from server.src.modules.practice.model import Exercise

from .model import EvidenceSnapshot, ExerciseMetadata, Observation, RecommendationInputs
from .patterns import observed_strategies, strategy_notes
from .service import build_learner_profile, derive_attempt_facts


POLICY_VERSION = 2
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

    def comparable(skill_key, attempt):
        return [
            item for item in candidates
            if item.problem_kind == attempt.problem_kind and item.assume_pos == attempt.assume_pos
            and (primary := metadata(item).primary_skill) is not None and primary.key == skill_key
        ]

    latest = next(
        (facts for attempt in inputs.evidence.attempts if (facts := derive_attempt_facts(attempt)).eligible),
        None,
    )
    source = latest.attempt.metadata if latest else ExerciseMetadata()
    if latest and latest.error:
        matches = comparable(latest.error.skill_key, latest.attempt)
        if matches:
            selected = min(matches, key=lambda item: (_distance(metadata(item).difficulty, source.difficulty), stable(item)))
            return ExerciseDecision(
                selected, "recognized_error",
                f"Bước biến đổi trong bài gần nhất có lỗi «{latest.error.label_vi}». "
                "Bài này giúp bạn luyện lại kỹ năng đó.",
            )
    primary = source.primary_skill
    if (
        latest
        and not latest.completed
        and latest.blocking is not None
        and latest.blocking.check.outcome == "invalid"
        and primary is not None
    ):
        matches = comparable(primary.key, latest.attempt)
        if matches:
            selected = min(
                matches,
                key=lambda item: (_distance(metadata(item).difficulty, source.difficulty), stable(item)),
            )
            return ExerciseDecision(
                selected,
                "invalid_attempt_practice",
                f"Bước biến đổi trong bài gần nhất ở kỹ năng «{primary.name_vi}» chưa đúng. "
                "Bài này giúp bạn luyện lại kỹ năng đó.",
            )
    if latest and latest.completed and latest.attempt.help and primary and source.difficulty is not None:
        matches = [item for item in comparable(primary.key, latest.attempt) if metadata(item).difficulty == source.difficulty]
        if matches:
            return ExerciseDecision(
                min(matches, key=stable), "follow_up_after_help",
                "MathCDT đã gửi trợ giúp trong bài vừa hoàn thành. "
                "Bạn có thể luyện lại kỹ năng đó với một bài có cùng độ khó.",
            )
    if not use_profile:
        return None
    profile = build_learner_profile(inputs.evidence)
    eligible = {}
    for key, summary in profile.mastery.items():
        if summary.count < 3:
            continue
        reference = next(
            attempt for attempt in inputs.evidence.attempts
            if any(skill.key == key for skill in attempt.metadata.skills)
        )
        matches = comparable(key, reference)
        if matches:
            eligible[key] = reference, matches
    if not eligible:
        return None

    def rank_skill(key):
        performance = profile.performance.get(key)
        rate = performance.without_published_help.rate if performance else None
        return profile.mastery[key].score, rate is None, rate, key

    skill_key = min(eligible, key=rank_skill)
    latest_tagged, matches = eligible[skill_key]
    reference = latest_tagged.metadata.difficulty
    selected = min(matches, key=lambda item: (_distance(metadata(item).difficulty, reference), stable(item)))
    skill = metadata(selected).primary_skill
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
    primary = attempt.metadata.primary_skill
    notes = {key: note for key, note in strategy_notes(attempt).items() if primary and key[0] == primary.key}
    if current.valid_prefix:
        notes = {key: notes[key] for key in observed_strategies(attempt, current.valid_prefix) if key in notes}
    if notes:
        prior = EvidenceSnapshot(evidence.snapshot_at, tuple(
            row for row in evidence.attempts
            if row.id != attempt_id and row.problem_kind == attempt.problem_kind and row.assume_pos == attempt.assume_pos
        ))
        profile = build_learner_profile(prior)
        options = [(profile.strategies[key].latest, key) for key in notes if key in profile.strategies]
        if options:
            observation, key = max(options, key=lambda pair: (pair[0].at, pair[0].attempt_id, pair[1]))
            strategy = notes[key]
            sources.append(observation)
    return TutoringEvidence(diagnosis, strategy, tuple(sources))


def select_support_suggestion(evidence: EvidenceSnapshot, attempt_id: int) -> SupportSuggestion | None:
    attempt = next((row for row in evidence.attempts if row.id == attempt_id), None)
    if attempt is None or (primary := attempt.metadata.primary_skill) is None or derive_attempt_facts(attempt).completed:
        return None
    profile = build_learner_profile(evidence)
    rates: dict[str, Fraction] = {}
    for level in ("concept", "hint"):
        item = profile.support.get((primary.key, level))
        if item and item.follow_ups.eligible.count >= MIN_SUPPORT_EPISODES:
            rate = item.follow_ups.rate
            if rate is not None:
                rates[level] = rate
    if "hint" in rates and ("concept" not in rates or rates["hint"] > rates["concept"]):
        return SupportSuggestion(
            "hint",
            f"Từ các bài trước thuộc kỹ năng «{primary.name_vi}», gợi ý thường giúp bạn đi tiếp hiệu quả hơn.",
            True,
        )
    if rates:
        return SupportSuggestion(
            "concept",
            f"Từ các bài trước thuộc kỹ năng «{primary.name_vi}», xem lại khái niệm thường giúp bạn giải chắc hơn.",
            True,
        )
    return SupportSuggestion(
        "concept",
        f"Bạn có thể bắt đầu bằng việc xem lại khái niệm cho kỹ năng «{primary.name_vi}» trước khi nhận gợi ý sâu hơn.",
        False,
    )
