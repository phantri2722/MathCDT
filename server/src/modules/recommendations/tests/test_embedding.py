from datetime import datetime, timedelta, timezone
from math import sqrt
from unittest.mock import Mock

import pytest

from evaluation.adaptation.embedding_spike import build_pedagogical_document
from server.seed_adaptation_catalog import read_catalog
from server.src.modules.adaptation.model import (
    AttemptEvidence, CheckedRevision, EvidenceSnapshot, ExerciseMetadata, RecommendationInputs, Skill,
)
from server.src.modules.adaptation.policy import (
    select_embedding_similar_exercise, select_embedding_source,
)
from server.src.modules.adaptation.service import build_learner_profile
from server.src.modules.practice.model import Exercise, PathCheck, StepRevision
from server.src.modules.recommendations.embeddings import build_document, content_hash, l2_normalize
from server.src.modules.recommendations.service import RecommendationService

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)
ORDER = ("first",)


def meta(primary, *others):
    skills = tuple(Skill(key, f"Kỹ năng {key}") for key in (primary, *others))
    return ExerciseMetadata(2, skills, primary)


def exercise(id, key, *, kind="equation", attempted=False, visibility="public"):
    return Exercise(id, key, f"x={id}", attempted, attempted, problem_kind=kind, visibility=visibility)


def attempt(number, exercise_id, tag, *, kind="equation"):
    step = StepRevision(1, 1, 1, "3*x=9")
    check = CheckedRevision(PathCheck(1, 1, None, "valid", is_terminal=True), NOW, 1)
    return AttemptEvidence(
        number, exercise_id, "3*x+6=15", NOW + timedelta(seconds=number), tag, (step,), (check,), (), kind,
    )


def inputs(attempts, exercises, tags):
    return RecommendationInputs(EvidenceSnapshot(NOW, tuple(sorted(attempts, key=lambda a: -a.id))), tuple(exercises), tags)


def unit(angle):
    return (round(1 / sqrt(1 + angle**2), 6), round(angle / sqrt(1 + angle**2), 6))


SOURCE_ATTEMPT = attempt(1, 1, meta("a"))
TAGS = {1: meta("a"), 2: meta("b"), 3: meta("c"), 4: meta("d")}
VECTORS = {1: (1.0, 0.0), 2: unit(0.5), 3: unit(0.2), 4: (1.0, 0.0)}


def test_ranks_same_kind_candidates_by_cosine_and_ignores_cross_kind_and_assigned():
    candidates = [
        exercise(1, "src", attempted=True), exercise(2, "near"), exercise(3, "nearest"),
        exercise(4, "other-kind", kind="evaluate"),
        exercise(5, "private", visibility="assigned"),
    ]
    decision = select_embedding_similar_exercise(
        inputs([SOURCE_ATTEMPT], candidates, {**TAGS, 5: meta("e")}), ORDER, SOURCE_ATTEMPT, {**VECTORS, 5: (1.0, 0.0)},
    )
    assert (decision.exercise.id, decision.reason_code) == (3, "embedding_similar_practice")
    assert decision.trace.source_exercise_id == 1 and decision.trace.skill_key == "c"
    assert "Kỹ năng a" in decision.explanation and not any(ch.isdigit() for ch in decision.explanation)


def test_mastered_skill_ranks_after_unmastered_even_with_higher_cosine():
    history = [attempt(number, 10 + number, meta("c")) for number in (2, 3, 4)]
    tags = {**TAGS, 12: meta("c"), 13: meta("c"), 14: meta("c")}
    decision = select_embedding_similar_exercise(
        inputs([SOURCE_ATTEMPT, *history], [exercise(1, "src", attempted=True), exercise(2, "near"), exercise(3, "nearest")], tags),
        ORDER, SOURCE_ATTEMPT, VECTORS,
    )
    assert decision.exercise.id == 2


@pytest.mark.parametrize("vectors", [{}, {2: (1.0, 0.0)}, {1: (1.0, 0.0)}])
def test_returns_none_without_source_or_candidate_vectors(vectors):
    data = inputs([SOURCE_ATTEMPT], [exercise(1, "src", attempted=True), exercise(2, "near")], TAGS)
    assert select_embedding_similar_exercise(data, ORDER, SOURCE_ATTEMPT, vectors) is None


def test_source_is_latest_eligible_attempt_unless_a_practiced_skill_needs_work():
    latest = attempt(5, 1, meta("a"))
    data = inputs([latest], [exercise(1, "src", attempted=True)], TAGS)
    assert select_embedding_source(data) is latest
    history = [attempt(number, 20 + number, meta("c")) for number in (2, 3, 4)]
    data = inputs([latest, *history], [exercise(1, "src", attempted=True)], TAGS)
    assert select_embedding_source(data) is history[-1]
    assert select_embedding_source(inputs([], [], {})) is None


def service(embeddings, data):
    adaptation = Mock()
    adaptation.load_recommendation_inputs.return_value = data
    return RecommendationService(Mock(), adaptation, mode="embedding", embeddings=embeddings)


def exhausted_inputs():
    return inputs([SOURCE_ATTEMPT], [exercise(1, "src", attempted=True), exercise(2, "b"), exercise(3, "c")], TAGS)


def test_embedding_mode_falls_through_to_tier_three_only_when_earlier_tiers_return_none():
    store = Mock()
    store.load.return_value = {1: (1.0, 0.0), 2: unit(0.5), 3: unit(0.2)}
    result = service(store, exhausted_inputs()).recommend(7)
    assert (result.exercise.id, result.reason_code) == (3, "embedding_similar_practice")
    assert set(store.load.call_args.args[0]) == {1, 2, 3}


def test_embedding_mode_falls_back_to_baseline_without_valid_vectors():
    store = Mock()
    store.load.return_value = {}
    assert service(store, exhausted_inputs()).recommend(7).reason_code == "fallback_not_attempted"


def test_embedding_mode_requires_a_store():
    with pytest.raises(ValueError):
        RecommendationService(Mock(), Mock(), mode="embedding")


def test_document_matches_the_b0_spike_documents_used_for_dec03():
    catalog = read_catalog()
    for key, row in catalog["exercises"].items():
        secondary = sorted(row.get("secondary_skill_keys") or [])
        names = catalog["skills"]
        tags = ExerciseMetadata(
            row["difficulty_rank"],
            tuple(Skill(k, names[k]) for k in (row["primary_skill_key"], *secondary)),
            row["primary_skill_key"],
        )
        item = Exercise(
            0, key, row["equation_text"], False, False,
            assume_pos=row.get("assume_pos", False), statement=row.get("statement"),
        )
        expected = build_pedagogical_document(key, {**row, "secondary_skill_keys": secondary}, names)
        assert build_document(item, tags) == expected, key


def test_hash_and_normalisation():
    assert content_hash("a") != content_hash("b")
    assert sum(x * x for x in l2_normalize((3.0, 4.0))) == pytest.approx(1.0)
    assert l2_normalize((0.0, 0.0)) == (0.0, 0.0)
