from dataclasses import replace
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import re

from server.src.modules.adaptation.model import (
    AttemptEvidence, CheckedRevision, ErrorMatch, EvidenceSnapshot, ExerciseMetadata,
    PublishedHelp, RecommendationInputs, Skill,
)
from server.src.modules.adaptation.patterns import ERROR_KEY, SKILL_KEY, STRATEGY_KEY
from server.src.modules.adaptation.policy import (
    POLICY_VERSION, select_next_exercise, select_recent_skill_exercise,
    select_support_dependent_skill, select_support_suggestion,
)
from server.src.modules.adaptation.service import build_learner_profile
from server.src.modules.practice.model import Exercise, PathCheck, StepRevision


NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)
SKILL = Skill(SKILL_KEY, "Cân bằng phương trình")
META = ExerciseMetadata(2, (SKILL,))
ERROR = ErrorMatch(SKILL_KEY, ERROR_KEY, 1, "Sai dấu", "Trừ ở cả hai vế.")


def attempt(number, *, outcome="valid", complete=False, tagged=META, helped=()):
    step = StepRevision(1, 1, 1, "3*x=9" if outcome == "valid" else "3*x=21")
    check = CheckedRevision(
        PathCheck(1, 1, None, outcome, is_terminal=complete), NOW, 1,
        ERROR if outcome == "invalid" else None,
    )
    return AttemptEvidence(
        number, number, "3*x+6=15", NOW + timedelta(seconds=number),
        tagged, (step,), (check,), helped,
    )


def profile(*attempts):
    return build_learner_profile(EvidenceSnapshot(NOW, attempts))


def test_five_components_keep_samples_and_exclude_untagged_work():
    hint = PublishedHelp(1, "hint", NOW, 1, None, None)
    learner = profile(
        attempt(1, complete=True),
        attempt(2, outcome="invalid"),
        attempt(3, complete=True, helped=(hint,)),
        attempt(4, tagged=ExerciseMetadata()),
    )
    assert learner.model_version == 1
    assert learner.mastery[SKILL_KEY].score == Fraction(1, 2)
    assert learner.mastery[SKILL_KEY].count == 2
    assert learner.errors[(SKILL_KEY, ERROR_KEY)].latest.pattern_revision == 1
    assert learner.strategies[(SKILL_KEY, STRATEGY_KEY)].count == 2
    assert learner.performance[SKILL_KEY].without_published_help.rate == Fraction(1, 2)
    assert learner.performance[SKILL_KEY].with_published_help.rate == 1
    assert learner.support[(SKILL_KEY, "hint")].offered.count == 1
    assert learner.support[(SKILL_KEY, "hint")].follow_ups.rate is None


def test_performance_caps_total_per_skill_before_splitting_groups():
    hint = PublishedHelp(1, "hint", NOW, 1, None, None)
    samples = [attempt(index, complete=index % 2 == 0, helped=(hint,) if index > 5 else ())
               for index in range(1, 12)]
    stats = profile(*samples).performance[SKILL_KEY]
    assert stats.without_published_help.eligible.count == 4
    assert stats.with_published_help.eligible.count == 6
    assert all(source.attempt_id != 1 for source in stats.without_published_help.eligible.sources)


def test_path_correction_removes_error_and_changes_mastery():
    initial = attempt(1, outcome="invalid")
    repaired = replace(
        initial,
        steps=initial.steps + (StepRevision(2, 1, 2, "3*x=9"), StepRevision(3, 2, 1, "x=3")),
        checks=initial.checks + (
            CheckedRevision(PathCheck(2, 2, None, "valid"), NOW, 2),
            CheckedRevision(PathCheck(3, 3, 2, "valid", is_terminal=True), NOW, 3),
        ),
    )
    assert profile(initial).mastery[SKILL_KEY].score == Fraction(1, 3)
    assert profile(repaired).errors == {}
    assert profile(repaired).mastery[SKILL_KEY].score == Fraction(2, 3)
    assert profile().mastery == {}


def support_attempt(outcome="valid", state_version=2, predecessor=None):
    lesson = attempt(1, outcome="invalid", helped=(
        PublishedHelp(1, "concept", NOW, 1, 1, 1),
        PublishedHelp(2, "hint", NOW, 1, 1, 1),
    ))
    return replace(
        lesson,
        steps=lesson.steps + (StepRevision(2, 1, 2, "3*x=9"),),
        checks=lesson.checks + (
            CheckedRevision(PathCheck(2, 2, predecessor, outcome), NOW, state_version),
            CheckedRevision(PathCheck(3, 2, predecessor, "valid"), NOW, 3),
        ),
    )


def test_only_latest_offer_gets_credit_for_first_comparable_check():
    support = profile(support_attempt()).support
    assert support[(SKILL_KEY, "concept")].offered.count == 1
    assert support[(SKILL_KEY, "concept")].follow_ups.rate is None
    hint = support[(SKILL_KEY, "hint")].follow_ups
    assert hint.rate == 1 and hint.eligible.latest.check_id == 2
    assert profile(support_attempt("invalid")).support[(SKILL_KEY, "hint")].follow_ups.rate == 0


def test_failed_unknown_and_changed_predecessor_first_checks_are_incomparable():
    for sample in (support_attempt("check_failed"), support_attempt(state_version=None),
                   support_attempt(predecessor=99)):
        assert profile(sample).support[(SKILL_KEY, "hint")].follow_ups.rate is None


def test_suggestions_use_only_sufficient_comparable_episodes():
    unfinished = attempt(99)
    helped = tuple(replace(support_attempt(), id=number) for number in range(1, 4))
    sparse = EvidenceSnapshot(NOW, (unfinished, *helped[:2]))
    sparse_suggestion = select_support_suggestion(sparse, unfinished.id)
    assert sparse_suggestion.help_level == "concept"
    assert sparse_suggestion.based_on_history is False
    assert SKILL.name_vi in sparse_suggestion.label
    enough = EvidenceSnapshot(NOW, (unfinished, *helped))
    enough_suggestion = select_support_suggestion(enough, unfinished.id)
    assert enough_suggestion.help_level == "hint"
    assert enough_suggestion.based_on_history is True
    assert SKILL.name_vi in enough_suggestion.label
    assert select_support_suggestion(
        EvidenceSnapshot(NOW, (attempt(99, complete=True), *helped)), unfinished.id,
    ) is None


def test_profile_rule_needs_three_observations_and_prefers_known_near_difficulty():
    close = Exercise(99, "close", "2*x+5=7", False, False)
    unknown = Exercise(2, "fixed-order", "2*x+3=7", False, False)
    attempts = tuple(attempt(index, complete=True) for index in range(4, 0, -1))
    inputs = RecommendationInputs(
        EvidenceSnapshot(NOW, attempts[:3]), (unknown, close),
        {99: ExerciseMetadata(3, (SKILL,)), 2: ExerciseMetadata(None, (SKILL,))},
    )
    assert select_next_exercise(inputs, ("fixed-order",)) is None
    sparse = replace(inputs, evidence=replace(inputs.evidence, attempts=attempts[:2]))
    assert select_next_exercise(sparse, ("fixed-order",), use_profile=True) is None
    decision = select_next_exercise(inputs, ("fixed-order",), use_profile=True)
    assert decision.reason_code == "skill_practice"
    assert decision.exercise == close


def _helped_attempt(attempt_id, skill, meta, *, assistances, outcome="unsupported", complete=False, exercise_id=1):
    step = StepRevision(attempt_id * 10, 1, 1, "3*x=9" if outcome == "valid" else "3*x=21")
    check = CheckedRevision(
        PathCheck(attempt_id * 10, attempt_id * 10, None, outcome, is_terminal=complete),
        NOW + timedelta(seconds=attempt_id),
        1,
        None,
    )
    helps = tuple(
        PublishedHelp(
            attempt_id * 100 + idx,
            assistance,
            NOW + timedelta(seconds=attempt_id, milliseconds=idx),
            1,
            step.id,
            check.check.id,
        )
        for idx, assistance in enumerate(assistances, start=1)
    )
    return AttemptEvidence(
        attempt_id,
        exercise_id,
        "3*x+6=15",
        NOW + timedelta(seconds=attempt_id),
        meta,
        (step,),
        (check,),
        helps,
    )


def test_policy_version_is_three():
    assert POLICY_VERSION == 3


def test_support_dependent_skill_threshold_clarification_and_mastery_gate():
    skill_a = Skill("skill-a", "Kỹ năng A")
    meta_a = ExerciseMetadata(2, (skill_a,))
    candidates = (
        Exercise(10, "a-1", "x+1=2", False, False),
        Exercise(11, "a-2", "x+2=3", False, False),
    )
    bank_meta = {10: meta_a, 11: meta_a}

    # 2 teaching exchanges -> below threshold 3
    two_helps = _helped_attempt(1, skill_a, meta_a, assistances=("concept", "hint"))
    assert select_support_dependent_skill(
        RecommendationInputs(EvidenceSnapshot(NOW, (two_helps,)), candidates, bank_meta), ()
    ) is None

    # 2 teaching + 1 clarification -> clarification excluded, still below threshold
    with_clarification = _helped_attempt(1, skill_a, meta_a, assistances=("concept", "hint", "clarification"))
    assert select_support_dependent_skill(
        RecommendationInputs(EvidenceSnapshot(NOW, (with_clarification,)), candidates, bank_meta), ()
    ) is None

    # 3 teaching exchanges across different assistance types & 0 mastery -> activates
    three_helps = _helped_attempt(1, skill_a, meta_a, assistances=("concept", "hint", "worked_step"))
    decision = select_support_dependent_skill(
        RecommendationInputs(EvidenceSnapshot(NOW, (three_helps,)), candidates, bank_meta), ()
    )
    assert decision is not None
    assert decision.reason_code == "support_dependent_skill"
    assert decision.exercise == candidates[0]
    assert decision.trace is not None
    assert decision.trace.offered_count == 3
    assert decision.trace.mastery_count == 0
    assert "MathCDT đã gửi 3 lượt trợ giúp" in decision.explanation
    assert "Bạn đã nhận" not in decision.explanation
    assert re.findall(r"\d+", decision.explanation) == [str(decision.trace.offered_count)]

    # 1 independent mastery observation -> mastery.count != 0 -> blocked
    independent = attempt(2, complete=True, tagged=meta_a)
    assert select_support_dependent_skill(
        RecommendationInputs(EvidenceSnapshot(NOW, (three_helps, independent)), candidates, bank_meta), ()
    ) is None


def test_support_dependent_skill_ranks_by_offered_desc_then_skill_key_and_nearest_difficulty():
    skill_a = Skill("skill-a", "Kỹ năng A")
    skill_b = Skill("skill-b", "Kỹ năng B")
    meta_a = ExerciseMetadata(1, (skill_a,))
    meta_b = ExerciseMetadata(3, (skill_b,))
    candidates = (
        Exercise(10, "a-diff3", "x+1=2", False, False),
        Exercise(11, "b-diff1", "x+2=3", False, False),
        Exercise(12, "b-diff3", "x+3=4", False, False),
    )
    bank_meta = {
        10: ExerciseMetadata(3, (skill_a,)),
        11: ExerciseMetadata(1, (skill_b,)),
        12: ExerciseMetadata(3, (skill_b,)),
    }
    # skill_b has 4 offers vs skill_a 3 offers -> skill_b wins, and selects difficulty 3 nearest to meta_b (3)
    att_a = _helped_attempt(1, skill_a, meta_a, assistances=("concept", "hint", "worked_step"))
    att_b = _helped_attempt(2, skill_b, meta_b, assistances=("concept", "hint", "worked_step", "full_solution"))
    decision = select_support_dependent_skill(
        RecommendationInputs(EvidenceSnapshot(NOW, (att_a, att_b)), candidates, bank_meta), ()
    )
    assert decision is not None
    assert decision.exercise.exercise_key == "b-diff3"
    assert decision.trace.offered_count == 4
    assert re.findall(r"\d+", decision.explanation) == ["4"]

    # Tie in offered count (3 vs 3) -> skill_a < skill_b lexicographically
    att_b_tie = _helped_attempt(2, skill_b, meta_b, assistances=("concept", "hint", "worked_step"))
    tie_decision = select_support_dependent_skill(
        RecommendationInputs(EvidenceSnapshot(NOW, (att_a, att_b_tie)), candidates, bank_meta), ()
    )
    assert tie_decision is not None
    assert tie_decision.exercise.exercise_key == "a-diff3"


def test_continue_recent_skill_and_phase_a_priority_order():
    skill_a = Skill("skill-a", "Kỹ năng A")
    meta_a = ExerciseMetadata(2, (skill_a,))
    candidates = (
        Exercise(10, "a-peer", "x+1=2", False, False),
        Exercise(11, "a-other-kind", "x+2", False, False, problem_kind="evaluate"),
    )
    bank_meta = {10: meta_a, 11: meta_a}

    completed = attempt(1, complete=True, tagged=meta_a)
    inputs = RecommendationInputs(EvidenceSnapshot(NOW, (completed,)), candidates, bank_meta)

    # Disabled when use_continue=False
    assert select_next_exercise(inputs, (), use_profile=True, use_continue=False) is None

    # Enabled when use_continue=True -> picks comparable same-kind peer
    decision = select_next_exercise(inputs, (), use_profile=True, use_continue=True)
    assert decision is not None
    assert decision.reason_code == "continue_recent_skill"
    assert decision.exercise.exercise_key == "a-peer"
    assert decision.trace is not None and decision.trace.intent == "continue_recent_skill"

    # Exhausted same-kind comparable candidates -> None (ignores evaluate kind)
    exhausted_inputs = RecommendationInputs(EvidenceSnapshot(NOW, (completed,)), (candidates[1],), bank_meta)
    assert select_recent_skill_exercise(exhausted_inputs, ()) is None

    # Untagged latest attempt -> None
    untagged_inputs = RecommendationInputs(
        EvidenceSnapshot(NOW, (attempt(1, complete=True, tagged=ExerciseMetadata()),)),
        candidates,
        bank_meta,
    )
    assert select_recent_skill_exercise(untagged_inputs, ()) is None

    # Priority: Tier 1 (recognized_error) > Tier 2a (support_dependent_skill) > Tier 2b (continue_recent_skill)
    skill_b = Skill("skill-b", "Kỹ năng B")
    meta_b = ExerciseMetadata(2, (skill_b,))
    both_candidates = (Exercise(10, "a-peer", "x+1=2", False, False), Exercise(12, "b-peer", "x+5=7", False, False))
    both_meta = {10: meta_a, 12: meta_b}
    helped_b = _helped_attempt(2, skill_b, meta_b, assistances=("concept", "hint", "worked_step"))
    complete_a = attempt(3, complete=True, tagged=meta_a)
    # Latest is complete_a (would trigger 2b), but helped_b has 3 offers & 0 mastery -> 2a beats 2b
    tier_2a_wins = select_next_exercise(
        RecommendationInputs(EvidenceSnapshot(NOW, (complete_a, helped_b)), both_candidates, both_meta),
        (),
        use_profile=True,
        use_continue=True,
    )
    assert tier_2a_wins is not None and tier_2a_wins.reason_code == "support_dependent_skill"

    # Latest has recognized error -> Tier 1 beats 2a
    err_a = attempt(4, outcome="invalid", tagged=META)
    tier_1_wins = select_next_exercise(
        RecommendationInputs(
            EvidenceSnapshot(NOW, (err_a, helped_b)),
            (Exercise(10, "a-peer", "x+1=2", False, False), Exercise(12, "b-peer", "x+5=7", False, False)),
            {10: META, 12: meta_b},
        ),
        (),
        use_profile=True,
        use_continue=True,
    )
    assert tier_1_wins is not None and tier_1_wins.reason_code == "recognized_error"
