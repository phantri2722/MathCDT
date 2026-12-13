"""Public interface for MathCDT's STACK mathematical checker."""

from .stack_v1 import (
    MAX_STACK_LINE_CHARS,
    STACK_VERSION,
    CheckStatus,
    StackCheck,
    StackConfigurationError,
    StackSolve,
    StackTechnicalError,
    check_stack_step,
    solve_stack_equation,
    stack_feedback,
    validate_stack_equation,
)

__all__ = [
    "CheckStatus",
    "MAX_STACK_LINE_CHARS",
    "STACK_VERSION",
    "StackCheck",
    "StackConfigurationError",
    "StackSolve",
    "StackTechnicalError",
    "check_stack_step",
    "solve_stack_equation",
    "stack_feedback",
    "validate_stack_equation",
]
