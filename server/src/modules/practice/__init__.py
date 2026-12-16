"""Public interface for practice-domain services."""

from .authoring_ai import (
    AuthoringAIError,
    ExerciseAuthoringProvider,
    GeminiExerciseAuthoringProvider,
)
from .model import AttemptState, PathCheck, PathEvaluation, PracticeAttempt, StepRevision
from .path import evaluate_path
from .repository import PracticeRepository
from .service import (
    PracticeConflict,
    PracticeForbidden,
    PracticeNotFound,
    PracticeService,
    PracticeValidationError,
)

__all__ = [
    "AttemptState",
    "AuthoringAIError",
    "ExerciseAuthoringProvider",
    "GeminiExerciseAuthoringProvider",
    "PathCheck",
    "PathEvaluation",
    "PracticeAttempt",
    "PracticeConflict",
    "PracticeForbidden",
    "PracticeNotFound",
    "PracticeRepository",
    "PracticeService",
    "PracticeValidationError",
    "StepRevision",
    "evaluate_path",
]
