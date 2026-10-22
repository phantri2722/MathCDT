"""Public interface for MathCDT's standalone mathematical checker."""

from . import v1_checker as checker
from .terminal import is_terminal_answer
from .v1_checker import CheckResult, CheckStatus, EquationAnalysis, SolutionSet, check_step

__all__ = [
    "CheckResult",
    "CheckStatus",
    "EquationAnalysis",
    "SolutionSet",
    "check_step",
    "is_terminal_answer",
]
