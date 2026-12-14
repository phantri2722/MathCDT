"""Deterministic checks on declared assistance, not a semantic prose verifier."""

from pydantic import ValidationError

from server.src.modules.mathematics import (
    StackConfigurationError,
    StackTechnicalError,
    check_stack_step,
    validate_stack_equation,
)

from .model import CandidateResponse, TutoringContext


POLICY_VERSION = "tutoring-v1"


class TutoringCandidateRejected(ValueError):
    """Reject the entire candidate; the error contains no candidate text."""


def validate_candidate(candidate: object, context: TutoringContext) -> CandidateResponse:
    """Return a structurally permitted reply or reject it without publishing parts.

    Context must come from build_context(), not from a client or the model.
    The caller still must reauthorize, check staleness, and commit publication.
    """
    try:
        response = CandidateResponse.model_validate(candidate)
    except ValidationError:
        raise TutoringCandidateRejected("invalid candidate format") from None

    sequences = response.worked_sequences
    if response.kind == "clarification":
        if response.assistance_type != "clarification" or sequences:
            raise TutoringCandidateRejected("clarification must contain no worked assistance")
        return response

    request = context.request
    if response.assistance_type != request.help_level:
        raise TutoringCandidateRejected("assistance does not match current permission")

    if request.help_level in ("concept", "hint") and request.presentation != "example":
        if sequences:
            raise TutoringCandidateRejected("this permission allows no worked sequence")
        return response

    if len(sequences) != 1:
        raise TutoringCandidateRejected("this answer requires one worked sequence")
    sequence = sequences[0]

    if request.presentation == "example":
        if sequence.target != "example" or not sequence.equations:
            raise TutoringCandidateRejected("example requires a separate worked sequence")
        try:
            validate_stack_equation(
                sequence.root, kind=context.problem_kind, assume_pos=context.assume_pos
            )
            if (
                check_stack_step(
                    context.original_equation,
                    [],
                    sequence.root,
                    kind=context.problem_kind,
                    assume_pos=context.assume_pos,
                ).status
                != "invalid"
            ):
                raise TutoringCandidateRejected("example must have a different supported solution set")
        except (StackConfigurationError, StackTechnicalError):
            raise TutoringCandidateRejected("example could not be verified") from None
    else:
        if sequence.target != "current":
            raise TutoringCandidateRejected("current work requires a current sequence")
        if request.help_level == "worked_step":
            root = context.worked_step_root
            if root is None or sequence.root != root:
                raise TutoringCandidateRejected("worked step has no matching trusted root")
            if len(sequence.equations) != 1:
                raise TutoringCandidateRejected("worked step requires exactly one transformation")
        else:
            if sequence.root != context.original_equation:
                raise TutoringCandidateRejected("full solution must start at the original equation")

    try:
        if (
            request.help_level == "worked_step"
            and context.problem_kind == "prime_factor"
            and sequence.root != context.original_equation
        ):
            validate_stack_equation(
                context.original_equation, kind=context.problem_kind, assume_pos=context.assume_pos
            )
            result = check_stack_step(
                context.original_equation,
                [sequence.root, *sequence.equations[:-1]],
                sequence.equations[-1],
                kind=context.problem_kind,
                assume_pos=context.assume_pos,
            )
        else:
            validate_stack_equation(
                sequence.root, kind=context.problem_kind, assume_pos=context.assume_pos
            )
            if sequence.equations:
                result = check_stack_step(
                    sequence.root,
                    sequence.equations[:-1],
                    sequence.equations[-1],
                    kind=context.problem_kind,
                    assume_pos=context.assume_pos,
                )
            else:
                result = check_stack_step(
                    sequence.root,
                    [],
                    sequence.root,
                    kind=context.problem_kind,
                    assume_pos=context.assume_pos,
                )
    except (StackConfigurationError, StackTechnicalError):
        raise TutoringCandidateRejected("worked root is unsupported or could not be checked") from None

    if result.status != "valid":
        raise TutoringCandidateRejected("worked transition is not verified valid")
    if request.help_level == "full_solution" and not result.terminal:
        raise TutoringCandidateRejected("full solution is not terminal")
    return response
