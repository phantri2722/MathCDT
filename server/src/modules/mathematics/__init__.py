"""Public interface for MathCDT's standalone mathematical checker."""

from .v1_checker import CheckResult, CheckStatus, EquationAnalysis, SolutionSet, check_step

__all__ = ["CheckResult", "CheckStatus", "EquationAnalysis", "SolutionSet", "check_step"]
