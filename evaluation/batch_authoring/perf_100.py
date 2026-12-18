"""Measure 100-cell batch-authoring performance with a stub AI provider and real STACK.

Runs 100 valid cell specs through ``BatchAuthoringService.generate`` split into
max-size requests (5 students x 3 cells = 15 cells; 6x15 + 1x10 = 100 cells across
34 students) under sequential (1) and concurrent (2, 3) request modes to expose
contention on the shared 4-slot backend concurrency gate (``_AUTHORING_SLOTS`` in
``batch_authoring.py``) and real STACK latency.

Does NOT call Gemini, the 1338 proxy, Postgres, or ``/assignments/batch`` publish.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from threading import Lock
from time import monotonic
from unittest.mock import patch
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]


def _bootstrap_stack_env() -> None:
    """Load only non-secret STACK_* keys from .env before importing stack_v1."""
    env_path = REPO_ROOT / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key in ("STACK_API_URL", "STACK_MAX_CONCURRENCY"):
            os.environ.setdefault(key, value.strip().strip("\"'"))


_bootstrap_stack_env()

from evaluation.batch_authoring.run import FixtureCursor, fixture_catalog
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.adaptation.digest import build_learner_digest
from server.src.modules.adaptation.model import EvidenceSnapshot
from server.src.modules.mathematics import ProblemKind, StackTechnicalError, solve_stack_equation
from server.src.modules.mathematics.stack_v1 import STACK_MAX_CONCURRENCY, STACK_TIMEOUT_SECONDS
from server.src.modules.practice import PracticeService
from server.src.modules.practice.authoring_ai import GeneratedExerciseCandidate
from server.src.modules.practice.batch_authoring import (
    MAX_CONCURRENT_CALLS,
    REQUEST_BUDGET_SECONDS,
    BatchAuthoringService,
)
from server.src.modules.practice.batch_model import (
    MAX_BATCH_ROWS,
    MAX_BATCH_STUDENTS,
    MAX_DRAFT_ROWS,
    MAX_STUDENT_ROWS,
    ExistingDraftRow,
    GenerateBatchRequest,
    GenerateRow,
)
from tests.learner_digest_support import AS_OF

_CELL_TAG_RE = re.compile(r"perf-cell-(\d{3})")


@dataclass(frozen=True)
class CannedCell:
    index: int
    row: GenerateRow
    candidate: GeneratedExerciseCandidate


def _load_stack_env_only() -> dict[str, str]:
    """Return redacted STACK_* configuration without ever reading secrets."""
    _bootstrap_stack_env()
    raw_url = (os.getenv("STACK_API_URL") or "").strip()
    redacted_url = ""
    if raw_url:
        parsed = urlparse(raw_url)
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        redacted_url = f"{parsed.scheme}://{host}{port}{parsed.path}"
    return {
        "stack_api_url": redacted_url,
        "stack_max_concurrency_env": os.getenv("STACK_MAX_CONCURRENCY", ""),
        "stack_max_concurrency_active": str(STACK_MAX_CONCURRENCY),
    }


def _percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (p / 100.0) * (len(ordered) - 1)
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 2)


def _summarize_ms(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "min": None, "p50": None, "p95": None, "max": None, "mean": None}
    return {
        "count": len(values),
        "min": round(min(values), 2),
        "p50": _percentile(values, 50),
        "p95": _percentile(values, 95),
        "max": round(max(values), 2),
        "mean": round(sum(values) / len(values), 2),
    }


def build_100_cells() -> tuple[list[CannedCell], list[list[CannedCell]]]:
    """Build 100 distinct valid cells across 34 students (33x3 + 1x1) and split into max-size batches.

    App limits (batch_model.py):
    - MAX_DRAFT_ROWS = 100
    - MAX_STUDENT_ROWS = 3 (slots 1..3)
    - MAX_BATCH_STUDENTS = 5 -> MAX_BATCH_ROWS = 15 per GenerateBatchRequest
    Splitting 34 students (100 cells) into max-size requests yields 6 requests of 15 cells
    and 1 request of 10 cells (7 requests total).
    """
    templates: list[tuple[str, ProblemKind, int, str]] = []
    for i in range(10):
        # 1. linear-equation-balance (rank 1)
        templates.append(("linear-equation-balance", "equation", 1, f"x + {101 + 3 * i} = {215 + 7 * i}"))
        # 2. linear-equation-balance (rank 2)
        a, b, sol = 3 + i, 17 + 4 * i, 5 + 2 * i
        templates.append(("linear-equation-balance", "equation", 2, f"{a}*x + {b} = {a * sol + b}"))
        # 3. linear-equation-distribution (rank 2)
        a, b, sol = 2 + i, 7 + 3 * i, 4 + i
        templates.append(("linear-equation-distribution", "equation", 2, f"{a}*(x + {b}) = {a * (sol + b)}"))
        # 4. linear-equation-both-sides (rank 2)
        a, c, b, sol = 6 + 2 * i, 2 + i, 11 + 3 * i, 3 + i
        d = (a - c) * sol + b
        templates.append(("linear-equation-both-sides", "equation", 2, f"{a}*x + {b} = {c}*x + {d}"))
        # 5. quadratic-equation (rank 3)
        r1, r2 = 2 + i, 7 + 2 * i
        templates.append(("quadratic-equation", "equation", 3, f"x^2 - {r1 + r2}*x + {r1 * r2} = 0"))
        # 6. fraction-arithmetic (rank 2)
        templates.append(("fraction-arithmetic", "evaluate", 2, f"{2 * i + 3}/7 + {2 * i + 5}/11"))
        # 7. polynomial-expansion (rank 2)
        templates.append(("polynomial-expansion", "expand", 2, f"(x + {11 + 2 * i})*(x - {13 + 3 * i})"))
        # 8. polynomial-factorization (rank 2)
        r1, r2 = 3 + i, 8 + 2 * i
        templates.append(("polynomial-factorization", "factor", 2, f"x^2 + {r1 + r2}*x + {r1 * r2}"))
        # 9. polynomial-derivative (rank 2)
        templates.append(("polynomial-derivative", "derivative", 2, f"{2 + i}*x^3 + {5 + 3 * i}*x"))
        # 10. polynomial-antiderivative (rank 2)
        templates.append(("polynomial-antiderivative", "integral", 2, f"{3 + i}*x^2 + {7 + 2 * i}"))

    assert len(templates) == MAX_DRAFT_ROWS

    cells: list[CannedCell] = []
    for idx, (skill, kind, rank, eq) in enumerate(templates):
        student_num = idx // MAX_STUDENT_ROWS + 1
        slot = idx % MAX_STUDENT_ROWS + 1
        student_id = str(student_num)
        row = GenerateRow(
            row_id=f"{student_id}:{slot}",
            student_id=student_id,
            slot=slot,
            skill_key=skill,
            problem_kind=kind,
            target_difficulty=rank,
            hint=f"perf-cell-{idx:03d}",
        )
        candidate = GeneratedExerciseCandidate(
            equation_text=eq,
            problem_kind=kind,
            difficulty_rank=rank,
            primary_skill_key=skill,
            statement=f"Giải bài tập luyện kỹ năng {skill}.",
        )
        cells.append(CannedCell(index=idx, row=row, candidate=candidate))

    batches: list[list[CannedCell]] = []
    for start in range(0, len(cells), MAX_BATCH_ROWS):
        chunk = cells[start : start + MAX_BATCH_ROWS]
        assert len({c.row.student_id for c in chunk}) <= MAX_BATCH_STUDENTS
        batches.append(chunk)
    assert sum(len(b) for b in batches) == MAX_DRAFT_ROWS
    return cells, batches


class OfflineLearners:
    """In-memory learner digest provider avoiding Postgres while running BatchAuthoringService."""

    @contextmanager
    def read_snapshot(self, session, student_ids):
        empty = EvidenceSnapshot(AS_OF, ())
        histories = {sid: empty for sid in student_ids}
        digests = {sid: build_learner_digest(empty) for sid in histories}
        yield FixtureCursor(), VerifiedAccount(3, "teacher"), digests, histories


class StubAuthoringProvider:
    """Zero-latency deterministic provider returning pre-verified valid exercises per cell tag."""

    def __init__(self, cells: list[CannedCell]):
        self._by_index = {cell.index: cell.candidate for cell in cells}
        self._lock = Lock()
        self.calls = 0

    def generate_exercise(self, prompt, skills, *, feedback=None):
        match = _CELL_TAG_RE.search(prompt)
        if not match:
            raise RuntimeError(f"Missing perf-cell tag in prompt: {prompt!r}")
        idx = int(match.group(1))
        with self._lock:
            self.calls += 1
        return self._by_index[idx]


def probe_stack() -> dict:
    """Verify live STACK connectivity with a single lightweight equation."""
    started = monotonic()
    try:
        result = solve_stack_equation("2*x + 3 = 7", kind="equation")
    except StackTechnicalError as exc:
        return {
            "reachable": False,
            "elapsed_ms": round((monotonic() - started) * 1000, 2),
            "error": str(exc),
        }
    return {
        "reachable": result.status == "ok",
        "elapsed_ms": round((monotonic() - started) * 1000, 2),
        "status": result.status,
        "solution": result.solution,
    }


def run_mode(
    mode_name: str,
    concurrency: int,
    cells: list[CannedCell],
    batches: list[list[CannedCell]],
    catalog,
    *,
    carry_draft_rows: bool,
) -> dict:
    """Run all 7 batches (100 cells) through BatchAuthoringService with real STACK."""
    provider = StubAuthoringProvider(cells)
    service = BatchAuthoringService(
        PracticeService(None, authoring_provider=provider),
        OfflineLearners(),
        None,
    )
    session = SessionEvidence("perf-fixture", "csrf", "POST")

    metrics_lock = Lock()
    request_starts: dict[str, float] = {}
    cell_e2e_ms: dict[str, float] = {}
    cell_exec_ms: list[float] = []
    cell_slot_wait_ms: list[float] = []
    stack_call_ms: list[float] = []
    stack_statuses: Counter[str] = Counter()
    in_flight_stack = 0
    max_in_flight_stack = 0
    request_wall_ms: list[float] = []
    request_details: list[dict] = []

    orig_try_candidate = service._try_candidate

    def instrumented_try_candidate(
        actor, row, skills, cat, reference_id, prompt, feedback, identities, guidance, same_level,
    ):
        t_start = monotonic()
        with metrics_lock:
            req_t0 = request_starts.get(row.row_id, t_start)
            cell_slot_wait_ms.append((t_start - req_t0) * 1000.0)
        try:
            return orig_try_candidate(
                actor, row, skills, cat, reference_id, prompt, feedback, identities, guidance, same_level,
            )
        finally:
            t_end = monotonic()
            with metrics_lock:
                cell_exec_ms.append((t_end - t_start) * 1000.0)
                cell_e2e_ms[row.row_id] = (t_end - req_t0) * 1000.0

    def instrumented_solve(problem: str, *, kind: ProblemKind = "equation", assume_pos: bool = False):
        nonlocal in_flight_stack, max_in_flight_stack
        with metrics_lock:
            in_flight_stack += 1
            if in_flight_stack > max_in_flight_stack:
                max_in_flight_stack = in_flight_stack
        t0 = monotonic()
        try:
            res = solve_stack_equation(problem, kind=kind, assume_pos=assume_pos)
            dt = (monotonic() - t0) * 1000.0
            with metrics_lock:
                stack_call_ms.append(dt)
                stack_statuses[res.status] += 1
            return res
        except Exception as exc:
            dt = (monotonic() - t0) * 1000.0
            with metrics_lock:
                stack_call_ms.append(dt)
                stack_statuses[f"exception:{type(exc).__name__}"] += 1
            raise
        finally:
            with metrics_lock:
                in_flight_stack -= 1

    def run_single_batch(batch_index: int, chunk: list[CannedCell], draft_rows: list[ExistingDraftRow]):
        req = GenerateBatchRequest(
            rows=[cell.row for cell in chunk],
            draft_rows=list(draft_rows),
        )
        t0 = monotonic()
        with metrics_lock:
            for cell in chunk:
                request_starts[cell.row.row_id] = t0
        response = service.generate(session, req)
        dt = (monotonic() - t0) * 1000.0
        ready_count = sum(1 for r in response.rows if r.status == "ready")
        err_codes = Counter(r.code for r in response.rows if r.status == "error")
        with metrics_lock:
            request_wall_ms.append(dt)
            request_details.append({
                "batch_index": batch_index,
                "cells": len(chunk),
                "draft_rows_in": len(draft_rows),
                "wall_ms": round(dt, 2),
                "ready": ready_count,
                "errors": dict(err_codes),
            })
        return response

    all_responses = []
    empty_assignments = defaultdict(list)

    with (
        patch("server.src.modules.practice.batch_authoring.load_batch_catalog", return_value=catalog),
        patch("server.src.modules.practice.batch_authoring.load_assignment_comparisons", return_value=empty_assignments),
        patch("server.src.modules.practice.service.solve_stack_equation", side_effect=instrumented_solve),
        patch.object(service, "_try_candidate", side_effect=instrumented_try_candidate),
    ):
        total_started = monotonic()
        if concurrency == 1:
            accumulated_draft: list[ExistingDraftRow] = []
            for batch_index, chunk in enumerate(batches, start=1):
                resp = run_single_batch(batch_index, chunk, accumulated_draft if carry_draft_rows else [])
                all_responses.append(resp)
                if carry_draft_rows:
                    by_id = {c.row.row_id: c.row for c in chunk}
                    for item in resp.rows:
                        if item.status == "ready":
                            row_spec = by_id[item.row_id]
                            accumulated_draft.append(ExistingDraftRow(
                                row_id=item.row_id,
                                student_id=row_spec.student_id,
                                slot=row_spec.slot,
                                equation_text=item.exercise.equation_text,
                                problem_kind=row_spec.problem_kind,
                                assume_pos=row_spec.assume_pos,
                            ))
        else:
            with ThreadPoolExecutor(max_workers=concurrency) as req_pool:
                futures = [
                    req_pool.submit(run_single_batch, batch_index, chunk, [])
                    for batch_index, chunk in enumerate(batches, start=1)
                ]
                all_responses = [f.result() for f in futures]
        total_wall_s = monotonic() - total_started

    ready_rows = [r for resp in all_responses for r in resp.rows if r.status == "ready"]
    error_rows = [r for resp in all_responses for r in resp.rows if r.status == "error"]
    errors_by_code = dict(Counter(r.code for r in error_rows))
    error_samples = [
        {"row_id": r.row_id, "code": r.code, "reason": r.reason}
        for r in error_rows[:10]
    ]
    e2e_values = list(cell_e2e_ms.values())

    return {
        "mode": mode_name,
        "request_concurrency": concurrency,
        "carry_draft_rows": carry_draft_rows if concurrency == 1 else False,
        "requests": len(batches),
        "total_cells": len(cells),
        "ready_cells": len(ready_rows),
        "error_cells": len(error_rows),
        "errors_by_code": errors_by_code,
        "error_samples": error_samples,
        "total_wall_s": round(total_wall_s, 3),
        "throughput_cells_per_s": round(len(ready_rows) / total_wall_s, 2) if total_wall_s > 0 else 0.0,
        "provider_calls": provider.calls,
        "stack_calls": len(stack_call_ms),
        "stack_statuses": dict(stack_statuses),
        "max_in_flight_stack": max_in_flight_stack,
        "request_wall_ms": _summarize_ms(request_wall_ms),
        "cell_e2e_ms": _summarize_ms(e2e_values),
        "cell_slot_wait_ms": _summarize_ms(cell_slot_wait_ms),
        "cell_exec_ms": _summarize_ms(cell_exec_ms),
        "stack_call_ms": _summarize_ms(stack_call_ms),
        "batches": sorted(request_details, key=lambda d: d["batch_index"]),
    }


def _print_summary(report: dict) -> None:
    print(f"STACK URL: {report['config']['stack_api_url'] or '(unset)'}")
    print(
        f"Concurrency gates: batch_authoring._AUTHORING_SLOTS={report['config']['batch_authoring_slots']}, "
        f"batch_publish._STACK_CHECKS=4 (not called), "
        f"stack_v1.STACK_MAX_CONCURRENCY={report['config']['stack_max_concurrency_active']}, "
        f"request_budget={report['config']['request_budget_seconds']}s"
    )
    probe = report["stack_probe"]
    print(f"STACK probe: reachable={probe['reachable']} elapsed_ms={probe['elapsed_ms']}")
    if not probe["reachable"]:
        print(f"STACK probe error: {probe.get('error', probe.get('status'))}")
        return

    header = (
        f"{'Mode':14s} {'Wall(s)':>8s} {'Cell/s':>7s} {'Req p50/p95(ms)':>18s} "
        f"{'CellE2E p50/p95(ms)':>20s} {'CellExec p50/p95(ms)':>21s} "
        f"{'STACK#':>6s} {'Peak':>4s} {'Err':>4s}"
    )
    print("\n" + header)
    print("-" * len(header))
    for item in report["runs"]:
        req = item["request_wall_ms"]
        e2e = item["cell_e2e_ms"]
        exc = item["cell_exec_ms"]
        print(
            f"{item['mode']:14s} {item['total_wall_s']:8.2f} {item['throughput_cells_per_s']:7.2f} "
            f"{req['p50']:8.0f}/{req['p95']:<9.0f} "
            f"{e2e['p50']:9.0f}/{e2e['p95']:<10.0f} "
            f"{exc['p50']:10.0f}/{exc['p95']:<10.0f} "
            f"{item['stack_calls']:6d} {item['max_in_flight_stack']:4d} {item['error_cells']:4d}"
        )
        if item["errors_by_code"]:
            print(f"  errors: {item['errors_by_code']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--modes",
        default="sequential,concurrent_2,concurrent_3",
        help="Comma-separated modes: sequential, concurrent_2, concurrent_3",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write full JSON results.",
    )
    args = parser.parse_args()

    env_info = _load_stack_env_only()
    probe = probe_stack()
    report: dict = {
        "config": {
            **env_info,
            "max_draft_rows": MAX_DRAFT_ROWS,
            "max_batch_students": MAX_BATCH_STUDENTS,
            "max_student_rows": MAX_STUDENT_ROWS,
            "max_batch_rows": MAX_BATCH_ROWS,
            "students": 34,
            "batch_sizes": [15, 15, 15, 15, 15, 15, 10],
            "batch_authoring_slots": MAX_CONCURRENT_CALLS,
            "request_budget_seconds": REQUEST_BUDGET_SECONDS,
            "stack_timeout_seconds": STACK_TIMEOUT_SECONDS,
            "provider": "StubAuthoringProvider (0ms canned valid exercises)",
            "stack": "real STACK HTTP (/grade)",
            "db": "OfflineLearners + fixture_catalog (no Postgres)",
        },
        "stack_probe": probe,
        "runs": [],
    }

    if not probe["reachable"]:
        _print_summary(report)
        if args.output:
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 2

    catalog = fixture_catalog()
    cells, batches = build_100_cells()
    mode_specs = {
        "sequential": (1, True),
        "concurrent_2": (2, False),
        "concurrent_3": (3, False),
    }
    selected = [m.strip() for m in args.modes.split(",") if m.strip()]
    for mode in selected:
        if mode not in mode_specs:
            raise SystemExit(f"Unknown mode: {mode!r}")
        concurrency, carry = mode_specs[mode]
        report["runs"].append(
            run_mode(mode, concurrency, cells, batches, catalog, carry_draft_rows=carry)
        )

    _print_summary(report)
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved JSON report to {args.output}")
    return 0 if all(r["error_cells"] == 0 for r in report["runs"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
