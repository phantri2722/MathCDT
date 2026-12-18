"""Practice workflows and business rules."""

from datetime import datetime
import logging
import os
from typing import Sequence
from uuid import UUID, uuid4

import psycopg.errors

from server.src.modules.accounts import VerifiedAccount
from server.src.modules.adaptation.patterns import CheckedTransition, diagnose_transition
from server.src.modules.mathematics import (
    CheckStatus,
    ProblemKind,
    StackConfigurationError,
    StackTechnicalError,
    check_stack_step,
    is_trivially_already_solved,
    solve_stack_equation,
    stack_feedback,
    validate_stack_equation,
)

from .authoring_ai import ExerciseAuthoringProvider, GeminiExerciseAuthoringProvider, GeneratedExerciseCandidate
from .authoring_openai_compat import OpenAICompatAuthoringProvider
from .model import (
    AttemptState,
    Exercise,
    ExerciseAssignment,
    ExerciseVisibility,
    PracticeAttempt,
    SkillSummary,
    StepRevision,
)
from .path import evaluate_path
from .repository import PracticeRepository, PracticeTransaction

_LOGGER = logging.getLogger(__name__)


class PracticeNotFound(Exception):
    """The owned attempt or selectable exercise does not exist."""


class PracticeConflict(Exception):
    """The request conflicts with committed attempt state."""


class PracticeForbidden(Exception):
    """The authenticated account does not have permission for this practice operation."""


class PracticeValidationError(Exception):
    """The requested practice operation is invalid."""


def _validate_equation(
    equation_text: str,
    *,
    kind: ProblemKind = "equation",
    assume_pos: bool = False,
) -> None:
    try:
        validate_stack_equation(equation_text, kind=kind, assume_pos=assume_pos)
    except StackConfigurationError as error:
        raise PracticeValidationError(str(error)) from error


def _normalize_statement(statement: str | None) -> str | None:
    if statement is None:
        return None
    stripped = statement.strip()
    return stripped or None


def _validate_publishable(
    equation_text: str,
    *,
    kind: ProblemKind = "equation",
    assume_pos: bool = False,
    require_stack: bool = False,
    allow_no_solution: bool = False,
) -> None:
    _validate_equation(equation_text, kind=kind, assume_pos=assume_pos)
    if is_trivially_already_solved(equation_text, kind=kind):
        raise PracticeValidationError(
            "Bài tập đã ở dạng đáp án/nghiệm cuối cùng. Hãy nhập đề bài chưa giải."
        )
    if require_stack or os.environ.get("STACK_API_URL"):
        try:
            res = solve_stack_equation(equation_text, kind=kind, assume_pos=assume_pos)
        except StackTechnicalError as error:
            if require_stack:
                raise
            _LOGGER.warning("STACK preview check skipped during publish: %s", error)
            return
        if res.reason == "already_solved":
            raise PracticeValidationError(
                "Bài tập đã ở dạng đáp án/nghiệm cuối cùng. Hãy nhập đề bài chưa giải."
            )
        if require_stack and res.status != "ok" and not (allow_no_solution and res.status == "no_real_solution"):
            raise PracticeValidationError(res.message or "STACK chưa xác nhận được đề bài.")


def _validate_visibility(visibility: str) -> ExerciseVisibility:
    if visibility not in ("public", "assigned"):
        raise PracticeValidationError("visibility must be 'public' or 'assigned'")
    return visibility  # type: ignore[return-value]


def _validate_difficulty_rank(difficulty_rank: int | None) -> int | None:
    if difficulty_rank is not None and not (1 <= difficulty_rank <= 10):
        raise PracticeValidationError("difficulty_rank must be between 1 and 10")
    return difficulty_rank


def _resolve_exercise_key(exercise_key: str | None, problem_kind: ProblemKind) -> str:
    if exercise_key is None:
        return f"custom-{problem_kind.replace('_', '-')}-{uuid4().hex[:8]}"
    stripped = exercise_key.strip()
    if not stripped:
        raise PracticeValidationError("exercise_key cannot be blank")
    return stripped


def _run_check(
    original_equation: str,
    prior_steps: list[str],
    current_text: str,
    *,
    kind: ProblemKind = "equation",
    assume_pos: bool = False,
) -> tuple[CheckStatus, str, bool]:
    # ponytail: holds the attempt FOR UPDATE row lock across the STACK HTTP call (up to 8s);
    # split the transaction if DB pool contention appears under high concurrency.
    try:
        if kind != "equation" or assume_pos:
            res = check_stack_step(
                original_equation,
                prior_steps,
                current_text,
                kind=kind,
                assume_pos=assume_pos,
            )
        else:
            res = check_stack_step(original_equation, prior_steps, current_text)
    except StackTechnicalError:
        return "check_failed", stack_feedback("check_failed"), False
    return res.status, res.feedback or stack_feedback(res.status), res.status == "valid" and res.terminal


def _check_and_save(
    transaction: PracticeTransaction, attempt: PracticeAttempt, step: StepRevision,
    predecessor_id: int | None, prior_steps: list[str],
) -> None:
    outcome, feedback, terminal = _run_check(
        attempt.original_equation,
        prior_steps,
        step.equation_text,
        kind=attempt.problem_kind,
        assume_pos=attempt.assume_pos,
    )
    check_id = transaction.add_check(
        attempt.id, step.id, predecessor_id, outcome, feedback, is_terminal=terminal,
        recorded_state_version=attempt.state_version + 1,
    )
    if outcome == "invalid":
        patterns = transaction.active_error_patterns(attempt.exercise_id)
        match = diagnose_transition(CheckedTransition(
            attempt.problem_kind, attempt.assume_pos, attempt.original_equation, tuple(prior_steps),
            step.equation_text, outcome,
        ), patterns)
        if match:
            transaction.add_error_observation(check_id, patterns[match])


def _sanitize_ai_metadata(
    problem_kind: ProblemKind,
    assume_pos: bool,
    primary_skill_key: str | None,
    difficulty_rank: int | None,
    valid_skill_keys: set[str],
) -> tuple[bool, str | None, int | None]:
    clean_assume_pos = bool(assume_pos) if problem_kind == "equation" else False
    clean_skill = (
        primary_skill_key.strip()
        if isinstance(primary_skill_key, str) and primary_skill_key.strip() in valid_skill_keys
        else None
    )
    if isinstance(difficulty_rank, int) and not isinstance(difficulty_rank, bool):
        clean_difficulty = max(1, min(5, difficulty_rank))
    else:
        clean_difficulty = None
    return clean_assume_pos, clean_skill, clean_difficulty


def _default_authoring_provider() -> ExerciseAuthoringProvider:
    if os.environ.get("AUTHORING_PROVIDER", "").strip() == "openai_compat":
        return OpenAICompatAuthoringProvider()
    return GeminiExerciseAuthoringProvider()


class PracticeService:
    def __init__(
        self,
        repository: PracticeRepository,
        authoring_provider: ExerciseAuthoringProvider | None = None,
    ):
        self.repository = repository
        self.authoring_provider = authoring_provider or _default_authoring_provider()

    def create_attempt(
        self,
        owner_id: int,
        exercise_id: int,
        client_attempt_key: str | UUID,
        *,
        role: str = "student",
    ) -> AttemptState:
        key = _uuid(client_attempt_key)
        with self.repository.transaction() as transaction:
            attempt = transaction.find_attempt_by_key(owner_id, key)
            if attempt is None:
                attempt = transaction.create_attempt(owner_id, exercise_id, key, role=role)
            if attempt is None:
                attempt = transaction.find_attempt_by_key(owner_id, key)
            if attempt is None:
                raise PracticeNotFound("reviewed exercise not found")
            if attempt.exercise_id != exercise_id:
                raise PracticeConflict("attempt key was used for another exercise")
            return _state(transaction, attempt)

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

        with self.repository.transaction() as transaction:
            attempt = _owned_attempt(transaction, owner_id, attempt_id, for_update=True)
            prior_submission = transaction.find_submission(attempt_id, key)
            if prior_submission is not None:
                if prior_submission[2] or prior_submission[:2] != (position, equation_text):
                    raise PracticeConflict("submission key was reused with different content")
                return _state(transaction, attempt)

            if attempt.state_version != expected_state_version:
                raise PracticeConflict("attempt state version is stale")

            steps = transaction.load_steps(attempt_id)
            current = _current_steps(steps)
            if position > len(current) + 1:
                raise PracticeValidationError("new step position must follow the current path")

            revision_number = max(
                (step.revision_number for step in steps if step.position == position),
                default=0,
            ) + 1
            step_id = transaction.add_step(
                attempt_id, position, revision_number, key, equation_text
            )

            refreshed = dict(current)
            refreshed[position] = StepRevision(
                step_id, position, revision_number, equation_text
            )
            for next_position in range(position, len(refreshed) + 1):
                step = refreshed[next_position]
                predecessor_id = None if next_position == 1 else refreshed[next_position - 1].id
                prior_steps = [refreshed[p].equation_text for p in range(1, next_position)]
                _check_and_save(transaction, attempt, step, predecessor_id, prior_steps)

            return _finish_mutation(transaction, attempt)

    def retry_check(
        self, owner_id: int, attempt_id: int, step_id: int, expected_state_version: int
    ) -> AttemptState:
        with self.repository.transaction() as transaction:
            attempt = _owned_attempt(transaction, owner_id, attempt_id, for_update=True)
            if attempt.state_version != expected_state_version:
                raise PracticeConflict("attempt state version is stale")

            state = _state(transaction, attempt)
            current_check = next(
                (
                    check
                    for check in state.current_path.checks
                    if check and check.step_id == step_id
                ),
                None,
            )
            if current_check is None or current_check.outcome != "check_failed":
                raise PracticeConflict("failed check is no longer current")

            step_index = next(
                index
                for index, item in enumerate(state.current_path.steps)
                if item.id == current_check.step_id
            )
            step = state.current_path.steps[step_index]
            prior_steps = [
                item.equation_text for item in state.current_path.steps[:step_index]
            ]
            _check_and_save(transaction, attempt, step, current_check.predecessor_step_id, prior_steps)
            return _finish_mutation(transaction, attempt)

    def resume_attempt(self, owner_id: int, attempt_id: int) -> AttemptState:
        with self.repository.transaction() as transaction:
            attempt = _owned_attempt(transaction, owner_id, attempt_id)
            return _state(transaction, attempt)

    def remove_last_step(
        self,
        owner_id: int,
        attempt_id: int,
        client_submission_key: str | UUID,
        expected_state_version: int,
    ) -> AttemptState:
        key = _uuid(client_submission_key)
        with self.repository.transaction() as transaction:
            attempt = _owned_attempt(transaction, owner_id, attempt_id, for_update=True)
            prior = transaction.find_submission(attempt_id, key)
            if prior is not None:
                if prior[2]:
                    return _state(transaction, attempt)
                raise PracticeConflict("submission key was reused with different content")

            if attempt.state_version != expected_state_version:
                raise PracticeConflict("attempt state version is stale")

            steps = transaction.load_steps(attempt_id)
            current = _current_steps(steps)
            if not current:
                raise PracticeConflict("there is no step to remove")

            last = current[max(current)]
            revision_number = (
                max(
                    (step.revision_number for step in steps if step.position == last.position),
                    default=0,
                )
                + 1
            )
            transaction.add_step(
                attempt_id,
                last.position,
                revision_number,
                key,
                last.equation_text,
                removed=True,
            )
            return _finish_mutation(transaction, attempt)

    def hide_attempt(self, owner_id: int, attempt_id: int) -> None:
        with self.repository.transaction() as transaction:
            _owned_attempt(transaction, owner_id, attempt_id, for_update=True)
            if transaction.has_pending_tutoring(attempt_id):
                raise PracticeConflict("a tutoring request is still pending")
            transaction.hide_attempt(attempt_id)

    def restore_attempt(self, owner_id: int, attempt_id: int) -> PracticeAttempt:
        with self.repository.transaction() as transaction:
            attempt = transaction.get_hidden_attempt(owner_id, attempt_id, for_update=True)
            if attempt is None:
                raise PracticeNotFound("hidden attempt not found")
            transaction.restore_attempt(attempt_id)
            return attempt

    def list_exercises(self, owner_id: int, *, role: str = "student") -> tuple[Exercise, ...]:
        with self.repository.transaction() as transaction:
            return transaction.list_exercises(owner_id, role=role)

    def list_attempts(self, owner_id: int) -> tuple[PracticeAttempt, ...]:
        with self.repository.transaction() as transaction:
            return transaction.list_attempts(owner_id)

    def verify_staff_read_target(self, caller: VerifiedAccount, target_owner_id: int) -> None:
        if caller.role == "admin" or target_owner_id == caller.id:
            return
        if caller.role != "teacher":
            raise PracticeForbidden("Role not permitted")
        with self.repository.transaction() as transaction:
            target_role = transaction.get_account_role(target_owner_id)
        if target_role != "student":
            raise PracticeNotFound("student account not found")

    def create_exercise(
        self,
        actor: VerifiedAccount,
        exercise_key: str | None,
        equation_text: str,
        *,
        problem_kind: ProblemKind = "equation",
        assume_pos: bool = False,
        statement: str | None = None,
        visibility: ExerciseVisibility = "public",
        difficulty_rank: int | None = None,
        primary_skill_key: str | None = None,
    ) -> Exercise:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        resolved_key = _resolve_exercise_key(exercise_key, problem_kind)
        resolved_visibility = _validate_visibility(visibility)
        resolved_difficulty = _validate_difficulty_rank(difficulty_rank)
        resolved_skill = _normalize_statement(primary_skill_key)
        equation = equation_text.strip()
        _validate_publishable(equation, kind=problem_kind, assume_pos=assume_pos)
        normalized_statement = _normalize_statement(statement)
        try:
            with self.repository.transaction() as transaction:
                return transaction.create_exercise(
                    resolved_key,
                    equation,
                    actor.id,
                    problem_kind=problem_kind,
                    assume_pos=assume_pos,
                    statement=normalized_statement,
                    visibility=resolved_visibility,
                    difficulty_rank=resolved_difficulty,
                    primary_skill_key=resolved_skill,
                )
        except LookupError as error:
            raise PracticeValidationError(str(error)) from error
        except psycopg.errors.UniqueViolation as error:
            raise PracticeConflict("exercise_key is already in use") from error

    def update_exercise(
        self,
        actor: VerifiedAccount,
        exercise_id: int,
        equation_text: str,
        *,
        problem_kind: ProblemKind = "equation",
        assume_pos: bool = False,
        statement: str | None = None,
        visibility: ExerciseVisibility | None = None,
        difficulty_rank: int | None = None,
        difficulty_rank_provided: bool = False,
        primary_skill_key: str | None = None,
        primary_skill_provided: bool = False,
    ) -> Exercise:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        resolved_visibility = _validate_visibility(visibility) if visibility is not None else None
        resolved_difficulty = _validate_difficulty_rank(difficulty_rank) if difficulty_rank_provided else None
        resolved_skill = _normalize_statement(primary_skill_key) if primary_skill_provided else None
        with self.repository.transaction() as transaction:
            row = transaction.get_exercise_for_update(exercise_id)
            if row is None or row["retired_at"] is not None:
                raise PracticeNotFound("exercise not found")
            if actor.role != "admin" and row["author_id"] != actor.id:
                raise PracticeForbidden("Role not permitted")
            if transaction.has_any_attempts(exercise_id):
                raise PracticeConflict("Cannot edit exercise after attempts exist")
            equation = equation_text.strip()
            _validate_publishable(equation, kind=problem_kind, assume_pos=assume_pos)
            normalized_statement = _normalize_statement(statement)
            try:
                final_vis, final_diff, final_skill_key, final_skill_name = (
                    transaction.update_exercise_equation(
                        exercise_id,
                        equation,
                        actor_id=actor.id,
                        problem_kind=problem_kind,
                        assume_pos=assume_pos,
                        statement=normalized_statement,
                        visibility=resolved_visibility,
                        difficulty_rank=resolved_difficulty,
                        difficulty_rank_provided=difficulty_rank_provided,
                        primary_skill_key=resolved_skill,
                        primary_skill_provided=primary_skill_provided,
                    )
                )
            except LookupError as error:
                raise PracticeValidationError(str(error)) from error
            return Exercise(
                id=row["id"],
                exercise_key=row["exercise_key"],
                equation_text=equation,
                has_attempt=False,
                completed=False,
                author_id=row["author_id"],
                problem_kind=problem_kind,
                assume_pos=assume_pos,
                statement=normalized_statement,
                visibility=final_vis,
                difficulty_rank=final_diff,
                primary_skill_key=final_skill_key,
                primary_skill_name=final_skill_name,
            )

    def preview_exercise(
        self,
        actor: VerifiedAccount,
        equation_text: str,
        *,
        problem_kind: ProblemKind = "equation",
        assume_pos: bool = False,
    ) -> dict:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        equation = equation_text.strip()
        try:
            if problem_kind != "equation" or assume_pos:
                res = solve_stack_equation(
                    equation, kind=problem_kind, assume_pos=assume_pos
                )
            else:
                res = solve_stack_equation(equation)
        except StackConfigurationError as error:
            return {
                "status": "invalid",
                "reason": error.code,
                "message": str(error),
                "params": error.params,
                "solution": None,
            }
        except StackTechnicalError:
            return {
                "status": "check_failed",
                "reason": "checker_unavailable",
                "message": stack_feedback("check_failed"),
                "params": {},
                "solution": None,
            }
        return {
            "status": res.status,
            "reason": res.reason,
            "message": res.message,
            "params": {},
            "solution": res.solution,
        }

    def _evaluate_candidate(
        self, actor: VerifiedAccount, candidate: GeneratedExerciseCandidate, valid_skill_keys: set[str],
    ):
        eq = candidate.equation_text.strip()
        assume_pos, skill_key, difficulty_rank = _sanitize_ai_metadata(
            candidate.problem_kind,
            candidate.assume_pos,
            candidate.primary_skill_key,
            candidate.difficulty_rank,
            valid_skill_keys,
        )
        preview = self.preview_exercise(
            actor,
            eq,
            problem_kind=candidate.problem_kind,
            assume_pos=assume_pos,
        )
        if preview["status"] != "invalid" and is_trivially_already_solved(
            eq, kind=candidate.problem_kind
        ):
            preview = {
                "status": "invalid",
                "reason": "already_solved",
                "message": "The equation is already in solved form",
                "params": {},
                "solution": None,
            }
        return eq, assume_pos, skill_key, difficulty_rank, preview

    def ai_generate_exercise(self, actor: VerifiedAccount, prompt: str) -> dict:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        cleaned_prompt = prompt.strip()
        if not cleaned_prompt:
            raise PracticeValidationError("Vui lòng nhập mô tả bài tập cần tạo.")

        skills = self.list_skills(actor)
        valid_skill_keys = {skill.skill_key for skill in skills}

        candidate = self.authoring_provider.generate_exercise(cleaned_prompt, skills)
        eq, assume_pos, skill_key, difficulty_rank, preview = self._evaluate_candidate(actor, candidate, valid_skill_keys)

        if preview["status"] == "invalid" or preview.get("reason") == "already_solved":
            feedback = (
                preview.get("message")
                or preview.get("reason")
                or "Biểu thức chưa hợp lệ theo cú pháp STACK"
            )
            candidate = self.authoring_provider.generate_exercise(
                cleaned_prompt,
                skills,
                feedback=str(feedback),
            )
            eq, assume_pos, skill_key, difficulty_rank, preview = self._evaluate_candidate(actor, candidate, valid_skill_keys)

        return {
            "equation_text": eq,
            "problem_kind": candidate.problem_kind,
            "assume_pos": assume_pos,
            "statement": _normalize_statement(candidate.statement),
            "primary_skill_key": skill_key,
            "difficulty_rank": difficulty_rank,
            "preview": preview,
        }

    def ai_classify_exercise(
        self,
        actor: VerifiedAccount,
        equation_text: str,
        *,
        statement: str | None = None,
    ) -> dict:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        cleaned_equation = equation_text.strip()
        if not cleaned_equation:
            raise PracticeValidationError("Vui lòng nhập biểu thức hoặc phương trình trước khi phân loại.")

        skills = self.list_skills(actor)
        valid_skill_keys = {skill.skill_key for skill in skills}
        candidate = self.authoring_provider.classify_exercise(
            cleaned_equation,
            _normalize_statement(statement),
            skills,
        )
        assume_pos, skill_key, difficulty_rank = _sanitize_ai_metadata(
            candidate.problem_kind,
            candidate.assume_pos,
            candidate.primary_skill_key,
            candidate.difficulty_rank,
            valid_skill_keys,
        )
        preview = self.preview_exercise(
            actor,
            cleaned_equation,
            problem_kind=candidate.problem_kind,
            assume_pos=assume_pos,
        )
        return {
            "problem_kind": candidate.problem_kind,
            "assume_pos": assume_pos,
            "primary_skill_key": skill_key,
            "difficulty_rank": difficulty_rank,
            "preview": preview,
        }

    def delete_exercise(self, actor: VerifiedAccount, exercise_id: int) -> None:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        with self.repository.transaction() as transaction:
            row = transaction.get_exercise_for_update(exercise_id)
            if row is None or row["retired_at"] is not None:
                raise PracticeNotFound("exercise not found")
            if actor.role != "admin" and row["author_id"] != actor.id:
                raise PracticeForbidden("Role not permitted")
            transaction.retire_exercise(exercise_id)

    def list_skills(self, actor: VerifiedAccount) -> tuple[SkillSummary, ...]:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        with self.repository.transaction() as transaction:
            return transaction.list_active_skills()

    def create_assignments(
        self,
        actor: VerifiedAccount,
        student_ids: Sequence[int],
        *,
        exercise_id: int | None = None,
        new_exercise: dict | None = None,
        note: str | None = None,
        due_at: datetime | None = None,
    ) -> tuple[ExerciseAssignment, ...]:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        unique_students = list(dict.fromkeys(student_ids))
        if not unique_students or len(unique_students) > 100:
            raise PracticeValidationError("Chọn từ 1 đến 100 học sinh để giao bài.")
        if (exercise_id is None) == (new_exercise is None):
            raise PracticeValidationError("Chỉ định đúng một bài tập có sẵn hoặc tạo bài tập mới.")
        normalized_note = _normalize_statement(note)

        if new_exercise is not None:
            kind: ProblemKind = new_exercise.get("problem_kind", "equation")
            assume_pos = bool(new_exercise.get("assume_pos", False))
            equation = str(new_exercise.get("equation_text", "")).strip()
            resolved_key = _resolve_exercise_key(new_exercise.get("exercise_key"), kind)
            resolved_visibility = _validate_visibility(new_exercise.get("visibility", "assigned"))
            resolved_difficulty = _validate_difficulty_rank(new_exercise.get("difficulty_rank"))
            resolved_skill = _normalize_statement(new_exercise.get("primary_skill_key"))
            normalized_statement = _normalize_statement(new_exercise.get("statement"))
            _validate_publishable(equation, kind=kind, assume_pos=assume_pos)

        try:
            with self.repository.transaction() as transaction:
                verified_students = transaction.find_verified_student_ids(unique_students)
                if len(verified_students) != len(unique_students):
                    raise PracticeValidationError(
                        "Một hoặc nhiều học sinh không hợp lệ hoặc chưa xác thực email."
                    )

                target_exercise_id: int
                if new_exercise is not None:
                    created = transaction.create_exercise(
                        resolved_key,
                        equation,
                        actor.id,
                        problem_kind=kind,
                        assume_pos=assume_pos,
                        statement=normalized_statement,
                        visibility=resolved_visibility,
                        difficulty_rank=resolved_difficulty,
                        primary_skill_key=resolved_skill,
                    )
                    target_exercise_id = created.id
                else:
                    assert exercise_id is not None
                    row = transaction.get_exercise_for_assignment(exercise_id)
                    if row is None or row["retired_at"] is not None or row["reviewed_at"] is None:
                        raise PracticeNotFound("exercise not found")
                    if (
                        row["visibility"] == "assigned"
                        and actor.role != "admin"
                        and row["author_id"] != actor.id
                    ):
                        raise PracticeForbidden("Role not permitted")
                    target_exercise_id = row["id"]

                created_ids = transaction.create_assignments(
                    target_exercise_id,
                    unique_students,
                    actor.id,
                    note=normalized_note,
                    due_at=due_at,
                )
                return transaction.list_assignments(
                    viewer_id=actor.id,
                    viewer_role=actor.role,
                    assignment_ids=created_ids,
                )
        except LookupError as error:
            raise PracticeValidationError(str(error)) from error
        except psycopg.errors.UniqueViolation as error:
            if "exercise_assignments" in str(error):
                raise PracticeConflict("Bài tập này đã được giao cho học sinh đã chọn.") from error
            raise PracticeConflict("exercise_key is already in use") from error

    def list_assignments(
        self,
        actor: VerifiedAccount,
        *,
        student_id: int | None = None,
        exercise_id: int | None = None,
    ) -> tuple[ExerciseAssignment, ...]:
        with self.repository.transaction() as transaction:
            return transaction.list_assignments(
                viewer_id=actor.id,
                viewer_role=actor.role,
                student_id=student_id,
                exercise_id=exercise_id,
            )

    def update_assignment(
        self,
        actor: VerifiedAccount,
        assignment_id: int,
        *,
        note: str | None,
        due_at: datetime | None,
    ) -> ExerciseAssignment:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        normalized_note = _normalize_statement(note)
        with self.repository.transaction() as transaction:
            row = transaction.get_assignment_for_update(assignment_id)
            if row is None or row["revoked_at"] is not None:
                raise PracticeNotFound("assignment not found")
            if actor.role != "admin" and row["assigned_by"] != actor.id:
                raise PracticeForbidden("Role not permitted")
            transaction.update_assignment(assignment_id, note=normalized_note, due_at=due_at)
            items = transaction.list_assignments(
                viewer_id=actor.id,
                viewer_role=actor.role,
                assignment_ids=[assignment_id],
            )
            if not items:
                raise PracticeNotFound("assignment not found")
            return items[0]

    def revoke_assignment(self, actor: VerifiedAccount, assignment_id: int) -> None:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        with self.repository.transaction() as transaction:
            row = transaction.get_assignment_for_update(assignment_id)
            if row is None or row["revoked_at"] is not None:
                raise PracticeNotFound("assignment not found")
            if actor.role != "admin" and row["assigned_by"] != actor.id:
                raise PracticeForbidden("Role not permitted")
            transaction.revoke_assignment(assignment_id)


def _owned_attempt(
    transaction: PracticeTransaction,
    owner_id: int,
    attempt_id: int,
    *,
    for_update: bool = False,
) -> PracticeAttempt:
    attempt = transaction.get_attempt(owner_id, attempt_id, for_update=for_update)
    if attempt is None:
        raise PracticeNotFound("attempt not found")
    return attempt


def _finish_mutation(
    transaction: PracticeTransaction, attempt: PracticeAttempt
) -> AttemptState:
    steps = transaction.load_steps(attempt.id)
    checks = transaction.load_checks(attempt.id)
    path = evaluate_path(steps, checks)
    state_version, completed = transaction.update_attempt(attempt.id, path.completed)
    return AttemptState(
        attempt.id,
        attempt.original_equation,
        state_version,
        completed,
        steps,
        checks,
        path,
        problem_kind=attempt.problem_kind,
        assume_pos=attempt.assume_pos,
        statement=attempt.statement,
    )


def _state(
    transaction: PracticeTransaction, attempt: PracticeAttempt
) -> AttemptState:
    steps = transaction.load_steps(attempt.id)
    checks = transaction.load_checks(attempt.id)
    return AttemptState(
        attempt.id,
        attempt.original_equation,
        attempt.state_version,
        attempt.completed,
        steps,
        checks,
        evaluate_path(steps, checks),
        problem_kind=attempt.problem_kind,
        assume_pos=attempt.assume_pos,
        statement=attempt.statement,
    )


def _current_steps(steps: tuple[StepRevision, ...]) -> dict[int, StepRevision]:
    current: dict[int, StepRevision] = {}
    for step in steps:
        if (
            step.position not in current
            or step.revision_number > current[step.position].revision_number
        ):
            current[step.position] = step
    return {
        position: step
        for position, step in current.items()
        if not step.removed
    }


def _uuid(value: str | UUID) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(value)
    except (TypeError, ValueError, AttributeError) as error:
        raise PracticeValidationError("client key must be a UUID") from error
