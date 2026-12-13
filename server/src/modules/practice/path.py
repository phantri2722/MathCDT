"""Derive the current saved practice path and its completion state."""

from typing import Iterable

from .model import PathCheck, PathEvaluation, StepRevision


def evaluate_path(
    steps: Iterable[StepRevision],
    checks: Iterable[PathCheck],
) -> PathEvaluation:
    """Select current revisions/checks and determine mathematical completion."""
    current_by_position: dict[int, StepRevision] = {}
    for step in steps:
        current = current_by_position.get(step.position)
        if current is None or step.revision_number > current.revision_number:
            current_by_position[step.position] = step

    current_by_position = {
        position: step
        for position, step in current_by_position.items()
        if not step.removed
    }

    current_steps = tuple(
        current_by_position[position] for position in sorted(current_by_position)
    )
    contiguous = tuple(step.position for step in current_steps) == tuple(
        range(1, len(current_steps) + 1)
    )

    latest_by_pair: dict[tuple[int | None, int], PathCheck] = {}
    for check in checks:
        pair = (check.predecessor_step_id, check.step_id)
        current = latest_by_pair.get(pair)
        if current is None or check.id > current.id:
            latest_by_pair[pair] = check

    current_checks: list[PathCheck | None] = []
    predecessor_id = None
    for step in current_steps:
        current_checks.append(latest_by_pair.get((predecessor_id, step.id)))
        predecessor_id = step.id

    last_check = current_checks[-1] if current_checks else None
    is_terminal = bool(last_check is not None and last_check.is_terminal)
    completed = (
        bool(current_steps)
        and contiguous
        and all(check is not None and check.outcome == "valid" for check in current_checks)
        and is_terminal
    )
    return PathEvaluation(current_steps, tuple(current_checks), completed)
