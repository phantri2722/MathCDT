"""Build bounded, pedagogical context from an already authorized saved attempt.

Authorization belongs to the repository: callers must load state and ancestors
through the same owned transaction. This module does no SQL or network access.
"""

from dataclasses import dataclass, replace

from server.src.modules.adaptation.policy import TutoringEvidence
import json

from server.src.modules.practice.model import AttemptState, PathCheck

from .model import (
    JsonObject, TutoringConflict, TutoringContext, TutoringExchange,
    TutoringNotFound, TutoringRequest,
)


MAX_CONTEXT_CHARS = 24_000
MAX_EARLIER_STEPS = 8
MAX_ANCESTOR_EXCHANGES = 6


class TutoringContextTooLarge(ValueError):
    """Mandatory context cannot fit; reject before reservation or generation."""


@dataclass(frozen=True)
class BuiltTutoringContext:
    context: TutoringContext
    provider_context: JsonObject
    context_manifest: JsonObject

    @property
    def serialized_context(self) -> str:
        return json.dumps(
            self.provider_context, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"),
        )


def _ancestors(state, request, exchanges):
    """Validate the complete chain before any history is omitted."""
    by_id = {exchange.id: exchange for exchange in exchanges}
    if len(by_id) != len(exchanges):
        raise TutoringConflict("duplicate ancestor exchange")
    chain = []
    parent = request.parent_exchange_id
    while parent is not None:
        exchange = by_id.pop(parent, None)
        if exchange is None or exchange.attempt_id != state.id:
            raise TutoringNotFound("parent exchange not found")
        if exchange.status != "published" or exchange.published_response is None:
            raise TutoringConflict("parent exchange is not published")
        if exchange.attempt_state_version > state.state_version:
            raise TutoringConflict("parent exchange has a future practice version")
        if exchange.parent_exchange_id is not None and exchange.parent_exchange_id >= exchange.id:
            raise TutoringConflict("invalid ancestor ordering")
        chain.append(exchange)
        parent = exchange.parent_exchange_id
    if by_id:
        raise TutoringConflict("unrelated exchanges supplied as ancestors")
    return tuple(reversed(chain))


def _check_payload(check: PathCheck | None):
    return None if check is None else {"outcome": check.outcome, "feedback": check.feedback}


def _discussion_payload(state: AttemptState, exchange: TutoringExchange):
    if exchange.selected_step_id is None:
        selected_work = {"kind": "original", "equation": state.original_equation}
    else:
        step = next((s for s in state.steps if s.id == exchange.selected_step_id), None)
        if step is None:
            raise TutoringConflict("historical selected work is unavailable")
        selected_work = {
            "kind": "step", "equation": step.equation_text,
            "position": step.position, "revision_number": step.revision_number,
        }
    # Project only published pedagogical fields, never diagnostics or manifests.
    response = exchange.published_response
    if not isinstance(response, dict):
        raise TutoringConflict("published response is unavailable")
    sequences = response.get("worked_sequences")
    if (
        response.get("kind") not in ("answer", "clarification")
        or not isinstance(response.get("message"), str)
        or response.get("assistance_type") not in
        ("concept", "hint", "worked_step", "full_solution", "clarification")
        or not isinstance(sequences, list)
    ):
        raise TutoringConflict("malformed published response")
    projected_sequences = []
    for sequence in sequences:
        if (
            not isinstance(sequence, dict)
            or sequence.get("target") not in ("current", "example")
            or not isinstance(sequence.get("root"), str)
            or not isinstance(sequence.get("equations"), list)
            or not all(isinstance(equation, str) for equation in sequence["equations"])
        ):
            raise TutoringConflict("malformed published worked sequence")
        projected_sequences.append({
            "target": sequence["target"], "root": sequence["root"],
            "equations": list(sequence["equations"]),
        })
    return {
        "question": exchange.question, "reasoning": exchange.student_reasoning,
        "help_level": exchange.help_level, "presentation": exchange.presentation,
        "selected_work": selected_work,
        "historical": exchange.attempt_state_version != state.state_version,
        "response": {
            "kind": response["kind"], "assistance_type": response["assistance_type"],
            "message": response["message"], "worked_sequences": projected_sequences,
        },
    }


def _project(state, context, selected_check, predecessor_id, root_id, adaptation):
    request = context.request
    payload = {
        "request": {
            "question": request.question, "reasoning": request.reasoning,
            "help_level": request.help_level, "presentation": request.presentation,
        },
        "work": {
            "problem_kind": context.problem_kind,
            "assume_pos": context.assume_pos,
            "statement": context.statement,
            "original_equation": context.original_equation,
            "selected_equation": context.selected_equation,
            "previous_equation": context.previous_equation,
            "selected_check": _check_payload(context.selected_check),
            "earlier_steps": [
                {"position": step.position, "equation": step.equation_text,
                 "check": _check_payload(check)}
                for step, check in zip(context.earlier_steps, context.earlier_checks)
            ],
            "path_to_predecessor_valid": context.path_to_predecessor_valid,
            "path_to_selected_valid": context.path_to_selected_valid,
            "worked_step_root": context.worked_step_root,
            "worked_step_root_source": context.worked_step_root_source,
        },
        "discussion": [_discussion_payload(state, e) for e in context.ancestor_exchanges],
        "evidence": {
            "omitted_earlier_step_count": context.omitted_earlier_step_count,
            "omitted_exchange_count": context.omitted_exchange_count,
            "cross_attempt_history": "available" if adaptation and adaptation.strategy else "unavailable",
        },
    }
    def identifier(value):
        return None if value is None else str(value)

    manifest = {
        "selected_step_id": identifier(request.selected_step_id),
        "check_id": identifier(selected_check.id if selected_check else None),
        "predecessor_step_id": identifier(predecessor_id),
        "earlier_steps": [
            {"step_id": str(step.id), "check_id": identifier(check.id if check else None)}
            for step, check in zip(context.earlier_steps, context.earlier_checks)
        ],
        "ancestor_exchange_ids": [str(e.id) for e in context.ancestor_exchanges],
        "worked_step_root_source": context.worked_step_root_source,
        "worked_step_root_step_id": identifier(root_id),
        "path_to_predecessor_valid": context.path_to_predecessor_valid,
        "path_to_selected_valid": context.path_to_selected_valid,
        "omitted_earlier_step_count": context.omitted_earlier_step_count,
        "omitted_exchange_count": context.omitted_exchange_count,
    }
    if adaptation and adaptation.sources:
        payload["evidence"]["reviewed_adaptation"] = {
            "current_diagnosis": adaptation.diagnosis,
            "prior_strategy": adaptation.strategy,
        }
        manifest["adaptation_sources"] = [
            {
                "attempt_id": str(source.attempt_id),
                "check_id": identifier(source.check_id),
                "pattern_revision": source.pattern_revision,
            }
            for source in adaptation.sources
        ]
    return BuiltTutoringContext(context, payload, manifest)


def build_context(
    state: AttemptState, request: TutoringRequest,
    ancestor_exchanges: tuple[TutoringExchange, ...] = (), *, system_instruction: str,
    adaptation: TutoringEvidence | None = None,
) -> BuiltTutoringContext:
    """Select exact saved work, then prune optional records to the character cap."""
    if not isinstance(system_instruction, str):
        raise TypeError("system_instruction must be text")
    if request.expected_state_version != state.state_version:
        raise TutoringConflict("practice version changed")
    ancestors = _ancestors(state, request, ancestor_exchanges)
    context = TutoringContext(
        request=request, original_equation=state.original_equation,
        selected_equation=state.original_equation,
        problem_kind=state.problem_kind,
        assume_pos=state.assume_pos,
        statement=state.statement,
        worked_step_root=state.original_equation, worked_step_root_source="original",
    )
    selected_check = None
    predecessor_id = root_id = None
    earlier_steps = earlier_checks = ()
    if request.selected_step_id is not None:
        path = state.current_path
        index = next((i for i, s in enumerate(path.steps) if s.id == request.selected_step_id), None)
        if index is None:
            if any(s.id == request.selected_step_id for s in state.steps):
                raise TutoringConflict("selected revision has been superseded")
            raise TutoringNotFound("selected revision not found")
        if len(path.steps) != len(path.checks):
            raise TutoringConflict("current path checks are incomplete")
        prefix_valid = True
        for i in range(index + 1):
            step, check = path.steps[i], path.checks[i]
            previous_id = path.steps[i - 1].id if i else None
            if step.position != i + 1:
                prefix_valid = False
            if check is not None and (check.step_id != step.id or check.predecessor_step_id != previous_id):
                raise TutoringConflict("current check has a different predecessor")
            if i == index:
                selected_check = check
                predecessor_id = previous_id
                before_valid = prefix_valid
            prefix_valid = prefix_valid and check is not None and check.outcome == "valid"
        if selected_check is None:
            raise TutoringConflict("selected revision has no current check")
        previous_equation = path.steps[index - 1].equation_text if index else state.original_equation
        root = source = None
        if prefix_valid:
            root, source, root_id = path.steps[index].equation_text, "selected", request.selected_step_id
        elif before_valid and selected_check.outcome == "invalid":
            root, source, root_id = previous_equation, "predecessor", predecessor_id
        earlier_steps, earlier_checks = path.steps[:index], path.checks[:index]
        context = replace(
            context, selected_equation=path.steps[index].equation_text,
            previous_equation=previous_equation, selected_check=selected_check,
            path_to_predecessor_valid=before_valid, path_to_selected_valid=prefix_valid,
            worked_step_root=root, worked_step_root_source=source,
        )
    context = replace(
        context, earlier_steps=earlier_steps[-MAX_EARLIER_STEPS:],
        earlier_checks=earlier_checks[-MAX_EARLIER_STEPS:],
        ancestor_exchanges=ancestors[-MAX_ANCESTOR_EXCHANGES:],
        omitted_earlier_step_count=max(0, len(earlier_steps) - MAX_EARLIER_STEPS),
        omitted_exchange_count=max(0, len(ancestors) - MAX_ANCESTOR_EXCHANGES),
    )
    while True:
        built = _project(state, context, selected_check, predecessor_id, root_id, adaptation)
        if len(system_instruction) + len(built.serialized_context) <= MAX_CONTEXT_CHARS:
            return built
        if adaptation and adaptation.sources:
            adaptation = None
        elif context.ancestor_exchanges:
            context = replace(
                context, ancestor_exchanges=context.ancestor_exchanges[1:],
                omitted_exchange_count=context.omitted_exchange_count + 1,
            )
        elif len(context.earlier_steps) > 1:
            context = replace(
                context, earlier_steps=context.earlier_steps[1:],
                earlier_checks=context.earlier_checks[1:],
                omitted_earlier_step_count=context.omitted_earlier_step_count + 1,
            )
        else:
            raise TutoringContextTooLarge("mandatory tutoring context exceeds 24000 characters")
