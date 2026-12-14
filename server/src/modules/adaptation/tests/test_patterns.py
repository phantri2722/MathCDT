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
