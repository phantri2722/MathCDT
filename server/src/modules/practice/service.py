"""Practice workflows and business rules."""

from uuid import UUID

from server.src.modules.mathematics import check_step

from .model import AttemptState, PracticeAttempt, StepRevision, Exercise
from .path import evaluate_path
from .repository import PracticeRepository, PracticeTransaction


class PracticeNotFound(Exception):
    """The owned attempt or selectable exercise does not exist."""


class PracticeConflict(Exception):
    """The request conflicts with committed attempt state."""


class PracticeValidationError(Exception):
    """The requested practice operation is invalid."""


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
                if next_position == 1:
                    predecessor_id = None
                    predecessor_text = attempt.original_equation
                else:
                    predecessor = refreshed[next_position - 1]
                    predecessor_id = predecessor.id
                    predecessor_text = predecessor.equation_text
                result = check_step(predecessor_text, step.equation_text)
                transaction.add_check(
                    attempt_id,
                    step.id,
                    predecessor_id,
                    result.status,
                    result.feedback,
                )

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

            step = next(
                step
                for step in state.current_path.steps
                if step.id == current_check.step_id
            )
            if current_check.predecessor_step_id is None:
                predecessor_text = attempt.original_equation
            else:
                predecessor_text = next(
                    item.equation_text
                    for item in state.current_path.steps
                    if item.id == current_check.predecessor_step_id
                )
            result = check_step(predecessor_text, step.equation_text)
            transaction.add_check(
                attempt_id,
                step.id,
                current_check.predecessor_step_id,
                result.status,
                result.feedback,
            )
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
