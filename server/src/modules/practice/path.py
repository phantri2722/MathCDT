"""Derive the current saved practice path and its completion state."""

from dataclasses import dataclass
from typing import Iterable

from server.src.modules.mathematics import CheckStatus, is_terminal_answer


@dataclass(frozen=True)
class StepRevision:
    id: int
    position: int
    revision_number: int
    equation_text: str


@dataclass(frozen=True)
class PathCheck:
    id: int
    step_id: int
    predecessor_step_id: int | None
    outcome: CheckStatus
    feedback: str = ""


@dataclass(frozen=True)
class PathEvaluation:
    steps: tuple[StepRevision, ...]
    checks: tuple[PathCheck | None, ...]
    completed: bool


def evaluate_path(
    steps: Iterable[StepRevision], checks: Iterable[PathCheck]
) -> PathEvaluation:
    """Select current revisions/checks and determine mathematical completion."""
    current_by_position: dict[int, StepRevision] = {}
    for step in steps:
        current = current_by_position.get(step.position)
        if current is None or step.revision_number > current.revision_number:
            current_by_position[step.position] = step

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

    completed = (
        bool(current_steps)
        and contiguous
        and all(check is not None and check.outcome == "valid" for check in current_checks)
        and is_terminal_answer(current_steps[-1].equation_text)
    )
    return PathEvaluation(current_steps, tuple(current_checks), completed)
