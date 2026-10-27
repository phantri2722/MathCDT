"""Deterministic checks on declared assistance, not a semantic prose verifier."""

from pydantic import ValidationError

from server.src.modules.mathematics import check_step, is_terminal_answer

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
        # 'invalid' means both equations are supported but have different
        # solution sets. Unsupported/failed comparisons establish no difference.
        if check_step(context.original_equation, sequence.root).status != "invalid":
            raise TutoringCandidateRejected("example must have a different supported solution set")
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

    # Also check roots of zero-transformation terminal solutions. No private
    # parser calls or duplicate algebra: reuse the checker's supported domain.
    if check_step(sequence.root, sequence.root).status != "valid":
        raise TutoringCandidateRejected("worked root is unsupported or could not be checked")
    previous = sequence.root
    for equation in sequence.equations:
        if check_step(previous, equation).status != "valid":
            raise TutoringCandidateRejected("worked transition is not verified valid")
        previous = equation
    if request.help_level == "full_solution" and not is_terminal_answer(previous):
        raise TutoringCandidateRejected("full solution is not terminal")
    return response
