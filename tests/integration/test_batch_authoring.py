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


def test_mixed_retry_preserves_ready_rows_untouched(seeded_digest_db):
    _, accounts, _, _, auth, _ = seeded_digest_db
    verified = [email for email in STUDENT_PROFILES if email not in UNVERIFIED_STUDENTS][:7]
    session = _session(auth, PRIMARY_TEACHER)
    s0 = str(accounts[verified[0]])
    s6 = str(accounts[verified[6]])
    all_ids = sorted([s0, *(str(accounts[email]) for email in verified[1:6]), s6], key=int)
    phase2_aliases = {sid: f"HS-{idx:03}" for idx, sid in enumerate(all_ids, 1)}

    class MixedProvider:
        def __init__(self):
            self.calls = []
            self.phase = 1

        def generate_exercise(self, prompt, skills, *, feedback=None):
            alias = prompt.split("Mã ẩn danh: ")[1].split(".")[0]
            self.calls.append((self.phase, alias, feedback))
            if self.phase == 1:
                if "retry-slot" in prompt:
                    from server.src.modules.practice.authoring_ai import AuthoringAIError
                    raise AuthoringAIError("quota")
                return GeneratedExerciseCandidate(
                    equation_text="x+15=25", problem_kind="equation", difficulty_rank=1,
                )
            if alias == phase2_aliases[s0] and feedback is None:
                return GeneratedExerciseCandidate(
                    equation_text="y+15=25", problem_kind="equation", difficulty_rank=1,
                )
            eq = "x+33=47" if alias == phase2_aliases[s0] else "x+34=48"
            return GeneratedExerciseCandidate(equation_text=eq, problem_kind="equation", difficulty_rank=1)

    provider = MixedProvider()
    client = TestClient(create_app(auth.database_url, bytes(32), authoring_provider=provider))
    client.cookies.set("mathcdt_session", session.session_token)
    headers = {"X-CSRF-Token": session.csrf_token}

    slot1 = {
        "student_id": s0, "slot": 1, "row_id": f"{s0}:1",
        "skill_key": "linear-equation-balance", "problem_kind": "equation", "target_difficulty": 1,
    }
    slot2 = {
        "student_id": s0, "slot": 2, "row_id": f"{s0}:2",
        "skill_key": "linear-equation-balance", "problem_kind": "equation", "target_difficulty": 1,
        "hint": "retry-slot",
    }
    other_failed = {
        "student_id": s6, "slot": 1, "row_id": f"{s6}:1",
        "skill_key": "linear-equation-balance", "problem_kind": "equation", "target_difficulty": 1,
    }

    with patch("server.src.modules.practice.service.solve_stack_equation", return_value=StackSolve("ok", solution="x=10")):
        first = client.post("/api/v1/exercises/ai-generate-batch", headers=headers, json={"rows": [slot1, slot2]})
    assert first.status_code == 200, first.text
    first_rows = first.json()["rows"]
    assert [row["status"] for row in first_rows] == ["ready", "error"]
    ready_exercise = first_rows[0]["exercise"]

    # Six ready rows across six students + two failed rows: retry only failed rows.
    ready_draft_rows = [
        {"student_id": s0, "slot": 1, "row_id": f"{s0}:1", "problem_kind": "equation",
         "equation_text": ready_exercise["equation_text"]},
        *[
            {"student_id": str(accounts[email]), "slot": 1, "row_id": f"{accounts[email]}:1",
             "problem_kind": "equation", "equation_text": f"x+{11 + idx}={21 + idx}"}
            for idx, email in enumerate(verified[1:6])
        ],
    ]
    failed_draft_rows = [
        {"student_id": s0, "slot": 2, "row_id": f"{s0}:2", "problem_kind": "equation"},
        {"student_id": s6, "slot": 1, "row_id": f"{s6}:1", "problem_kind": "equation"},
    ]

    provider.phase = 2
    checked = []

    def tracking_stack(eq, **kwargs):
        checked.append(eq)
        return StackSolve("ok", solution="x=10")

    with patch("server.src.modules.practice.service.solve_stack_equation", side_effect=tracking_stack):
        retried = client.post("/api/v1/exercises/ai-generate-batch", headers=headers, json={
            "rows": [slot2, other_failed],
            "draft_rows": ready_draft_rows + failed_draft_rows,
        })
    assert retried.status_code == 200, retried.text
    retried_rows = retried.json()["rows"]
    assert [row["row_id"] for row in retried_rows] == [f"{s0}:2", f"{s6}:1"]
    assert [row["status"] for row in retried_rows] == ["ready", "ready"]
    assert [row["exercise"]["equation_text"] for row in retried_rows] == ["x+33=47", "x+34=48"]
    phase2_calls = [call for call in provider.calls if call[0] == 2]
    assert len(phase2_calls) == 3
    assert {alias for _, alias, _ in phase2_calls} == {phase2_aliases[s0], phase2_aliases[s6]}
    assert ready_exercise["equation_text"] not in checked
    assert sorted(checked) == ["x+33=47", "x+34=48", "y+15=25"]
