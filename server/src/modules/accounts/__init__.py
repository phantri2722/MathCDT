"""Public account-module interfaces used by other server modules."""

from .api import build_account_management_router, build_accounts_router
from .service import (
    AccountConflict,
    AccountNotFound,
    AccountService,
    AccountValidationError,
    InvalidCredentials,
    InvalidLink,
    SignedSessionResolver,
    UnverifiedAccount,
)
from .session import SessionEvidence, VerifiedAccount, VerifiedSessionResolver

__all__ = [
    "AccountConflict",
    "AccountNotFound",
    "AccountService",
    "AccountValidationError",
    "InvalidCredentials",
    "InvalidLink",
    "SessionEvidence",
    "SignedSessionResolver",
    "UnverifiedAccount",
    "VerifiedAccount",
    "VerifiedSessionResolver",
    "build_account_management_router",
    "build_accounts_router",
]
