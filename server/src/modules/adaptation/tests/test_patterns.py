import pytest

from server.src.modules.adaptation.patterns import (
    CheckedTransition, ERROR_KEY, SKILL_KEY, diagnose_transition, match_error, signatures,
)


@pytest.mark.parametrize(("source", "step", "outcome", "matches"), [
    ("3*x+6=15", "3*x=21", "invalid", True),
    ("3*x+6=15", "3x=21", "invalid", True),
    ("3*x - 5 = 7", "3*x=+2", "invalid", True),
    ("x+6=15", "x=21", "invalid", True),
    ("3*x+6=15", "3*x=9", "valid", False),
    ("3*x+6=15", "3*x=21", "unsupported", False),
    ("3*x+6=15", "3*x=21", "check_failed", False),
    ("3*x^2+6=15", "3*x^2=21", "invalid", False),
    ("3*x+6=15", "3*x=20", "invalid", False),
])
def test_reviewed_error_signature(source, step, outcome, matches):
    expected = (SKILL_KEY, ERROR_KEY, 1) if matches else None
    assert match_error(source, source, step, outcome, first_step=True) == expected
    assert match_error(source, source, step, outcome, first_step=False) is None


@pytest.mark.parametrize("signature", signatures(), ids=lambda row: row.pattern_key)
def test_registry_requires_matching_context_outcome_and_version(signature):
    from dataclasses import replace

    case = CheckedTransition(signature.kind, signature.assume_pos, signature.original,
                             tuple(signature.prior), signature.invalid_answer, "invalid")
    assert diagnose_transition(case, {signature.identity}) == signature.identity
    assert diagnose_transition(case, {(signature.skill_key, signature.pattern_key, signature.revision + 1)}) is None
    assert diagnose_transition(replace(case, kind="other"), {signature.identity}) is None
    assert diagnose_transition(replace(case, assume_pos=not case.assume_pos), {signature.identity}) is None
    for outcome in ("valid", "unsupported", "check_failed"):
        assert diagnose_transition(replace(case, outcome=outcome), {signature.identity}) is None
    assert diagnose_transition(replace(case, submitted=signature.valid_answer), {signature.identity}) is None


@pytest.mark.parametrize(("kind", "orig", "wrong", "correct", "expected_identity"), [
    ("equation", "5*(x+4)=30", "5*x+4=30", "x=2", ("linear-equation-distribution", "linear-equation-distribution-reviewed-error", 1)),
    ("equation", "-4*(x-2)=12", "-4*x-2=12", "x=-1", ("linear-equation-distribution", "negative-distribution-unscaled-constant", 1)),
    ("equation", "6*x+3=2*x+19", "8*x=16", "x=4", ("linear-equation-both-sides", "linear-equation-both-sides-reviewed-error", 1)),
    ("equation", "x^2-7=0", "x=sqrt(7)", "x=sqrt(7) or x=-sqrt(7)", ("quadratic-equation", "quadratic-equation-reviewed-error", 1)),
    ("evaluate", "1/4+1/7", "2/11", "11/28", ("fraction-arithmetic", "fraction-arithmetic-reviewed-error", 1)),
    ("evaluate", "sqrt(12)+sqrt(3)", "sqrt(15)", "3*sqrt(3)", ("radical-combination", "radical-combination-reviewed-error", 1)),
    ("expand", "(x+4)^2", "x^2+16", "x^2+8*x+16", ("polynomial-expansion", "expand-square-missing-cross-term", 1)),
    ("factor", "x^2-49", "(x-7)^2", "(x-7)*(x+7)", ("polynomial-factorization", "factor-difference-as-square", 1)),
    ("derivative", "x^4+5*x^2", "x^3+10*x", "4*x^3+10*x", ("polynomial-derivative", "polynomial-derivative-reviewed-error", 1)),
    ("integral", "x^4", "x^5+c", "x^5/5+c", ("polynomial-antiderivative", "polynomial-antiderivative-reviewed-error", 1)),
    ("vector", "[3,-4]+[2,9]", "[5,13]", "[5,5]", ("vector-addition", "vector-addition-reviewed-error", 1)),
    ("set", "union({2,4},{4,6})", "{4}", "{2,4,6}", ("set-union", "set-union-reviewed-error", 1)),
    ("set", "intersection({1,3,5},{3,5,7})", "{1,3,5,7}", "{3,5}", ("set-intersection", "set-intersection-reviewed-error", 1)),
])
def test_structural_detectors_generalize_to_unseen_prompts(kind, orig, wrong, correct, expected_identity):
    active = {row.identity for row in signatures()}
    assert diagnose_transition(CheckedTransition(kind, False, orig, (), wrong, "invalid"), active) == expected_identity
    assert diagnose_transition(CheckedTransition(kind, False, orig, (), correct, "valid"), active) is None
    assert diagnose_transition(CheckedTransition(kind, False, orig, (), correct, "invalid"), active) is None
