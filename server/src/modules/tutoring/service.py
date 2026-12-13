"""Reserve, generate without a transaction, then conditionally publish."""

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import replace

import psycopg

from server.src.modules.adaptation.policy import select_support_suggestion, select_tutoring_context

from .context import build_context
from .model import (
    TutoringAccessDenied, TutoringAskResult, TutoringConflict, TutoringExchange,
    TutoringExchangeView, TutoringFailure, TutoringHistory, TutoringNotFound,
    TutoringRequest,
)
from .policy import POLICY_VERSION, TutoringCandidateRejected, validate_candidate
from .provider import GeminiTutor, TutorGeneration, TutorProviderError
from .repository import TutoringRepository


_PROVIDER_FAILURES = {
    "configuration": ("failed", "provider_configuration"),
    "quota": ("failed", "provider_quota"),
    "timeout": ("failed", "provider_timeout"),
    "access": ("failed", "provider_access"),
    "provider_error": ("failed", "provider_unavailable"),
    "empty": ("rejected", "empty_response"),
    "blocked": ("rejected", "blocked_response"),
    "truncated": ("rejected", "truncated_response"),
    "malformed": ("rejected", "malformed_response"),
}
_ACCESS_MESSAGE = "Phiên truy cập không còn hợp lệ. Vui lòng đăng nhập lại."


def _authorized(reauthorize: Callable[[], bool]) -> bool:
    try:
        return reauthorize() is True
    except Exception:
        return False


def _require_access(reauthorize: Callable[[], bool]) -> None:
    if not _authorized(reauthorize):
        raise TutoringAccessDenied(_ACCESS_MESSAGE)


def _view(exchange: TutoringExchange, state) -> TutoringExchangeView:
    return TutoringExchangeView(exchange, exchange.attempt_state_version != state.state_version)


def _history(transaction, owner_id, state) -> TutoringHistory:
    return TutoringHistory(
        state.id, state.state_version, state.completed,
        tuple(_view(row, state) for row in transaction.list_exchanges(owner_id, state.id)),
    )


def _ask_result(exchange, history, *, replayed):
    view = next(view for view in history.exchanges if view.exchange.id == exchange.id)
    return TutoringAskResult(
        view, replayed, history.has_published_tutoring, history.completed_without_tutoring,
    )


class TutoringService:
    def __init__(
        self, repository: TutoringRepository, provider: GeminiTutor | None = None,
        *, adaptation_enabled: bool = False,
    ):
        self.repository = repository
        self.provider = provider
        self.adaptation_enabled = adaptation_enabled

    @contextmanager
    def _transaction(self):
        try:
            with self.repository.transaction() as transaction:
                yield transaction
        except psycopg.Error:
            pass
        else:
            return
        # Do not retain SQL exception bodies or acknowledge an uncertain commit.
        raise TutoringFailure("storage_unavailable") from None

    def _preflight(self, operation):
        if not self.adaptation_enabled:
            with self._transaction() as transaction:
                return operation(transaction)
        for retry in (False, True):
            try:
                with self.repository.transaction(repeatable_read=True) as transaction:
                    return operation(transaction)
            except psycopg.errors.SerializationFailure:
                if not retry:
                    continue
            except psycopg.Error:
                pass
            break
        raise TutoringFailure("storage_unavailable") from None

    def ask(
        self, owner_id: int, attempt_id: int, request: TutoringRequest, *,
        reauthorize: Callable[[], bool],
    ) -> TutoringAskResult:
        """Use a callback bound to the initiating session and the same owner.

        Replays resolve before checking current work/configuration and never
        generate again. Callers must not send session evidence to the provider.
        """
        _require_access(reauthorize)
        provider = self.provider
        def prepare(transaction):
            _require_access(reauthorize)
            state = transaction.load_attempt_state(owner_id, attempt_id, for_update=True)
            _require_access(reauthorize)
            transaction.expire_pending(owner_id, attempt_id)
            previous = transaction.find_exchange_by_key(owner_id, attempt_id, request.client_request_key)
            if previous is not None:
                if previous.request != request:
                    raise TutoringConflict("request key was reused with different content")
                return _ask_result(previous, _history(transaction, owner_id, state), replayed=True), None, None
            if provider is None:
                raise TutoringFailure("provider_configuration")
            try:
                provider.ensure_configured()
            except TutorProviderError:
                raise TutoringFailure("provider_configuration") from None
            ancestors = transaction.load_ancestor_exchanges(owner_id, attempt_id, request.parent_exchange_id)
            adaptation = None
            if self.adaptation_enabled:
                adaptation = select_tutoring_context(
                    transaction.load_adaptation_evidence(owner_id), attempt_id, request.selected_step_id,
                )
            context = build_context(
                state, request, ancestors, system_instruction=provider.system_instruction,
                adaptation=adaptation,
            )
            reserved = transaction.reserve_exchange(
                owner_id, attempt_id, request,
                check_id=context.context.selected_check.id if context.context.selected_check else None,
                context_manifest=context.context_manifest, model_id=provider.model_id,
                prompt_version=provider.prompt_version, policy_version=POLICY_VERSION,
            )
            return None, context, reserved

        replay, context, reserved = self._preflight(prepare)
        if replay is not None:
            _require_access(reauthorize)
            return replay

        # The reservation has committed and its connection/locks are released.
        status, failure_code = "published", None
        response = assistance = metadata = None
        try:
            metadata = provider.generate(context)
            if not isinstance(metadata, TutorGeneration):
                metadata = None
                raise TypeError("provider returned an invalid generation")
            validated = validate_candidate(metadata.candidate, context.context)
            response = validated.model_dump(mode="json")
            assistance = validated.assistance_type
        except TutorProviderError as error:
            metadata = error
            status, failure_code = _PROVIDER_FAILURES.get(error.code, ("failed", "provider_unavailable"))
        except TutoringCandidateRejected:
            status, failure_code = "rejected", "policy_rejected"
        except Exception:
            # An injected provider must not leak raw exceptions or leave a
            # recoverable fault pending forever. No server retry is attempted.
            metadata = None
            status, failure_code = "failed", "provider_unavailable"

        revoked = not _authorized(reauthorize)
        try:
            with self._transaction() as transaction:
                state = transaction.load_attempt_state(owner_id, attempt_id, for_update=True)
                revoked = revoked or not _authorized(reauthorize)
                if revoked:
                    status, failure_code = "failed", "access_revoked"
                    response = assistance = None
                finished = transaction.finish_exchange(
                    owner_id, attempt_id, reserved.id, status=status,
                    published_response=response, published_assistance=assistance,
                    failure_code=failure_code,
                    returned_model_version=metadata.returned_model_version if metadata else None,
                    usage=metadata.usage if metadata else None,
                    latency_ms=metadata.latency_ms if metadata else None,
                )
                if finished is None:
                    raise TutoringNotFound("exchange not found")
                result = _ask_result(finished, _history(transaction, owner_id, state), replayed=False)
        except (TutoringFailure, TutoringNotFound):
            if revoked:
                raise TutoringAccessDenied(_ACCESS_MESSAGE) from None
            raise
        if revoked:
            raise TutoringAccessDenied(_ACCESS_MESSAGE)
        # Publication/failure has committed. Recheck immediately before delivery.
        _require_access(reauthorize)
        if finished.status != "published":
            raise TutoringFailure(
                finished.failure_code or "provider_unavailable",
                exchange_id=finished.id, status=finished.status,
            )
        return result

    def get_exchange(
        self, owner_id: int, attempt_id: int, exchange_id: int, *,
        reauthorize: Callable[[], bool],
    ) -> TutoringExchangeView:
        _require_access(reauthorize)
        with self._transaction() as transaction:
            state = transaction.load_attempt_state(owner_id, attempt_id, for_update=True)
            _require_access(reauthorize)
            transaction.expire_pending(owner_id, attempt_id)
            exchange = transaction.get_exchange(owner_id, attempt_id, exchange_id)
            if exchange is None:
                raise TutoringNotFound("exchange not found")
            result = _view(exchange, state)
        _require_access(reauthorize)
        return result

    def list_exchanges(
        self, owner_id: int, attempt_id: int, *, reauthorize: Callable[[], bool],
    ) -> TutoringHistory:
        _require_access(reauthorize)
        def read(transaction):
            _require_access(reauthorize)
            state = transaction.load_attempt_state(owner_id, attempt_id, for_update=True)
            _require_access(reauthorize)
            transaction.expire_pending(owner_id, attempt_id)
            history = _history(transaction, owner_id, state)
            if self.adaptation_enabled:
                suggestion = select_support_suggestion(transaction.load_adaptation_evidence(owner_id), attempt_id)
                if suggestion:
                    history = replace(history, support_suggestion=(suggestion.help_level, suggestion.label))
            return history

        result = self._preflight(read)
        _require_access(reauthorize)
        return result
