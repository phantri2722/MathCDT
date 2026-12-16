"""Verify adaptation migrations and evidence in an isolated PostgreSQL schema."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
import pytest

from server.src.app import create_app
from server.seed_adaptation_catalog import load_catalog, read_catalog
from server.src.modules.accounts import VerifiedAccount
from server.src.modules.accounts.service import hash_password
from server.src.modules.adaptation import repository
from server.src.modules.adaptation.service import build_learner_profile, derive_attempt_facts
from server.src.modules.mathematics import StackCheck, StackTechnicalError
from server.src.modules.practice import PracticeRepository, PracticeService
from server.src.modules.practice.repository import PracticeTransaction
from server.src.modules.recommendations.service import RecommendationService
from server.src.modules.tutoring.model import TutoringFailure, TutoringRequest
from server.src.modules.tutoring.repository import TutoringRepository
from server.src.modules.tutoring.service import TutoringService
from server.src.modules.tutoring.tests.fakes import FakeTutor, candidate_response
from tests.integration.tutoring_support import _test_database_url
from evaluation.adaptation.audit_catalog import audit


ROOT = Path(__file__).resolve().parents[2]


class _TestDsn(str):
    def __repr__(self):
        return "<test database connection>"


@pytest.fixture
def adaptation_db():
    database_url = _test_database_url()
    schema = f"adaptation_{uuid4().hex}"
    with psycopg.connect(database_url, autocommit=True, connect_timeout=5) as db:
        assert db.execute("select current_database()").fetchone() == ("mathcdt_test",)
        db.execute(sql.SQL("create schema {}").format(sql.Identifier(schema)))
        db.execute(sql.SQL("set search_path to {}").format(sql.Identifier(schema)))
        try:
            for migration in sorted((ROOT / "server/migrations").glob("*.sql")):
                db.execute(migration.read_text(encoding="utf-8"))
            db.execute((ROOT / "server/seeds/dev_exercises.sql").read_text(encoding="utf-8"))
            yield db, _TestDsn(make_conninfo(database_url, options=f"-c search_path={schema}"))
        finally:
            db.execute(sql.SQL("drop schema {} cascade").format(sql.Identifier(schema)))


def seed_adaptation(db):
    db.execute((ROOT / "server/seeds/dev_adaptation_metadata.sql").read_text(encoding="utf-8"))


def create_owner(db):
    return db.execute(
        "insert into accounts (email, password_hash) values (%s, 'test') returning id",
        (f"{uuid4()}@example.test",),
    ).fetchone()[0]


def import_catalog(url, skills=None):
    with psycopg.connect(url, row_factory=dict_row) as db:
        return load_catalog(db, read_catalog(), apply=True, skills=skills)


def test_curriculum_audit_covers_entire_seed_and_import_is_atomic(adaptation_db):
    db, url = adaptation_db
    catalog = read_catalog()
    import_catalog(url)
    import_catalog(url)
    with psycopg.connect(url, row_factory=dict_row) as connection:
        report = audit(connection, catalog)
        assert report["reviewed_exercises"] == len(catalog["exercises"])
        assert not report["missing_primary_or_rank"]
        assert not report["unmapped_bank_keys"]
        assert not report["missing_bank_keys"]
        assert not report["drifted_reviewed_content"]
        assert {skill["skill_key"] for skill in report["skills"]} == set(catalog["skills"])
        assert all(skill["comparable_bank_ready"] and skill["active_reviewed_patterns"] for skill in report["skills"])
    catalog["exercises"]["linear-two-step"]["equation_text"] = "x=0"
    catalog["exercises"]["poly-factor-diff-squares"]["difficulty_rank"] = 3
    with pytest.raises(ValueError, match="linear-two-step"):
        with psycopg.connect(url, row_factory=dict_row) as connection:
            load_catalog(connection, catalog, apply=True)
    assert db.execute("select difficulty_rank from exercises where exercise_key='poly-factor-diff-squares'").fetchone() == (2,)


@pytest.mark.parametrize(("key", "answer", "kind"), [
    ("poly-factor-diff-squares", "(x-2)*(x+2)", "factor"),
    ("poly-expand-square", "x^2+2*x+1", "expand"),
])
def test_tagged_new_skill_isolated_recommendations(adaptation_db, monkeypatch, key, answer, kind):
    db, url = adaptation_db
    skills = {"polynomial-factorization", "polynomial-expansion"}
    expected = sum(row["primary_skill_key"] in skills for row in read_catalog()["exercises"].values())
    assert import_catalog(url, skills)["exercises"] == expected
    import_catalog(url, skills)
    exercise = db.execute("select id from exercises where exercise_key=%s", (key,)).fetchone()[0]
    owner, other = create_owner(db), create_owner(db)
    practice = PracticeService(PracticeRepository(url))
    recommender = RecommendationService(practice, repository.AdaptationRepository(url), mode="profile")

    def checker(_problem, _prior, _answer, **options):
        assert options["kind"] == kind
        return StackCheck("valid", True)

    monkeypatch.setattr("server.src.modules.practice.service.check_stack_step", checker)
    for _ in range(3):
        state = practice.create_attempt(owner, exercise, uuid4())
        assert practice.submit_step(owner, state.id, 1, answer, uuid4(), 0).completed
    chosen = recommender.recommend(owner)
    assert chosen.reason_code == "skill_practice"
    assert chosen.exercise.problem_kind == kind
    assert "kỹ năng" in chosen.explanation
    assert recommender.recommend(other).reason_code == "not_attempted"
    tutor = TutoringService(TutoringRepository(url), FakeTutor([candidate_response()]))
    request = TutoringRequest(state.current_path.steps[0].id if state.current_path.steps else None,
                              "Cho mình một gợi ý?", "hint", 1, uuid4())
    assert tutor.ask(owner, state.id, request, reauthorize=lambda: True).has_published_tutoring
    assert recommender.recommend(owner).reason_code == "follow_up_after_help"


def test_nonlinear_checked_error_recommendation_and_strategy_context(adaptation_db, monkeypatch):
    db, url = adaptation_db
    import_catalog(url, ["polynomial-expansion"])
    exercise = db.execute("select id from exercises where exercise_key='poly-expand-square'").fetchone()[0]
    owner = create_owner(db)
    practice = PracticeService(PracticeRepository(url))
    evidence = repository.AdaptationRepository(url)
    recommendation = RecommendationService(practice, evidence, mode="targeted")
    monkeypatch.setattr(
        "server.src.modules.practice.service.check_stack_step",
        lambda root, prior, answer, **options: StackCheck(
            "invalid" if answer == "x^2+1" else "valid", answer != "x^2+1",
        ),
    )
    prior = practice.create_attempt(owner, exercise, uuid4())
    practice.submit_step(owner, prior.id, 1, "x^2+2*x+1", uuid4(), 0)
    active = practice.create_attempt(owner, exercise, uuid4())
    invalid = practice.submit_step(owner, active.id, 1, "x^2+1", uuid4(), 0)
    assert recommendation.recommend(owner).reason_code == "recognized_error"
    fake = FakeTutor([candidate_response()])
    tutor = TutoringService(TutoringRepository(url), fake, adaptation_enabled=True)
    tutor.ask(
        owner, active.id, TutoringRequest(invalid.current_path.steps[0].id, "Có gì sai?", "hint", 1, uuid4()),
        reauthorize=lambda: True,
    )
    projected = fake.contexts[0].provider_context["evidence"]["reviewed_adaptation"]
    assert "hạng tử chéo" in projected["current_diagnosis"]
    assert "bình phương tổng" in projected["prior_strategy"]
    practice.submit_step(owner, active.id, 1, "x^2+2*x+1", uuid4(), 1)
    assert recommendation.recommend(owner).reason_code == "follow_up_after_help"


def test_metadata_seed_is_repeatable_and_preserves_untagged_exercises(adaptation_db):
    db, _ = adaptation_db
    seed_adaptation(db)
    seed_adaptation(db)
    assert db.execute("select count(*) from skills").fetchone() == (1,)
    assert db.execute("select count(*) from exercise_skills").fetchone() == (3,)
    assert db.execute("select count(*) from error_patterns").fetchone() == (1,)
    assert db.execute("select count(*) from exercises where difficulty_rank = 2").fetchone() == (3,)
    assert db.execute(
        "select difficulty_rank from exercises where exercise_key = 'linear-distribute'"
    ).fetchone() == (None,)
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("update exercises set difficulty_rank = 0")
    column = db.execute(
        "select is_nullable from information_schema.columns "
        "where table_schema = current_schema() and table_name = 'practice_checks' "
        "and column_name = 'recorded_state_version'"
    ).fetchone()
    assert column == ("YES",)


def test_reviewed_tags_are_cleared_when_an_unused_exercise_changes(adaptation_db):
    db, url = adaptation_db
    seed_adaptation(db)
    exercise = db.execute(
        "select id from exercises where exercise_key = 'linear-two-step'"
    ).fetchone()[0]
    with PracticeRepository(url).transaction() as transaction:
        transaction.update_exercise_equation(exercise, "3*x-5=7")
    assert db.execute(
        "select count(*) from exercise_skills where exercise_id = %s", (exercise,),
    ).fetchone() == (1,)
    with PracticeRepository(url).transaction() as transaction:
        transaction.update_exercise_equation(exercise, "2*x+3=7")
    assert db.execute("select difficulty_rank from exercises where id = %s", (exercise,)).fetchone() == (None,)
    assert db.execute(
        "select count(*) from exercise_skills where exercise_id = %s", (exercise,),
    ).fetchone() == (0,)


def test_checked_revisions_scoping_and_snapshot(adaptation_db, monkeypatch):
    db, url = adaptation_db
    seed_adaptation(db)
    owner, other = create_owner(db), create_owner(db)
    exercise = db.execute(
        "select id from exercises where exercise_key = 'linear-two-step'"
    ).fetchone()[0]
    practice = PracticeService(PracticeRepository(url))
    adaptation = repository.AdaptationRepository(url)
    recommender = RecommendationService(practice, adaptation, mode="targeted")
    start = practice.create_attempt(owner, exercise, uuid4())
    practice.create_attempt(other, exercise, uuid4())
    outcomes = iter((None, StackCheck("invalid"), StackCheck("valid"), StackCheck("valid", True)))

    def stack_check(*_):
        outcome = next(outcomes)
        if outcome is None:
            raise StackTechnicalError("test outage")
        return outcome

    monkeypatch.setattr("server.src.modules.practice.service.check_stack_step", stack_check)
    key = uuid4()
    failed = practice.submit_step(owner, start.id, 1, "3*x=2", key, 0)
    assert derive_attempt_facts(adaptation.load_evidence(owner).attempts[0]).error is None
    retry = practice.retry_check(owner, start.id, failed.current_path.steps[0].id, 1)
    practice.submit_step(owner, start.id, 1, "3*x=2", key, 0)
    snapshot = adaptation.load_evidence(owner)
    assert len(snapshot.attempts) == 1
    assert [row.state_version for row in snapshot.attempts[0].checks] == [1, 2]
    assert derive_attempt_facts(snapshot.attempts[0]).error.pattern_key == "wrong-sign-constant-transfer"
    targeted = recommender.recommend(owner)
    assert targeted.reason_code == "recognized_error"
    assert targeted.exercise.exercise_key == "linear-two-step-neg-coeff"
    assert "Sai dấu" in targeted.explanation
    assert recommender.recommend(other).reason_code == "not_attempted"

    fixed = practice.submit_step(owner, start.id, 1, "3*x=12", uuid4(), retry.state_version)
    finished = practice.submit_step(owner, start.id, 2, "x=4", uuid4(), fixed.state_version)
    assert finished.completed
    facts = derive_attempt_facts(adaptation.load_evidence(owner).attempts[0])
    assert facts.completed and facts.error is None and len(facts.valid_prefix) == 2
    assert recommender.recommend(owner).reason_code == "not_attempted"

    db.execute(
        """
        insert into tutoring_exchanges (
            attempt_id, client_request_key, attempt_state_version, context_manifest, question,
            help_level, status, published_response, published_assistance, model_id, prompt_version,
            policy_version, created_at, expires_at, finished_at, published_at
        ) values (
            %s, %s, %s, '{}', 'Why?', 'hint', 'published',
            '{"kind":"answer","assistance_type":"hint"}', 'hint', 'test', repeat('a', 64),
            'test', now(), now() + interval '5 minutes', now(), now()
        )
        """, (start.id, uuid4(), finished.state_version),
    )
    after_help = recommender.recommend(owner)
    assert after_help.reason_code == "follow_up_after_help"
    assert after_help.exercise.id == targeted.exercise.id

    original = repository.load_metadata

    def hide_between_reads(cursor, ids):
        practice.hide_attempt(owner, start.id)
        return original(cursor, ids)

    with monkeypatch.context() as scoped:
        scoped.setattr(repository, "load_metadata", hide_between_reads)
        assert len(adaptation.load_evidence(owner).attempts[0].checks) == 4
    assert adaptation.load_evidence(owner).attempts == ()
    assert len(adaptation.load_evidence(other).attempts) == 1


def test_enabled_tutoring_projects_reviewed_evidence_and_preserves_permissions(adaptation_db, monkeypatch):
    db, url = adaptation_db
    seed_adaptation(db)
    owner = create_owner(db)
    exercise = db.execute("select id from exercises where exercise_key = 'linear-two-step'").fetchone()[0]
    practice = PracticeService(PracticeRepository(url))
    monkeypatch.setattr(
        "server.src.modules.practice.service.check_stack_step",
        lambda _original, _prior, step: StackCheck("invalid" if step == "3*x=2" else "valid"),
    )
    old = practice.create_attempt(owner, exercise, uuid4())
    practice.submit_step(owner, old.id, 1, "3*x=12", uuid4(), 0)
    new = practice.create_attempt(owner, exercise, uuid4())
    invalid = practice.submit_step(owner, new.id, 1, "3*x=2", uuid4(), 0)
    step_id = invalid.current_path.steps[0].id
    provider = FakeTutor([candidate_response(), candidate_response("full_solution")])
    tutor = TutoringService(TutoringRepository(url), provider, adaptation_enabled=True)
    request = TutoringRequest(step_id, "Vì sao sai?", "hint", 1, uuid4())
    result = tutor.ask(owner, new.id, request, reauthorize=lambda: True)
    history = tutor.list_exchanges(owner, new.id, reauthorize=lambda: True)
    assert result.has_published_tutoring and history.support_suggestion[0] == "concept"
    payload = provider.contexts[0].provider_context["evidence"]["reviewed_adaptation"]
    assert "Sai dấu" in payload["current_diagnosis"]
    assert "tách hạng tử chứa ẩn" in payload["prior_strategy"]
    assert "attempt_id" not in provider.contexts[0].serialized_context
    assert len(provider.contexts[0].context_manifest["adaptation_sources"]) == 2
    assert tutor.ask(owner, new.id, request, reauthorize=lambda: True).replayed
    with pytest.raises(TutoringFailure):
        tutor.ask(owner, new.id, TutoringRequest(step_id, "Giúp thêm?", "hint", 1, uuid4()),
                  reauthorize=lambda: True)
    assert len(provider.contexts) == 2

    resolver = Mock()
    resolver.resolve.return_value = VerifiedAccount(owner)
    app = create_app(url, bytes(32), resolver, tutor_provider=provider,
                     adaptation_recommendations="profile", adaptation_tutoring="on")
    with TestClient(app) as client:
        client.cookies.set("mathcdt_session", "verified")
        response = client.get(f"/api/v1/practice/attempts/{new.id}/tutoring/exchanges")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["support_suggestion"]["attempt_state_version"] == "1"
        assert client.get("/api/v1/recommendations").json()["reason_code"] == "recognized_error"

    practice.submit_step(owner, new.id, 1, "3*x=12", uuid4(), 1)
    evidence = repository.AdaptationRepository(url).load_evidence(owner)
    hint = build_learner_profile(evidence).support[("linear-equation-balance", "hint")]
    assert hint.offered.count == 1
    assert hint.follow_ups.rate == 1


def test_publication_precedes_revision_waiting_for_the_attempt_lock(adaptation_db, monkeypatch):
    db, url = adaptation_db
    seed_adaptation(db)
    owner = create_owner(db)
    exercise = db.execute("select id from exercises where exercise_key = 'linear-two-step'").fetchone()[0]
    practice = PracticeService(PracticeRepository(url))
    tutoring = TutoringRepository(url)
    monkeypatch.setattr(
        "server.src.modules.practice.service.check_stack_step",
        lambda _original, _prior, step: StackCheck("invalid" if step == "3*x=2" else "valid"),
    )
    attempt = practice.create_attempt(owner, exercise, uuid4())
    wrong = practice.submit_step(owner, attempt.id, 1, "3*x=2", uuid4(), 0)
    selected = wrong.current_path.steps[0].id
    check_id = wrong.current_path.checks[0].id
    request = TutoringRequest(selected, "Gợi ý?", "hint", 1, uuid4())
    with tutoring.transaction() as transaction:
        exchange = transaction.reserve_exchange(
            owner, attempt.id, request, check_id=check_id, context_manifest={},
            model_id="test", prompt_version="a" * 64, policy_version="test",
        )
    waiting = Event()
    get_attempt = PracticeTransaction.get_attempt

    def observe_lock(transaction, *args, **kwargs):
        waiting.set()
        return get_attempt(transaction, *args, **kwargs)

    with ThreadPoolExecutor(max_workers=1) as pool:
        with tutoring.transaction() as transaction:
            transaction.load_attempt_state(owner, attempt.id, for_update=True)
            monkeypatch.setattr(PracticeTransaction, "get_attempt", observe_lock)
            revision = pool.submit(practice.submit_step, owner, attempt.id, 1, "3*x=12", uuid4(), 1)
            assert waiting.wait(5)
            published = transaction.finish_exchange(
                owner, attempt.id, exchange.id, status="published",
                published_response={"kind": "answer", "assistance_type": "hint"},
                published_assistance="hint",
            )
            assert published.status == "published"
        assert revision.result(timeout=5).state_version == 2
    evidence = repository.AdaptationRepository(url).load_evidence(owner)
    hint = build_learner_profile(evidence).support[("linear-equation-balance", "hint")]
    assert hint.follow_ups.rate == 1


def test_signed_api_session_can_reach_profile_skill_practice(adaptation_db, monkeypatch):
    db, url = adaptation_db
    seed_adaptation(db)
    db.execute(
        "insert into accounts (email, password_hash, verified_at) values (%s, %s, now())",
        ("profile@example.test", hash_password("test-password")),
    )
    exercise = db.execute("select id from exercises where exercise_key = 'linear-two-step'").fetchone()[0]
    monkeypatch.setattr(
        "server.src.modules.practice.service.check_stack_step",
        lambda *_: StackCheck("valid", True),
    )
    app = create_app(url, bytes(32), adaptation_recommendations="profile")
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get("/api/v1/recommendations").status_code == 401
        login = client.post("/api/v1/auth/login", json={
            "email": "profile@example.test", "password": "test-password",
        })
        assert login.status_code == 200
        headers = {"X-CSRF-Token": login.json()["csrf_token"]}
        assert client.get("/api/v1/recommendations").json()["reason_code"] == "not_attempted"
        for samples in (1, 2, 3):
            created = client.post("/api/v1/attempts", headers=headers, json={
                "exercise_id": str(exercise), "client_attempt_key": str(uuid4()),
            })
            assert created.status_code == 201
            attempt = created.json()["id"]
            saved = client.post(f"/api/v1/attempts/{attempt}/steps", headers=headers, json={
                "position": 1, "equation_text": "x=4", "client_submission_key": str(uuid4()),
                "expected_state_version": "0",
            })
            assert saved.status_code == 201 and saved.json()["completed"]
            recommendation = client.get("/api/v1/recommendations")
            assert recommendation.headers["cache-control"] == "no-store"
            expected_reason = "skill_practice" if samples == 3 else "not_attempted"
            assert recommendation.json()["reason_code"] == expected_reason
        assert recommendation.json()["exercise"]["exercise_key"] == "linear-two-step-neg-coeff"
        assert client.delete(f"/api/v1/attempts/{attempt}", headers=headers).status_code == 204
        assert client.get("/api/v1/recommendations").json()["reason_code"] == "not_attempted"


def test_profile_continue_filters_published_teaching_help_and_serves_phase_a_rules(adaptation_db, monkeypatch):
    db, url = adaptation_db
    seed_adaptation(db)
    db.execute(
        "insert into accounts (email, password_hash, verified_at) values (%s, %s, now())",
        ("phasea@example.test", hash_password("test-password")),
    )
    owner = db.execute("select id from accounts where email = 'phasea@example.test'").fetchone()[0]
    exercise = db.execute("select id from exercises where exercise_key = 'linear-two-step'").fetchone()[0]
    practice = PracticeService(PracticeRepository(url))
    tutoring = TutoringRepository(url)

    monkeypatch.setattr(
        "server.src.modules.practice.service.check_stack_step",
        lambda _original, _prior, step: StackCheck("unsupported" if step == "3*x=2" else "valid", terminal=(step == "x=4")),
    )

    attempt = practice.create_attempt(owner, exercise, uuid4())
    submitted = practice.submit_step(owner, attempt.id, 1, "3*x=2", uuid4(), 0)
    step_id = submitted.current_path.steps[0].id
    check_id = submitted.current_path.checks[0].id

    # Reserve & finish: 3 published teaching exchanges, 1 published clarification, 1 failed hint
    with tutoring.transaction() as transaction:
        for idx, (assistance, status) in enumerate(
            [
                ("concept", "published"),
                ("hint", "published"),
                ("worked_step", "published"),
                ("clarification", "published"),
                ("hint", "failed"),
            ],
            start=1,
        ):
            req = TutoringRequest(step_id, f"Hỏi {idx}?", "hint" if assistance == "clarification" else assistance, 1, uuid4())
            ex = transaction.reserve_exchange(
                owner, attempt.id, req, check_id=check_id, context_manifest={},
                model_id="test", prompt_version="a" * 64, policy_version="test",
            )
            response_kind = "clarification" if assistance == "clarification" else "answer"
            transaction.finish_exchange(
                owner, attempt.id, ex.id, status=status,
                published_response={"kind": response_kind, "assistance_type": assistance} if status == "published" else None,
                published_assistance=assistance if status == "published" else None,
                failure_code="provider_error" if status == "failed" else None,
            )

    evidence = repository.AdaptationRepository(url).load_evidence(owner)
    assert len(evidence.attempts) == 1
    assert [h.assistance for h in evidence.attempts[0].help] == ["concept", "hint", "worked_step"]

    app = create_app(url, bytes(32), adaptation_recommendations="profile_continue")
    with TestClient(app, base_url="https://testserver") as client:
        login = client.post("/api/v1/auth/login", json={
            "email": "phasea@example.test", "password": "test-password",
        })
        assert login.status_code == 200
        headers = {"X-CSRF-Token": login.json()["csrf_token"]}

        rec1 = client.get("/api/v1/recommendations")
        assert rec1.status_code == 200
        assert rec1.headers["cache-control"] == "no-store"
        body1 = rec1.json()
        assert body1["reason_code"] == "support_dependent_skill"
        assert "MathCDT đã gửi 3 lượt trợ giúp" in body1["explanation"]

        # Complete another exercise on the same skill without tutoring -> mastery.count == 1 -> switches to Tier 2b
        next_ex_id = int(body1["exercise"]["id"])
        created = client.post("/api/v1/attempts", headers=headers, json={
            "exercise_id": str(next_ex_id), "client_attempt_key": str(uuid4()),
        })
        assert created.status_code == 201
        saved = client.post(f"/api/v1/attempts/{created.json()['id']}/steps", headers=headers, json={
            "position": 1, "equation_text": "x=4", "client_submission_key": str(uuid4()),
            "expected_state_version": "0",
        })
        assert saved.status_code == 201 and saved.json()["completed"]

        rec2 = client.get("/api/v1/recommendations")
        assert rec2.status_code == 200
        assert rec2.headers["cache-control"] == "no-store"
        assert rec2.json()["reason_code"] == "continue_recent_skill"
