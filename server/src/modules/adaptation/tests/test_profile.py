from dataclasses import replace
from datetime import datetime, timedelta, timezone
from fractions import Fraction

from server.src.modules.adaptation.model import (
    AttemptEvidence, CheckedRevision, ErrorMatch, EvidenceSnapshot, ExerciseMetadata,
    PublishedHelp, RecommendationInputs, Skill,
)
from server.src.modules.adaptation.patterns import ERROR_KEY, SKILL_KEY, STRATEGY_KEY
from server.src.modules.adaptation.policy import select_next_exercise, select_support_suggestion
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
