from collections import Counter
from contextlib import nullcontext
from dataclasses import replace
from datetime import timedelta, timezone
from fractions import Fraction
from unittest.mock import Mock

import pytest

from server.demo_data import ATTEMPTS, STUDENT_PROFILES, UNVERIFIED_STUDENTS
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.adaptation.digest import assess_proposal, build_learner_digest
from server.src.modules.adaptation.model import EvidenceSnapshot
from server.src.modules.adaptation.service import derive_attempt_facts
from server.src.modules.practice.learner_digest import ExcludedLearner, LearnerDigestService
from server.src.modules.practice.service import PracticeForbidden
from tests.learner_digest_support import AS_OF, EXERCISE_IDS, demo_history, demo_snapshot, expected_segment


@pytest.fixture(scope="module")
def history():
    return demo_history()


@pytest.mark.parametrize("email", [email for email in STUDENT_PROFILES if email not in UNVERIFIED_STUDENTS])
def test_demo_digest_segments(email, history):
    evidence, deadlines = demo_snapshot(email, history)
    digest = build_learner_digest(evidence, deadlines)
    specs = [spec for spec in ATTEMPTS if spec.student_email == email]
    assert digest.attempt_count == len(specs)
    assert digest.without_published_help.completed + digest.with_published_help.completed == sum(
        spec.expected_completed for spec in specs
    )
    assert digest.segment == expected_segment(email), digest


def test_demo_oracle_has_all_31_students():
    assert Counter(expected_segment(email) for email in STUDENT_PROFILES) == {
        "weak": 5, "support_dependent": 4, "developing": 10, "advanced": 4,
        "cold_start": 3, "lapsed": 3, "unverified": 2,
    }


@pytest.mark.parametrize("actor", [None, VerifiedAccount(1, "student")])
def test_requires_staff_session_before_opening_snapshot(actor):
    repository = Mock()
    resolver = Mock()
    resolver.resolve.return_value = actor
    session = SessionEvidence("session", None, "POST")
    with pytest.raises(PracticeForbidden):
        LearnerDigestService(repository, resolver).read(session, [2, 3])
    resolver.resolve.assert_called_once_with(session)
    repository.read_snapshot.assert_not_called()


@pytest.mark.parametrize("role", ["teacher", "admin"])
def test_excluded_targets_have_no_history_reads(role):
    cursor = Mock()
    cursor.fetchall.return_value = [{"id": 2, "verified_at": None}]
    repository = Mock()
    repository.read_snapshot.return_value = nullcontext(cursor)
    resolver = Mock()
    resolver.resolve.return_value = VerifiedAccount(1, role)
    result = LearnerDigestService(repository, resolver).read(SessionEvidence("session", "csrf", "POST"), [2, 3])
    assert result == {
        2: ExcludedLearner("unverified", "Chưa xác thực email"),
        3: ExcludedLearner("invalid_target", "Học sinh không hợp lệ"),
    }
    cursor.execute.assert_called_once()


def test_demo_unverified_students_are_excluded():
    ids = dict(zip(UNVERIFIED_STUDENTS, (91, 104), strict=True))
    cursor = Mock()
    cursor.fetchall.return_value = [{"id": student_id, "verified_at": None} for student_id in ids.values()]
    repository = Mock()
    repository.read_snapshot.return_value = nullcontext(cursor)
    resolver = Mock()
    resolver.resolve.return_value = VerifiedAccount(1, "teacher")
    results = LearnerDigestService(repository, resolver).read(SessionEvidence("session", "csrf", "POST"), ids.values())
    for email, student_id in ids.items():
        assert results[student_id] == ExcludedLearner(expected_segment(email), "Chưa xác thực email")
    cursor.execute.assert_called_once()


def test_digest_is_independent_of_attempt_and_exercise_ids(history):
    evidence, deadlines = demo_snapshot("dung.pham@student.mathcdt.dev", history)
    remapped = tuple(replace(attempt, id=attempt.id + 10_000, exercise_id=attempt.exercise_id + 5000)
                     for attempt in reversed(evidence.attempts))
    original = build_learner_digest(evidence, deadlines)
    shifted = build_learner_digest(replace(evidence, attempts=remapped))
    assert shifted.segment == original.segment == "weak"
    assert shifted.without_published_help == original.without_published_help
    assert [skill.key for skill in shifted.skills] == [skill.key for skill in original.skills]


def test_lapsed_boundary_and_clock_shift(history):
    evidence, overdue = demo_snapshot("trang.ton@student.mathcdt.dev", history)
    latest_attempt = max(evidence.attempts, key=lambda attempt: attempt.updated_at)
    boundary = latest_attempt.updated_at + timedelta(days=14)
    assert build_learner_digest(replace(evidence, snapshot_at=boundary)).segment == "developing"
    assert build_learner_digest(replace(
        evidence, snapshot_at=boundary + timedelta(microseconds=1),
    )).segment == "lapsed"
    shifted = replace(
        evidence, snapshot_at=AS_OF + timedelta(days=30),
        attempts=tuple(replace(attempt, id=attempt.id + 5000) for attempt in evidence.attempts),
    )
    digest = build_learner_digest(shifted, overdue)
    assert digest.segment == "lapsed"
    assert digest.latest_attempt.at == latest_attempt.updated_at
    assert digest.latest_attempt.difficulty == latest_attempt.metadata.difficulty
    assert digest.latest_attempt.problem_kind == latest_attempt.problem_kind
    assert digest.recent_attempt_count == 0
    assert digest.without_published_help.rate is None
    assert digest.skills == ()
    assert digest.overdue == overdue


def test_error_stays_current_on_other_attempts_and_revisions_count_once(history):
    evidence, _ = demo_snapshot("binh.tran@student.mathcdt.dev", history)
    distribution = next(row for row in evidence.attempts if row.exercise_id == EXERCISE_IDS["linear-distribute"])
    assert any(row.error for row in distribution.checks)
    assert derive_attempt_facts(distribution).error is None

    chi, _ = demo_snapshot("chi.le@student.mathcdt.dev", history)
    wrong = next(row for row in chi.attempts if row.exercise_id == distribution.exercise_id)
    digest = build_learner_digest(EvidenceSnapshot(AS_OF, (wrong, distribution)))
    skill = digest.skills[0]
    assert skill.key == "linear-equation-distribution"
    assert skill.mastery.count == 2
    assert skill.errors[0].sample_count == 1
    assert digest.without_published_help.eligible == 2
    assert digest.without_published_help.rate == Fraction(1, 2)


def test_ranked_skills_and_mastery_prior(history):
    evidence, deadlines = demo_snapshot("dung.pham@student.mathcdt.dev", history)
    digest = build_learner_digest(evidence, deadlines)
    first = digest.skills[0]
    assert first.key == "linear-equation-distribution"
    assert first.mastery.score == Fraction(1, 4)
    assert sum(error.sample_count for error in first.errors) == 2
    helped, _ = demo_snapshot("linh.ngo@student.mathcdt.dev", history)
    digest = build_learner_digest(helped)
    expansion = next(skill for skill in digest.skills if skill.key == "polynomial-expansion")
    assert expansion.mastery.count == 0
    assert expansion.mastery.score == Fraction(1, 2)


def test_evidence_window_uses_check_time_for_errors_and_mastery(history):
    evidence, _ = demo_snapshot("chi.le@student.mathcdt.dev", history)
    attempt = next(row for row in evidence.attempts if row.exercise_id == EXERCISE_IDS["linear-two-step"])
    edge = AS_OF - timedelta(days=30)
    checked = replace(attempt.checks[0], checked_at=edge)
    old = replace(checked, checked_at=edge - timedelta(microseconds=1))
    future = replace(checked, checked_at=AS_OF + timedelta(microseconds=1))

    for check, expected in ((old, 0), (checked, 1), (future, 0)):
        digest = build_learner_digest(EvidenceSnapshot(AS_OF, (replace(attempt, checks=(check,)),)))
        assert digest.recent_attempt_count == 1
        skill = digest.skills[0]
        assert skill.mastery.count == expected
        assert len(skill.errors) == expected


def test_proposal_assessments_use_consistent_attempts_at_the_requested_skill(history):
    evidence, _ = demo_snapshot("chi.le@student.mathcdt.dev", history)
    digest = build_learner_digest(evidence)
    options = dict(skill_key="linear-equation-balance", signal="error", error_code="wrong-sign-constant-transfer")
    assessment = assess_proposal(digest, **options, anchor="direct")
    assert assessment.confidence == "medium"
    assert assessment.evidence.sample_count == 3
    assert assessment.evidence.error_label == "Sai dấu khi chuyển hạng tử"
    assert "3 lượt làm" in assessment.rationale
    assert assess_proposal(digest, **options, anchor="weak").confidence == "low"
    assert assess_proposal(digest, skill_key="linear-equation-fractions", signal="mastery", anchor="direct").confidence == "low"

    wrong = next(row for row in evidence.attempts if row.exercise_id == EXERCISE_IDS["linear-two-step"])
    samples = tuple(replace(wrong, id=index) for index in range(5))
    digest = build_learner_digest(EvidenceSnapshot(AS_OF, samples))
    assert assess_proposal(digest, **options, anchor="direct").confidence == "high"
    assert assess_proposal(digest, **options, anchor="indirect").confidence == "medium"
    cold = build_learner_digest(EvidenceSnapshot(AS_OF, ()))
    assessment = assess_proposal(cold, skill_key=None, signal="diagnostic", anchor="direct")
    assert assessment.confidence == "low"
    assert assessment.evidence.reason_code == "cold_start"


def test_three_help_offers_on_one_attempt_yield_low_proposal_confidence(history):
    evidence, _ = demo_snapshot("mai.ly@student.mathcdt.dev", history)
    helped = next(row for row in evidence.attempts if len(row.help) == 2)
    help_rows = (*helped.help, replace(helped.help[-1], id=helped.help[-1].id + 1))
    digest = build_learner_digest(EvidenceSnapshot(AS_OF, (replace(helped, help=help_rows),)))
    assessment = assess_proposal(digest, skill_key="linear-equation-fractions", signal="support", anchor="direct")
    assert digest.segment == "support_dependent"
    assert assessment.confidence == "low"
    assert assessment.evidence.sample_count == 1
    assert "MathCDT đã gửi 3 lượt trợ giúp" in assessment.rationale


def test_deadline_uses_utc_and_excludes_completed_exercises(history):
    evidence, deadlines = demo_snapshot("an.nguyen@student.mathcdt.dev", history)
    overdue = replace(deadlines[0], due_at=AS_OF - timedelta(seconds=1))
    assert build_learner_digest(evidence, (overdue,)).overdue == ()
    other_zone = timezone(timedelta(hours=7))
    overdue = replace(overdue, exercise_id=EXERCISE_IDS["linear-fraction"],
                      due_at=overdue.due_at.astimezone(other_zone))
    due_now = replace(deadlines[1], due_at=AS_OF, exercise_id=EXERCISE_IDS["linear-distribute"])
    digest = build_learner_digest(evidence, (due_now, overdue))
    assert digest.overdue == (overdue,)
    assert digest.overdue[0].due_at.tzinfo == timezone.utc
