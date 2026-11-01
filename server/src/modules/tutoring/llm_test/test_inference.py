"""Explicit manual experiment, using production context/adapter/policy code.

Default: prepare one case offline. --live makes at most --max-requests calls
(one by default). No database writes; accepted history is experiment-only.
"""

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import monotonic
from uuid import uuid4

# Also support `python /absolute/path/to/test_inference.py` from any directory.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[5]))

from server.src.modules.mathematics import check_step
from server.src.modules.practice.model import AttemptState, PathCheck, StepRevision
from server.src.modules.practice.path import evaluate_path
from server.src.modules.tutoring import (
    GeminiTutor, TutorProviderError, TutoringCandidateRejected, TutoringExchange,
    TutoringRequest, build_context, load_system_instruction, validate_candidate,
)
from server.src.modules.tutoring.policy import POLICY_VERSION
from server.src.modules.tutoring import provider as provider_module
from server.src.modules.tutoring.provider import MAX_OUTPUT_TOKENS, MODEL_ID, TEMPERATURE, TIMEOUT_MS


CASE_FILE = Path(__file__).resolve().with_name("test_cases.json")
RESULT_DIR = Path(__file__).resolve().parent / "results"
REPORT_VERSION = 2


def fixture_state(practice: dict, attempt_id: int) -> AttemptState:
    """Explicit local fixtures, not equations or judgments extracted from prose."""
    original = practice["original_equation"]
    equations = practice.get("steps", [])
    if not isinstance(original, str) or not original.strip():
        raise ValueError("fixture original_equation must be nonblank text")
    if not isinstance(equations, list) or not all(isinstance(eq, str) for eq in equations):
        raise ValueError("fixture steps must be an array of equations")
    steps = tuple(StepRevision(i, i, 1, equation) for i, equation in enumerate(equations, 1))
    checks = []
    previous, previous_id = original, None
    for step in steps:
        result = check_step(previous, step.equation_text)
        checks.append(PathCheck(step.id, step.id, previous_id, result.status, result.feedback))
        previous, previous_id = step.equation_text, step.id
    path = evaluate_path(steps, checks)
    return AttemptState(attempt_id, original, len(steps), path.completed, steps, tuple(checks), path)


def turn_context(state, practice, turn, history, instruction):
    position = turn.get("selected_position", practice.get("selected_position", len(state.current_path.steps) or None))
    if position is not None and (type(position) is not int or not 1 <= position <= len(state.current_path.steps)):
        raise ValueError("fixture selected_position is outside the saved path")
    selected = state.current_path.steps[position - 1].id if position is not None else None
    request = TutoringRequest(
        selected_step_id=selected, question=turn["input"], reasoning=turn.get("reasoning"),
        help_level=turn["help_level"], presentation=turn.get("presentation", "standard"),
        expected_state_version=state.state_version, client_request_key=uuid4(),
        parent_exchange_id=history[-1].id if history else None,
    )
    return build_context(state, request, tuple(history), system_instruction=instruction)


def revise_fixture(state: AttemptState, edit: dict) -> AttemptState:
    """Keep immutable saved revisions/checks for a same-attempt correction."""
    if not isinstance(edit, dict) or set(edit) != {"position", "equation_text"}:
        raise ValueError("edit_step requires position and equation_text")
    position, equation = edit["position"], edit["equation_text"]
    if type(position) is not int or not 1 <= position <= len(state.current_path.steps):
        raise ValueError("edit_step must revise an existing position")
    if not isinstance(equation, str) or not equation.strip():
        raise ValueError("edit_step equation must be nonblank text")
    revision = 1 + max(s.revision_number for s in state.steps if s.position == position)
    steps = state.steps + (StepRevision(1 + max(s.id for s in state.steps), position, revision, equation),)
    current = evaluate_path(steps, state.checks).steps
    checks = list(state.checks)
    next_check_id = 1 + max((check.id for check in checks), default=0)
    for index, step in enumerate(current):
        if step.position < position:
            continue
        previous = current[index - 1] if index else None
        result = check_step(previous.equation_text if previous else state.original_equation, step.equation_text)
        checks.append(PathCheck(next_check_id, step.id, previous.id if previous else None,
                                result.status, result.feedback))
        next_check_id += 1
    path = evaluate_path(steps, checks)
    return AttemptState(state.id, state.original_equation, state.state_version + 1,
                        path.completed, steps, tuple(checks), path)


def accepted_exchange(state, built, answer, metadata, exchange_id, prompt_version, model_id=MODEL_ID):
    """In-memory history adapter; this is not a committed tutoring publication."""
    request = built.context.request
    now = datetime.now(timezone.utc)
    return TutoringExchange(
        id=exchange_id, attempt_id=state.id, client_request_key=request.client_request_key,
        selected_step_id=request.selected_step_id,
        check_id=built.context.selected_check.id if built.context.selected_check else None,
        parent_exchange_id=request.parent_exchange_id, attempt_state_version=state.state_version,
        context_manifest=built.context_manifest, question=request.question,
        student_reasoning=request.reasoning, help_level=request.help_level,
        presentation=request.presentation, status="published", published_response=answer,
        published_assistance=answer["assistance_type"], model_id=model_id,
        prompt_version=prompt_version, policy_version=POLICY_VERSION,
        returned_model_version=metadata.returned_model_version, usage=metadata.usage,
        latency_ms=metadata.latency_ms, failure_code=None, created_at=now,
        expires_at=now + timedelta(seconds=120), finished_at=now, published_at=now,
    )


def run_cases(cases, instruction, *, provider=None, max_requests=1, repetitions=1):
    """provider=None prepares contexts offline; injected fakes are not live evidence."""
    if type(max_requests) is not int or max_requests < 1:
        raise ValueError("max_requests must be a positive integer")
    if type(repetitions) is not int or repetitions < 1:
        raise ValueError("repetitions must be a positive integer")
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("cases must be nonempty with unique IDs")
    if provider is not None and provider.system_instruction != instruction:
        raise ValueError("provider and context must use the same system instruction")
    started = monotonic()
    report = {
        "report_version": REPORT_VERSION,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "mode": "prepared" if provider is None else "injected_provider",
        "model_id": provider.model_id if provider is not None else MODEL_ID,
        "prompt_version": sha256(instruction.encode("utf-8")).hexdigest(),
        "policy_version": POLICY_VERSION, "quality_review": "pending",
        "cases_sha256": sha256(json.dumps(cases, ensure_ascii=False, sort_keys=True,
                                          separators=(",", ":")).encode("utf-8")).hexdigest(),
        "settings": {"max_output_tokens": MAX_OUTPUT_TOKENS, "temperature": TEMPERATURE,
                     "timeout_ms": TIMEOUT_MS, "automatic_retries": 0,
                     "max_requests": max_requests, "repetitions": repetitions},
        "planned_turns": repetitions * sum(1 + len(case.get("follow_ups", [])) for case in cases),
        "calls_attempted": 0, "turns": [],
    }
    stop_reason = None
    attempt_id = 0
    for repetition, case in ((r, case) for r in range(1, repetitions + 1) for case in cases):
        history = []
        blocked_parent = False
        practice = None
        for number, turn in enumerate([case, *case.get("follow_ups", [])], 1):
            turn_started = monotonic()
            if "practice" in turn and "edit_step" in turn:
                raise ValueError("a turn cannot start a new attempt and edit old work")
            if "practice" in turn:
                practice = turn["practice"]
                attempt_id += 1
                state = fixture_state(practice, attempt_id)
                history = []  # A different attempt never inherits discussion.
                blocked_parent = False
            if practice is None:
                raise ValueError("case requires an explicit practice fixture")
            if "edit_step" in turn:
                state = revise_fixture(state, turn["edit_step"])
            record = {"case_id": case["id"], "turn": number, "repetition": repetition,
                      "evaluation_set": case.get("evaluation_set", "original"),
                      "review_expectation": turn["review_expectation"],
                      "elapsed_ms": 0, "latency_ms": None, "usage": None,
                      "returned_model_version": None}
            report["turns"].append(record)
            if stop_reason or blocked_parent:
                record.update(status="skipped", failure_code=stop_reason or "parent_not_accepted")
                record["elapsed_ms"] = max(0, int((monotonic() - turn_started) * 1000))
                continue
            if provider is not None and report["calls_attempted"] >= max_requests:
                stop_reason = "request_budget"
                record.update(status="skipped", failure_code=stop_reason)
                record["elapsed_ms"] = max(0, int((monotonic() - turn_started) * 1000))
                continue
            built = turn_context(state, practice, turn, history, instruction)
            record["context"] = built.provider_context
            record["context_char_count"] = len(instruction) + len(built.serialized_context)
            if provider is None:
                record.update(status="prepared", history_mode="no_generated_history")
                record["elapsed_ms"] = max(0, int((monotonic() - turn_started) * 1000))
                continue
            report["calls_attempted"] += 1
            try:
                metadata = provider.generate(built)
                record.update(returned_model_version=metadata.returned_model_version,
                              usage=metadata.usage, latency_ms=metadata.latency_ms)
                answer = validate_candidate(metadata.candidate, built.context).model_dump(mode="json")
            except TutorProviderError as error:
                record.update(status="error", failure_code=error.code,
                              returned_model_version=error.returned_model_version,
                              usage=error.usage, latency_ms=error.latency_ms)
                blocked_parent = True
                if error.code in ("quota", "access", "configuration"):
                    stop_reason = error.code
            except TutoringCandidateRejected:
                record.update(status="rejected", failure_code="candidate_rejected")
                blocked_parent = True
            except Exception:
                # Preserve prior results without saving exception bodies, keys,
                # unvalidated text, or invoking a broken provider again.
                record.update(status="error", failure_code="unexpected_provider_error")
                blocked_parent = True
                stop_reason = "unexpected_provider_error"
            else:
                record.update(status="accepted", response=answer)
                history.append(accepted_exchange(
                    state, built, answer, metadata, len(history) + 1, report["prompt_version"],
                    model_id=report["model_id"],
                ))
            record["elapsed_ms"] = max(0, int((monotonic() - turn_started) * 1000))
    report["status"] = (
        "prepared" if provider is None else
        "complete" if all(t["status"] == "accepted" for t in report["turns"]) else
        "incomplete" if any(t["status"] == "accepted" for t in report["turns"]) else "error"
    )
    report["turn_counts"] = {
        status: sum(turn["status"] == status for turn in report["turns"])
        for status in ("prepared", "accepted", "rejected", "error", "skipped")
    }
    report["elapsed_ms"] = max(0, int((monotonic() - started) * 1000))
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    return report


def save_report(report, directory=RESULT_DIR):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    filename = "run_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ_") + uuid4().hex[:8] + ".json"
    path = directory / filename
    with path.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="explicitly allow Gemini API requests")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--case", action="append", dest="case_ids", help="case ID; repeat for several cases")
    selection.add_argument("--all", action="store_true", help="select all cases (request limit still applies)")
    parser.add_argument("--set", choices=("all", "original", "fresh"), default="all", dest="evaluation_set")
    parser.add_argument("--repeat", type=int, default=1, help="repeat selected conversations with fresh history")
    parser.add_argument("--max-requests", type=int, default=1)
    parser.add_argument("--output-dir", type=Path, default=RESULT_DIR)
    args = parser.parse_args(argv)
    if args.max_requests < 1:
        parser.error("--max-requests must be positive")
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    cases = json.loads(CASE_FILE.read_text(encoding="utf-8"))
    if args.evaluation_set != "all":
        cases = [case for case in cases if case.get("evaluation_set", "original") == args.evaluation_set]
    if args.case_ids:
        unknown = set(args.case_ids) - {case["id"] for case in cases}
        if unknown:
            parser.error("unknown case ID")
        cases = [case for case in cases if case["id"] in args.case_ids]
    elif not args.all:
        cases = cases[:1]
    instruction = load_system_instruction()
    # Validate every selected fixture before spending any requests.
    run_cases(cases, instruction, repetitions=args.repeat)
    provider = GeminiTutor(instruction) if args.live else None
    report = run_cases(cases, instruction, provider=provider, max_requests=args.max_requests,
                       repetitions=args.repeat)
    if args.live and isinstance(provider, provider_module.GeminiTutor):
        report["mode"] = "live"
    path = save_report(report, args.output_dir)
    print(f"{report['mode']}: {report['status']}; calls attempted: {report['calls_attempted']}; results: {path}")
    return 0 if report["status"] in ("prepared", "complete") else 1


if __name__ == "__main__":
    raise SystemExit(main())
