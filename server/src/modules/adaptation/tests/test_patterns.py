import pytest

from server.src.modules.adaptation.patterns import ERROR_KEY, SKILL_KEY, match_error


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
