"""Validate and atomically publish a selected set of AI draft rows."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from psycopg.errors import UniqueViolation

from server.src.modules.accounts import VerifiedAccount

from .batch_catalog import load_assignment_comparisons
from .batch_model import PublishBatchRequest, PublishRow
from .batch_structure import Structure, is_duplicate, structure
from .model import ExerciseAssignment
from .repository import PracticeRepository, PracticeTransaction
from .service import PracticeConflict, PracticeForbidden, PracticeValidationError, _normalize_statement, _validate_publishable

_STACK_CHECKS = ThreadPoolExecutor(max_workers=4)
_KEY_CONFLICT = "Mã lô đã được dùng cho nội dung giao bài khác."


@dataclass(frozen=True)
class BatchRow:
    key: str
    student_id: int
    exercise: PublishRow
    parsed: Structure


def _check_catalog(
    transaction: PracticeTransaction, rows: list[BatchRow], student_ids: list[int], *, lock: bool = False,
) -> None:
    keys = {row.exercise.primary_skill_key for row in rows}
    missing = keys - transaction.find_active_skill_keys(sorted(keys), lock=lock)
    if missing:
        raise PracticeValidationError(f"Kỹ năng không còn hiện hành: {', '.join(sorted(missing))}.")
    comparisons = load_assignment_comparisons(transaction.cursor, None, student_ids, include_attempts=True)
    for row in rows:
        if any(is_duplicate(row.parsed, other) for other in comparisons[row.student_id]):
            raise PracticeValidationError(f"Ô {row.exercise.row_id} trùng hoặc gần trùng bài đã làm hoặc đang giao.")


def _check_stack(row: BatchRow) -> None:
    exercise = row.exercise
    try:
        _validate_publishable(
            exercise.equation_text, kind=exercise.problem_kind, assume_pos=exercise.assume_pos,
            require_stack=True, allow_no_solution=exercise.allow_no_solution,
        )
    except PracticeValidationError as error:
        raise PracticeValidationError(f"Ô {exercise.row_id}: {error}") from error


def _replay(
    transaction: PracticeTransaction, actor: VerifiedAccount, prefix: str,
    rows: list[BatchRow], request: PublishBatchRequest,
) -> tuple[ExerciseAssignment, ...] | None:
    existing = transaction.find_batch_exercises(prefix)
    if not existing:
        return None
    if existing.keys() != {row.key for row in rows} or any(
        item["author_id"] != actor.id or item["assignment_id"] is None for item in existing.values()
    ):
        raise PracticeConflict(_KEY_CONFLICT)
    assignments = transaction.list_assignments(
        viewer_id=actor.id, viewer_role=actor.role, include_inactive=True,
        assignment_ids=[item["assignment_id"] for item in existing.values()],
    )
    by_key = {assignment.exercise_key: assignment for assignment in assignments}
    for row in rows:
        exercise = row.exercise
        item = existing[row.key]
        assignment = by_key.get(row.key)
        if (
            assignment is None or assignment.equation_text != exercise.equation_text
            or assignment.student_id != row.student_id or assignment.visibility != "assigned"
            or assignment.problem_kind != exercise.problem_kind or assignment.assume_pos != exercise.assume_pos
            or assignment.statement != exercise.statement or assignment.note != request.note
            or assignment.due_at != request.due_at or item["skill_key"] != exercise.primary_skill_key
            or item["difficulty_rank"] != exercise.difficulty_rank
        ):
            raise PracticeConflict(_KEY_CONFLICT)
    return tuple(by_key[row.key] for row in rows)


def _authorize_batch(
    transaction: PracticeTransaction, actor: VerifiedAccount, prefix: str,
    rows: list[BatchRow], request: PublishBatchRequest, student_ids: list[int], *, lock: bool = False,
) -> tuple[ExerciseAssignment, ...] | None:
    accounts = transaction.load_account_statuses([actor.id, *student_ids], lock=lock)
    staff = accounts.get(actor.id)
    if staff is None or staff["verified_at"] is None or staff["role"] not in ("teacher", "admin"):
        raise PracticeForbidden("Role not permitted")
    replay = _replay(transaction, actor, prefix, rows, request)
    if replay is not None:
        return replay
    for student_id in student_ids:
        student = accounts.get(student_id)
        if student is None or student["role"] != "student" or student["verified_at"] is None:
            raise PracticeValidationError("Một hoặc nhiều học sinh không hợp lệ hoặc chưa xác thực email.")
    return None


def publish_batch(
    repository: PracticeRepository, actor: VerifiedAccount | None, request: PublishBatchRequest,
) -> tuple[ExerciseAssignment, ...]:
    if actor is None or actor.role not in ("teacher", "admin"):
        raise PracticeForbidden("Role not permitted")
    prefix = f"ai-{request.batch_key}-"
    request = request.model_copy(update={"note": _normalize_statement(request.note)})
    rows = []
    for exercise in request.rows:
        exercise = exercise.model_copy(update={
            "equation_text": exercise.equation_text.strip(),
            "statement": _normalize_statement(exercise.statement),
        })
        parsed = structure(exercise.equation_text, exercise.problem_kind)
        rows.append(BatchRow(prefix + exercise.row_id, int(exercise.student_id), exercise, parsed))
    student_ids = sorted({row.student_id for row in rows})

    with repository.transaction(read_only=True) as transaction:
        replay = _authorize_batch(transaction, actor, prefix, rows, request, student_ids)
        if replay is not None:
            return replay
        for index, row in enumerate(rows):
            if any(is_duplicate(row.parsed, other.parsed) for other in rows[:index]):
                raise PracticeValidationError(f"Ô {row.exercise.row_id} trùng hoặc gần trùng ô khác trong lô.")
        _check_catalog(transaction, rows, student_ids)

    checks = [_STACK_CHECKS.submit(_check_stack, row) for row in rows]
    try:
        for check in as_completed(checks):
            check.result()
    finally:
        for check in checks:
            check.cancel()

    try:
        with repository.transaction() as transaction:
            transaction.lock_batch_key(prefix)
            replay = _authorize_batch(transaction, actor, prefix, rows, request, student_ids, lock=True)
            if replay is not None:
                return replay
            _check_catalog(transaction, rows, student_ids, lock=True)
            ids = []
            for row in rows:
                exercise = row.exercise
                created = transaction.create_exercise(
                    row.key, exercise.equation_text, actor.id, visibility="assigned",
                    problem_kind=exercise.problem_kind, assume_pos=exercise.assume_pos,
                    statement=exercise.statement, primary_skill_key=exercise.primary_skill_key,
                    difficulty_rank=exercise.difficulty_rank,
                )
                ids.extend(transaction.create_assignments(
                    created.id, [row.student_id], actor.id, note=request.note, due_at=request.due_at,
                ))
            assignments = transaction.list_assignments(viewer_id=actor.id, viewer_role=actor.role, assignment_ids=ids)
            by_id = {assignment.id: assignment for assignment in assignments}
            return tuple(by_id[assignment_id] for assignment_id in ids)
    except UniqueViolation as error:
        if error.diag.constraint_name != "exercises_exercise_key_key":
            raise
        # A writer outside this workflow can still race the exercise key constraint.
        with repository.transaction(read_only=True) as transaction:
            replay = _authorize_batch(transaction, actor, prefix, rows, request, student_ids)
            if replay is not None:
                return replay
        raise PracticeConflict(_KEY_CONFLICT) from error
