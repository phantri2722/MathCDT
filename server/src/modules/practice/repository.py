"""PostgreSQL persistence for practice attempts."""

from contextlib import contextmanager
from datetime import datetime
from typing import Iterator, Sequence
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from .model import (
    Exercise,
    ExerciseAssignment,
    PathCheck,
    PracticeAttempt,
    SkillSummary,
    StepRevision,
)


class PracticeRepository:
    def __init__(self, database_url: str):
        self.database_url = database_url

    @contextmanager
    def transaction(self, *, read_only: bool = False) -> Iterator["PracticeTransaction"]:
        with psycopg.connect(
            self.database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            with connection.cursor() as cursor:
                if read_only:
                    cursor.execute("set transaction isolation level repeatable read read only")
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
                   problem_kind, assume_pos, statement, updated_at
            from practice_attempts
            where owner_id = %s and client_attempt_key = %s
            for share
            """,
            (owner_id, client_attempt_key),
        )
        return _attempt(self.cursor.fetchone())

    def create_attempt(
        self,
        owner_id: int,
        exercise_id: int,
        client_attempt_key: UUID,
        *,
        role: str = "student",
    ) -> PracticeAttempt | None:
        if role == "admin":
            visibility_sql = "true"
            params: tuple = (owner_id, client_attempt_key, exercise_id)
        elif role == "teacher":
            visibility_sql = (
                "(visibility = 'public' or author_id = %s or exists ("
                "select 1 from exercise_assignments ea "
                "where ea.exercise_id = exercises.id and ea.assigned_by = %s and ea.revoked_at is null"
                "))"
            )
            params = (owner_id, client_attempt_key, exercise_id, owner_id, owner_id)
        else:
            visibility_sql = (
                "(visibility = 'public' or exists ("
                "select 1 from exercise_assignments ea "
                "where ea.exercise_id = exercises.id and ea.student_id = %s and ea.revoked_at is null"
                "))"
            )
            params = (owner_id, client_attempt_key, exercise_id, owner_id)
        self.cursor.execute(
            f"""
            insert into practice_attempts (
                owner_id, exercise_id, original_equation, client_attempt_key,
                problem_kind, assume_pos, statement
            )
            select %s, id, equation_text, %s, problem_kind, assume_pos, statement
            from exercises
            where id = %s and reviewed_at is not null and retired_at is null
              and {visibility_sql}
            on conflict (owner_id, client_attempt_key) do nothing
            returning id, exercise_id, original_equation, state_version, completed,
                      problem_kind, assume_pos, statement, updated_at
            """,
            params,
        )
        return _attempt(self.cursor.fetchone())

    def get_attempt(
        self, owner_id: int, attempt_id: int, *, for_update: bool = False
    ) -> PracticeAttempt | None:
        lock = "for update" if for_update else "for share"
        self.cursor.execute(
            f"""
            select id, exercise_id, original_equation, state_version, completed,
                   problem_kind, assume_pos, statement, updated_at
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
    
    def list_exercises(self, owner_id: int, *, role: str = "student") -> tuple[Exercise, ...]:
        if role == "admin":
            visibility_sql = "true"
            params: tuple = (owner_id, owner_id)
        elif role == "teacher":
            visibility_sql = (
                "(e.visibility = 'public' or e.author_id = %s or exists ("
                "select 1 from exercise_assignments ea "
                "where ea.exercise_id = e.id and ea.assigned_by = %s and ea.revoked_at is null"
                "))"
            )
            params = (owner_id, owner_id, owner_id, owner_id)
        else:
            visibility_sql = (
                "(e.visibility = 'public' or exists ("
                "select 1 from exercise_assignments ea "
                "where ea.exercise_id = e.id and ea.student_id = %s and ea.revoked_at is null"
                "))"
            )
            params = (owner_id, owner_id, owner_id)
        self.cursor.execute(
            f"""
            select e.id, e.exercise_key, e.equation_text, e.author_id,
                   e.problem_kind, e.assume_pos, e.statement,
                   e.visibility, e.difficulty_rank,
                   skill_info.skill_key as primary_skill_key,
                   skill_info.name_vi as primary_skill_name,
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
            left join lateral (
                select s.skill_key, s.name_vi
                from exercise_skills es
                join skills s on s.id = es.skill_id and s.retired_at is null
                where es.exercise_id = e.id
                order by es.is_primary desc, s.skill_key
                limit 1
            ) skill_info on true
            where e.reviewed_at is not null
              and e.retired_at is null
              and {visibility_sql}
            order by e.id
            """,
            params,
        )
        return tuple(Exercise(**row) for row in self.cursor.fetchall())

    def _resolve_active_skill(self, skill_key: str) -> tuple[int, str, str] | None:
        self.cursor.execute(
            """
            select id, skill_key, name_vi
            from skills
            where skill_key = %s and retired_at is null
            """,
            (skill_key,),
        )
        row = self.cursor.fetchone()
        if row is None:
            return None
        return row["id"], row["skill_key"], row["name_vi"]

    def set_exercise_primary_skill(
        self, exercise_id: int, skill_id: int, reviewer_id: int
    ) -> None:
        self.cursor.execute(
            "delete from exercise_skills where exercise_id = %s",
            (exercise_id,),
        )
        self.cursor.execute(
            """
            insert into exercise_skills (
                exercise_id, skill_id, reviewed_by_account_id, reviewed_at, is_primary
            )
            values (%s, %s, %s, now(), true)
            """,
            (exercise_id, skill_id, reviewer_id),
        )

    def create_exercise(
        self,
        exercise_key: str,
        equation_text: str,
        author_id: int,
        *,
        problem_kind: str = "equation",
        assume_pos: bool = False,
        statement: str | None = None,
        visibility: str = "public",
        difficulty_rank: int | None = None,
        primary_skill_key: str | None = None,
    ) -> Exercise:
        skill_info: tuple[int, str, str] | None = None
        if primary_skill_key is not None:
            skill_info = self._resolve_active_skill(primary_skill_key)
            if skill_info is None:
                raise LookupError(f"unknown skill_key: {primary_skill_key}")
        self.cursor.execute(
            """
            insert into exercises (
                exercise_key, equation_text, reviewed_at, author_id,
                problem_kind, assume_pos, statement, visibility, difficulty_rank
            )
            values (%s, %s, now(), %s, %s, %s, %s, %s, %s)
            returning id, exercise_key, equation_text, author_id,
                      problem_kind, assume_pos, statement, visibility, difficulty_rank
            """,
            (
                exercise_key,
                equation_text,
                author_id,
                problem_kind,
                assume_pos,
                statement,
                visibility,
                difficulty_rank,
            ),
        )
        row = self.cursor.fetchone()
        if skill_info is not None:
            self.set_exercise_primary_skill(row["id"], skill_info[0], author_id)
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
            visibility=row["visibility"],
            difficulty_rank=row["difficulty_rank"],
            primary_skill_key=skill_info[1] if skill_info else None,
            primary_skill_name=skill_info[2] if skill_info else None,
        )

    def get_exercise_for_update(self, exercise_id: int) -> dict | None:
        self.cursor.execute(
            """
            select id, exercise_key, equation_text, author_id, reviewed_at, retired_at,
                   problem_kind, assume_pos, statement, visibility, difficulty_rank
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
        actor_id: int | None = None,
        problem_kind: str = "equation",
        assume_pos: bool = False,
        statement: str | None = None,
        visibility: str | None = None,
        difficulty_rank: int | None = None,
        difficulty_rank_provided: bool = False,
        primary_skill_key: str | None = None,
        primary_skill_provided: bool = False,
    ) -> tuple[str, int | None, str | None, str | None]:
        skill_info: tuple[int, str, str] | None = None
        if primary_skill_provided and primary_skill_key is not None:
            skill_info = self._resolve_active_skill(primary_skill_key)
            if skill_info is None:
                raise LookupError(f"unknown skill_key: {primary_skill_key}")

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
        if visibility is not None:
            self.cursor.execute(
                "update exercises set visibility = %s where id = %s",
                (visibility, exercise_id),
            )
        if difficulty_rank_provided:
            self.cursor.execute(
                "update exercises set difficulty_rank = %s where id = %s",
                (difficulty_rank, exercise_id),
            )
        if primary_skill_provided:
            if skill_info is not None:
                self.set_exercise_primary_skill(exercise_id, skill_info[0], actor_id or 0)
            else:
                self.cursor.execute(
                    "delete from exercise_skills where exercise_id = %s",
                    (exercise_id,),
                )

        self.cursor.execute(
            """
            select e.visibility, e.difficulty_rank,
                   s.skill_key as primary_skill_key,
                   s.name_vi as primary_skill_name
            from exercises e
            left join lateral (
                select sk.skill_key, sk.name_vi
                from exercise_skills es
                join skills sk on sk.id = es.skill_id and sk.retired_at is null
                where es.exercise_id = e.id
                order by es.is_primary desc, sk.skill_key
                limit 1
            ) s on true
            where e.id = %s
            """,
            (exercise_id,),
        )
        row = self.cursor.fetchone()
        return (
            row["visibility"],
            row["difficulty_rank"],
            row["primary_skill_key"],
            row["primary_skill_name"],
        )

    def retire_exercise(self, exercise_id: int) -> None:
        self.cursor.execute(
            "update exercises set retired_at = now() where id = %s",
            (exercise_id,),
        )

    def list_active_skills(self) -> tuple[SkillSummary, ...]:
        self.cursor.execute(
            """
            select id, skill_key, name_vi, description_vi
            from skills
            where retired_at is null
            order by name_vi, skill_key
            """
        )
        return tuple(SkillSummary(**row) for row in self.cursor.fetchall())

    def find_active_skill_keys(self, skill_keys: Sequence[str], *, lock: bool = False) -> set[str]:
        self.cursor.execute(
            "select skill_key from skills where skill_key = any(%s) and retired_at is null order by id"
            + (" for share" if lock else ""),
            (list(skill_keys),),
        )
        return {row["skill_key"] for row in self.cursor.fetchall()}

    def load_account_statuses(self, account_ids: Sequence[int], *, lock: bool = False) -> dict[int, dict]:
        self.cursor.execute(
            "select id, role, verified_at from accounts where id = any(%s) order by id"
            + (" for no key update" if lock else ""),
            (list(account_ids),),
        )
        return {row["id"]: row for row in self.cursor.fetchall()}

    def lock_batch_key(self, prefix: str) -> None:
        # Serialize the whole UUID, including requests whose row IDs are disjoint.
        self.cursor.execute("select pg_advisory_xact_lock(hashtextextended(%s, 0))", (prefix,))

    def find_batch_exercises(self, prefix: str) -> dict[str, dict]:
        self.cursor.execute(
            """
            select e.exercise_key, e.author_id, e.difficulty_rank, s.skill_key, first_assignment.id as assignment_id
            from exercises e
            left join exercise_skills es on es.exercise_id = e.id and es.is_primary
            left join skills s on s.id = es.skill_id
            left join lateral (
                select id from exercise_assignments
                where exercise_id = e.id and assigned_by = e.author_id
                order by id limit 1
            ) first_assignment on true
            where e.exercise_key like %s
            """,
            (f"{prefix}%",),
        )
        return {row["exercise_key"]: row for row in self.cursor.fetchall()}

    def get_account_role(self, account_id: int) -> str | None:
        self.cursor.execute(
            "select role from accounts where id = %s",
            (account_id,),
        )
        row = self.cursor.fetchone()
        return row["role"] if row else None

    def find_verified_student_ids(self, student_ids: Sequence[int]) -> set[int]:
        if not student_ids:
            return set()
        self.cursor.execute(
            """
            select id
            from accounts
            where id = any(%s) and role = 'student' and verified_at is not null
            """,
            (list(student_ids),),
        )
        return {row["id"] for row in self.cursor.fetchall()}

    def get_exercise_for_assignment(self, exercise_id: int) -> dict | None:
        self.cursor.execute(
            """
            select id, exercise_key, author_id, visibility, reviewed_at, retired_at
            from exercises
            where id = %s
            for share
            """,
            (exercise_id,),
        )
        return self.cursor.fetchone()

    def create_assignments(
        self,
        exercise_id: int,
        student_ids: Sequence[int],
        assigned_by: int,
        *,
        note: str | None,
        due_at: datetime | None,
    ) -> list[int]:
        created_ids: list[int] = []
        for student_id in student_ids:
            self.cursor.execute(
                """
                insert into exercise_assignments (
                    exercise_id, student_id, assigned_by, note, due_at
                )
                values (%s, %s, %s, %s, %s)
                returning id
                """,
                (exercise_id, student_id, assigned_by, note, due_at),
            )
            created_ids.append(self.cursor.fetchone()["id"])
        return created_ids

    def list_assignments(
        self,
        *,
        viewer_id: int,
        viewer_role: str,
        student_id: int | None = None,
        exercise_id: int | None = None,
        assignment_ids: Sequence[int] | None = None,
        include_inactive: bool = False,
    ) -> tuple[ExerciseAssignment, ...]:
        clauses = ["true"] if include_inactive else ["ea.revoked_at is null", "e.retired_at is null"]
        params: list = []
        if viewer_role == "student":
            clauses.append("ea.student_id = %s")
            params.append(viewer_id)
        elif viewer_role == "teacher":
            clauses.append("ea.assigned_by = %s")
            params.append(viewer_id)
        if student_id is not None:
            clauses.append("ea.student_id = %s")
            params.append(student_id)
        if exercise_id is not None:
            clauses.append("ea.exercise_id = %s")
            params.append(exercise_id)
        if assignment_ids is not None:
            if not assignment_ids:
                return ()
            clauses.append("ea.id = any(%s)")
            params.append(list(assignment_ids))

        where_sql = " and ".join(clauses)
        self.cursor.execute(
            f"""
            select ea.id,
                   ea.exercise_id,
                   e.exercise_key,
                   e.equation_text,
                   e.problem_kind,
                   e.assume_pos,
                   e.statement,
                   e.visibility,
                   ea.student_id,
                   stu.email as student_email,
                   ea.assigned_by,
                   assigner.email as assigned_by_email,
                   ea.note,
                   ea.due_at,
                   ea.assigned_at,
                   exists (
                       select 1 from practice_attempts a
                       where a.exercise_id = ea.exercise_id
                         and a.owner_id = ea.student_id
                         and a.hidden_at is null
                   ) as has_attempt,
                   exists (
                       select 1 from practice_attempts a
                       where a.exercise_id = ea.exercise_id
                         and a.owner_id = ea.student_id
                         and a.hidden_at is null
                         and a.completed
                   ) as completed,
                   (
                       select a.id from practice_attempts a
                       where a.exercise_id = ea.exercise_id
                         and a.owner_id = ea.student_id
                         and a.hidden_at is null
                         and not a.completed
                       order by a.updated_at desc, a.id desc
                       limit 1
                   ) as open_attempt_id,
                   (
                       select a.id from practice_attempts a
                       where a.exercise_id = ea.exercise_id
                         and a.owner_id = ea.student_id
                         and a.hidden_at is null
                         and a.completed
                       order by a.updated_at desc, a.id desc
                       limit 1
                   ) as completed_attempt_id
            from exercise_assignments ea
            join exercises e on e.id = ea.exercise_id
            join accounts stu on stu.id = ea.student_id
            left join accounts assigner on assigner.id = ea.assigned_by
            where {where_sql}
            order by ea.assigned_at desc, ea.id desc
            """,
            tuple(params),
        )
        return tuple(ExerciseAssignment(**row) for row in self.cursor.fetchall())

    def get_assignment_for_update(self, assignment_id: int) -> dict | None:
        self.cursor.execute(
            """
            select id, exercise_id, student_id, assigned_by, note, due_at, revoked_at
            from exercise_assignments
            where id = %s
            for update
            """,
            (assignment_id,),
        )
        return self.cursor.fetchone()

    def update_assignment(
        self,
        assignment_id: int,
        *,
        note: str | None,
        due_at: datetime | None,
    ) -> None:
        self.cursor.execute(
            """
            update exercise_assignments
            set note = %s, due_at = %s
            where id = %s
            """,
            (note, due_at, assignment_id),
        )

    def revoke_assignment(self, assignment_id: int) -> None:
        self.cursor.execute(
            "update exercise_assignments set revoked_at = now() where id = %s",
            (assignment_id,),
        )

    def get_hidden_attempt(
        self, owner_id: int, attempt_id: int, *, for_update: bool = False
    ) -> PracticeAttempt | None:
        lock = "for update" if for_update else "for share"
        self.cursor.execute(
            f"""
            select id, exercise_id, original_equation, state_version, completed,
                   problem_kind, assume_pos, statement, updated_at
            from practice_attempts
            where id = %s and owner_id = %s and hidden_at is not null
            {lock}
            """,
            (attempt_id, owner_id),
        )
        return _attempt(self.cursor.fetchone())

    def list_attempts(self, owner_id: int) -> tuple[PracticeAttempt, ...]:
        self.cursor.execute(
            """
            select id, exercise_id, original_equation, state_version, completed,
                   problem_kind, assume_pos, statement, updated_at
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

    def restore_attempt(self, attempt_id: int) -> None:
        self.cursor.execute(
            "update practice_attempts set hidden_at = null where id = %s",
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
        updated_at=row.get("updated_at"),
    )
