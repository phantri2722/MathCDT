"""Measure STACK adapter latency and check grading against known answers."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import math
import os
from statistics import median
from time import perf_counter

from server.src.modules.mathematics.stack_v1 import (
    PROBLEM_KINDS,
    CheckStatus,
    ProblemKind,
    StackTechnicalError,
    check_stack_step,
)


@dataclass(frozen=True)
class Case:
    kind: ProblemKind
    name: str
    problem: str
    answer: str
    expected_status: CheckStatus = "valid"
    terminal: bool = True
    prior_steps: tuple[str, ...] = ()
    assume_pos: bool = False


CASES = (
    Case("equation", "intermediate", "3*x-5=7", "3*x=12", terminal=False),
    Case("equation", "short-chain", "3*x-5=7", "x=4", prior_steps=("3*x=12",)),
    Case("equation", "wrong", "3*x-5=7", "x=5", "invalid", False),
    Case("equation", "positive-root", "c^2=9+16", "c=5", assume_pos=True),
    Case("equation", "at-step-limit", "x+1=3", "x=2", prior_steps=("2*x+2=6", "x+1=3") * 6 + ("2*x+2=6",)),
    Case("equation", "over-step-limit", "x+1=3", "x=2", "unsupported", False,
         prior_steps=("2*x+2=6", "x+1=3") * 7),
    Case("evaluate", "fraction", "1/2+1/3", "5/6"),
    Case("evaluate", "radical", "sqrt(8)", "2*sqrt(2)"),
    Case("evaluate", "combinations", "binomial(10,3)", "120"),
    Case("evaluate", "unevaluated", "gcd(24,36)", "gcd(24,36)", terminal=False),
    Case("evaluate", "wrong", "1/2+1/3", "2/5", "invalid", False),
    Case("expand", "correct", "(x+1)^2", "x^2+2*x+1"),
    Case("expand", "unexpanded", "(x+1)^2", "(x+1)^2", terminal=False),
    Case("expand", "wrong", "(x+1)^2", "x^2+1", "invalid", False),
    Case("factor", "correct", "x^2-4", "(x-2)*(x+2)"),
    Case("factor", "unfactored", "x^2-4", "x^2-4", terminal=False),
    Case("factor", "wrong", "x^2-4", "(x-4)*(x+1)", "invalid", False),
    Case("prime_factor", "correct", "360", "2^3*3^2*5"),
    Case("prime_factor", "composite-factor", "360", "6*60", terminal=False),
    Case("prime_factor", "wrong", "360", "2^2*3^2*5", "invalid", False),
    Case("derivative", "correct", "x^2*sin(x)", "2*x*sin(x)+x^2*cos(x)"),
    Case("derivative", "wrong", "x^2*sin(x)", "2*x*sin(x)", "invalid", False),
    Case("integral", "correct", "x^2", "x^3/3+c"),
    Case("integral", "missing-constant", "x^2", "x^3/3", "invalid", False),
    Case("vector", "sum", "[1,2]+[3,4]", "[4,6]"),
    Case("vector", "dot-product", "[1,2] . [3,4]", "11"),
    Case("vector", "wrong", "[1,2]+[3,4]", "[4,5]", "invalid", False),
    Case("set", "union", "union({1,2},{2,3})", "{3,2,1}"),
    Case("set", "empty-intersection", "intersection({1,2},{3,4})", "{}"),
    Case("set", "wrong", "union({1,2},{2,3})", "{1,3}", "invalid", False),
)


def measure(case: Case) -> tuple[float, str | None]:
    start = perf_counter()
    try:
        result = check_stack_step(
            case.problem, case.prior_steps, case.answer, kind=case.kind, assume_pos=case.assume_pos
        )
    except StackTechnicalError as error:
        return (perf_counter() - start) * 1000, f"checker error: {error}"
    duration_ms = (perf_counter() - start) * 1000
    expected = (case.expected_status, case.terminal)
    actual = (result.status, result.terminal)
    if actual != expected:
        return duration_ms, f"expected {expected}, got {actual}"
    return duration_ms, None


def percentile_95(samples: list[float]) -> float:
    return sorted(samples)[math.ceil(len(samples) * 0.95) - 1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=10, help="Measured repetitions per case")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent requests")
    parser.add_argument("--p95-budget-ms", type=float, help="Optional per-type latency limit")
    args = parser.parse_args()
    if not (os.environ.get("STACK_API_URL") or "").strip():
        parser.error("Set STACK_API_URL to the running STACK /grade endpoint.")
    if args.repeat < 1 or args.workers < 1:
        parser.error("Repeat and worker counts must be positive.")
    if args.p95_budget_ms is not None and (not math.isfinite(args.p95_budget_ms) or args.p95_budget_ms <= 0):
        parser.error("The latency budget must be finite and positive.")

    representative_cases = {kind: next(case for case in CASES if case.kind == kind) for kind in PROBLEM_KINDS}
    for kind, case in representative_cases.items():
        _, error = measure(case)
        if error:
            print(f"Warm-up {kind}/{case.name}: {error}")

    requests = CASES * args.repeat
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        results = list(executor.map(measure, requests))
    elapsed = perf_counter() - start

    print(f"{len(requests)} checks, {args.workers} worker(s), {elapsed:.2f}s elapsed")
    print(f"{'Type':<15} {'OK':>8} {'p50 ms':>9} {'p95 ms':>9} {'max ms':>9}")
    failed = False
    for kind in PROBLEM_KINDS:
        readings = [(duration, error) for case, (duration, error) in zip(requests, results) if case.kind == kind]
        timings = [duration for duration, _ in readings]
        passed = sum(error is None for _, error in readings)
        p95 = percentile_95(timings)
        print(f"{kind:<15} {f'{passed}/{len(readings)}':>8} {median(timings):9.1f} {p95:9.1f} {max(timings):9.1f}")
        if args.p95_budget_ms is not None and p95 > args.p95_budget_ms:
            print(f"  {kind} exceeded the {args.p95_budget_ms:g} ms p95 budget.")
            failed = True

    for case in CASES:
        case_readings = [reading for request, reading in zip(requests, results) if request == case]
        errors = {error for _, error in case_readings if error is not None}
        for error in sorted(errors):
            count = sum(observed == error for _, observed in case_readings)
            print(f"  {case.kind}/{case.name} ({count}/{len(case_readings)}): {error}")
            failed = True
    for case_name, lines in (("at-step-limit", 14), ("over-step-limit", 15)):
        timings = [duration for case, (duration, _) in zip(requests, results) if case.name == case_name]
        print(f"{lines}-line equation submission p95: {percentile_95(timings):.1f} ms")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
