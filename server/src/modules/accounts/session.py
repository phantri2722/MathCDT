"""Boundary between authenticated sessions and learning APIs."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VerifiedAccount:
    id: int
    role: str = "student"


@dataclass(frozen=True)
class SessionEvidence:
    session_token: str
    csrf_token: str | None
    method: str


class VerifiedSessionResolver(Protocol):
    """Resolve after verification, expiry, revocation, and unsafe-method CSRF checks."""

    def resolve(self, evidence: SessionEvidence) -> VerifiedAccount | None: ...
