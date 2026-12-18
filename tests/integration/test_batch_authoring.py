"""Exercise the staff batch endpoints against the isolated demo database."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from server.demo_data import PRIMARY_TEACHER, STUDENT_PROFILES, UNVERIFIED_STUDENTS
from server.src.app import create_app
from server.src.modules.mathematics import StackSolve
from server.src.modules.practice.authoring_ai import GeneratedExerciseCandidate
from tests.integration.test_learner_digest import _session, adaptation_db, seeded_digest_db
from tests.learner_digest_support import expected_segment


def test_batch_routes_read_demo_snapshot_and_never_persist_draft(seeded_digest_db):
    db, accounts, _, _, auth, _ = seeded_digest_db
    cold = next(email for email in STUDENT_PROFILES if expected_segment(email) == "cold_start")
    unverified = UNVERIFIED_STUDENTS[0]
    session = _session(auth, PRIMARY_TEACHER)

    class FakeProvider:
        calls = 0

        def generate_exercise(self, prompt, skills, *, feedback=None):
            self.calls += 1
            assert cold not in prompt and PRIMARY_TEACHER not in prompt
            assert "HS-" in prompt
            return GeneratedExerciseCandidate(
                equation_text="x+17=52" if self.calls == 1 else "x+19=54",
                problem_kind="equation", difficulty_rank=5,
            )

    provider = FakeProvider()
    client = TestClient(create_app(auth.database_url, bytes(32), authoring_provider=provider))
    client.cookies.set("mathcdt_session", session.session_token)
    headers = {"X-CSRF-Token": session.csrf_token}
    count_sql = "select (select count(*) from exercises), (select count(*) from exercise_assignments)"
    before = db.execute(count_sql).fetchone()
    response = client.post("/api/v1/exercises/ai-plan-batch", headers=headers, json={
        "student_ids": [str(accounts[cold]), str(accounts[unverified]), str(accounts[PRIMARY_TEACHER])],
        "intent": f"Cho {cold} ôn cơ bản",
    })
    assert response.status_code == 200
    plan = response.json()
    assert [row["exclusion"]["status"] for row in plan["excluded"]] == ["unverified", "invalid_target"]
    row = plan["specs"][0]["rows"][0]["spec"]
    assert row["target_difficulty"] == 1 and row["skill_key"] == "linear-equation-balance"
    with patch("server.src.modules.practice.service.solve_stack_equation", return_value=StackSolve("ok", solution="x=35")):
        response = client.post("/api/v1/exercises/ai-generate-batch", headers=headers, json={
            "rows": [row], "intent": plan["intent"],
            "draft_rows": [{
                "student_id": str(accounts[unverified]), "row_id": f"{accounts[unverified]}:1", "slot": 1,
                "problem_kind": "equation", "equation_text": "y+17=52",
            }],
        })
    assert response.status_code == 200
    result = response.json()["rows"][0]
    assert provider.calls == 2
    assert result["status"] == "ready"
    assert result["exercise"]["anchored_difficulty"] == 1
    assert result["exercise"]["equation_text"] == "x+19=54"
    assert db.execute(count_sql).fetchone() == before


def test_refine_then_generate_via_signed_session(seeded_digest_db):
    db, accounts, _, _, auth, _ = seeded_digest_db
    cold = [email for email in STUDENT_PROFILES if expected_segment(email) == "cold_start"][:2]
    session = _session(auth, PRIMARY_TEACHER)
    student_ids = [str(accounts[email]) for email in cold]
    captured = []

    class FakeProvider:
        def interpret_batch_refine(self, prompt):
            captured.append(prompt)
            return {"operations": [{
                "op": "regenerate", "selector": {"type": "all"}, "target_difficulty": 1,
            }]}

        def generate_exercise(self, prompt, skills, *, feedback=None):
            captured.append(prompt)
            return GeneratedExerciseCandidate(equation_text="x+17=52", problem_kind="equation", difficulty_rank=5)

    client = TestClient(create_app(auth.database_url, bytes(32), authoring_provider=FakeProvider()))
    client.cookies.set("mathcdt_session", session.session_token)
    headers = {"X-CSRF-Token": session.csrf_token}
    draft = [{
        "student_id": sid, "slot": 1, "row_id": f"{sid}:1", "skill_key": "linear-equation-balance",
        "problem_kind": "equation", "target_difficulty": 3, "segment": "cold_start",
    } for sid in student_ids]
    body = {
        "draft": draft, "draft_revision": "fixture-revision", "instruction": f"hạ độ khó xuống 1 cho {cold[0]}",
        "scope": {"type": "student_ids", "student_ids": student_ids[:1]},
    }
    path = "/api/v1/exercises/ai-refine-batch"
    assert client.post(path, json=body).status_code == 403
    assert not captured
    response = client.post(path, headers=headers, json=body)
    assert response.status_code == 200, response.text
    patch_body = response.json()
    assert patch_body["draft_revision"] == body["draft_revision"]
    edit, = patch_body["operations"]
    assert edit["op"] == "regenerate"
    assert (edit["spec"]["student_id"], edit["spec"]["target_difficulty"]) == (student_ids[0], 1)
    with patch("server.src.modules.practice.service.solve_stack_equation", return_value=StackSolve("ok", solution="x=35")):
        response = client.post("/api/v1/exercises/ai-generate-batch", headers=headers, json={"rows": [edit["spec"]]})
    assert response.status_code == 200, response.text
    ready, = response.json()["rows"]
    assert ready["status"] == "ready" and ready["exercise"]["difficulty_rank"] == 1
    assert len(captured) == 2
    assert all(email not in prompt for prompt in captured for email in (*cold, PRIMARY_TEACHER))
    db.execute("update accounts set verified_at = null where id = %s", (accounts[cold[0]],))
    assert client.post(path, headers=headers, json=body).status_code == 422
    assert len(captured) == 2
