"""Public interface for MathCDT's STACK mathematical checker."""

from .stack_v1 import (
    MAX_STACK_LINE_CHARS,
    PROBLEM_KINDS,
    STACK_VERSION,
    CheckStatus,
    ProblemKind,
    StackCheck,
    StackConfigurationError,
    StackSolve,
    StackTechnicalError,
    check_stack_step,
    is_trivially_already_solved,
    solve_stack_equation,
    stack_feedback,
    validate_stack_equation,
)

__all__ = [
    "CheckStatus",
    "MAX_STACK_LINE_CHARS",
    "PROBLEM_KINDS",
    "ProblemKind",
    "STACK_VERSION",
    "StackCheck",
    "StackConfigurationError",
    "StackSolve",
    "StackTechnicalError",
    "check_stack_step",
    "is_trivially_already_solved",
    "solve_stack_equation",
    "stack_feedback",
    "validate_stack_equation",
]
