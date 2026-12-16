"""Deterministic selection from reviewed adaptation evidence."""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
import math
from typing import Literal

from server.src.modules.practice.model import Exercise

from .model import (
    AttemptEvidence, AttemptFacts, EvidenceSnapshot, ExerciseMetadata, LearnerProfile,
    Observation, RecommendationInputs, TEACHING_ASSISTANCE,
)
from .patterns import observed_strategies, strategy_notes
from .service import build_learner_profile, derive_attempt_facts


POLICY_VERSION = 3
MIN_SUPPORT_EPISODES = 3
# Design default (ASSUMPTION-001, DEP-003, pending DEC03 review): counts published teaching
# exchanges, distinct from MIN_SUPPORT_EPISODES which counts evaluable follow-ups.
MIN_SUPPORT_DEPENDENT_OFFERS = 3


@dataclass(frozen=True)
class DecisionTrace:
    intent: str
    skill_key: str | None = None
    offered_count: int | None = None
    mastery_count: int | None = None
    source_exercise_id: int | None = None


@dataclass(frozen=True)
class ExerciseDecision:
    exercise: Exercise
    reason_code: str
    explanation: str
    trace: DecisionTrace | None = None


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


def _stable_order(practice_order: tuple[str, ...]) -> dict[str, int]:
    return {key: index for index, key in enumerate(practice_order)}


def _stable_key(exercise: Exercise, stable_order: dict[str, int]) -> tuple[int, int]:
    return stable_order.get(exercise.exercise_key, len(stable_order)), exercise.id


def _exercise_metadata(inputs: RecommendationInputs, exercise: Exercise) -> ExerciseMetadata:
    return inputs.metadata.get(exercise.id, ExerciseMetadata())


def _comparable_candidates(
    candidates: tuple[Exercise, ...],
    inputs: RecommendationInputs,
    skill_key: str,
    problem_kind: str,
    assume_pos: bool,
) -> list[Exercise]:
    return [
        item for item in candidates
        if item.problem_kind == problem_kind and item.assume_pos == assume_pos
        and (primary := _exercise_metadata(inputs, item).primary_skill) is not None and primary.key == skill_key
    ]


def _select_nearest_difficulty(
    matches: list[Exercise],
    inputs: RecommendationInputs,
    reference_difficulty: int | None,
    stable_order: dict[str, int],
) -> Exercise:
    return min(
        matches,
        key=lambda item: (
            _distance(_exercise_metadata(inputs, item).difficulty, reference_difficulty),
            _stable_key(item, stable_order),
        ),
    )


def _latest_eligible_attempt(inputs: RecommendationInputs) -> AttemptFacts | None:
    return next(
        (facts for attempt in inputs.evidence.attempts if (facts := derive_attempt_facts(attempt)).eligible),
        None,
    )


def _offered_by_skill(profile: LearnerProfile) -> dict[str, int]:
    offered: dict[str, int] = defaultdict(int)
    for (skill_key, assistance), summary in profile.support.items():
        if assistance in TEACHING_ASSISTANCE:
            offered[skill_key] += summary.offered.count
    return offered


def _mastery_rank(profile: LearnerProfile, key: str):
    performance = profile.performance.get(key)
    rate = performance.without_published_help.rate if performance else None
    return profile.mastery[key].score, rate is None, rate, key


def select_support_dependent_skill(
    inputs: RecommendationInputs,
    practice_order: tuple[str, ...],
    *,
    profile: LearnerProfile | None = None,
    candidates: tuple[Exercise, ...] | None = None,
) -> ExerciseDecision | None:
    """Recommend practice for a skill with repeated published teaching help and no independent mastery."""
    resolved_profile = profile if profile is not None else build_learner_profile(inputs.evidence)
    resolved_candidates = (
        candidates if candidates is not None
        else tuple(exercise for exercise in inputs.exercises if not exercise.has_attempt)
    )
    if not resolved_candidates:
        return None
    offered_by_skill = _offered_by_skill(resolved_profile)
    ordered_attempts = sorted(
        inputs.evidence.attempts,
        key=lambda item: (item.updated_at, item.id),
        reverse=True,
    )
    eligible = {}
    for skill_key, offered_count in offered_by_skill.items():
        if offered_count < MIN_SUPPORT_DEPENDENT_OFFERS:
            continue
        mastery = resolved_profile.mastery.get(skill_key)
        if mastery is not None and mastery.count != 0:
            continue
        reference = next(
            (
                attempt for attempt in ordered_attempts
                if (primary := attempt.metadata.primary_skill) is not None
                and primary.key == skill_key
                and any(item.assistance in TEACHING_ASSISTANCE for item in attempt.help)
            ),
            None,
        )
        if reference is None:
            continue
        matches = _comparable_candidates(
            resolved_candidates, inputs, skill_key, reference.problem_kind, reference.assume_pos,
        )
        if matches:
            eligible[skill_key] = (offered_count, reference, matches)
    if not eligible:
        return None
    chosen_key = min(eligible, key=lambda key: (-eligible[key][0], key))
    offered_count, reference, matches = eligible[chosen_key]
    selected = _select_nearest_difficulty(
        matches, inputs, reference.metadata.difficulty, _stable_order(practice_order),
    )
    skill = _exercise_metadata(inputs, selected).primary_skill
    return ExerciseDecision(
        selected,
        "support_dependent_skill",
        f"MathCDT đã gửi {offered_count} lượt trợ giúp ở kỹ năng «{skill.name_vi}» "
        "và chưa có bài hoàn thành không cần trợ giúp. Bạn có thể luyện thêm một bài cùng kỹ năng này.",
        trace=DecisionTrace(
            intent="support_dependent_skill",
            skill_key=skill.key,
            offered_count=offered_count,
            mastery_count=0,
            source_exercise_id=reference.exercise_id,
        ),
    )


def select_recent_skill_exercise(
    inputs: RecommendationInputs,
    practice_order: tuple[str, ...],
    *,
    latest: AttemptFacts | None = None,
    candidates: tuple[Exercise, ...] | None = None,
) -> ExerciseDecision | None:
    """Continue with a comparable exercise on the most recent eligible attempt's primary skill."""
    resolved_latest = latest if latest is not None else _latest_eligible_attempt(inputs)
    if resolved_latest is None:
        return None
    primary = resolved_latest.attempt.metadata.primary_skill
    if primary is None:
        return None
    resolved_candidates = (
        candidates if candidates is not None
        else tuple(exercise for exercise in inputs.exercises if not exercise.has_attempt)
    )
    matches = _comparable_candidates(
        resolved_candidates,
        inputs,
        primary.key,
        resolved_latest.attempt.problem_kind,
        resolved_latest.attempt.assume_pos,
    )
    if not matches:
        return None
    selected = _select_nearest_difficulty(
        matches, inputs, resolved_latest.attempt.metadata.difficulty, _stable_order(practice_order),
    )
    return ExerciseDecision(
        selected,
        "continue_recent_skill",
        f"Bạn vừa luyện tập kỹ năng «{primary.name_vi}». "
        "Đây là một bài tập khác cùng kỹ năng để bạn tiếp tục luyện thêm.",
        trace=DecisionTrace(
            intent="continue_recent_skill",
            skill_key=primary.key,
            source_exercise_id=resolved_latest.attempt.exercise_id,
        ),
    )


def select_next_exercise(
    inputs: RecommendationInputs,
    practice_order: tuple[str, ...],
    *,
    use_profile=False,
    use_continue=False,
):
    stable_order = _stable_order(practice_order)
    candidates = tuple(exercise for exercise in inputs.exercises if not exercise.has_attempt)

    def comparable(skill_key, attempt):
        return _comparable_candidates(candidates, inputs, skill_key, attempt.problem_kind, attempt.assume_pos)

    latest = _latest_eligible_attempt(inputs)
    source = latest.attempt.metadata if latest else ExerciseMetadata()
    if latest and latest.error:
        matches = comparable(latest.error.skill_key, latest.attempt)
        if matches:
            selected = _select_nearest_difficulty(matches, inputs, source.difficulty, stable_order)
            return ExerciseDecision(
                selected, "recognized_error",
                f"Bước biến đổi trong bài gần nhất có lỗi «{latest.error.label_vi}». "
                "Bài này giúp bạn luyện lại kỹ năng đó.",
                trace=DecisionTrace(
                    intent="recognized_error",
                    skill_key=latest.error.skill_key,
                    source_exercise_id=latest.attempt.exercise_id,
                ),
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
            selected = _select_nearest_difficulty(matches, inputs, source.difficulty, stable_order)
            return ExerciseDecision(
                selected,
                "invalid_attempt_practice",
                f"Bước biến đổi trong bài gần nhất ở kỹ năng «{primary.name_vi}» chưa đúng. "
                "Bài này giúp bạn luyện lại kỹ năng đó.",
                trace=DecisionTrace(
                    intent="invalid_attempt_practice",
                    skill_key=primary.key,
                    source_exercise_id=latest.attempt.exercise_id,
                ),
            )
    if latest and latest.completed and latest.attempt.help and primary and source.difficulty is not None:
        matches = [item for item in comparable(primary.key, latest.attempt) if _exercise_metadata(inputs, item).difficulty == source.difficulty]
        if matches:
            return ExerciseDecision(
                min(matches, key=lambda item: _stable_key(item, stable_order)), "follow_up_after_help",
                "MathCDT đã gửi trợ giúp trong bài vừa hoàn thành. "
                "Bạn có thể luyện lại kỹ năng đó với một bài có cùng độ khó.",
                trace=DecisionTrace(
                    intent="follow_up_after_help",
                    skill_key=primary.key,
                    source_exercise_id=latest.attempt.exercise_id,
                ),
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
        if not use_continue:
            return None
        return (
            select_support_dependent_skill(inputs, practice_order, profile=profile, candidates=candidates)
            or select_recent_skill_exercise(inputs, practice_order, latest=latest, candidates=candidates)
        )

    skill_key = min(eligible, key=lambda key: _mastery_rank(profile, key))
    latest_tagged, matches = eligible[skill_key]
    reference = latest_tagged.metadata.difficulty
    selected = _select_nearest_difficulty(matches, inputs, reference, stable_order)
    skill = _exercise_metadata(inputs, selected).primary_skill
    return ExerciseDecision(
        selected, "skill_practice",
        f"Dựa trên các bài đã lưu, bạn có thể luyện thêm kỹ năng «{skill.name_vi}».",
        trace=DecisionTrace(
            intent="skill_practice",
            skill_key=skill.key,
            mastery_count=profile.mastery[skill_key].count,
            source_exercise_id=latest_tagged.exercise_id,
        ),
    )


def select_embedding_source(inputs: RecommendationInputs, profile: LearnerProfile | None = None) -> AttemptEvidence | None:
    """Pick the single query attempt for tier 3 (Plan v6 A3, falling back to the latest eligible attempt, A2).

    Unlike the earlier tiers this ranks target skills without dropping skills whose comparable
    exercises are exhausted: those are exactly the cases tier 3 exists for.
    """
    latest = _latest_eligible_attempt(inputs)
    if latest is None:
        return None
    resolved_profile = profile if profile is not None else build_learner_profile(inputs.evidence)
    primary = latest.attempt.metadata.primary_skill
    target = None
    if latest.error:
        target = latest.error.skill_key
    elif primary is not None and (
        (not latest.completed and latest.blocking is not None and latest.blocking.check.outcome == "invalid")
        or (latest.completed and latest.attempt.help)
    ):
        target = primary.key
    if target is None:
        practiced = [key for key, summary in resolved_profile.mastery.items() if summary.count >= 3]
        if practiced:
            target = min(practiced, key=lambda key: _mastery_rank(resolved_profile, key))
    if target is None:
        dependent = {
            key: offered for key, offered in _offered_by_skill(resolved_profile).items()
            if offered >= MIN_SUPPORT_DEPENDENT_OFFERS
            and (key not in resolved_profile.mastery or resolved_profile.mastery[key].count == 0)
        }
        if dependent:
            target = min(dependent, key=lambda key: (-dependent[key], key))
    source = next(
        (
            attempt for attempt in inputs.evidence.attempts
            if target is not None and any(skill.key == target for skill in attempt.metadata.skills)
            and derive_attempt_facts(attempt).eligible
        ),
        None,
    )
    return source or latest.attempt


def embedding_candidates(inputs: RecommendationInputs, source: AttemptEvidence) -> tuple[Exercise, ...]:
    """Unattempted public exercises of the source's problem_kind; cross-kind is B0 ablation only."""
    return tuple(
        exercise for exercise in inputs.exercises
        if not exercise.has_attempt and exercise.visibility == "public"
        and exercise.problem_kind == source.problem_kind
    )


def select_embedding_similar_exercise(
    inputs: RecommendationInputs,
    practice_order: tuple[str, ...],
    source: AttemptEvidence,
    vectors: dict[int, tuple[float, ...]],
    *,
    profile: LearnerProfile | None = None,
) -> ExerciseDecision | None:
    """Rank by (not mastered, cosine desc, PRACTICE_ORDER, id); vectors are L2-normalised so dot = cosine."""
    source_vector = vectors.get(source.exercise_id)
    if source_vector is None:
        return None
    resolved_profile = profile if profile is not None else build_learner_profile(inputs.evidence)
    mastered = {
        key for key, summary in resolved_profile.mastery.items()
        if summary.positive.count >= 3 and summary.negative.count == 0
    }
    stable_order = _stable_order(practice_order)
    ranked = []
    for exercise in embedding_candidates(inputs, source):
        vector = vectors.get(exercise.id)
        if vector is None:
            continue
        primary = _exercise_metadata(inputs, exercise).primary_skill
        ranked.append((
            (primary is not None and primary.key in mastered, -math.sumprod(source_vector, vector),
             *_stable_key(exercise, stable_order)),
            exercise,
        ))
    if not ranked:
        return None
    _, selected = min(ranked, key=lambda pair: pair[0])
    selected_skill = _exercise_metadata(inputs, selected).primary_skill
    source_skill = source.metadata.primary_skill
    label = source_skill.name_vi if source_skill is not None else source.original_equation
    return ExerciseDecision(
        selected,
        "embedding_similar_practice",
        f"Bài này có liên hệ với bài «{label}» bạn đã luyện tập. "
        "Đây là gợi ý tham khảo khi chưa có bài cùng kỹ năng chưa làm.",
        trace=DecisionTrace(
            intent="embedding_similar_practice",
            skill_key=selected_skill.key if selected_skill is not None else None,
            source_exercise_id=source.exercise_id,
        ),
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
