from collections import defaultdict, deque
from contextlib import contextmanager
from dataclasses import replace
from threading import Event, Lock
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from server.demo_data import STUDENT_PROFILES, UNVERIFIED_STUDENTS
from server.src.app import create_app
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.adaptation.digest import build_learner_digest
from server.src.modules.practice import PracticeService
from server.src.modules.practice.authoring_ai import AuthoringAIError, GeneratedExerciseCandidate
from server.src.modules.practice.batch_authoring import BatchAuthoringService
from server.src.modules.practice.batch_catalog import BatchCatalog
from server.src.modules.practice.batch_model import GenerateBatchRequest, PlanBatchRequest
from server.src.modules.practice.batch_planner import plan_batch
from server.src.modules.practice.batch_structure import is_duplicate, structure
from server.src.modules.practice.learner_digest import ExcludedLearner
from server.src.modules.practice.model import Exercise, SkillSummary
from server.src.modules.practice.service import PracticeValidationError
from server.src.modules.mathematics import StackSolve, StackTechnicalError
from tests.learner_digest_support import CATALOG, EXERCISE_IDS, EXERCISES, demo_history, demo_snapshot, expected_segment

SESSION = SessionEvidence("fixture", "csrf", "POST")


@pytest.fixture
def demo():
    history = demo_history()
    digests, histories = {}, {}
    for student, email in enumerate(STUDENT_PROFILES, 1):
        if email in UNVERIFIED_STUDENTS:
            digests[student] = ExcludedLearner("unverified", "Chưa xác thực email")
        else:
            histories[student], deadlines = demo_snapshot(email, history)
            digests[student] = build_learner_digest(histories[student], deadlines)
    skills = tuple(SkillSummary(i, key, label) for i, (key, label) in enumerate(CATALOG["skills"].items(), 1))
    public = tuple(Exercise(
        EXERCISE_IDS[key], key, data["equation_text"], False, False,
        problem_kind=data["problem_kind"], assume_pos=data["assume_pos"], visibility=data.get("visibility", "public"),
        difficulty_rank=data["difficulty_rank"], primary_skill_key=data["primary_skill_key"],
    ) for key, data in EXERCISES.items())
    return digests, histories, BatchCatalog(skills, public)


def test_demo_deterministic_for_all_seven_segments(demo):
    digests, histories, catalog = demo
    digests = {**digests, 99: ExcludedLearner("invalid_target", "Học sinh không hợp lệ")}
    request = PlanBatchRequest(student_ids=list(map(str, digests)), count_per_student=3, intent="Bài tự luyện")
    plan = plan_batch(request, digests, histories, catalog)
    assert plan == plan_batch(request, digests, histories, catalog)
    assert len(plan.specs) == 29
    students = {int(spec.student_id): spec for spec in plan.specs}
    for index, email in enumerate(STUDENT_PROFILES, 1):
        segment = expected_segment(email)
        if index not in students:
            assert segment == "unverified"
            continue
        assert students[index].segment == segment
        assert [row.spec.row_id for row in students[index].rows] == [f"{index}:{slot}" for slot in (1, 2, 3)]
    assert [item.exclusion.status for item in plan.excluded] == ["unverified", "unverified", "invalid_target"]
    assert students[1].skill_key == "linear-equation-balance"
    assert students[2].skill_key == "linear-equation-distribution"
    assert students[2].target_difficulty == 1
    assert students[2].rows[0].has_difficulty_anchor is True
    assert students[1].rows[0].has_difficulty_anchor is True
    assert students[5].problem_kind == "prime_factor"
    assert students[6].skill_key == digests[6].support.reference.skill_key
    assert "tự làm" in students[6].rationale
    assert students[10].skill_key == "absolute-value-equation"
    assert students[15].problem_kind == "integral"
    assert students[20].target_difficulty == 3
    assert "Chưa có bước kế tiếp" in students[20].rationale
    assert [row.spec.skill_key for row in students[24].rows] == [
        "linear-equation-balance", "fraction-arithmetic", "linear-equation-distribution",
    ]
    assert students[27].target_difficulty == 1


def test_requested_rank_remains_visible_without_anchor_and_skill_kind_is_checked(demo):
    digests, histories, catalog = demo
    request = PlanBatchRequest(student_ids=["1"], skill_key="fraction-arithmetic", target_difficulty=5)
    row = plan_batch(request, {1: digests[1]}, histories, catalog).specs[0].rows[0]
    assert row.spec.problem_kind == "evaluate"
    assert row.spec.target_difficulty == 5
    assert row.has_difficulty_anchor is False
    assert "Chưa có mốc mức 5" in row.rationale
    with pytest.raises(PracticeValidationError):
        plan_batch(request.model_copy(update={"problem_kind": "equation"}), {1: digests[1]}, histories, catalog)


def test_planner_floor_ceiling_and_reviewed_successor(demo):
    digests, histories, catalog = demo
    weak = digests[1]
    history = histories[1]
    histories[1] = replace(history, attempts=tuple(
        replace(item, metadata=replace(item.metadata, difficulty=1)) for item in history.attempts
    ))
    assert plan_batch(PlanBatchRequest(student_ids=["1"]), {1: weak}, histories, catalog).specs[0].target_difficulty == 1
    digest = digests[20]
    next_skill = SkillSummary(999, "reviewed-rational-derivative", "Đạo hàm hữu tỉ")
    ranked = Exercise(999, "reviewed-fixture", "x^5/(x^2+1)", False, False, problem_kind="derivative",
                      primary_skill_key=next_skill.skill_key, difficulty_rank=5)
    catalog = BatchCatalog(tuple(catalog.skills.values()) + (next_skill,),
                           tuple(item.exercise for item in catalog.public) + (ranked,))
    plan = plan_batch(
        PlanBatchRequest(student_ids=["20"]),
        {20: replace(digest, latest_attempt=replace(digest.latest_attempt, difficulty=5))}, histories, catalog,
        reviewed_successors={"product-rule-derivative": (next_skill.skill_key,)},
    )
    assert (plan.specs[0].skill_key, plan.specs[0].target_difficulty) == (next_skill.skill_key, 5)


def test_plan_limits_after_exclusions(demo):
    digests, histories, catalog = demo
    valid = {i: digests[24] for i in range(1, 35)}
    excluded = {34: ExcludedLearner("invalid_target", "Không hợp lệ")}
    request = PlanBatchRequest(student_ids=list(map(str, valid)), count_per_student=3)
    with pytest.raises(PracticeValidationError, match="100"):
        plan_batch(request, valid, {}, catalog)
    assert len(plan_batch(request, valid | excluded, dict.fromkeys(valid, histories[24]), catalog).specs) == 33
    one = PlanBatchRequest(student_ids=[str(i) for i in range(1, 101)])
    assert len(plan_batch(one, dict.fromkeys(range(1, 101), digests[24]),
                          dict.fromkeys(range(1, 101), histories[24]), catalog).specs) == 100


def _row(student=24, slot=1, **updates):
    return dict(student_id=str(student), slot=slot, row_id=f"{student}:{slot}", skill_key="linear-equation-balance",
                problem_kind="equation", target_difficulty=1) | updates


def _existing(student, slot=1, equation_text=None):
    return {key: value for key, value in _row(student, slot).items() if key in (
        "student_id", "slot", "row_id", "problem_kind",
    )} | {"equation_text": equation_text}


def test_generate_limits_and_valid_replacement_at_100():
    with pytest.raises(ValidationError, match="5 học sinh"):
        GenerateBatchRequest(rows=[_row(student) for student in range(1, 7)])
    with pytest.raises(ValidationError):
        GenerateBatchRequest(rows=[_row(1, slot) for slot in range(1, 5)])
    with pytest.raises(ValidationError, match="lặp ô"):
        GenerateBatchRequest(rows=[_row(1), _row(1)])
    draft = [_existing(i) for i in range(1, 101)]
    with pytest.raises(ValidationError, match="100 ô"):
        GenerateBatchRequest(rows=[_row(101)], draft_rows=draft)
    assert GenerateBatchRequest(rows=[_row(100)], draft_rows=draft).rows[0].row_id == "100:1"


class ScriptedProvider:
    def __init__(self, scripts):
        self.scripts = {alias: deque(items) for alias, items in scripts.items()}
        self.calls = []
        self.lock = Lock()
        self.snapshot_open = None

    def generate_exercise(self, prompt, skills, *, feedback=None):
        assert not self.snapshot_open or not self.snapshot_open.is_set()
        alias = prompt.split("Mã ẩn danh: ")[1].split(".")[0]
        with self.lock:
            self.calls.append((alias, prompt, skills, feedback))
            candidate = self.scripts[alias].popleft()
        if isinstance(candidate, AuthoringAIError):
            raise candidate
        if isinstance(candidate, str):
            candidate = {"equation_text": candidate}
        return GeneratedExerciseCandidate(**({"problem_kind": "equation", "difficulty_rank": 10} | candidate))


class FakeCursor:
    def execute(self, sql, params):
        assert "select id, email from accounts" in sql

    def fetchall(self):
        return [{"id": 24, "email": "an.nguyen@school.example"}, {"id": 999, "email": "teacher@example.org"}]


class FakeLearners:
    def __init__(self, digests, histories):
        self.digests, self.histories = digests, histories
        self.open = Event()

    @contextmanager
    def read_snapshot(self, session, student_ids):
        assert session == SESSION
        ids = list(dict.fromkeys(student_ids))
        self.open.set()
        try:
            yield FakeCursor(), VerifiedAccount(999, "teacher"), {
                student: self.digests[student] for student in ids
            }, {
                student: self.histories[student] for student in ids if student in self.histories
            }
        finally:
            self.open.clear()


@pytest.fixture
def generate(demo, monkeypatch):
    digests, histories, catalog = demo
    learners = FakeLearners(digests, histories)
    monkeypatch.setattr("server.src.modules.practice.batch_authoring.load_batch_catalog", lambda *a, **k: catalog)
    monkeypatch.setattr("server.src.modules.practice.batch_authoring.load_assignment_comparisons",
                        lambda *a: defaultdict(list, {24: [structure("x+22=41", "equation")]}))

    def run(rows, scripts, *, draft=(), intent="", stack=None):
        provider = ScriptedProvider(scripts)
        provider.snapshot_open = learners.open
        service = BatchAuthoringService(PracticeService(None, authoring_provider=provider), learners, None)
        with patch("server.src.modules.practice.service.solve_stack_equation", side_effect=stack or (
            lambda eq, **kwargs: StackSolve("ok", solution="x = 1")
        )) as checker:
            response = service.generate(SESSION, GenerateBatchRequest(rows=rows, draft_rows=list(draft), intent=intent))
        return response.rows, provider.calls, checker.call_count
    return run


def test_fake_gemini_stack_mixed_retry_privacy_and_local_duplicate(generate):
    def stack(eq, **kwargs):
        if eq == "x+12=83":
            return StackSolve("invalid", "unreadable")
        if eq == "x+91=99":
            raise StackTechnicalError("Fake checker failure")
        return StackSolve("ok", solution="x = 10")

    rows, calls, count = generate(
        [_row(24, hint="Gợi ý từ nguyen an, teacher@example.org"), _row(25), _row(26), _row(27), _row(30)],
        {"HS-001": ["x+12=83", "x+17=27"], "HS-002": ["y + 8 = 3", "z+17=27"],
         "HS-003": ["x+91=99"], "HS-004": ["x+15=25"]},
        draft=[_existing(99, equation_text="a+17=27")],
        intent="Cho an.nguyen@school.example luyện; liên hệ hidden@other.example", stack=stack,
    )
    assert [row.status for row in rows] == ["error", "error", "error", "ready", "error"]
    assert [row.code for row in rows if row.status == "error"] == [
        "duplicate_draft", "duplicate_draft", "checker_unavailable", "unverified",
    ]
    assert [row.retryable for row in rows if row.status == "error"] == [True, True, True, False]
    ready_row = rows[3]
    assert ready_row.exercise.equation_text == "x+15=25"
    assert count == 6
    assert len(calls) == 6
    outbound = "\n".join(prompt for _, prompt, _, _ in calls)
    assert all(person not in outbound for person in (
        "an.nguyen", "nguyen an", "teacher@example", "hidden@", "a+17=27", "x+22=41",
    ))
    assert "HS-001" in outbound
    for alias in ("HS-001", "HS-002"):
        first, second = [call for call in calls if call[0] == alias]
        assert first[-1] is None and second[-1]

    # Retry only the retryable failed rows while keeping ready row 27:1 untouched in draft_rows.
    checked_equations = []

    def retry_stack(eq, **kwargs):
        checked_equations.append(eq)
        return StackSolve("ok", solution="x = 10")

    draft = [
        _existing(24), _existing(25), _existing(26),
        _existing(27, equation_text=ready_row.exercise.equation_text),
        _existing(30), _existing(99, equation_text="a+17=27"),
    ]
    retried, retry_calls, retry_count = generate(
        [_row(24), _row(25), _row(26)],
        {"HS-001": ["y+15=25", "x+33=47"], "HS-002": ["x+34=48"], "HS-003": ["x+35=49"]},
        draft=draft, stack=retry_stack,
    )
    assert [row.row_id for row in retried] == ["24:1", "25:1", "26:1"]
    assert [row.status for row in retried] == ["ready", "ready", "ready"]
    assert [row.exercise.equation_text for row in retried] == ["x+33=47", "x+34=48", "x+35=49"]
    assert [alias for alias, _, _, _ in retry_calls] == ["HS-001", "HS-001", "HS-002", "HS-003"]
    assert retry_count == 4
    assert "x+15=25" not in checked_equations
    assert ready_row.exercise.equation_text == "x+15=25"


def test_mixed_retry_preserves_ready_rows_untouched_and_excludes_from_retry_limit(generate):
    ready_draft = [
        _existing(1, equation_text="x+11=21"),
        _existing(2, equation_text="x+12=22"),
        _existing(3, equation_text="x+13=23"),
        _existing(4, equation_text="x+14=24"),
        _existing(5, equation_text="x+16=26"),
        _existing(24, slot=1, equation_text="x+15=25"),
    ]
    failed_draft = [_existing(24, slot=2), _existing(25), _existing(26), _existing(27), _existing(28)]
    checked_equations = []

    def tracking_stack(eq, **kwargs):
        checked_equations.append(eq)
        return StackSolve("ok", solution="x = 10")

    rows, calls, count = generate(
        [_row(24, slot=2), _row(25), _row(26), _row(27), _row(28)],
        {
            "HS-006": ["y+15=25", "x+31=41"],
            "HS-007": ["x+32=42"],
            "HS-008": ["x+33=43"],
            "HS-009": ["x+34=44"],
            "HS-010": ["x+35=45"],
        },
        draft=ready_draft + failed_draft,
        stack=tracking_stack,
    )
    assert [row.row_id for row in rows] == ["24:2", "25:1", "26:1", "27:1", "28:1"]
    assert [row.status for row in rows] == ["ready", "ready", "ready", "ready", "ready"]
    assert rows[0].exercise.equation_text == "x+31=41"
    assert {alias for alias, _, _, _ in calls} == {"HS-006", "HS-007", "HS-008", "HS-009", "HS-010"}
    assert len(calls) == 6
    assert count == 6
    for ready_eq in ("x+11=21", "x+12=22", "x+13=23", "x+14=24", "x+16=26", "x+15=25"):
        assert ready_eq not in checked_equations


def test_anchors_model_rank_ignored_and_between_batches(generate):
    rows, calls, count = generate(
        [_row(24), _row(25)], {"HS-001": ["y + 19 = 29", "x+17=27"], "HS-002": [AuthoringAIError("quota")]},
        draft=[_existing(99, equation_text="x+19=29")],
    )
    assert [row.status for row in rows] == ["ready", "error"]
    exercise = rows[0].exercise
    assert (exercise.target_difficulty, exercise.difficulty_rank, exercise.anchored_difficulty) == (1, 1, 1)
    assert exercise.primary_skill_key == "linear-equation-balance"
    assert rows[1].code == "provider_quota"
    assert count == 2 and len(calls) == 3


def test_generation_without_anchor_and_reject_mismatched_estimate(generate, demo, monkeypatch):
    _, _, catalog = demo
    # Drop the reviewed demo anchors so this skill/rank has no anchor to match.
    unanchored = BatchCatalog(tuple(catalog.skills.values()), tuple(
        item.exercise for item in catalog.public if not item.exercise.exercise_key.startswith("anchor-")
    ))
    monkeypatch.setattr("server.src.modules.practice.batch_authoring.load_batch_catalog", lambda *a, **k: unanchored)
    rows, _, _ = generate(
        [_row(24, skill_key="prime-factorization", problem_kind="prime_factor"), _row(25, target_difficulty=4)],
        {"HS-001": [{"equation_text": "36", "problem_kind": "prime_factor"}], "HS-002": ["x+16=52", "x+18=52"]},
    )
    assert rows[0].status == "ready"
    assert rows[0].exercise.estimated_difficulty == 1
    assert rows[0].exercise.anchored_difficulty is None
    assert not rows[0].exercise.has_difficulty_anchor
    assert rows[1].code == "difficulty_mismatch"


def test_generation_redacts_identifiers_steps_and_transcript_in_intent_and_hint(generate):
    intent = "Cho em An (học sinh 24, ô 24:1) ôn vì Bước 1: 2*x+3=7\nTutor: em sai dấu"
    hint = "Dùng ví dụ x+5=9 cho an.nguyen@school.example, học sinh 24"
    rows, calls, _ = generate([_row(24, hint=hint)], {"HS-001": ["x+17=52"]}, intent=intent)
    assert rows[0].status == "ready"
    prompt = calls[0][1]
    for leaked in ("2*x+3=7", "x+5=9", "Tutor", "sai dấu", "24:1", "học sinh 24", "em An", "an.nguyen"):
        assert leaked not in prompt
    assert "Ý định" in prompt and "Gợi ý" in prompt


def test_deduplicates_concurrent_results_and_active_assignment(generate):
    rows, _, _ = generate(
        [_row(24), _row(25)],
        {"HS-001": ["x+22=41", "x+16=40"], "HS-002": ["z+16=40", "z+16=40"]},
    )
    assert sorted(row.status for row in rows) == ["error", "ready"]
    assert next(row for row in rows if row.status == "error").code == "duplicate_batch"


def test_retry_for_wrong_kind_already_solved_and_missing_budget(generate, monkeypatch):
    rows, calls, _ = generate(
        [_row(24)],
        {"HS-001": [{"equation_text": "100", "problem_kind": "prime_factor"}, "x=9"]},
    )
    assert rows[0].code == "stack_invalid"
    assert len(calls) == 2 and calls[1][-1]
    monkeypatch.setattr("server.src.modules.practice.batch_authoring.REQUEST_BUDGET_SECONDS", 0)
    rows, calls, _ = generate([_row(24)], {})
    assert rows[0].code == "budget_exhausted" and not calls


def test_self_reported_linear_skill_rejects_variable_products(generate):
    rows, calls, _ = generate(
        [_row(24, skill_key="linear-equation-distribution", target_difficulty=2)],
        {"HS-001": [
            {"equation_text": "x*(x+3)=10", "primary_skill_key": "linear-equation-distribution"},
            {"equation_text": "(x+3)^2=10", "primary_skill_key": "linear-equation-distribution"},
        ]},
    )
    assert rows[0].code == "skill_mismatch"
    assert len(calls) == 2


def test_no_solution_requires_spec_and_correct_skill(generate):
    def stack(eq, **kwargs):
        return StackSolve("no_real_solution", "no_real_solution", "[]")

    rows, _, _ = generate([
        _row(24, skill_key="linear-equation-solution-cases", allow_no_solution=True),
        _row(25, skill_key="linear-equation-solution-cases"),
        _row(26, skill_key="prime-factorization", problem_kind="prime_factor", allow_no_solution=True),
    ], {"HS-001": ["x+10=x+15"], "HS-002": ["x+11=x+14", "x+17=x+19"]}, stack=stack)
    assert rows[0].status == "ready" and rows[0].exercise.preview.status == "no_real_solution"
    assert (rows[1].code, rows[2].code) == ("stack_invalid", "invalid_spec")


def test_support_dependent_ready_statement_includes_independent_attempt_instruction(generate):
    rows, _, _ = generate(
        [_row(6, skill_key="linear-equation-distribution", target_difficulty=2)],
        {"HS-001": ["2*(x+12)=60"]},
    )
    assert rows[0].status == "ready"
    assert rows[0].exercise.statement == "Thử tự làm trước khi dùng trợ giảng."


def test_public_reviewed_anchors_and_vector_fallback(demo):
    digests, histories, old = demo
    key = "linear-equation-balance"
    skill = old.skills[key]
    base = Exercise(801, "base", "x+47=53", False, False, primary_skill_key=key, difficulty_rank=1)
    variant = replace(base, id=802, equation_text="x+48=53")
    private = replace(base, id=803, equation_text="x+49=53", visibility="assigned", difficulty_rank=5)
    historic = replace(base, id=804, equation_text="x+50=53", difficulty_rank=7)
    expected = {base.equation_text, variant.equation_text}
    entries = (base, variant, private, historic)
    without_vectors = BatchCatalog((skill,), entries)
    with_vectors = BatchCatalog((skill,), entries, {801: (1.0, 0.0), 802: (1.0, 0.0), 803: (1.0, 0.0)})
    plan = plan_batch(PlanBatchRequest(student_ids=["24"]), {24: digests[24]}, histories, with_vectors)
    row = plan.specs[0].rows[0].spec
    assert with_vectors.levels(key, "equation", False) == {1}
    assert with_vectors.levels(key, "equation", True) == set()
    assert set(without_vectors.prompt_examples(row, 801)) == expected
    assert with_vectors.prompt_examples(row, 801) == [base.equation_text]
    parsed = structure("y+37=42", "equation")
    assert with_vectors.match_anchor(row, parsed, 801).exercise.id == 801
    assert without_vectors.match_anchor(row, parsed, None).exercise.id == 801


def test_duplicate_structure_allows_math_variants():
    assert is_duplicate(structure("x + 4.0 = 9", "equation"), structure("z+4=9", "equation"))
    assert not is_duplicate(structure("x+4=9", "equation"), structure("y+5=11", "equation"))
    assert is_duplicate(
        structure("2*x + 31 = 3*x + 4", "equation"), structure("2*z + 32 = 3*z + 4", "equation"),
    )


class BatchRouteResolver:
    def resolve(self, session):
        assert session.method == "POST"
        assert session.session_token == SESSION.session_token
        if session.csrf_token == SESSION.csrf_token:
            return VerifiedAccount(999, "teacher")
        if session.csrf_token == "student-csrf":
            return VerifiedAccount(24, "student")
        return None


@pytest.mark.parametrize(("route", "body"), [
    ("/exercises/ai-plan-batch", {"student_ids": ["1"]}),
    ("/exercises/ai-generate-batch", {"rows": [_row(1)]}),
    ("/assignments/batch", {
        "batch_key": "e8925a8f-01ac-4f92-8d23-88e59ebea01c", "due_at": "2030-01-02T18:00:00+07:00",
        "rows": [{"row_id": "1:1", "student_id": "1", "slot": 1, "equation_text": "x+17=52",
                  "problem_kind": "equation", "primary_skill_key": "linear-equation-balance", "difficulty_rank": 1}],
    }),
])
def test_routes_require_verified_staff_and_csrf_before_db(route, body):
    client = TestClient(create_app("unused", bytes(32), BatchRouteResolver()))
    url = f"/api/v1{route}"
    invalid = {"bad": 1}
    staff = {"X-CSRF-Token": SESSION.csrf_token}
    with (
        patch("server.src.modules.adaptation.repository.AdaptationRepository.read_snapshot") as digest_db,
        patch("server.src.modules.practice.repository.PracticeRepository.transaction") as practice_db,
    ):
        assert client.post(url, json=body, headers=staff).status_code == 401
        assert client.post(url, json=invalid, headers=staff).status_code == 401
        client.cookies.set("mathcdt_session", SESSION.session_token)
        assert client.post(url, json=body).status_code == 403
        assert client.post(url, json=body, headers={"X-CSRF-Token": "wrong"}).status_code == 403
        assert client.post(url, json=body, headers={"X-CSRF-Token": "student-csrf"}).status_code == 403
        assert client.post(url, json=invalid, headers=staff).status_code == 422
        digest_db.assert_not_called()
        practice_db.assert_not_called()


def test_openai_compat_provider_runs_sequentially_by_default_and_preserves_gemini_defaults(demo, monkeypatch):
    import json
    import time
    import httpx
    from server.src.modules.practice.authoring_openai_compat import OpenAICompatAuthoringProvider
    import server.src.modules.practice.batch_authoring as batch_mod

    assert batch_mod.MAX_CONCURRENT_CALLS == 4
    assert batch_mod.REQUEST_BUDGET_SECONDS == 135

    digests, histories, catalog = demo
    learners = FakeLearners(digests, histories)
    monkeypatch.setattr("server.src.modules.practice.batch_authoring.load_batch_catalog", lambda *a, **k: catalog)
    monkeypatch.setattr("server.src.modules.practice.batch_authoring.load_assignment_comparisons", lambda *a: defaultdict(list))

    active = 0
    peak = 0
    lock = Lock()
    eqs = iter(["x+11=21", "x+13=23"])

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.03)
        with lock:
            active -= 1
            eq = next(eqs)
        return httpx.Response(200, json={
            "choices": [{
                "message": {"role": "assistant", "content": json.dumps({
                    "equation_text": eq,
                    "problem_kind": "equation",
                    "assume_pos": False,
                    "statement": None,
                    "primary_skill_key": "linear-equation-balance",
                    "difficulty_rank": 1,
                })},
                "finish_reason": "stop",
            }]
        })

    provider = OpenAICompatAuthoringProvider(transport=httpx.MockTransport(handler))
    service = BatchAuthoringService(PracticeService(None, authoring_provider=provider), learners, None)
    with patch("server.src.modules.practice.service.solve_stack_equation", return_value=StackSolve("ok", solution="x=10")):
        response = service.generate(SESSION, GenerateBatchRequest(rows=[_row(24), _row(25)]))

    assert [row.status for row in response.rows] == ["ready", "ready"]
    assert peak == 1


def test_same_level_anchor_prompt_and_explicit_difficulty_retry_feedback(generate, demo):
    from server.src.modules.practice.batch_model import BatchRowSpec

    _, _, catalog = demo
    row_dict = _row(24, skill_key="linear-equation-distribution", target_difficulty=1)
    row_spec = BatchRowSpec(**row_dict)
    same_level = catalog.same_level_examples(row_spec, None)
    assert same_level

    # First candidate has extra multiplication (estimated 2, closer to level-2 4*(2*x+5)=20),
    # second candidate matches level-1 anchor structure 3*(x+1)=9 even though level-2 2*(x+3)=10 has lower id.
    rows, calls, _ = generate(
        [row_dict],
        {"HS-001": ["3*(2*x+1)=15", "5*(x+2)=20"]},
    )
    assert rows[0].status == "ready"
    assert rows[0].exercise.difficulty_rank == 1
    assert rows[0].exercise.anchored_difficulty == 1
    assert len(calls) == 2

    initial_prompt = calls[0][1]
    assert "Ví dụ mẫu đúng mức 1/5" in initial_prompt
    assert any(ex in initial_prompt for ex in same_level)

    retry_feedback = calls[1][3]
    assert retry_feedback is not None
    assert "2/5" in retry_feedback
    assert "1/5" in retry_feedback
    assert any(ex in retry_feedback for ex in same_level)
