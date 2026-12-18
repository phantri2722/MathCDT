"""Run the offline or live batch-authoring rubric and audit demo anchor coverage."""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import replace
import json
import os
from pathlib import Path
import re
from threading import Lock
from time import monotonic
from unittest.mock import patch
from urllib.parse import urlparse

import httpx

from evaluation.batch_authoring.refine import evaluate_refine, evaluate_refine_live
from server.demo_data import STUDENT_PROFILES, UNVERIFIED_STUDENTS
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.adaptation.digest import build_learner_digest
from server.src.modules.adaptation.model import EvidenceSnapshot
from server.src.modules.mathematics import StackSolve
from server.src.modules.practice import PracticeService
from server.src.modules.practice import service as practice_service_mod
from server.src.modules.practice.authoring_ai import AuthoringAIError, GeneratedExerciseCandidate
from server.src.modules.practice.authoring_openai_compat import OpenAICompatAuthoringProvider
from server.src.modules.practice.batch_authoring import BatchAuthoringService
from server.src.modules.practice.batch_catalog import BatchCatalog
from server.src.modules.practice.batch_model import GenerateBatchRequest, PlanBatchRequest
from server.src.modules.practice.batch_planner import plan_batch
from server.src.modules.practice.batch_structure import structure
from server.src.modules.practice.learner_digest import ExcludedLearner
from server.src.modules.practice.model import Exercise, SkillSummary
from tests.learner_digest_support import AS_OF, CATALOG, EXERCISES, EXERCISE_IDS, demo_history, demo_snapshot


CASES_PATH = Path(__file__).with_name("cases.json")
REPO_ROOT = Path(__file__).resolve().parents[2]
_LIVE_ENV_KEYS = (
    "AUTHORING_PROVIDER",
    "OPENAI_COMPAT_BASE_URL",
    "OPENAI_COMPAT_MODEL",
    "OPENAI_COMPAT_API_KEY",
    "OPENAI_COMPAT_BASIC_USER",
    "OPENAI_COMPAT_BASIC_PASSWORD",
    "OPENAI_COMPAT_JSON_MODE",
    "OPENAI_COMPAT_TIMEOUT_SECONDS",
    "OPENAI_COMPAT_MAX_CONCURRENT_CALLS",
    "OPENAI_COMPAT_REQUEST_BUDGET_SECONDS",
    "STACK_API_URL",
    "STACK_MAX_CONCURRENCY",
)


def fixture_catalog():
    return BatchCatalog(
        tuple(SkillSummary(i, key, name) for i, (key, name) in enumerate(CATALOG["skills"].items(), 1)),
        tuple(Exercise(
            EXERCISE_IDS[key], key, row["equation_text"], False, False, problem_kind=row["problem_kind"],
            assume_pos=row["assume_pos"], difficulty_rank=row["difficulty_rank"],
            primary_skill_key=row["primary_skill_key"], visibility=row.get("visibility", "public"),
        ) for key, row in EXERCISES.items()),
    )


def demo_coverage(catalog):
    histories, digests, groups = {}, {}, defaultdict(list)
    history = demo_history()
    for student, (email, profile) in enumerate(STUDENT_PROFILES.items(), 1):
        if email in UNVERIFIED_STUDENTS:
            digests[student] = ExcludedLearner("unverified", "Chưa xác thực email")
        else:
            histories[student], deadlines = demo_snapshot(email, history)
            digests[student] = build_learner_digest(histories[student], deadlines)
            groups[profile.group_code].append(student)
    scenarios = [
        ("all", list(digests), 1, None),
        ("A_level_1", groups["A"], 1, 1),
        ("E_three_level_3", groups["E"], 3, 3),
        ("cold_start", [sid for sid in histories if digests[sid].segment == "cold_start"], 3, None),
    ]
    report = {}
    for name, selected, count, rank in scenarios:
        plan = plan_batch(
            PlanBatchRequest(student_ids=list(map(str, selected)), count_per_student=count, target_difficulty=rank),
            {student: digests[student] for student in selected}, histories, catalog,
        )
        missing = Counter(
            (spec.skill_key, spec.problem_kind, spec.target_difficulty)
            for item in plan.specs for row in item.rows
            if not row.has_difficulty_anchor for spec in (row.spec,)
        )
        report[name] = {
            "selected": len(selected),
            "excluded": len(plan.excluded),
            "segments": dict(Counter(item.segment for item in plan.specs)),
            "rows": sum(len(item.rows) for item in plan.specs),
            "missing": [
                {"skill": key, "kind": kind, "rank": rank, "rows": n}
                for (key, kind, rank), n in sorted(missing.items())
            ],
        }
    return report


class FixtureCursor:
    def execute(self, query, params):
        pass

    def fetchall(self):
        return []


class FixtureLearners:
    def __init__(self, history):
        self.history = history

    @contextmanager
    def read_snapshot(self, session, student_ids):
        histories = {student: self.history if student == 1 else EvidenceSnapshot(AS_OF, ()) for student in student_ids}
        yield FixtureCursor(), VerifiedAccount(3, "teacher"), {
            student: build_learner_digest(history) for student, history in histories.items()
        }, histories


class FixtureProvider:
    def __init__(self, script, kind):
        self.script = script
        self.kind = kind
        self.calls = Counter()
        self.lock = Lock()

    def generate_exercise(self, prompt, skills, *, feedback=None):
        alias = re.search(r"Mã ẩn danh: (HS-\d+)\.", prompt)[1]
        with self.lock:
            index = self.calls[alias]
            self.calls[alias] += 1
        return GeneratedExerciseCandidate(
            equation_text=self.script[min(index, len(self.script) - 1)]["text"],
            problem_kind=self.kind, difficulty_rank=5, primary_skill_key=None,
        )


def evaluate(case, catalog, exemplar):
    if case.get("unanchored"):
        # Keep the no-anchor path covered now that the demo anchors exist in the catalog.
        catalog = BatchCatalog(tuple(catalog.skills.values()), tuple(
            item.exercise for item in catalog.public if not item.exercise.exercise_key.startswith("anchor-")
        ))
    kind = case["kind"]
    script = case["script"]
    history = EvidenceSnapshot(AS_OF, (replace(exemplar, original_equation=case["history"]),) if "history" in case else ())
    assignments = defaultdict(list, {1: [structure(case["active"], kind)]} if "active" in case else {})
    provider = FixtureProvider(script, kind)
    service = BatchAuthoringService(PracticeService(None, authoring_provider=provider), FixtureLearners(history), None)
    rows = [
        dict(row_id=f"{student}:1", student_id=str(student), slot=1, skill_key=case["skill"],
             target_difficulty=case["rank"], problem_kind=kind)
        for student in range(1, 3 if case.get("second_row") else 2)
    ]
    draft = [
        dict(row_id="9:1", student_id="9", slot=1, equation_text=case["draft"], problem_kind=kind)
    ] if "draft" in case else []
    request = GenerateBatchRequest(rows=rows, draft_rows=draft)
    statuses = {entry["text"]: entry["stack"] for entry in script}
    fake_checks = []

    def stack(text, **kwargs):
        fake_checks.append(statuses[text])
        return StackSolve(statuses[text], solution="fixture" if statuses[text] == "ok" else None)

    started = monotonic()
    with (
        patch("server.src.modules.practice.batch_authoring.load_batch_catalog", return_value=catalog),
        patch("server.src.modules.practice.batch_authoring.load_assignment_comparisons", return_value=assignments),
        patch("server.src.modules.practice.service.solve_stack_equation", side_effect=stack),
    ):
        response = service.generate(SessionEvidence("fixture", "csrf", "POST"), request)
    ready = [row.exercise for row in response.rows if row.status == "ready"]
    codes = sorted(row.code for row in response.rows if row.status == "error")
    rubric = case.get("rubric")
    independent_matches = sum(
        bool(re.fullmatch(rubric, item.equation_text)) and item.problem_kind == case["kind"] for item in ready
    ) if rubric else 0
    anchor_matches = sum(item.anchored_difficulty == case["anchored_rank"] for item in ready)
    actual = codes[0] if codes else "ready"
    passed = (
        actual == case["expect"] and len(codes) == int(case["expect"] != "ready")
        and independent_matches == len(ready) and anchor_matches == len(ready)
        and all(item.target_difficulty == item.difficulty_rank == case["rank"] for item in ready)
    )
    return {
        "id": case["id"], "expected": case["expect"], "actual": actual, "passed": passed,
        "elapsed_ms": round((monotonic() - started) * 1000, 2),
        "provider_calls": sum(provider.calls.values()), "fake_stack_checks": fake_checks,
        "ready": [item.model_dump() for item in ready],
        "skill_kind_rubric_matches": independent_matches, "anchor_matches": anchor_matches,
        "comparison": case.get("comparison"), "duplicate_expected": case.get("duplicate_expected"),
    }


def _bootstrap_live_env() -> None:
    """Load only OpenAI-compat and STACK keys from .env when running live mode."""
    env_path = REPO_ROOT / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key in _LIVE_ENV_KEYS:
            os.environ.setdefault(key, value.strip().strip("\"'"))


def _redact_url(raw_url: str) -> str:
    if not raw_url:
        return ""
    parsed = urlparse(raw_url)
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{host}{port}{parsed.path}"


class _CountingTransport(httpx.BaseTransport):
    def __init__(self, inner: httpx.BaseTransport | None = None):
        self._inner = inner if inner is not None else httpx.HTTPTransport()
        self.requests = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        return self._inner.handle_request(request)

    def close(self) -> None:
        pass

    def close_underlying(self) -> None:
        self._inner.close()


class InstrumentedOpenAICompatProvider(OpenAICompatAuthoringProvider):
    """Single-lane OpenAI-compat provider instrumented for live harness reporting."""

    def __init__(self, *args, transport: httpx.BaseTransport | None = None, **kwargs):
        kwargs.setdefault("max_concurrent_calls", 1)
        self._counting_transport = _CountingTransport(transport)
        super().__init__(*args, transport=self._counting_transport, **kwargs)
        self._call_lock = Lock()
        self.reset_case_stats()

    def reset_case_stats(self) -> None:
        self._provider_calls = 0
        self._http_start = self._counting_transport.requests
        self._error_codes: Counter[str] = Counter()
        self.last_refine_prompt = ""
        self.last_refine_interpretation = None

    def take_case_stats(self) -> dict:
        http_requests = self._counting_transport.requests - self._http_start
        return {
            "provider_calls": self._provider_calls,
            "http_requests": http_requests,
            "malformed_count": self._error_codes["malformed"],
            "malformed_internal_retries": max(0, http_requests - self._provider_calls),
            "provider_error_codes": dict(self._error_codes),
        }

    def generate_exercise(self, prompt, skills, *, feedback=None):
        with self._call_lock:
            self._provider_calls += 1
            try:
                return super().generate_exercise(prompt, skills, feedback=feedback)
            except AuthoringAIError as error:
                self._error_codes[error.code] += 1
                raise

    def interpret_batch_refine(self, prompt):
        with self._call_lock:
            self._provider_calls += 1
            self.last_refine_prompt = prompt
            self.last_refine_interpretation = None
            try:
                result = super().interpret_batch_refine(prompt)
                self.last_refine_interpretation = result
                return result
            except AuthoringAIError as error:
                self._error_codes[error.code] += 1
                raise


def _make_live_provider() -> InstrumentedOpenAICompatProvider:
    return InstrumentedOpenAICompatProvider(max_concurrent_calls=1)


def evaluate_live(case, catalog, exemplar, provider: InstrumentedOpenAICompatProvider):
    if case.get("unanchored"):
        catalog = BatchCatalog(tuple(catalog.skills.values()), tuple(
            item.exercise for item in catalog.public if not item.exercise.exercise_key.startswith("anchor-")
        ))
    kind = case["kind"]
    history = EvidenceSnapshot(AS_OF, (replace(exemplar, original_equation=case["history"]),) if "history" in case else ())
    assignments = defaultdict(list, {1: [structure(case["active"], kind)]} if "active" in case else {})
    provider.reset_case_stats()
    service = BatchAuthoringService(PracticeService(None, authoring_provider=provider), FixtureLearners(history), None)
    rows = [
        dict(row_id=f"{student}:1", student_id=str(student), slot=1, skill_key=case["skill"],
             target_difficulty=case["rank"], problem_kind=kind)
        for student in range(1, 3 if case.get("second_row") else 2)
    ]
    draft = [
        dict(row_id="9:1", student_id="9", slot=1, equation_text=case["draft"], problem_kind=kind)
    ] if "draft" in case else []
    request = GenerateBatchRequest(rows=rows, draft_rows=draft)
    real_solve = practice_service_mod.solve_stack_equation
    stack_checks: list[str] = []

    def spy_stack(text, **kwargs):
        result = real_solve(text, **kwargs)
        stack_checks.append(result.status)
        return result

    started = monotonic()
    with (
        patch("server.src.modules.practice.batch_authoring.load_batch_catalog", return_value=catalog),
        patch("server.src.modules.practice.batch_authoring.load_assignment_comparisons", return_value=assignments),
        patch("server.src.modules.practice.service.solve_stack_equation", side_effect=spy_stack),
    ):
        response = service.generate(SessionEvidence("live-eval", "csrf", "POST"), request)
    elapsed_ms = round((monotonic() - started) * 1000, 2)
    stats = provider.take_case_stats()
    ready = [row.exercise for row in response.rows if row.status == "ready"]
    errors = [
        {"row_id": row.row_id, "code": row.code, "reason": row.reason}
        for row in response.rows if row.status == "error"
    ]
    actual = errors[0]["code"] if errors else "ready"
    passed = (
        actual == "ready"
        and len(ready) == len(rows)
        and all(item.target_difficulty == item.difficulty_rank == case["rank"] for item in ready)
    )
    return {
        "id": case["id"],
        "skill": case["skill"],
        "kind": kind,
        "target_difficulty": case["rank"],
        "unanchored": bool(case.get("unanchored")),
        "expected": "ready",
        "actual": actual,
        "passed": passed,
        "elapsed_ms": elapsed_ms,
        "provider_calls": stats["provider_calls"],
        "http_requests": stats["http_requests"],
        "malformed_count": stats["malformed_count"],
        "malformed_internal_retries": stats["malformed_internal_retries"],
        "provider_error_codes": stats["provider_error_codes"],
        "stack_checks": stack_checks,
        "ready": [item.model_dump() for item in ready],
        "errors": errors,
    }


def _run_live(options, catalog, exemplar, cases):
    _bootstrap_live_env()
    provider = _make_live_provider()
    eligible = [case for case in cases if case["expect"] == "ready"]
    selected = eligible if options.max_generation_cases is None else eligible[:options.max_generation_cases]
    started = monotonic()
    overall_deadline = started + options.max_seconds if options.max_seconds is not None else None
    gen_deadline = overall_deadline
    if overall_deadline is not None and options.max_refine_cases != 0:
        gen_deadline = started + max(1.0, options.max_seconds - min(300.0, options.max_seconds * 0.35))

    records = []
    stopped_early = False
    try:
        for idx, case in enumerate(selected, 1):
            if gen_deadline is not None and monotonic() >= gen_deadline:
                stopped_early = True
                break
            record = evaluate_live(case, catalog, exemplar, provider)
            records.append(record)
            print(
                f'[live] gen {idx}/{len(selected)} {case["id"]}: {record["actual"]} ({record["elapsed_ms"]} ms)',
                flush=True,
            )

        refine_live = evaluate_refine_live(
            catalog, provider, max_cases=options.max_refine_cases, deadline=overall_deadline,
        )
    finally:
        provider._counting_transport.close_underlying()

    checks = [status for row in records for status in row["stack_checks"]]
    ready = [item for row in records for item in row["ready"]]
    failure_reasons = Counter(err["code"] for row in records for err in row["errors"])
    provider_error_counts: Counter[str] = Counter()
    for row in records:
        provider_error_counts.update(row["provider_error_codes"])
    anchored_ready = [item for item in ready if item["has_difficulty_anchor"]]
    unanchored_ready = [item for item in ready if not item["has_difficulty_anchor"]]
    avg_latency_ms = round(sum(row["elapsed_ms"] for row in records) / len(records), 2) if records else 0.0
    total_elapsed_ms = round((monotonic() - started) * 1000, 2)
    passed_count = sum(row["passed"] for row in records)
    result = {
        "mode": "live_openai_compat_real_stack",
        "config": {
            "authoring_provider": "openai_compat",
            "provider_base_url": _redact_url(provider._resolve_base_url()),
            "model_id": provider._resolve_model_id(),
            "max_concurrent_calls": provider.max_concurrent_calls,
            "timeout_seconds": provider.timeout_seconds,
            "request_budget_seconds": provider.request_budget_seconds,
            "stack_api_url": _redact_url(os.getenv("STACK_API_URL", "")),
        },
        "summary": {
            "cases_eligible": len(eligible),
            "cases_run": len(records),
            "stopped_early_budget": stopped_early,
            "passed": passed_count,
            "failed": len(records) - passed_count,
            "ready_rate": round(passed_count / len(records), 4) if records else 0.0,
            "ready_rows": len(ready),
            "provider_calls": sum(row["provider_calls"] for row in records),
            "http_requests": sum(row["http_requests"] for row in records),
            "malformed_count": sum(row["malformed_count"] for row in records),
            "malformed_internal_retries": sum(row["malformed_internal_retries"] for row in records),
            "provider_error_counts": dict(provider_error_counts),
            "stack_checks": len(checks),
            "stack_accepted": sum(status == "ok" for status in checks),
            "avg_latency_ms": avg_latency_ms,
            "total_elapsed_ms": total_elapsed_ms,
            "difficulty_accuracy": {
                "ready_rows": len(ready),
                "final_rank_matches_target": sum(
                    item["difficulty_rank"] == item["target_difficulty"] for item in ready
                ),
                "estimated_matches_target": sum(
                    item["estimated_difficulty"] == item["target_difficulty"] for item in ready
                ),
                "anchored_ready_rows": len(anchored_ready),
                "anchored_matches_target": sum(
                    item["anchored_difficulty"] == item["target_difficulty"] for item in anchored_ready
                ),
                "anchored_matches_estimated": sum(
                    item["anchored_difficulty"] == item["estimated_difficulty"] for item in anchored_ready
                ),
                "unanchored_ready_rows": len(unanchored_ready),
                "unanchored_estimated_matches_target": sum(
                    item["estimated_difficulty"] == item["target_difficulty"] for item in unanchored_ready
                ),
            },
            "failure_reasons": dict(failure_reasons),
        },
        "samples": records,
        "refine_live": refine_live,
    }
    options.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    print(
        f'Refine live ({refine_live["status"]}): '
        f'{refine_live["passed"]}/{refine_live["cases"]} passed, '
        f'difficulty_mode_correct={refine_live["difficulty_mode_correct"]}/{refine_live["cases"]}.'
    )
    gen_ok = passed_count == len(records) and not stopped_early
    refine_ok = refine_live["passed"] == refine_live["cases"] and refine_live["status"] != "stopped_budget"
    return 0 if gen_ok and refine_ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("fake", "live"), default="fake")
    parser.add_argument("--max-generation-cases", type=int, default=None)
    parser.add_argument("--max-refine-cases", type=int, default=None)
    parser.add_argument("--max-seconds", type=float, default=None)
    options = parser.parse_args(argv)
    catalog = fixture_catalog()
    history, _ = demo_history()
    exemplar = next(iter(history.values()))[0]
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if options.mode == "live":
        return _run_live(options, catalog, exemplar, cases)
    records = [evaluate(case, catalog, exemplar) for case in cases]
    checks = [status for row in records for status in row["fake_stack_checks"]]
    ready = [item for row in records for item in row["ready"]]
    duplication = defaultdict(Counter)
    for row in records:
        if row["comparison"]:
            expected, detected = row["duplicate_expected"], row["actual"].startswith("duplicate_")
            category = "true_positive" if expected else "false_positive"
            if not detected:
                category = "false_negative" if expected else "true_negative"
            duplication[row["comparison"]][category] += 1
    result = {
        "mode": "fake_gemini_fake_stack",
        "summary": {
            "cases": len(records), "passed": sum(row["passed"] for row in records),
            "fake_stack_accepted": sum(status == "ok" for status in checks), "fake_stack_checks": len(checks),
            "ready_rows": len(ready), "independent_skill_kind_matches": sum(row["skill_kind_rubric_matches"] for row in records),
            "anchored_targets_matched": sum(
                item["anchored_difficulty"] == item["target_difficulty"] for item in ready if item["has_difficulty_anchor"]
            ),
            "anchored_ready_rows": sum(item["has_difficulty_anchor"] for item in ready),
            "duplicates_by_scope": duplication,
        },
        "samples": records,
        "demo_planner": demo_coverage(catalog),
        "refine_fake": evaluate_refine(catalog),
        "refine_live": {"status": "not_run"},
    }
    options.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    refine = result["refine_fake"]
    print(f'Refine fake: {refine["passed"]}/{refine["cases"]}. Refine live: not run.')
    return 0 if result["summary"]["passed"] == len(records) and refine["passed"] == refine["cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
