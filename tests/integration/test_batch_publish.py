"""Publish through the signed-session API with real PostgreSQL and fake STACK."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg.errors import LockNotAvailable
import pytest

from server.src.app import create_app
from server.src.modules.accounts import AccountService
from server.src.modules.accounts.service import hash_password
from server.src.modules.mathematics import StackSolve, StackTechnicalError
from server.src.modules.practice import service
from server.src.modules.practice.repository import PracticeTransaction
from tests.integration.test_adaptation_evidence import adaptation_db
from tests.test_batch_publish import payload, row


PATH = "/api/v1/assignments/batch"
SKILL = "linear-equation-balance"
PASSWORD = "test-password"


@pytest.fixture
def batch(adaptation_db, monkeypatch):
    db, url = adaptation_db
    password_hash = hash_password(PASSWORD)
    ids = {}
    for name, role, verified in (
        ("teacher", "teacher", True), ("admin", "admin", True),
        ("first", "student", True), ("second", "student", True), ("unverified", "student", False),
    ):
        ids[name], = db.execute(
            "insert into accounts (email, password_hash, role, verified_at) "
            "values (%s, %s, %s, case when %s then now() end) returning id",
            (f"{name}@example.test", password_hash, role, verified),
        ).fetchone()
    db.execute("insert into skills (skill_key, name_vi) values (%s, 'Cân bằng phương trình')", (SKILL,))
    secret = bytes(32)
    auth = AccountService(url, secret, "http://testserver")
    app = create_app(url, secret)
    stack = Mock(return_value=StackSolve("ok", solution="x=35"))
    monkeypatch.setattr(service, "solve_stack_equation", stack)

    def client_for(name):
        token = auth.login(f"{name}@example.test", PASSWORD)
        return TestClient(app, cookies={"mathcdt_session": token}, headers={"X-CSRF-Token": auth.csrf_for(token)})

    return db, ids, stack, client_for


def _counts(db, key):
    return db.execute(
        """
        select count(distinct e.id), count(distinct ea.id), count(distinct tag.exercise_id)
        from exercises e
        left join exercise_assignments ea on ea.exercise_id = e.id
        left join exercise_skills tag on tag.exercise_id = e.id
        where e.exercise_key like %s
        """,
        (f"ai-{key}-%",),
    ).fetchone()


@pytest.mark.parametrize("staff", ["teacher", "admin"])
def test_publish_retry_and_student_visibility(batch, staff):
    db, ids, stack, client_for = batch
    first, second = ids["first"], ids["second"]
    body = payload([row(first, statement="Giải phương trình."), row(second, equation_text="x+25=67")])
    body["note"] = " Hoàn thành trong tuần này. "
    with client_for(staff) as client:
        response = client.post(PATH, json=body)
        assert response.status_code == 201, response.text
        assignments = response.json()
        retry = client.post(PATH, json=body)
        assert retry.status_code == 201 and retry.json() == assignments
        for changed in (
            body | {"rows": [row(first, equation_text="x+13=63"), body["rows"][1]]},
            body | {"rows": body["rows"][:1]},
            body | {"note": "Ghi chú khác"},
            body | {"due_at": "2030-02-02T18:00:00+07:00"},
        ):
            assert client.post(PATH, json=changed).status_code == 409
    assert stack.call_count == 2
    assert _counts(db, body["batch_key"]) == (2, 2, 2)
    assert db.execute(
        "select e.author_id, e.difficulty_rank, s.skill_key, tag.is_primary "
        "from exercises e join exercise_skills tag on tag.exercise_id = e.id "
        "join skills s on s.id = tag.skill_id where e.exercise_key like %s",
        (f"ai-{body['batch_key']}-%",),
    ).fetchall() == [(ids[staff], 1, SKILL, True)] * 2
    for name, assignment in zip(("first", "second"), assignments, strict=True):
        student_id = ids[name]
        assert assignment["exercise_key"] == f"ai-{body['batch_key']}-{student_id}:1"
        assert assignment["student_id"] == str(student_id)
        assert assignment["assigned_by"] == str(ids[staff])
        assert assignment["visibility"] == "assigned"
        with client_for(name) as student:
            exercises = student.get("/api/v1/exercises")
            received = student.get("/api/v1/assignments")
            assert exercises.status_code == received.status_code == 200
            private = [item for item in exercises.json() if item["visibility"] == "assigned"]
            assert [item["id"] for item in private] == [assignment["exercise_id"]]
            assert private[0]["difficulty_rank"] == 1 and private[0]["primary_skill_key"] == SKILL
            assert received.json() == [assignment]
            assert assignment["note"] == "Hoàn thành trong tuần này."
            assert datetime.fromisoformat(assignment["due_at"]) == datetime.fromisoformat(body["due_at"])


@pytest.mark.parametrize("race", ["identical", "changed_equation", "disjoint_rows"])
def test_concurrent_same_key_publishes_one_batch(batch, race):
    db, ids, stack, client_for = batch
    body = payload([row(ids["first"])])
    other = body
    if race == "changed_equation":
        other = body | {"rows": [row(ids["first"], equation_text="x+25=67")]}
    if race == "disjoint_rows":
        other = body | {"rows": [row(ids["second"], equation_text="x+25=67")]}
    barrier = Barrier(2, timeout=10)

    def solve(*args, **kwargs):
        barrier.wait()
        return StackSolve("ok")

    stack.side_effect = solve
    with client_for("teacher") as first, client_for("teacher") as second:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(client.post, PATH, json=request) for client, request in ((first, body), (second, other))]
            responses = [result.result(timeout=15) for result in results]
    assert stack.call_count == 2
    assert sorted(resp.status_code for resp in responses) == ([201, 201] if race == "identical" else [201, 409])
    if race == "identical":
        assert responses[0].json() == responses[1].json()
    assert _counts(db, body["batch_key"]) == (1, 1, 1)


def test_failure_on_second_assignment_rolls_back_entire_batch(batch, monkeypatch):
    db, ids, stack, client_for = batch
    first, second = ids["first"], ids["second"]
    body = payload([row(first), row(second, equation_text="x+25=67")])
    original = PracticeTransaction.create_assignments

    def fail_second(transaction, exercise_id, student_ids, actor_id, **kwargs):
        if student_ids == [second]:
            transaction.cursor.execute(
                "select student_id from exercise_assignments where assigned_by = %s", (actor_id,),
            )
            assert transaction.cursor.fetchall() == [{"student_id": first}]
            transaction.cursor.execute("select 1 / 0")
        return original(transaction, exercise_id, student_ids, actor_id, **kwargs)

    with client_for("teacher") as client:
        with monkeypatch.context() as injected:
            injected.setattr(PracticeTransaction, "create_assignments", fail_second)
            assert client.post(PATH, json=body).status_code == 503
        assert stack.call_count == 2
        assert _counts(db, body["batch_key"]) == (0, 0, 0)
        assert client.post(PATH, json=body).status_code == 201
    assert _counts(db, body["batch_key"]) == (2, 2, 2)


@pytest.mark.parametrize("change", ["unverified", "role", "retired_skill"])
def test_publish_rechecks_student_and_skill_after_stack(batch, change):
    db, ids, stack, client_for = batch
    body = payload([row(ids["first"])])

    def solve(*args, **kwargs):
        if change == "unverified":
            db.execute("update accounts set verified_at = null where id = %s", (ids["first"],))
        elif change == "role":
            db.execute("update accounts set role = 'teacher' where id = %s", (ids["first"],))
        else:
            db.execute("update skills set retired_at = now() where skill_key = %s", (SKILL,))
        return StackSolve("ok")

    db.execute("set lock_timeout = '2s'")
    stack.side_effect = solve
    with client_for("teacher") as client:
        response = client.post(PATH, json=body)
    assert response.status_code == 422, response.text
    assert stack.call_count == 1
    assert _counts(db, body["batch_key"]) == (0, 0, 0)


def test_student_status_is_locked_from_final_recheck_through_write(batch, monkeypatch):
    db, ids, stack, client_for = batch
    body = payload([row(ids["first"])])
    original = PracticeTransaction.create_exercise
    db.execute("set lock_timeout = '200ms'")

    def check_lock(transaction, *args, **kwargs):
        with pytest.raises(LockNotAvailable):
            db.execute("update accounts set verified_at = null where id = %s", (ids["first"],))
        return original(transaction, *args, **kwargs)

    monkeypatch.setattr(PracticeTransaction, "create_exercise", check_lock)
    with client_for("teacher") as client:
        response = client.post(PATH, json=body)
        assert response.status_code == 201, response.text
        db.execute("update accounts set verified_at = null where id = %s", (ids["first"],))
        retry = client.post(PATH, json=body)
        assert retry.status_code == 201 and retry.json() == response.json()
    stack.assert_called_once()
    assert _counts(db, body["batch_key"]) == (1, 1, 1)


def test_invalid_role_csrf_targets_skill_and_limits_fail_before_stack(batch):
    db, ids, stack, client_for = batch
    first = ids["first"]
    body = payload([row(first)])
    with client_for("first") as client:
        assert client.post(PATH, json=body).status_code == 403
    with client_for("teacher") as client:
        assert client.post(PATH, json=body, headers={"X-CSRF-Token": "invalid"}).status_code == 403
        for invalid in (
            [row(ids["unverified"])], [row(ids["admin"])], [row(first, primary_skill_key="missing")],
            [row(first, slot) for slot in range(1, 5)], [row(i) for i in range(1, 102)],
        ):
            response = client.post(PATH, json=body | {"rows": invalid})
            assert response.status_code == 422, response.text
    stack.assert_not_called()
    assert _counts(db, body["batch_key"]) == (0, 0, 0)


@pytest.mark.parametrize("source", ["batch", "attempt", "active_assignment"])
def test_publish_rejects_structural_duplicates_before_stack(batch, source):
    db, ids, stack, client_for = batch
    body = payload([row(ids["first"])])
    if source == "batch":
        body["rows"].append(row(ids["second"], equation_text="y + 17 = 52"))
    else:
        exercise_id, = db.execute(
            "insert into exercises (exercise_key, equation_text, reviewed_at, author_id, visibility) "
            "values ('prior-private', 'y+17=52', now(), %s, 'assigned') returning id", (ids["admin"],),
        ).fetchone()
        if source == "attempt":
            db.execute(
                "insert into practice_attempts (owner_id, exercise_id, original_equation, client_attempt_key) "
                "values (%s, %s, 'y+17=52', %s)", (ids["first"], exercise_id, uuid4()),
            )
        else:
            db.execute(
                "insert into exercise_assignments (exercise_id, student_id, assigned_by) values (%s, %s, %s)",
                (exercise_id, ids["first"], ids["admin"]),
            )
    with client_for("teacher") as client:
        response = client.post(PATH, json=body)
    assert response.status_code == 422 and "trùng" in response.json()["detail"]
    stack.assert_not_called()
    assert _counts(db, body["batch_key"]) == (0, 0, 0)


@pytest.mark.parametrize("result, status", [(StackSolve("invalid", "unreadable"), 422), (StackTechnicalError("offline"), 503)])
def test_failed_stack_check_writes_nothing(batch, result, status):
    db, ids, stack, client_for = batch
    stack.side_effect = [result]
    body = payload([row(ids["first"])])
    with client_for("teacher") as client:
        assert client.post(PATH, json=body).status_code == status
    stack.assert_called_once()
    assert _counts(db, body["batch_key"]) == (0, 0, 0)
