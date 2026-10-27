"""Domain and persistence interface for saved tutoring exchanges."""

from .model import (
    CandidateResponse,
    TutoringAccessDenied,
    TutoringAskResult,
    TutoringConflict,
    TutoringContext,
    TutoringExchange,
    TutoringExchangeView,
    TutoringFailure,
    TutoringHistory,
    TutoringNotFound,
    TutoringRequest,
    WorkedSequence,
)
from .repository import TutoringRepository
from .context import BuiltTutoringContext, TutoringContextTooLarge, build_context
from .policy import TutoringCandidateRejected, validate_candidate
from .provider import GeminiTutor, TutorGeneration, TutorProviderError, load_system_instruction
from .service import TutoringService

__all__ = [
    "TutoringService",
    "TutoringAccessDenied",
    "TutoringAskResult",
    "TutoringExchangeView",
    "TutoringFailure",
    "TutoringHistory",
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
