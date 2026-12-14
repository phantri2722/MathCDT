"""PostgreSQL persistence for practice attempts."""

from contextlib import contextmanager
from typing import Iterator
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from .model import Exercise, PathCheck, PracticeAttempt, StepRevision


class PracticeRepository:
    def __init__(self, database_url: str):
        self.database_url = database_url

    @contextmanager
    def transaction(self) -> Iterator["PracticeTransaction"]:
        with psycopg.connect(
            self.database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            with connection.cursor() as cursor:
                yield PracticeTransaction(cursor)


class PracticeTransaction:
    """Database operations sharing one atomic PostgreSQL transaction."""

    def __init__(self, cursor):
        self.cursor = cursor
        self._error_patterns = {}

    def find_attempt_by_key(
        self, owner_id: int, client_attempt_key: UUID
    ) -> PracticeAttempt | None:
        self.cursor.execute(
            """
            select id, exercise_id, original_equation, state_version, completed,
                   problem_kind, assume_pos, statement
            from practice_attempts
            where owner_id = %s and client_attempt_key = %s
            for share
            """,
            (owner_id, client_attempt_key),
        )
        return _attempt(self.cursor.fetchone())

    def create_attempt(
        self, owner_id: int, exercise_id: int, client_attempt_key: UUID
    ) -> PracticeAttempt | None:
        self.cursor.execute(
            """
            insert into practice_attempts (
                owner_id, exercise_id, original_equation, client_attempt_key,
                problem_kind, assume_pos, statement
            )
            select %s, id, equation_text, %s, problem_kind, assume_pos, statement
            from exercises
            where id = %s and reviewed_at is not null and retired_at is null
            on conflict (owner_id, client_attempt_key) do nothing
            returning id, exercise_id, original_equation, state_version, completed,
                      problem_kind, assume_pos, statement
            """,
            (owner_id, client_attempt_key, exercise_id),
        )
        return _attempt(self.cursor.fetchone())

    def get_attempt(
        self, owner_id: int, attempt_id: int, *, for_update: bool = False
    ) -> PracticeAttempt | None:
        lock = "for update" if for_update else "for share"
        self.cursor.execute(
            f"""
            select id, exercise_id, original_equation, state_version, completed,
                   problem_kind, assume_pos, statement
            from practice_attempts
            where id = %s and owner_id = %s and hidden_at is null
            {lock}
            """,
            (attempt_id, owner_id),
        )
        return _attempt(self.cursor.fetchone())

    def find_submission(
        self, attempt_id: int, client_submission_key: UUID
    ) -> tuple[int, str, bool] | None:
        self.cursor.execute(
            """
            select position, equation_text, removed
            from practice_steps
            where attempt_id = %s and client_submission_key = %s
            """,
            (attempt_id, client_submission_key),
        )
        row = self.cursor.fetchone()
        return (
            None
            if row is None
            else (row["position"], row["equation_text"], row["removed"])
        )

    def add_step(
        self,
        attempt_id: int,
        position: int,
        revision_number: int,
        client_submission_key: UUID,
        equation_text: str,
        *,
        removed: bool = False,
    ) -> int:
        self.cursor.execute(
            """
            insert into practice_steps (
                attempt_id, position, revision_number,
                client_submission_key, equation_text, removed
            )
            values (%s, %s, %s, %s, %s, %s)
            returning id
            """,
            (
                attempt_id,
                position,
                revision_number,
                client_submission_key,
                equation_text,
                removed,
            ),
        )
        return self.cursor.fetchone()["id"]

    def add_check(
        self,
        attempt_id: int,
        step_id: int,
        predecessor_step_id: int | None,
        outcome: str,
        feedback: str,
        *,
        is_terminal: bool = False,
        recorded_state_version: int | None = None,
    ) -> int:
        self.cursor.execute(
            """
            insert into practice_checks (
                attempt_id, step_id, predecessor_step_id, outcome, feedback,
                is_terminal, checked_at, recorded_state_version
            ) values (%s, %s, %s, %s, %s, %s, clock_timestamp(), %s)
            returning id
            """,
            (attempt_id, step_id, predecessor_step_id, outcome, feedback, is_terminal,
             recorded_state_version),
        )
        return self.cursor.fetchone()["id"]

    def active_error_patterns(self, exercise_id: int) -> dict[tuple[str, str, int], int]:
        if exercise_id in self._error_patterns:
            return self._error_patterns[exercise_id]
        self.cursor.execute(
            """
            select s.skill_key, p.pattern_key, p.revision_number, p.id
            from exercise_skills tag
            join skills s on s.id = tag.skill_id
            join error_patterns p on p.skill_id = s.id
            where tag.exercise_id = %s and s.retired_at is null and p.retired_at is null
              and not exists (
                  select 1 from error_patterns newer
                  where newer.pattern_key = p.pattern_key
                    and newer.revision_number > p.revision_number
                    and newer.retired_at is null
              )
            """,
            (exercise_id,),
        )
        patterns = {
            (row["skill_key"], row["pattern_key"], row["revision_number"]): row["id"]
            for row in self.cursor.fetchall()
        }
        self._error_patterns[exercise_id] = patterns
        return patterns

    def add_error_observation(self, check_id: int, pattern_id: int) -> None:
        self.cursor.execute(
            "insert into error_observations (check_id, error_pattern_id) values (%s, %s) "
            "on conflict (check_id) do nothing",
            (check_id, pattern_id),
        )

    def update_attempt(self, attempt_id: int, completed: bool) -> tuple[int, bool]:
        self.cursor.execute(
            """
            update practice_attempts
            set completed = %s, state_version = state_version + 1, updated_at = clock_timestamp()
            where id = %s
            returning state_version, completed
            """,
            (completed, attempt_id),
        )
        row = self.cursor.fetchone()
        return row["state_version"], row["completed"]

    def load_steps(self, attempt_id: int) -> tuple[StepRevision, ...]:
        self.cursor.execute(
            """
            select id, position, revision_number, equation_text, removed
            from practice_steps
            where attempt_id = %s
            order by position, revision_number, id
            """,
            (attempt_id,),
        )
        return tuple(
            StepRevision(
                row["id"],
                row["position"],
                row["revision_number"],
                row["equation_text"],
                removed=row["removed"],
            )
            for row in self.cursor.fetchall()
        )

    def load_checks(self, attempt_id: int) -> tuple[PathCheck, ...]:
        self.cursor.execute(
            """
            select id, step_id, predecessor_step_id, outcome, feedback, is_terminal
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
                is_terminal=row["is_terminal"],
            )
            for row in self.cursor.fetchall()
        )
    
    def list_exercises(self, owner_id: int) -> tuple[Exercise, ...]:
        self.cursor.execute(
            """
            select e.id, e.exercise_key, e.equation_text, e.author_id,
                   e.problem_kind, e.assume_pos, e.statement,
                exists (
                    select 1
                    from practice_attempts a
                    where a.exercise_id = e.id and a.owner_id = %s and a.hidden_at is null
                ) as has_attempt,
                exists (
                    select 1
                    from practice_attempts a
                    where a.exercise_id = e.id
                      and a.owner_id = %s
                      and a.hidden_at is null
                      and a.completed
                ) as completed
            from exercises e
            where e.reviewed_at is not null
              and e.retired_at is null
            order by e.id
            """,
            (owner_id, owner_id),
        )
        return tuple(Exercise(**row) for row in self.cursor.fetchall())

    def create_exercise(
        self,
        exercise_key: str,
        equation_text: str,
        author_id: int,
        *,
        problem_kind: str = "equation",
        assume_pos: bool = False,
        statement: str | None = None,
    ) -> Exercise:
        self.cursor.execute(
            """
            insert into exercises (
                exercise_key, equation_text, reviewed_at, author_id,
                problem_kind, assume_pos, statement
            )
            values (%s, %s, now(), %s, %s, %s, %s)
            returning id, exercise_key, equation_text, author_id,
                      problem_kind, assume_pos, statement
            """,
            (exercise_key, equation_text, author_id, problem_kind, assume_pos, statement),
        )
        row = self.cursor.fetchone()
        return Exercise(
            id=row["id"],
            exercise_key=row["exercise_key"],
            equation_text=row["equation_text"],
            has_attempt=False,
            completed=False,
            author_id=row["author_id"],
            problem_kind=row["problem_kind"],
            assume_pos=row["assume_pos"],
            statement=row["statement"],
        )

    def get_exercise_for_update(self, exercise_id: int) -> dict | None:
        self.cursor.execute(
            """
            select id, exercise_key, equation_text, author_id, reviewed_at, retired_at,
                   problem_kind, assume_pos, statement
            from exercises
            where id = %s
            for update
            """,
            (exercise_id,),
        )
        return self.cursor.fetchone()

    def has_any_attempts(self, exercise_id: int) -> bool:
        self.cursor.execute(
            "select exists(select 1 from practice_attempts where exercise_id = %s)",
            (exercise_id,),
        )
        row = self.cursor.fetchone()
        return bool(row["exists"]) if row else False

    def update_exercise_equation(
        self,
        exercise_id: int,
        equation_text: str,
        *,
        problem_kind: str = "equation",
        assume_pos: bool = False,
        statement: str | None = None,
    ) -> None:
        self.cursor.execute(
            """
            with changed as (
                update exercises set equation_text = %s, problem_kind = %s,
                    assume_pos = %s, statement = %s, difficulty_rank = null
                where id = %s and (equation_text, problem_kind, assume_pos, statement)
                    is distinct from (%s, %s, %s, %s)
                returning id
            )
            delete from exercise_skills tags using changed
            where tags.exercise_id = changed.id
            """,
            (equation_text, problem_kind, assume_pos, statement, exercise_id,
             equation_text, problem_kind, assume_pos, statement),
        )

    def retire_exercise(self, exercise_id: int) -> None:
        self.cursor.execute(
            "update exercises set retired_at = now() where id = %s",
            (exercise_id,),
        )

    def list_attempts(self, owner_id: int) -> tuple[PracticeAttempt, ...]:
        self.cursor.execute(
            """
            select id, exercise_id, original_equation, state_version, completed,
                   problem_kind, assume_pos, statement
            from practice_attempts
            where owner_id = %s and hidden_at is null
            order by updated_at desc, id desc
            """,
            (owner_id,),
        )
        return tuple(_attempt(row) for row in self.cursor.fetchall())

    def has_pending_tutoring(self, attempt_id: int) -> bool:
        self.cursor.execute(
            "select exists(select 1 from tutoring_exchanges where attempt_id = %s and status = %s)",
            (attempt_id, "pending"),
        )
        row = self.cursor.fetchone()
        return bool(row["exists"]) if row else False

    def hide_attempt(self, attempt_id: int) -> None:
        self.cursor.execute(
            "update practice_attempts set hidden_at = now() where id = %s",
            (attempt_id,),
        )


def _attempt(row) -> PracticeAttempt | None:
    if row is None:
        return None
    return PracticeAttempt(
        row["id"],
        row["exercise_id"],
        row["original_equation"],
        row["state_version"],
        row["completed"],
        problem_kind=row["problem_kind"],
        assume_pos=row["assume_pos"],
        statement=row["statement"],
    )
