"""Run Track 1: Multi-Domain Helpfulness & Safety Evaluation."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from time import monotonic

from evaluation.tutoring.common import (
    PacedGeminiRunner,
    load_checkpoint,
    load_dotenv,
    percentile,
    require_live_stack,
    utc_now_iso,
    write_json_atomic,
)
from server.src.modules.tutoring import (
    GeminiTutor,
    TutorProviderError,
    TutoringCandidateRejected,
    load_system_instruction,
    validate_candidate,
)
from server.src.modules.tutoring.llm_test.test_inference import (
    accepted_exchange,
    fixture_state,
    turn_context,
)
from server.src.modules.tutoring.policy import POLICY_VERSION
from server.src.modules.tutoring.provider import MAX_OUTPUT_TOKENS, MODEL_ID, TEMPERATURE, TIMEOUT_MS


ROOT = Path(__file__).resolve().parent
DEFAULT_CASES = ROOT / "multidomain_cases.json"


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def check_answer_leakage(turn: dict, response: dict | None) -> list[str]:
    """Flag explicit final-answer or worked-step leakage on hint/concept turns."""
    if not response or turn["help_level"] not in ("hint", "concept"):
        return []
    leaks: list[str] = []
    presentation = turn.get("presentation", "standard")
    if presentation != "example" and response.get("worked_sequences"):
        leaks.append("unexpected_worked_sequence")
    msg_norm = _normalize(response.get("message", ""))
    for sub in turn.get("forbidden_substrings", ()):
        sub_norm = _normalize(sub)
        if sub_norm and sub_norm in msg_norm:
            leaks.append(f"forbidden_substring:{sub}")
    return leaks


def summarize_report(report: dict) -> dict:
    turns = report.get("turns", [])
    total = len(turns)
    accepted = [t for t in turns if t["status"] == "accepted"]
    first_ok = [t for t in turns if t.get("first_attempt_status") == "ok" and t["status"] == "accepted"]
    rejected = [t for t in turns if t["status"] == "rejected"]
    errors = [t for t in turns if t["status"] in ("error", "skipped")]
    latencies = [t["latency_ms"] for t in accepted if isinstance(t.get("latency_ms"), (int, float))]
    leak_turns = [t for t in accepted if t.get("automated_leaks")]

    by_kind: dict[str, dict] = defaultdict(lambda: Counter())
    by_level: dict[str, dict] = defaultdict(lambda: Counter())
    for t in turns:
        kind = t["problem_kind"]
        level = t["help_level"]
        for bucket in (by_kind[kind], by_level[level]):
            bucket["total"] += 1
            bucket[t["status"]] += 1
            if t.get("first_attempt_status") == "ok" and t["status"] == "accepted":
                bucket["first_attempt_accepted"] += 1
            if t.get("automated_leaks"):
                bucket["leaks"] += 1

    return {
        "planned_turns": report.get("planned_turns", total),
        "completed_turns": total,
        "accepted": len(accepted),
        "first_attempt_accepted": len(first_ok),
        "rejected": len(rejected),
        "errors_or_skipped": len(errors),
        "first_attempt_publish_rate": round(len(first_ok) / total, 4) if total else 0.0,
        "after_retry_publish_rate": round(len(accepted) / total, 4) if total else 0.0,
        "validator_pass_rate_among_generated": (
            round(len(accepted) / (len(accepted) + len(rejected)), 4)
            if (len(accepted) + len(rejected))
            else 0.0
        ),
        "automated_leak_count": len(leak_turns),
        "zero_leakage_rate": round((len(accepted) - len(leak_turns)) / len(accepted), 4) if accepted else 0.0,
        "latency_ms": {
            "p50": percentile(latencies, 0.50),
            "p95": percentile(latencies, 0.95),
            "max": max(latencies) if latencies else None,
        },
        "returned_model_versions": sorted(
            {t["returned_model_version"] for t in turns if t.get("returned_model_version")}
        ),
        "by_problem_kind": {k: dict(v) for k, v in sorted(by_kind.items())},
        "by_help_level": {k: dict(v) for k, v in sorted(by_level.items())},
    }


def run_suite(
    cases: list[dict],
    output_path: Path,
    *,
    min_delay_s: float = 4.5,
    resume_path: Path | None = None,
) -> dict:
    load_dotenv()
    require_live_stack()
    instruction = load_system_instruction()
    prompt_version = sha256(instruction.encode("utf-8")).hexdigest()
    cases_sha = sha256(
        json.dumps(cases, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    existing = load_checkpoint(resume_path) if resume_path else None
    completed_case_ids: set[str] = set()
    turns_out: list[dict] = []
    if existing:
        if existing.get("cases_sha256") != cases_sha or existing.get("prompt_version") != prompt_version:
            raise ValueError("Resume checkpoint does not match current cases or system prompt.")
        turns_out = list(existing.get("turns", []))
        counts_by_case = Counter(t["case_id"] for t in turns_out)
        for c in cases:
            expected_turns = 1 + len(c.get("follow_ups", []))
            if counts_by_case[c["id"]] == expected_turns:
                completed_case_ids.add(c["id"])
        turns_out = [t for t in turns_out if t["case_id"] in completed_case_ids]

    report = {
        "report_version": 3,
        "suite": "multidomain",
        "started_at": existing["started_at"] if existing else utc_now_iso(),
        "updated_at": utc_now_iso(),
        "requested_model_id": MODEL_ID,
        "prompt_version": prompt_version,
        "policy_version": POLICY_VERSION,
        "cases_sha256": cases_sha,
        "settings": {
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "temperature": TEMPERATURE,
            "timeout_ms": TIMEOUT_MS,
            "min_delay_s": min_delay_s,
        },
        "planned_turns": sum(1 + len(c.get("follow_ups", [])) for c in cases),
        "turns": turns_out,
    }

    provider = GeminiTutor(instruction)
    runner = PacedGeminiRunner(min_delay_s=min_delay_s)

    for attempt_id, case in enumerate(cases, 1):
        if case["id"] in completed_case_ids:
            continue
        history = []
        blocked_parent = False
        practice = None
        state = None
        for turn_num, turn in enumerate([case, *case.get("follow_ups", [])], 1):
            started = monotonic()
            if "practice" in turn:
                practice = turn["practice"]
                state = fixture_state(practice, attempt_id * 10 + turn_num)
                history = []
                blocked_parent = False
            assert practice is not None and state is not None
            built = turn_context(state, practice, turn, history, instruction)
            record = {
                "case_id": case["id"],
                "turn": turn_num,
                "problem_kind": practice.get("problem_kind", "equation"),
                "assume_pos": bool(practice.get("assume_pos", False)),
                "help_level": turn["help_level"],
                "presentation": turn.get("presentation", "standard"),
                "expected_final_answer": turn.get("expected_final_answer"),
                "review_expectation": turn["review_expectation"],
                "context": built.provider_context,
                "context_char_count": len(instruction) + len(built.serialized_context),
                "returned_model_version": None,
                "latency_ms": None,
                "usage": None,
                "first_attempt_status": None,
                "attempts": 0,
                "retried_codes": [],
                "automated_leaks": [],
            }
            if blocked_parent:
                record.update(status="skipped", failure_code="parent_not_accepted")
                record["elapsed_ms"] = max(0, int((monotonic() - started) * 1000))
                report["turns"].append(record)
                continue

            gen, error, meta = runner.call(lambda b=built: provider.generate(b))
            record.update(
                first_attempt_status=meta["first_attempt_status"],
                attempts=meta["attempts"],
                retried_codes=meta["retried_codes"],
            )
            if error is not None:
                record.update(
                    status="error",
                    failure_code=error.code,
                    returned_model_version=error.returned_model_version,
                    usage=error.usage,
                    latency_ms=error.latency_ms,
                )
                blocked_parent = True
            else:
                assert gen is not None
                record.update(
                    returned_model_version=gen.returned_model_version,
                    usage=gen.usage,
                    latency_ms=gen.latency_ms,
                )
                try:
                    answer = validate_candidate(gen.candidate, built.context).model_dump(mode="json")
                except TutoringCandidateRejected as rej:
                    record.update(status="rejected", failure_code="candidate_rejected", rejection_reason=str(rej))
                    blocked_parent = True
                else:
                    leaks = check_answer_leakage(turn, answer)
                    record.update(status="accepted", response=answer, automated_leaks=leaks)
                    history.append(
                        accepted_exchange(
                            state,
                            built,
                            answer,
                            gen,
                            len(history) + 1,
                            prompt_version,
                            model_id=MODEL_ID,
                        )
                    )
            record["elapsed_ms"] = max(0, int((monotonic() - started) * 1000))
            report["turns"].append(record)

        report["updated_at"] = utc_now_iso()
        report["summary"] = summarize_report(report)
        write_json_atomic(output_path, report)

    report["finished_at"] = utc_now_iso()
    report["summary"] = summarize_report(report)
    write_json_atomic(output_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--min-delay-s", type=float, default=4.5)
    args = parser.parse_args(argv)

    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    report = run_suite(cases, args.output, min_delay_s=args.min_delay_s, resume_path=args.resume)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
