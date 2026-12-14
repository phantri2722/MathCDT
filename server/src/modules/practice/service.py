"""Practice workflows and business rules."""

from uuid import UUID

import psycopg.errors

from server.src.modules.accounts import VerifiedAccount
from server.src.modules.adaptation.patterns import CheckedTransition, diagnose_transition
from server.src.modules.mathematics import (
    CheckStatus,
    ProblemKind,
    StackConfigurationError,
    StackTechnicalError,
    check_stack_step,
    solve_stack_equation,
    stack_feedback,
    validate_stack_equation,
)

from .model import AttemptState, Exercise, PracticeAttempt, StepRevision
from .path import evaluate_path
from .repository import PracticeRepository, PracticeTransaction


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


class PracticeService:
    def __init__(self, repository: PracticeRepository):
        self.repository = repository

    def create_attempt(
        self, owner_id: int, exercise_id: int, client_attempt_key: str | UUID
    ) -> AttemptState:
        key = _uuid(client_attempt_key)
        with self.repository.transaction() as transaction:
            attempt = transaction.find_attempt_by_key(owner_id, key)
            if attempt is None:
                attempt = transaction.create_attempt(owner_id, exercise_id, key)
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

    def list_exercises(self, owner_id: int) -> tuple[Exercise, ...]:
        with self.repository.transaction() as transaction:
            return transaction.list_exercises(owner_id)

    def list_attempts(self, owner_id: int) -> tuple[PracticeAttempt, ...]:
        with self.repository.transaction() as transaction:
            return transaction.list_attempts(owner_id)

    def create_exercise(
        self,
        actor: VerifiedAccount,
        exercise_key: str,
        equation_text: str,
        *,
        problem_kind: ProblemKind = "equation",
        assume_pos: bool = False,
        statement: str | None = None,
    ) -> Exercise:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        if not exercise_key or not exercise_key.strip():
            raise PracticeValidationError("exercise_key cannot be blank")
        _validate_equation(
            equation_text.strip(), kind=problem_kind, assume_pos=assume_pos
        )
        normalized_statement = _normalize_statement(statement)
        try:
            with self.repository.transaction() as transaction:
                return transaction.create_exercise(
                    exercise_key.strip(),
                    equation_text.strip(),
                    actor.id,
                    problem_kind=problem_kind,
                    assume_pos=assume_pos,
                    statement=normalized_statement,
                )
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
    ) -> Exercise:
        if actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")
        with self.repository.transaction() as transaction:
            row = transaction.get_exercise_for_update(exercise_id)
            if row is None or row["retired_at"] is not None:
                raise PracticeNotFound("exercise not found")
            if actor.role != "admin" and row["author_id"] != actor.id:
                raise PracticeForbidden("Role not permitted")
            if transaction.has_any_attempts(exercise_id):
                raise PracticeConflict("Cannot edit exercise after attempts exist")
            _validate_equation(
                equation_text.strip(), kind=problem_kind, assume_pos=assume_pos
            )
            normalized_statement = _normalize_statement(statement)
            transaction.update_exercise_equation(
                exercise_id,
                equation_text.strip(),
                problem_kind=problem_kind,
                assume_pos=assume_pos,
                statement=normalized_statement,
            )
            return Exercise(
                id=row["id"],
                exercise_key=row["exercise_key"],
                equation_text=equation_text.strip(),
                has_attempt=False,
                completed=False,
                author_id=row["author_id"],
                problem_kind=problem_kind,
                assume_pos=assume_pos,
                statement=normalized_statement,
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
