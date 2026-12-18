from collections import defaultdict
import json
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from server.src.app import create_app
from server.src.modules.mathematics import StackSolve
from server.src.modules.practice.authoring_ai import AuthoringAIError, GeneratedExerciseCandidate, GeminiExerciseAuthoringProvider
from server.src.modules.practice.batch_refine_model import BatchInterpretation, MAX_REFINE_BODY_BYTES
from server.src.modules.practice.learner_digest import ExcludedLearner
from tests.test_batch_authoring import SESSION, BatchRouteResolver, FakeLearners, _row, demo

URL = "/api/v1/exercises/ai-refine-batch"
GENERATE_URL = "/api/v1/exercises/ai-generate-batch"
HEADERS = {"X-CSRF-Token": SESSION.csrf_token}
ALL = {"type": "all"}


class FakeProvider:
    def __init__(self):
        self.payloads = []
        self.interpret = lambda payload: {"operations": []}
        self.generated = []

    def interpret_batch_refine(self, prompt):
        self.payloads.append(json.loads(prompt))
        return self.interpret(self.payloads[-1])

    def generate_exercise(self, prompt, skills, *, feedback=None):
        self.generated.append(prompt)
        rank_one = "Mức đích: 1/5" in prompt
        if "quota-fixture" in prompt:
            raise AuthoringAIError("quota")
        return GeneratedExerciseCandidate(
            equation_text="x+17=52" if rank_one else "2*(x+17)=3*(x-23)",
            problem_kind="equation", difficulty_rank=5,
        )


@pytest.fixture
def refine_api(demo, monkeypatch):
    digests, histories, catalog = demo
    learners = FakeLearners(digests, histories)
    provider = FakeProvider()

    def snapshot(self, session, ids):
        actor = self.sessions.resolve(session)
        assert actor is not None and actor.role == "teacher"
        return learners.read_snapshot(session, ids)

    original = provider.interpret_batch_refine

    def record(prompt):
        assert not learners.open.is_set()
        return original(prompt)

    provider.interpret_batch_refine = record
    monkeypatch.setattr("server.src.modules.practice.batch_refine.load_batch_catalog", lambda *a, **k: catalog)
    monkeypatch.setattr("server.src.modules.practice.batch_authoring.load_batch_catalog", lambda *a, **k: catalog)
    monkeypatch.setattr("server.src.modules.practice.batch_authoring.load_assignment_comparisons",
                        lambda *a: defaultdict(list))
    monkeypatch.setattr("server.src.modules.practice.service.solve_stack_equation",
                        lambda *a, **k: StackSolve("ok", solution="x=35"))
    client = TestClient(create_app("unused", bytes(32), BatchRouteResolver(), authoring_provider=provider))
    client.cookies.set("mathcdt_session", SESSION.session_token)
    return client, provider, learners, snapshot


def draft_row(student=24, slot=1, **changes):
    return _row(student, slot, segment="cold_start", target_difficulty=3) | changes


def request(draft=None, **changes):
    return {
        "instruction": "hạ độ khó xuống 1", "draft_revision": "draft-1", "scope": ALL,
        "draft": [draft_row()] if draft is None else draft,
    } | changes


def operation(op="regenerate", selector=None, **fields):
    return {"operations": [{"op": op, "selector": ALL if selector is None else selector, **fields}]}


def post(api, body, *, headers=HEADERS):
    client, _, _, snapshot = api
    if headers == HEADERS:
        with patch("server.src.modules.practice.learner_digest.LearnerDigestService.read_snapshot", snapshot):
            return client.post(URL, json=body, headers=headers)
    return client.post(URL, json=body, headers=headers)


def test_target_level_and_follow_up_with_stable_alias_and_private_payload(refine_api):
    client, provider, _, snapshot = refine_api
    provider.interpret = lambda payload: operation(
        selector={"type": "rows", "aliases": [payload["students"][0]["rows"][0]["alias"]]},
        target_difficulty=1, hint="Cho Nguyễn Văn An luyện; teacher@example.org",
    )
    first = post(refine_api, request(
        [draft_row(21, segment="advanced"), draft_row(24, equation_text="x/537+17=52"), draft_row(25)],
        scope={"type": "student_ids", "student_ids": ["24"]},
        instruction="hạ độ khó xuống 1 cho Nguyễn Văn An, an.nguyen [at] school [dot] example; ô 24:1, "
                    "Tutor: transcript-fixture, bước x + 12345 = 67890",
        history=[{"scope": ALL, "instruction": "An Nguyễn cần ôn; họ và tên: Võ Tuyết Mai"}],
    ))
    assert first.status_code == 200, first.text
    patch_body = first.json()
    assert patch_body["draft_revision"] == "draft-1"
    edited, = patch_body["operations"]
    spec = edited["spec"]
    assert (spec["row_id"], spec["target_difficulty"]) == ("24:1", 1)
    payload = provider.payloads[0]
    selected, = payload["students"]
    alias = selected["alias"]
    assert selected["rows"][0]["alias"] == f"{alias}-1"
    assert "phân số / phép chia" in selected["rows"][0]["description"]
    assert payload["instruction"].count(alias) == 3 and alias in payload["history"][0]["instruction"]
    assert alias in spec["hint"]
    outbound = json.dumps(payload, ensure_ascii=False)
    for private in ("Nguyễn", "Võ Tuyết Mai", "an.nguyen", "teacher@", "transcript-fixture", "12345", "x/537+17=52", "24:1", "draft-1"):
        assert private not in outbound
    assert "tutor" not in outbound.casefold()
    assert "student_id" not in selected
    assert "row_id" not in selected["rows"][0]
    assert all(key not in outbound for key in ("equation_text", "feedback", "step_id"))
    assert not provider.generated

    with patch("server.src.modules.practice.learner_digest.LearnerDigestService.read_snapshot", snapshot):
        result = client.post(GENERATE_URL, json={"rows": [spec]}, headers=HEADERS)
    assert result.status_code == 200
    row, = result.json()["rows"]
    assert row["status"] == "ready" and row["exercise"]["difficulty_rank"] == 1
    assert all(private not in provider.generated[0] for private in ("Nguyễn", "teacher@", "an.nguyen"))

    def follow_up(payload):
        assert payload["instruction"] == "Giảm thêm một mức cho em đó"
        assert "hạ độ khó xuống 1" in payload["history"][-1]["instruction"]
        assert payload["history"][-1]["students"] == [alias]
        assert payload["history"][-1]["outcome"]["regenerated"] == 1
        assert payload["students"][0]["alias"] == alias
        return operation(difficulty_delta=-1)

    provider.interpret = follow_up
    second = post(refine_api, request(
        [draft_row(24), draft_row(25)], draft_revision="draft-2",
        scope={"type": "row_ids", "row_ids": ["24:1"]},
        instruction="Giảm thêm một mức cho em đó", history=[patch_body["history_turn"] | {
            "outcome": {"regenerated": 1, "added": 0, "removed": 0, "failed": 0},
        }],
    ))
    assert second.status_code == 200, second.text
    row, = second.json()["operations"]
    assert (row["spec"]["row_id"], row["spec"]["target_difficulty"]) == ("24:1", 2)


def test_group_replacement_three_per_advanced_student(refine_api):
    _, provider, _, _ = refine_api
    selector = {"type": "segment", "segment": "advanced"}

    def interpret(payload):
        assert payload["instruction"] == "bỏ nhóm Giỏi ra khỏi bài cơ bản, tạo riêng 3 bài độ khó 3"
        assert [item["segment"] for item in payload["students"]] == ["advanced", "advanced", "weak"]
        return {"operations": [
            {"op": "remove", "selector": selector},
            {"op": "add", "selector": selector, "count": 3, "target_difficulty": 3},
        ]}

    provider.interpret = interpret
    body = request([
        draft_row(21, segment="advanced", target_difficulty=1, skill_key="linear-equation-distribution"),
        draft_row(22, segment="advanced", target_difficulty=1, skill_key="linear-equation-balance"),
        draft_row(1, segment="weak", target_difficulty=1),
    ], instruction="bỏ nhóm Giỏi ra khỏi bài cơ bản, tạo riêng 3 bài độ khó 3")
    response = post(refine_api, body)
    assert response.status_code == 200, response.text
    patch = response.json()["operations"]
    assert [edit["row_id"] for edit in patch if edit["op"] == "remove"] == ["21:1", "22:1"]
    for student, skill in (("21", "linear-equation-distribution"), ("22", "linear-equation-balance")):
        adds = [edit for edit in patch if edit["op"] == "add" and edit["spec"]["student_id"] == student]
        assert {edit["spec"]["row_id"] for edit in adds} == {f"{student}:{slot}" for slot in (1, 2, 3)}
        assert all(edit["spec"]["target_difficulty"] == 3 and edit["spec"]["skill_key"] == skill for edit in adds)
    assert not next(edit for edit in patch if edit["op"] == "add" and edit["spec"]["student_id"] == "22")[
        "has_difficulty_anchor"
    ]


@pytest.mark.parametrize("result", [
    "{bad json",
    '{"operations":[],"operations":[]}',
    operation(extra="rejected"),
    operation(selector={"type": "all", "aliases": []}),
    operation(target_difficulty=1, difficulty_delta=-1),
    operation(target_difficulty="1"),
    operation(difficulty_delta=True),
    operation("add", selector={"type": "rows", "aliases": ["some-row"]}, count=1),
])
def test_provider_requires_strict_json_union(refine_api, result):
    refine_api[1].interpret = lambda _: result
    response = post(refine_api, request())
    assert response.status_code == 502, response.text


@pytest.mark.parametrize("result,scope,expected", [
    (operation(selector={"type": "students", "aliases": ["HS-fake"]}), ALL, "phạm vi"),
    (operation(selector={"type": "rows", "aliases": ["24:1"]}), ALL, "phạm vi"),
    (operation("add", count=3), ALL, "tối đa 3"),
    (operation("add", count=1), {"type": "row_ids", "row_ids": ["24:1"]}, "không cho phép"),
    (operation(skill_key="retired-fixture"), ALL, "ngừng dùng"),
    (operation(kind="evaluate"), ALL, "không tương thích"),
    (operation(), {"type": "student_ids", "student_ids": ["999"]}, "phạm vi"),
    (operation(), {"type": "row_ids", "row_ids": ["24:2"]}, "phạm vi"),
    ({"operations": [operation()["operations"][0], operation("remove")["operations"][0]]}, ALL, "xung đột"),
])
def test_check_patch_rejects_out_of_scope_and_invalid_edits(refine_api, result, scope, expected):
    refine_api[1].interpret = lambda _: result
    response = post(refine_api, request(scope=scope))
    assert response.status_code == 422 and expected in response.json()["detail"]


def test_alias_from_real_unselected_row_is_rejected(refine_api):
    _, provider, _, _ = refine_api
    draft = [draft_row(24), draft_row(24, 2), draft_row(25)]
    assert post(refine_api, request(draft)).status_code == 200
    outside = provider.payloads[-1]["students"][0]["rows"][1]["alias"]
    provider.interpret = lambda _: operation(selector={"type": "rows", "aliases": [outside]})
    response = post(refine_api, request(draft, scope={"type": "row_ids", "row_ids": ["24:1"]}))
    assert response.status_code == 422


def test_full_draft_limits_and_reusing_removed_slots(refine_api):
    _, provider, learners, _ = refine_api
    learners.digests.update({i: learners.digests[24] for i in range(100, 200)})
    draft = [draft_row(student) for student in range(100, 200)]
    scope = {"type": "student_ids", "student_ids": ["100"]}
    provider.interpret = lambda _: operation("add", count=1)
    assert post(refine_api, request(draft, scope=scope)).json()["detail"].endswith("100 ô.")
    provider.interpret = lambda _: {"operations": [
        {"op": "add", "selector": ALL, "count": 1},
        {"op": "remove", "selector": ALL},
    ]}
    response = post(refine_api, request(draft, scope=scope))
    assert response.status_code == 200
    remove, add = response.json()["operations"]
    assert remove["row_id"] == add["spec"]["row_id"] == "100:1"


def test_limits_roles_and_recheck_before_interpretation(refine_api):
    client, provider, learners, _ = refine_api
    with patch("server.src.modules.adaptation.repository.AdaptationRepository.read_snapshot") as db:
        assert post(refine_api, request(), headers={}).status_code == 403
        assert post(refine_api, request(), headers={"X-CSRF-Token": "wrong"}).status_code == 403
        assert post(refine_api, request(), headers={"X-CSRF-Token": "student-csrf"}).status_code == 403
        client.cookies.clear()
        assert post(refine_api, request(), headers={}).status_code == 401
        assert post(refine_api, {"bad": 1}).status_code == 401
        db.assert_not_called()
    client.cookies.set("mathcdt_session", SESSION.session_token)
    assert post(refine_api, request(history=[{"instruction": "giữ", "scope": ALL}] * 7)).status_code == 422
    assert post(refine_api, request(instruction="a" * 2001)).status_code == 422
    assert post(refine_api, request(draft=[draft_row(), draft_row()])).status_code == 422
    assert post(refine_api, request(draft=[draft_row(i) for i in range(1, 102)])).status_code == 422
    assert post(refine_api, request(draft=[draft_row() | {"transcript": "private"}])).status_code == 422
    assert client.post(URL, headers=HEADERS, content=iter([b" " * MAX_REFINE_BODY_BYTES, b"{}"])).status_code == 413
    learners.digests[24] = ExcludedLearner("unverified", "Chưa xác thực email")
    assert post(refine_api, request()).status_code == 422
    assert not provider.payloads


def test_gemini_adapter_uses_compact_remote_schema_and_strict_local_schema():
    provider = GeminiExerciseAuthoringProvider()
    with patch.object(provider, "_call_structured", return_value=BatchInterpretation(operations=[])) as call:
        result = provider.interpret_batch_refine("{}")
    assert result.operations == []
    config = call.call_args.kwargs
    assert config["model_cls"] is BatchInterpretation
    assert config["user_content"] == "{}"
    schema = config["response_schema"]
    variants = schema["properties"]["operations"]["items"]
    assert len(variants["anyOf"]) == 4
    assert schema["$defs"]["Regenerate"]["properties"]["op"]["enum"] == ["regenerate"]
    assert schema["$defs"]["Regenerate"]["additionalProperties"] is False
    assert "discriminator" not in json.dumps(schema)


def test_redaction_preserves_instruction_and_keeps_only_recognized_learning_metadata(refine_api):
    _, provider, _, _ = refine_api
    response = post(refine_api, request(
        [draft_row(1, segment="weak"), draft_row(24)],
        instruction="Đổi bài cho học sinh tên Nguyễn Văn An cần dễ hơn, cho học sinh 24. "
                    "Cho học sinh 2 bài.\n    Assistant: sensitive-tutor-content",
        history=[{"scope": {"type": "row_ids", "row_ids": ["1:1"]}, "instruction": f"Lượt {i}"} for i in range(6)],
    ))
    assert response.status_code == 200, response.text
    payload, = provider.payloads
    weak, cold = payload["students"]
    assert weak["errors"] and len(weak["errors"]) <= 2
    assert all(set(label) == {"skill_key", "label"} for label in weak["errors"])
    assert cold["alias"] in payload["instruction"]
    assert "cần dễ hơn" in payload["instruction"] and "Cho học sinh 2 bài" in payload["instruction"]
    assert "Nguyễn" not in payload["instruction"] and "24" not in payload["instruction"].replace(cold["alias"], "")
    assert "sensitive" not in payload["instruction"]
    assert [turn["instruction"] for turn in payload["history"]] == [f"Lượt {i}" for i in range(6)]
    assert payload["history"][0]["rows"] == [weak["rows"][0]["alias"]]


def test_refine_schema_sent_to_gemini_has_no_numeric_or_array_bounds():
    # Live Gemini rejects this schema ("too many states") when bounds are kept; Pydantic re-validates the reply.
    from server.src.modules.practice.authoring_ai import _refine_json_schema
    from server.src.modules.practice.batch_refine_model import BatchInterpretation

    text = json.dumps(_refine_json_schema(BatchInterpretation.model_json_schema()))
    for keyword in ('"minimum"', '"maximum"', '"minItems"', '"maxItems"', '"minLength"', '"maxLength"', '"title"'):
        assert keyword not in text


def test_refine_schema_requires_difficulty_mode_and_wire_model_maps_to_batch_interpretation():
    from server.src.modules.practice.authoring_ai import _refine_json_schema
    from server.src.modules.practice.batch_refine_model import WireBatchInterpretation

    schema = _refine_json_schema(BatchInterpretation.model_json_schema())
    for def_name, expected_modes in (("Regenerate", ["keep", "set", "shift"]), ("Add", ["keep", "set"])):
        node = schema["$defs"][def_name]
        assert "difficulty_mode" in node["required"]
        assert "difficulty_value" in node["required"]
        assert node["properties"]["difficulty_mode"]["enum"] == expected_modes
        assert "target_difficulty" not in node["properties"]
        assert "difficulty_delta" not in node["properties"]

    wire = WireBatchInterpretation.model_validate({
        "operations": [
            {"op": "regenerate", "selector": {"type": "all"}, "difficulty_mode": "set", "difficulty_value": 1},
            {"op": "add", "selector": {"type": "segment", "segment": "advanced"}, "count": 3, "difficulty_mode": "set", "difficulty_value": 3},
        ]
    })
    mapped = wire.to_batch_interpretation()
    assert isinstance(mapped, BatchInterpretation)
    assert mapped.operations[0].target_difficulty == 1
    assert mapped.operations[0].difficulty_delta is None
    assert mapped.operations[1].target_difficulty == 3
