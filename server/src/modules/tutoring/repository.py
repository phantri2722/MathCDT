"""Owned tutoring persistence; provider calls belong outside these transactions."""

from contextlib import contextmanager
from typing import Iterator, Literal

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from server.src.modules.adaptation.repository import load_evidence
from server.src.modules.practice.model import AttemptState, PracticeAttempt
from server.src.modules.practice.path import evaluate_path
from server.src.modules.practice.repository import PracticeTransaction

from .model import (
    AssistanceType,
    JsonObject,
    MAX_BIGINT,
    TutoringConflict,
    TutoringExchange,
    TutoringNotFound,
    TutoringRequest,
)


class TutoringRepository:
    def __init__(self, database_url: str):
        self.database_url = database_url

    @contextmanager
    def transaction(self, *, repeatable_read: bool = False) -> Iterator["TutoringTransaction"]:
        with psycopg.connect(
            self.database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            with connection.cursor() as cursor:
                if repeatable_read:
                    cursor.execute("set transaction isolation level repeatable read")
                yield TutoringTransaction(cursor)


class TutoringTransaction:
    """Short atomic operations; always lock the owned attempt before exchanges.

    Reserve/finalize in separate transactions around generation. A workflow
    that reads state before mutating it should use for_update=True immediately,
    rather than upgrading two concurrent shared locks later.
    """

    def __init__(self, cursor):
        self.cursor = cursor
        self.practice = PracticeTransaction(cursor)

    def load_adaptation_evidence(self, owner_id: int):
        return load_evidence(self.cursor, owner_id)

    def _owned_attempt(
        self, owner_id: int, attempt_id: int, *, for_update: bool = False
    ) -> PracticeAttempt:
        attempt = self.practice.get_attempt(owner_id, attempt_id, for_update=for_update)
        if attempt is None:
            raise TutoringNotFound("attempt not found")
        return attempt

    def _state(self, attempt: PracticeAttempt) -> AttemptState:
        steps = self.practice.load_steps(attempt.id)
        checks = self.practice.load_checks(attempt.id)
        return AttemptState(
            attempt.id, attempt.original_equation, attempt.state_version,
            attempt.completed, steps, checks, evaluate_path(steps, checks),
        )

    def load_attempt_state(
        self, owner_id: int, attempt_id: int, *, for_update: bool = False
    ) -> AttemptState:
        return self._state(self._owned_attempt(owner_id, attempt_id, for_update=for_update))

    def _get_exchange(self, attempt_id: int, exchange_id: int) -> TutoringExchange | None:
        self.cursor.execute(
            "select * from tutoring_exchanges where attempt_id = %s and id = %s",
            (attempt_id, exchange_id),
        )
        return _exchange(self.cursor.fetchone())

    def get_exchange(
        self, owner_id: int, attempt_id: int, exchange_id: int
    ) -> TutoringExchange | None:
        self._owned_attempt(owner_id, attempt_id)
        return self._get_exchange(attempt_id, exchange_id)

    def list_exchanges(self, owner_id: int, attempt_id: int) -> tuple[TutoringExchange, ...]:
        self._owned_attempt(owner_id, attempt_id)
        self.cursor.execute(
            "select * from tutoring_exchanges where attempt_id = %s order by id",
            (attempt_id,),
        )
        return tuple(TutoringExchange(**row) for row in self.cursor.fetchall())

    def find_exchange_by_key(self, owner_id: int, attempt_id: int, request_key) -> TutoringExchange | None:
        """Owner-scoped lookup backed by the existing attempt/key unique index."""
        self._owned_attempt(owner_id, attempt_id)
        self.cursor.execute(
            "select * from tutoring_exchanges where attempt_id = %s and client_request_key = %s",
            (attempt_id, request_key),
        )
        return _exchange(self.cursor.fetchone())

    def load_ancestor_exchanges(
        self, owner_id: int, attempt_id: int, parent_exchange_id: int | None
    ) -> tuple[TutoringExchange, ...]:
        """Load only the selected ancestry; context assembly applies its budget later."""
        self._owned_attempt(owner_id, attempt_id)
        if parent_exchange_id is None:
            return ()
        self.cursor.execute(
            """
            with recursive ancestors as (
                select * from tutoring_exchanges where attempt_id = %s and id = %s
                union all
                select parent.* from tutoring_exchanges parent
                join ancestors child on parent.attempt_id = child.attempt_id
                    and parent.id = child.parent_exchange_id
            )
            select * from ancestors order by id
            """,
            (attempt_id, parent_exchange_id),
        )
        rows = tuple(TutoringExchange(**row) for row in self.cursor.fetchall())
        if not rows:
            raise TutoringNotFound("parent exchange not found")
        if any(row.status != "published" for row in rows):
            raise TutoringConflict("discussion parent must be published")
        return rows

    def _expire_pending(self, attempt_id: int) -> tuple[TutoringExchange, ...]:
        self.cursor.execute(
            """
            update tutoring_exchanges
            set status = 'failed', failure_code = 'request_expired',
                finished_at = clock_timestamp()
            where attempt_id = %s and status = 'pending'
                and expires_at <= clock_timestamp()
            returning *
            """,
            (attempt_id,),
        )
        return tuple(TutoringExchange(**row) for row in self.cursor.fetchall())

    def expire_pending(self, owner_id: int, attempt_id: int) -> tuple[TutoringExchange, ...]:
        self._owned_attempt(owner_id, attempt_id, for_update=True)
        return self._expire_pending(attempt_id)

    def reserve_exchange(
        self,
        owner_id: int,
        attempt_id: int,
        request: TutoringRequest,
        *,
        check_id: int | None,
        context_manifest: JsonObject,
        model_id: str,
        prompt_version: str,
        policy_version: str,
    ) -> TutoringExchange:
        attempt = self._owned_attempt(owner_id, attempt_id, for_update=True)
        self._expire_pending(attempt_id)
        self.cursor.execute(
            "select * from tutoring_exchanges where attempt_id = %s and client_request_key = %s",
            (attempt_id, request.client_request_key),
        )
        previous = _exchange(self.cursor.fetchone())
        if previous is not None:
            if previous.request != request:
                raise TutoringConflict("request key was reused with different content")
            return previous
        if request.expected_state_version != attempt.state_version:
            raise TutoringConflict("attempt state version is stale")
        if check_id is not None and (type(check_id) is not int or not 1 <= check_id <= MAX_BIGINT):
            raise ValueError("check_id must be a positive BIGINT or null")
        state = self._state(attempt)
        if request.selected_step_id is not None and not any(
            step.id == request.selected_step_id for step in state.steps
        ):
            raise TutoringNotFound("selected revision not found")
        if not _binding_is_current(state, request.selected_step_id, check_id):
            raise TutoringConflict("selected revision or check is no longer current")
        if request.parent_exchange_id is not None:
            parent = self._get_exchange(attempt_id, request.parent_exchange_id)
            if parent is None:
                raise TutoringNotFound("parent exchange not found")
            if parent.status != "published":
                raise TutoringConflict("discussion parent must be published")
        self.cursor.execute(
            "select id from tutoring_exchanges where attempt_id = %s and status = 'pending'",
            (attempt_id,),
        )
        if self.cursor.fetchone() is not None:
            raise TutoringConflict("another tutoring request is pending")
        self.cursor.execute(
            """
            with stamp as (select clock_timestamp() as at)
            insert into tutoring_exchanges (
                attempt_id, client_request_key, selected_step_id, check_id,
                parent_exchange_id, attempt_state_version, context_manifest,
                question, student_reasoning, help_level, presentation,
                model_id, prompt_version, policy_version, created_at, expires_at
            )
            select %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                stamp.at, stamp.at + interval '120 seconds'
            from stamp
            returning *
            """,
            (
                attempt_id, request.client_request_key, request.selected_step_id, check_id,
                request.parent_exchange_id, request.expected_state_version, Jsonb(context_manifest),
                request.question, request.reasoning, request.help_level, request.presentation,
                model_id, prompt_version, policy_version,
            ),
        )
        return TutoringExchange(**self.cursor.fetchone())

    def finish_exchange(
        self,
        owner_id: int,
        attempt_id: int,
        exchange_id: int,
        *,
        status: Literal["published", "failed", "rejected", "stale"],
        published_response: JsonObject | None = None,
        published_assistance: AssistanceType | None = None,
        failure_code: str | None = None,
        returned_model_version: str | None = None,
        usage: JsonObject | None = None,
        latency_ms: int | None = None,
    ) -> TutoringExchange | None:
        """Finish a validated candidate, never replace a terminal or expired row.

        Authentication and candidate-policy validation belong to the future service.
        This operation independently checks owner, version, current binding and deadline.
        """
        attempt = self._owned_attempt(owner_id, attempt_id, for_update=True)
        self._expire_pending(attempt_id)
        exchange = self._get_exchange(attempt_id, exchange_id)
        if exchange is None or exchange.status != "pending":
            return exchange
        if status not in ("published", "failed", "rejected", "stale"):
            raise ValueError("finalization requires a terminal status")
        access_revoked = status == "failed" and failure_code == "access_revoked"
        if not access_revoked and (
            attempt.state_version != exchange.attempt_state_version
            or not _binding_is_current(self._state(attempt), exchange.selected_step_id, exchange.check_id)
        ):
            status, failure_code = "stale", "stale_context"
            published_response = published_assistance = None
        self.cursor.execute(
            """
            with stamp as (select clock_timestamp() as at)
            update tutoring_exchanges exchange
            set status = %s, published_response = %s, published_assistance = %s,
                failure_code = %s, returned_model_version = %s, usage = %s,
                latency_ms = %s, finished_at = stamp.at,
                published_at = case when %s = 'published' then stamp.at else null end
            from stamp
            where exchange.attempt_id = %s and exchange.id = %s
                and exchange.status = 'pending' and exchange.expires_at > stamp.at
            returning exchange.*
            """,
            (
                status, Jsonb(published_response) if published_response is not None else None,
                published_assistance, failure_code, returned_model_version,
                Jsonb(usage) if usage is not None else None, latency_ms,
                status, attempt_id, exchange_id,
            ),
        )
        finished = _exchange(self.cursor.fetchone())
        if finished is not None:
            return finished
        # The deadline can pass while validating the row in this transaction.
        self._expire_pending(attempt_id)
        return self._get_exchange(attempt_id, exchange_id)


def _exchange(row) -> TutoringExchange | None:
    return TutoringExchange(**row) if row is not None else None


def _binding_is_current(state: AttemptState, step_id: int | None, check_id: int | None) -> bool:
    if step_id is None:
        return check_id is None
    return any(
        step.id == step_id and check is not None and check.id == check_id
        for step, check in zip(state.current_path.steps, state.current_path.checks)
    )
