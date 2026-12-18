"""Check the internal staff digest against rows in mathcdt_test."""

from dataclasses import asdict
from datetime import timedelta, timezone
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
import pytest

from server.demo_data import (
    ASSIGNMENTS, PRIMARY_TEACHER, SECONDARY_TEACHER, STUDENT_PROFILES, TEACHER_EXERCISES, UNVERIFIED_STUDENTS,
)
from server.seed_adaptation_catalog import load_catalog
from server.src.modules.accounts import AccountService, SessionEvidence, SignedSessionResolver
from server.src.modules.accounts.service import hash_password
from server.src.modules.adaptation.digest import build_learner_digest
from server.src.modules.adaptation.repository import AdaptationRepository
from server.src.modules.adaptation.service import derive_attempt_facts
from server.src.modules.practice import learner_digest
from server.src.modules.practice.learner_digest import ExcludedLearner, LearnerDigestService
from server.src.modules.practice.service import PracticeForbidden
from tests.integration.test_adaptation_evidence import adaptation_db
from tests.learner_digest_support import AS_OF, CATALOG, demo_history, demo_snapshot, expected_segment


ADMIN = "admin@example.test"
PASSWORD = "test-password"


def _insert_help(db, attempt_id, help_row, *, status="published"):
    published = help_row.published_at if status == "published" else None
    assistance = help_row.assistance if published else None
    response = Jsonb({"kind": "answer", "assistance_type": assistance}) if published else None
    db.execute(
        """
        insert into tutoring_exchanges (
            id, attempt_id, client_request_key, selected_step_id, check_id,
            attempt_state_version, context_manifest, question, help_level, status,
            published_response, published_assistance, model_id, prompt_version, policy_version,
            created_at, expires_at, finished_at, published_at
        ) overriding system value values (
            %s, %s, %s, %s, %s, %s, '{}', 'Fixture', %s, %s, %s, %s, 'test',
            repeat('a', 64), 'test', %s, %s, %s, %s
        )
        """,
        (help_row.id, attempt_id, uuid4(), help_row.selected_step_id, help_row.selected_check_id,
         help_row.state_version, help_row.assistance, status, response, assistance,
         help_row.published_at - timedelta(seconds=2), help_row.published_at + timedelta(minutes=2),
         published, published),
    )


def _insert_attempt(db, student_id, attempt):
    db.execute(
        """
        insert into practice_attempts (
            id, owner_id, exercise_id, original_equation, client_attempt_key, state_version,
            completed, created_at, updated_at, problem_kind, assume_pos
        ) overriding system value values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (attempt.id, student_id, attempt.exercise_id, attempt.original_equation, uuid4(), len(attempt.steps),
         derive_attempt_facts(attempt).completed, attempt.checks[0].checked_at - timedelta(seconds=92),
         attempt.updated_at, attempt.problem_kind, attempt.assume_pos),
    )
    for step, row in zip(attempt.steps, attempt.checks, strict=True):
        db.execute(
            """
            insert into practice_steps (
                id, attempt_id, position, revision_number, client_submission_key, equation_text, submitted_at, removed
            ) overriding system value values (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (step.id, attempt.id, step.position, step.revision_number, uuid4(), step.equation_text,
             row.checked_at - timedelta(seconds=2), step.removed),
        )
        check = row.check
        db.execute(
            """
            insert into practice_checks (
                id, attempt_id, step_id, predecessor_step_id, outcome, feedback, checked_at,
                is_terminal, recorded_state_version
            ) overriding system value values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (check.id, attempt.id, check.step_id, check.predecessor_step_id, check.outcome, check.feedback,
             row.checked_at, check.is_terminal, row.state_version),
        )
        if row.error:
            pattern_id, = db.execute(
                "select id from error_patterns where pattern_key = %s and revision_number = %s",
                (row.error.pattern_key, row.error.revision),
            ).fetchone()
            db.execute(
                "insert into error_observations (check_id, error_pattern_id, recorded_at) values (%s, %s, %s)",
                (check.id, pattern_id, row.checked_at),
            )
    for help_row in attempt.help:
        _insert_help(db, attempt.id, help_row)


@pytest.fixture
def seeded_digest_db(adaptation_db):
    db, url = adaptation_db
    with psycopg.connect(url, row_factory=dict_row) as connection:
        load_catalog(connection, CATALOG, apply=True)
    people = {email: "student" for email in STUDENT_PROFILES}
    people.update({PRIMARY_TEACHER: "teacher", SECONDARY_TEACHER: "teacher", ADMIN: "admin"})
    password_hash = hash_password(PASSWORD)
    accounts = {
        email: db.execute(
            "insert into accounts (email, password_hash, role, verified_at) values (%s, %s, %s, %s) returning id",
            (email, password_hash, role, None if email in UNVERIFIED_STUDENTS else AS_OF),
        ).fetchone()[0]
        for email, role in people.items()
    }
    for spec in TEACHER_EXERCISES:
        exercise_id, = db.execute(
            """
            insert into exercises (
                exercise_key, equation_text, problem_kind, visibility, difficulty_rank, statement, reviewed_at, author_id
            ) values (%s, %s, %s, %s, %s, %s, %s, %s) returning id
            """,
            (spec.exercise_key, spec.equation_text, spec.problem_kind, spec.visibility, spec.difficulty_rank,
             spec.statement, AS_OF, accounts[PRIMARY_TEACHER]),
        ).fetchone()
        db.execute(
            """
            insert into exercise_skills (exercise_id, skill_id, reviewed_at, is_primary)
            select %s, id, %s, true from skills where skill_key = %s
            """,
            (exercise_id, AS_OF, spec.primary_skill_key),
        )
    exercise_ids = dict(db.execute("select exercise_key, id from exercises").fetchall())
    history = demo_history(exercise_ids)
    with db.transaction():
        for index, spec in enumerate(ASSIGNMENTS, start=1000):
            db.execute(
                """
                insert into exercise_assignments (id, exercise_id, student_id, assigned_by, due_at, note, assigned_at)
                overriding system value values (%s, %s, %s, %s, %s, %s, %s)
                """,
                (index, exercise_ids[spec.exercise_key], accounts[spec.student_email], accounts[spec.assigner_email],
                 AS_OF + timedelta(hours=spec.due_hours), spec.note, AS_OF - timedelta(days=spec.assigned_days_ago)),
            )
        for email, attempts in history[0].items():
            for attempt in attempts:
                _insert_attempt(db, accounts[email], attempt)

    auth = AccountService(url, bytes(32), "https://testserver")
    service = LearnerDigestService(AdaptationRepository(url), SignedSessionResolver(auth))
    return db, accounts, exercise_ids, history, auth, service


def _session(auth, email, method="POST"):
    token = auth.login(email, PASSWORD)
    return SessionEvidence(token, auth.csrf_for(token), method)


def test_digest_all_demo_students(seeded_digest_db):
    db, accounts, _, history, auth, service = seeded_digest_db
    session = _session(auth, PRIMARY_TEACHER)
    results = service.read(session, [accounts[email] for email in STUDENT_PROFILES], as_of=AS_OF)
    assert len(results) == 31
    for email in STUDENT_PROFILES:
        result = results[accounts[email]]
        if expected_segment(email) == "unverified":
            assert asdict(result) == {"status": "unverified", "reason": "Chưa xác thực email"}
        else:
            expected = build_learner_digest(*demo_snapshot(email, history))
            assert result == expected, email
            assert result.segment == expected_segment(email), email
    lapsed = accounts["trang.ton@student.mathcdt.dev"]
    boundary = results[lapsed].latest_attempt.at + timedelta(days=14)
    assert service.read(session, [lapsed], as_of=boundary)[lapsed].segment == "developing"
    assert service.read(session, [lapsed], as_of=boundary + timedelta(microseconds=1))[lapsed].segment == "lapsed"
    cold_students = [accounts[email] for email in STUDENT_PROFILES if expected_segment(email) == "cold_start"]
    before, = db.execute("select clock_timestamp()").fetchone()
    current = service.read(session, cold_students)
    after, = db.execute("select clock_timestamp()").fetchone()
    clocks = {result.as_of for result in current.values()}
    assert len(clocks) == 1
    clock = clocks.pop()
    assert clock.tzinfo == timezone.utc
    assert before <= clock <= after


def test_role_csrf_and_targets(seeded_digest_db, monkeypatch):
    db, accounts, _, history, auth, service = seeded_digest_db
    email = "binh.tran@student.mathcdt.dev"
    teacher = _session(auth, PRIMARY_TEACHER)
    student = _session(auth, email)
    admin = _session(auth, ADMIN)
    unverified = accounts[UNVERIFIED_STUDENTS[0]]
    db.execute(
        """
        insert into practice_attempts (owner_id, exercise_id, original_equation, client_attempt_key)
        values (%s, %s, 'x+1=2', %s)
        """,
        (unverified, history[0][email][0].exercise_id, uuid4()),
    )

    original = learner_digest.load_evidence
    loaded = []

    def track_load(cursor, owner_id):
        loaded.append(owner_id)
        return original(cursor, owner_id)

    monkeypatch.setattr(learner_digest, "load_evidence", track_load)
    with pytest.raises(PracticeForbidden):
        service.read(student, [accounts[email]])
    with pytest.raises(PracticeForbidden):
        service.read(SessionEvidence(teacher.session_token, None, "POST"), [accounts[email]])
    with pytest.raises(PracticeForbidden):
        service.read(SessionEvidence(teacher.session_token, "invalid", "POST"), [accounts[email]])
    assert loaded == []
    targets = [accounts[email], unverified, accounts[PRIMARY_TEACHER], accounts[ADMIN], 10_000_000]
    for session in (teacher, admin):
        results = service.read(session, targets, as_of=AS_OF)
        assert results[accounts[email]].segment == "developing"
        assert results[unverified] == ExcludedLearner("unverified", "Chưa xác thực email")
        for target in targets[2:]:
            assert results[target] == ExcludedLearner("invalid_target", "Học sinh không hợp lệ")
    assert loaded == [accounts[email], accounts[email]]


def test_cross_teacher_deadlines_ignore_completed_revoked_and_retired(seeded_digest_db):
    db, accounts, exercises, history, auth, service = seeded_digest_db
    email = "mai.ly@student.mathcdt.dev"
    student, teacher2 = accounts[email], accounts[SECONDARY_TEACHER]
    due = AS_OF - timedelta(days=1)
    finished, open_exercise = exercises["linear-fraction"], exercises["linear-one-step-add"]
    db.execute("update exercise_assignments set due_at = %s where exercise_id = %s and student_id = %s",
               (due, finished, student))
    db.execute(
        "update practice_attempts set completed = false where owner_id = %s and exercise_id = %s",
        (student, finished),
    )
    for key, revoked_at in (("linear-one-step-add", None), ("linear-one-step-sub", AS_OF), ("linear-one-step-zero", None)):
        db.execute(
            """
            insert into exercise_assignments (exercise_id, student_id, assigned_by, due_at, revoked_at)
            values (%s, %s, %s, %s, %s)
            """,
            (exercises[key], student, teacher2, due, revoked_at),
        )
    db.execute("update exercises set retired_at = %s where id = %s", (AS_OF, exercises["linear-one-step-zero"]))
    session = _session(auth, PRIMARY_TEACHER)
    digest = service.read(session, [student], as_of=AS_OF)[student]
    assert digest.segment == "support_dependent"
    assert digest.with_published_help.completed == 2
    assert [entry.exercise_id for entry in digest.overdue] == [open_exercise]

    attempt = next(row for row in history[0][email] if row.exercise_id == finished)
    db.execute("update practice_attempts set hidden_at = %s where id = %s", (AS_OF, attempt.id))
    read_again = service.read(session, [student], as_of=AS_OF)[student]
    assert read_again.attempt_count == digest.attempt_count - 1
    assert read_again.with_published_help.completed == 1
    assert read_again.segment == "developing"
    assert {entry.exercise_id for entry in read_again.overdue} == {open_exercise, finished}


def test_digest_snapshot_and_unpublished_help(seeded_digest_db, monkeypatch):
    db, accounts, exercises, history, auth, service = seeded_digest_db
    email = "mai.ly@student.mathcdt.dev"
    student = accounts[email]
    attempt = next(row for row in history[0][email] if row.exercise_id == exercises["linear-fraction"])
    last_help = attempt.help[-1]
    db.execute("delete from tutoring_exchanges where id = %s", (last_help.id,))
    _insert_help(db, attempt.id, last_help, status="pending")
    other = exercises["linear-one-step-add"]
    db.execute(
        "insert into exercise_assignments (exercise_id, student_id, assigned_by) values (%s, %s, %s)",
        (other, student, accounts[SECONDARY_TEACHER]),
    )
    session = _session(auth, PRIMARY_TEACHER)
    digest = service.read(session, [student], as_of=AS_OF)[student]
    assert digest.segment == "developing"
    assert digest.with_published_help.eligible == 2
    assert all(not skill.errors for skill in digest.skills)

    original = learner_digest.load_evidence

    def mutate_after_target_lookup(cursor, owner_id):
        with db.transaction():
            db.execute("update practice_attempts set hidden_at = %s where id = %s", (AS_OF, attempt.id))
            db.execute(
                "update exercise_assignments set due_at = %s where student_id = %s and exercise_id = %s",
                (AS_OF - timedelta(days=1), student, other),
            )
            db.execute("update accounts set verified_at = null where id = %s", (student,))
        return original(cursor, owner_id)

    with monkeypatch.context() as scoped:
        scoped.setattr(learner_digest, "load_evidence", mutate_after_target_lookup)
        assert service.read(session, [student], as_of=AS_OF)[student] == digest
    assert service.read(session, [student], as_of=AS_OF)[student] == ExcludedLearner("unverified", "Chưa xác thực email")
    db.execute("update accounts set verified_at = %s where id = %s", (AS_OF, student))
    changed = service.read(session, [student], as_of=AS_OF)[student]
    assert changed.attempt_count == digest.attempt_count - 1
    assert [entry.exercise_id for entry in changed.overdue] == [other]
