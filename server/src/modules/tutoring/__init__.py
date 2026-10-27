"""Domain and persistence interface for saved tutoring exchanges."""

from .model import (
    CandidateResponse,
    TutoringConflict,
    TutoringContext,
    TutoringExchange,
    TutoringNotFound,
    TutoringRequest,
    WorkedSequence,
)
from .repository import TutoringRepository
from .context import BuiltTutoringContext, TutoringContextTooLarge, build_context
from .policy import TutoringCandidateRejected, validate_candidate
from .provider import GeminiTutor, TutorGeneration, TutorProviderError, load_system_instruction

__all__ = [
    "load_system_instruction",
    "GeminiTutor",
    "TutorGeneration",
    "TutorProviderError",
    "CandidateResponse",
    "WorkedSequence",
    "TutoringCandidateRejected",
    "validate_candidate",
    "BuiltTutoringContext",
    "TutoringContextTooLarge",
    "build_context",
    "TutoringConflict",
    "TutoringContext",
    "TutoringExchange",
    "TutoringNotFound",
    "TutoringRequest",
    "TutoringRepository",
]
