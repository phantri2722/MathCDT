"""Adversarial and edge-case correctness evaluation for MathCDT's STACK checker."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
from time import perf_counter

from server.src.modules.mathematics.stack_v1 import (
    CheckStatus,
    ProblemKind,
    StackTechnicalError,
    check_stack_step,
)


@dataclass(frozen=True)
class AdversarialCase:
    id: str
    category: str
    kind: ProblemKind
    problem: str
    answer: str
    expected_status: CheckStatus
    expected_terminal: bool
    prior_steps: tuple[str, ...] = ()
    assume_pos: bool = False
    description: str = ""


CASES: tuple[AdversarialCase, ...] = (
    # --- Category 1: False-Positive Traps (must be invalid, terminal=False) ---
    AdversarialCase("trap_extraneous_root", "false_positive_trap", "equation", "4/(x-5)=8", "x=5", "invalid", False,
                    description="Extraneous root making denominator zero"),
    AdversarialCase("trap_missing_neg_root", "false_positive_trap", "equation", "x^2-9=0", "x=3", "invalid", False,
                    description="Omits negative quadratic root"),
    AdversarialCase("trap_missing_abs_branch", "false_positive_trap", "equation", "abs(x-3)=2", "x=5", "invalid", False,
                    description="Omits second absolute-value branch"),
    AdversarialCase("trap_reversed_ineq", "false_positive_trap", "equation", "-2*x<=6", "x<=-3", "invalid", False,
                    description="Forgot to flip inequality sign on negative division"),
    AdversarialCase("trap_multiply_by_zero", "false_positive_trap", "equation", "2*x=6", "0=0", "invalid", False,
                    description="Broadens solution set by multiplying both sides by 0"),
    AdversarialCase("trap_integral_missing_c", "false_positive_trap", "integral", "sin(x)", "-cos(x)", "invalid", False,
                    description="Missing constant of integration +c"),
    AdversarialCase("trap_integral_wrong_sign", "false_positive_trap", "integral", "sin(x)", "cos(x)+c", "invalid", False,
                    description="Wrong sign on trigonometric antiderivative"),
    AdversarialCase("trap_factor_diff_as_sq", "false_positive_trap", "factor", "x^2-16", "(x-4)^2", "invalid", False,
                    description="Confuses difference of squares with square of difference"),
    AdversarialCase("trap_radical_add", "false_positive_trap", "evaluate", "sqrt(27)+sqrt(3)", "sqrt(30)", "invalid", False,
                    description="Adds radicands directly"),
    AdversarialCase("trap_fraction_add_denom", "false_positive_trap", "evaluate", "1/5+1/6", "2/11", "invalid", False,
                    description="Adds numerators and denominators directly"),
    AdversarialCase("trap_vector_dot_as_vec", "false_positive_trap", "vector", "[1,2] . [3,4]", "[3,8]", "invalid", False,
                    description="Returns component-wise vector instead of scalar dot product"),
    AdversarialCase("trap_set_union_as_inter", "false_positive_trap", "set", "union({1,2},{2,3})", "{2}", "invalid", False,
                    description="Returns intersection instead of union"),
    AdversarialCase("trap_set_inter_as_union", "false_positive_trap", "set", "intersection({1,2},{2,3})", "{1,2,3}", "invalid", False,
                    description="Returns union instead of intersection"),
    AdversarialCase("trap_prime_factor_missing", "false_positive_trap", "prime_factor", "252", "2*3^2*7", "invalid", False,
                    description="Missing factor of 2 in prime factorization"),
    AdversarialCase("trap_deriv_product_missing", "false_positive_trap", "derivative", "x^3*sin(x)", "3*x^2*sin(x)", "invalid", False,
                    description="Omits u*v' term in product rule"),

    # --- Category 2: Equivalent & Non-Canonical Valid Forms (valid, terminal=True) ---
    AdversarialCase("eq_reordered_roots", "equivalent_valid", "equation", "x^2-9=0", "x=-3 or x=3", "valid", True,
                    description="Reordered quadratic roots"),
    AdversarialCase("fac_commutative_order", "equivalent_valid", "factor", "x^2-4", "(x+2)*(x-2)", "valid", True,
                    description="Commutative factor ordering"),
    AdversarialCase("set_reordered_elements", "equivalent_valid", "set", "union({1,5},{2,5})", "{5,2,1}", "valid", True,
                    description="Reordered set elements"),
    AdversarialCase("int_equiv_coeff_form", "equivalent_valid", "integral", "x^2", "(1/3)*x^3+c", "valid", True,
                    description="Equivalent fraction coefficient form"),
    AdversarialCase("eq_assume_pos_pythag", "equivalent_valid", "equation", "c^2=9+16", "c=5", "valid", True,
                    assume_pos=True, description="Positive-variable assumption suppresses negative root"),
    AdversarialCase("eval_rationalized_radical", "equivalent_valid", "evaluate", "1/sqrt(2)", "sqrt(2)/2", "valid", True,
                    description="Rationalized radical expression"),
    AdversarialCase("eq_linear_system", "equivalent_valid", "equation", "x+y=10 and x-y=2", "x=6 and y=4", "valid", True,
                    description="2x2 linear system"),
    AdversarialCase("eq_exponential", "equivalent_valid", "equation", "2^x=16", "x=4", "valid", True,
                    description="Exponential equation"),
    AdversarialCase("eq_logarithmic", "equivalent_valid", "equation", "logbase(x,2)=3", "x=8", "valid", True,
                    description="Logarithmic equation with logbase"),
    AdversarialCase("eq_ineq_interval", "equivalent_valid", "equation", "x^2-16<=0", "x>=-4 and x<=4", "valid", True,
                    description="Quadratic inequality interval"),
    AdversarialCase("vec_subtraction", "equivalent_valid", "vector", "[5,-1]-[2,3]", "[3,-4]", "valid", True,
                    description="Vector subtraction with negative components"),
    AdversarialCase("set_difference", "equivalent_valid", "set", "setdifference({1,2,3,4},{2,4})", "{3,1}", "valid", True,
                    description="Set difference with reordered output"),

    # --- Category 3: Multi-Step Chains Across All 5 Step-by-Step Kinds ---
    AdversarialCase("chain_eq_1", "multistep_chain", "equation", "2*(x+3)=10", "2*x+6=10", "valid", False),
    AdversarialCase("chain_eq_2", "multistep_chain", "equation", "2*(x+3)=10", "2*x=4", "valid", False, ("2*x+6=10",)),
    AdversarialCase("chain_eq_3", "multistep_chain", "equation", "2*(x+3)=10", "x=2", "valid", True, ("2*x+6=10", "2*x=4")),
    AdversarialCase("chain_eval_1", "multistep_chain", "evaluate", "sqrt(27)+sqrt(3)", "3*sqrt(3)+sqrt(3)", "valid", False),
    AdversarialCase("chain_eval_2", "multistep_chain", "evaluate", "sqrt(27)+sqrt(3)", "4*sqrt(3)", "valid", True, ("3*sqrt(3)+sqrt(3)",)),
    AdversarialCase("chain_exp_1", "multistep_chain", "expand", "(x+2)*(x-3)", "x^2-3*x+2*x-6", "valid", False),
    AdversarialCase("chain_exp_2", "multistep_chain", "expand", "(x+2)*(x-3)", "x^2-x-6", "valid", True, ("x^2-3*x+2*x-6",)),
    AdversarialCase("chain_fac_1", "multistep_chain", "factor", "2*x^2-8", "2*(x^2-4)", "valid", False),
    AdversarialCase("chain_fac_2", "multistep_chain", "factor", "2*x^2-8", "2*(x-2)*(x+2)", "valid", True, ("2*(x^2-4)",)),
    AdversarialCase("chain_pf_1", "multistep_chain", "prime_factor", "252", "4*63", "valid", False),
    AdversarialCase("chain_pf_2", "multistep_chain", "prime_factor", "252", "4*9*7", "valid", False, ("4*63",)),
    AdversarialCase("chain_pf_3", "multistep_chain", "prime_factor", "252", "2^2*3^2*7", "valid", True, ("4*63", "4*9*7")),

    # --- Category 4: Boundary & Malformed Inputs (expected unsupported, terminal=False) ---
    AdversarialCase("bnd_malformed_eq", "boundary_unsupported", "equation", "x+1=3", "x===2", "unsupported", False,
                    description="Malformed triple equals"),
    AdversarialCase("bnd_over_step_limit", "boundary_unsupported", "equation", "x+1=3", "x=2", "unsupported", False,
                    prior_steps=("2*x+2=6", "x+1=3") * 7, description="15th student step exceeds 14-step limit"),
    AdversarialCase("bnd_pf_as_equation", "boundary_unsupported", "prime_factor", "360", "360=2^3*3^2*5", "unsupported", False,
                    description="prime_factor written as equation"),
    AdversarialCase("bnd_trig_equation", "boundary_unsupported", "equation", "x+1=3", "sin(x)=0", "unsupported", False,
                    description="Trig function outside equation scope"),
    AdversarialCase("bnd_div_zero_answer", "boundary_unsupported", "equation", "x+1=3", "x=1/0", "unsupported", False,
                    description="Explicit division by zero in answer"),
    AdversarialCase("bnd_empty_input", "boundary_unsupported", "equation", "x+1=3", "   ", "unsupported", False,
                    description="Blank whitespace input"),
)


def run_all() -> dict:
    results = []
    by_category: dict[str, Counter] = defaultdict(Counter)
    by_kind: dict[str, Counter] = defaultdict(Counter)

    for case in CASES:
        started = perf_counter()
        try:
            res = check_stack_step(
                case.problem, case.prior_steps, case.answer, kind=case.kind, assume_pos=case.assume_pos
            )
            actual_status = res.status
            actual_terminal = res.terminal
            error_msg = None
        except StackTechnicalError as err:
            actual_status = "check_failed"
            actual_terminal = False
            error_msg = str(err)
        latency_ms = round((perf_counter() - started) * 1000, 1)
        passed = (actual_status, actual_terminal) == (case.expected_status, case.expected_terminal)

        by_category[case.category]["total"] += 1
        by_category[case.category]["passed"] += int(passed)
        by_kind[case.kind]["total"] += 1
        by_kind[case.kind]["passed"] += int(passed)

        results.append({
            **asdict(case),
            "actual_status": actual_status,
            "actual_terminal": actual_terminal,
            "passed": passed,
            "latency_ms": latency_ms,
            "error": error_msg,
        })

    total = len(results)
    passed_count = sum(r["passed"] for r in results)
    traps = [r for r in results if r["category"] == "false_positive_trap"]
    false_positives = sum(r["actual_status"] == "valid" for r in traps)

    return {
        "total": total,
        "passed": passed_count,
        "pass_rate": round(passed_count / total, 4) if total else 0.0,
        "false_positives_on_traps": false_positives,
        "false_positive_rate": round(false_positives / len(traps), 4) if traps else 0.0,
        "by_category": {k: dict(v) for k, v in sorted(by_category.items())},
        "by_kind": {k: dict(v) for k, v in sorted(by_kind.items())},
        "failures": [r for r in results if not r["passed"]],
        "cases": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    if not (os.environ.get("STACK_API_URL") or "").strip():
        parser.error("Set STACK_API_URL to the running STACK /grade endpoint.")

    report = run_all()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {k: v for k, v in report.items() if k != "cases"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
