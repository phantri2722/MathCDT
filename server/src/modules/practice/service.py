"""PostgreSQL-backed practice attempt operations."""

from dataclasses import dataclass
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from server.src.modules.mathematics import check_step

from .path import PathCheck, PathEvaluation, StepRevision, evaluate_path


class PracticeNotFound(Exception):
    """The owned attempt or selectable exercise does not exist."""


class PracticeConflict(Exception):
    """The request conflicts with committed attempt state."""


class PracticeValidationError(Exception):
    """The requested practice operation is invalid."""


@dataclass(frozen=True)
class AttemptState:
    id: int
    original_equation: str
    state_version: int
    completed: bool
    steps: tuple[StepRevision, ...]
    checks: tuple[PathCheck, ...]
    current_path: PathEvaluation


class PracticeService:
    def __init__(self, database_url: str):
        self.database_url = database_url

    def create_attempt(
        self, owner_id: int, exercise_id: int, client_attempt_key: str | UUID
    ) -> AttemptState:
        key = _uuid(client_attempt_key)
        with psycopg.connect(
            self.database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select id, exercise_id, original_equation, state_version, completed
                    from practice_attempts
                    where owner_id = %s and client_attempt_key = %s
                    for share
                    """,
                    (owner_id, key),
                )
                attempt = cursor.fetchone()
                if attempt is not None:
                    if attempt["exercise_id"] != exercise_id:
                        raise PracticeConflict("attempt key was used for another exercise")
                    return self._state(cursor, attempt)

                cursor.execute(
                    """
                    insert into practice_attempts (
                        owner_id, exercise_id, original_equation, client_attempt_key
                    )
                    select %s, id, equation_text, %s
                    from exercises
                    where id = %s and reviewed_at is not null and retired_at is null
                    on conflict (owner_id, client_attempt_key) do nothing
                    returning id, exercise_id, original_equation, state_version, completed
                    """,
                    (owner_id, key, exercise_id),
                )
                attempt = cursor.fetchone()
                if attempt is None:
                    cursor.execute(
                        """
                        select id, exercise_id, original_equation, state_version, completed
                        from practice_attempts
                        where owner_id = %s and client_attempt_key = %s
                        for share
                        """,
                        (owner_id, key),
                    )
                    attempt = cursor.fetchone()
                if attempt is None:
                    raise PracticeNotFound("reviewed exercise not found")
                if attempt["exercise_id"] != exercise_id:
                    raise PracticeConflict("attempt key was used for another exercise")
                return self._state(cursor, attempt)

    def submit_step(
        self,
        owner_id: int,
        attempt_id: int,
        position: int,
        equation_text: str,
        client_submission_key: str | UUID,
        expected_state_version: int,
    ) -> AttemptState:
        if position < 1 or not equation_text.strip():
            raise PracticeValidationError("position and equation are required")
        key = _uuid(client_submission_key)

        with psycopg.connect(
            self.database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            with connection.cursor() as cursor:
                attempt = self._lock_attempt(cursor, owner_id, attempt_id)
                cursor.execute(
                    """
                    select position, equation_text
                    from practice_steps
                    where attempt_id = %s and client_submission_key = %s
                    """,
                    (attempt_id, key),
                )
                prior_submission = cursor.fetchone()
                if prior_submission is not None:
                    if (
                        prior_submission["position"] != position
                        or prior_submission["equation_text"] != equation_text
                    ):
                        raise PracticeConflict("submission key was reused with different content")
                    return self._state(cursor, attempt)

                if attempt["state_version"] != expected_state_version:
                    raise PracticeConflict("attempt state version is stale")

                steps = self._load_steps(cursor, attempt_id)
                current = _current_steps(steps)
                if position > len(current) + 1:
                    raise PracticeValidationError("new step position must follow the current path")

                revision = max(
                    (step.revision_number for step in steps if step.position == position),
                    default=0,
                ) + 1
                cursor.execute(
                    """
                    insert into practice_steps (
                        attempt_id, position, revision_number,
                        client_submission_key, equation_text
                    )
                    values (%s, %s, %s, %s, %s)
                    returning id
                    """,
                    (attempt_id, position, revision, key, equation_text),
                )
                step_id = cursor.fetchone()["id"]

                refreshed = dict(current)
                refreshed[position] = StepRevision(step_id, position, revision, equation_text)
                for next_position in range(position, len(refreshed) + 1):
                    step = refreshed[next_position]
                    if next_position == 1:
                        predecessor_id = None
                        predecessor_text = attempt["original_equation"]
                    else:
                        predecessor = refreshed[next_position - 1]
                        predecessor_id = predecessor.id
                        predecessor_text = predecessor.equation_text
                    result = check_step(predecessor_text, step.equation_text)
                    cursor.execute(
                        """
                        insert into practice_checks (
                            attempt_id, step_id, predecessor_step_id, outcome, feedback
                        ) values (%s, %s, %s, %s, %s)
                        """,
                        (attempt_id, step.id, predecessor_id, result.status, result.feedback),
                    )

                return self._finish_mutation(cursor, attempt)

    def retry_check(
        self, owner_id: int, attempt_id: int, check_id: int, expected_state_version: int
    ) -> AttemptState:
        with psycopg.connect(
            self.database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            with connection.cursor() as cursor:
                attempt = self._lock_attempt(cursor, owner_id, attempt_id)
                if attempt["state_version"] != expected_state_version:
                    raise PracticeConflict("attempt state version is stale")

                state = self._state(cursor, attempt)
                current_check = next(
                    (check for check in state.current_path.checks if check and check.id == check_id),
                    None,
                )
                if current_check is None or current_check.outcome != "check_failed":
                    raise PracticeConflict("failed check is no longer current")

                step = next(step for step in state.current_path.steps if step.id == current_check.step_id)
                if current_check.predecessor_step_id is None:
                    predecessor_text = attempt["original_equation"]
                else:
                    predecessor_text = next(
                        item.equation_text
                        for item in state.current_path.steps
                        if item.id == current_check.predecessor_step_id
                    )
                result = check_step(predecessor_text, step.equation_text)
                cursor.execute(
                    """
                    insert into practice_checks (
                        attempt_id, step_id, predecessor_step_id, outcome, feedback
                    ) values (%s, %s, %s, %s, %s)
                    """,
                    (
                        attempt_id,
                        step.id,
                        current_check.predecessor_step_id,
                        result.status,
                        result.feedback,
                    ),
                )
                return self._finish_mutation(cursor, attempt)

    def resume_attempt(self, owner_id: int, attempt_id: int) -> AttemptState:
        with psycopg.connect(
            self.database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select id, exercise_id, original_equation, state_version, completed
                    from practice_attempts
                    where id = %s and owner_id = %s
                    for share
                    """,
                    (attempt_id, owner_id),
                )
                attempt = cursor.fetchone()
                if attempt is None:
                    raise PracticeNotFound("attempt not found")
                return self._state(cursor, attempt)

    def _lock_attempt(self, cursor, owner_id: int, attempt_id: int):
        cursor.execute(
            """
            select id, exercise_id, original_equation, state_version, completed
            from practice_attempts
            where id = %s and owner_id = %s
            for update
            """,
            (attempt_id, owner_id),
        )
        attempt = cursor.fetchone()
        if attempt is None:
            raise PracticeNotFound("attempt not found")
        return attempt

    def _finish_mutation(self, cursor, attempt) -> AttemptState:
        steps = self._load_steps(cursor, attempt["id"])
        checks = self._load_checks(cursor, attempt["id"])
        path = evaluate_path(steps, checks)
        cursor.execute(
            """
            update practice_attempts
            set completed = %s, state_version = state_version + 1, updated_at = now()
            where id = %s
            returning state_version, completed
            """,
            (path.completed, attempt["id"]),
        )
        updated = cursor.fetchone()
        return AttemptState(
            attempt["id"],
            attempt["original_equation"],
            updated["state_version"],
            updated["completed"],
            steps,
            checks,
            path,
        )

    def _state(self, cursor, attempt) -> AttemptState:
        steps = self._load_steps(cursor, attempt["id"])
        checks = self._load_checks(cursor, attempt["id"])
        return AttemptState(
            attempt["id"],
            attempt["original_equation"],
            attempt["state_version"],
            attempt["completed"],
            steps,
            checks,
            evaluate_path(steps, checks),
        )

    @staticmethod
    def _load_steps(cursor, attempt_id: int) -> tuple[StepRevision, ...]:
        cursor.execute(
            """
            select id, position, revision_number, equation_text
            from practice_steps
            where attempt_id = %s
            order by position, revision_number, id
            """,
            (attempt_id,),
        )
        return tuple(
            StepRevision(row["id"], row["position"], row["revision_number"], row["equation_text"])
            for row in cursor.fetchall()
        )

    @staticmethod
    def _load_checks(cursor, attempt_id: int) -> tuple[PathCheck, ...]:
        cursor.execute(
            """
            select id, step_id, predecessor_step_id, outcome, feedback
            from practice_checks
            where attempt_id = %s
            order by id
            """,
            (attempt_id,),
        )
        return tuple(
            PathCheck(
                row["id"],
                row["step_id"],
                row["predecessor_step_id"],
                row["outcome"],
                row["feedback"],
            )
            for row in cursor.fetchall()
        )


def _current_steps(steps: tuple[StepRevision, ...]) -> dict[int, StepRevision]:
    current: dict[int, StepRevision] = {}
    for step in steps:
        if step.position not in current or step.revision_number > current[step.position].revision_number:
            current[step.position] = step
    return current


def _uuid(value: str | UUID) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(value)
    except (TypeError, ValueError, AttributeError) as error:
        raise PracticeValidationError("client key must be a UUID") from error
