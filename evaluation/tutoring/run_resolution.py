"""Run Track 2: Closed-Loop STACK-Verified Problem-Resolution Benchmark."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import os
from uuid import uuid4

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field

from evaluation.tutoring.common import (
    PacedGeminiRunner,
    load_checkpoint,
    load_dotenv,
    require_live_stack,
    utc_now_iso,
    write_json_atomic,
)
from server.src.modules.mathematics import check_stack_step, stack_feedback
from server.src.modules.practice.model import AttemptState, PathCheck, StepRevision
from server.src.modules.practice.path import evaluate_path
from server.src.modules.tutoring import (
    GeminiTutor,
    TutorProviderError,
    TutoringCandidateRejected,
    TutoringRequest,
    build_context,
    load_system_instruction,
    validate_candidate,
)
from server.src.modules.tutoring.llm_test.test_inference import accepted_exchange
from server.src.modules.tutoring.policy import POLICY_VERSION
from server.src.modules.tutoring.provider import MODEL_ID


ROOT = Path(__file__).resolve().parent
DEFAULT_CASES = ROOT / "resolution_cases.json"
STEP_BY_STEP_KINDS = frozenset({"equation", "evaluate", "expand", "factor", "prime_factor"})
MAX_TURNS = 3


class StudentMove(BaseModel):
    next_step: str = Field(min_length=1, max_length=256)
    question: str = Field(min_length=1, max_length=500)


STUDENT_SYSTEM_PROMPT = """Bạn đang đóng vai một học sinh trung học Việt Nam đang làm bài tập toán trên hệ thống MathCDT (dùng cú pháp Maxima/STACK).
Quy tắc bắt buộc:
1. Bạn bắt đầu từ một lỗi sai cụ thể (misconception). Bạn KHÔNG tự động biết đáp án đúng.
2. Trong chế độ CHỈ CÓ CHECKER (không có gia sư): bạn chỉ biết bước vừa nộp bị báo sai chung chung ("Bước biến đổi chưa đúng."), không biết sai ở đâu. Hãy phản ứng như một học sinh thật đang thử đoán/sửa một cách tự nhiên dựa trên hiểu nhầm ban đầu (có thể vẫn sai hoặc thử sửa một chi tiết khác, không tự nhiên sửa đúng ngay chỉ vì hệ thống báo sai trừ khi hiểu nhầm rất rõ ràng).
3. Trong chế độ CÓ GIA SƯ AI: hãy đọc kỹ lời giải thích/gợi ý (và worked_sequences nếu có) của gia sư để sửa lỗi của mình theo đúng cú pháp Maxima (dùng `*` tường minh như `2*x`, `^` cho lũy thừa, `sqrt(...)`, `binomial(n,k)`, `union(...)`, `intersection(...)`, vectơ `[a,b]`, nguyên hàm nhớ `+ c`).
4. Chỉ trả về JSON với 2 trường:
   - `next_step`: biểu thức/phương trình Maxima cho bước tiếp theo hoặc bước sửa.
   - `question`: câu hỏi ngắn bằng tiếng Việt gửi gia sư nếu cần hỏi thêm.
"""


class StudentSimulator:
    def __init__(self, model_id: str = MODEL_ID):
        self.model_id = model_id

    def next_move(self, payload: dict) -> StudentMove:
        key = (os.environ.get("GEMINI_API_KEY") or "").strip()
        if not key:
            raise TutorProviderError("configuration")
        try:
            with genai.Client(
                api_key=key,
                vertexai=False,
                enterprise=False,
                http_options=types.HttpOptions(
                    timeout=60_000, retry_options=types.HttpRetryOptions(attempts=1)
                ),
            ) as client:
                response = client.models.generate_content(
                    model=self.model_id,
                    contents=json.dumps(payload, ensure_ascii=False),
                    config=types.GenerateContentConfig(
                        system_instruction=STUDENT_SYSTEM_PROMPT,
                        temperature=0.2,
                        max_output_tokens=512,
                        candidate_count=1,
                        response_modalities=["TEXT"],
                        response_mime_type="application/json",
                        response_json_schema=StudentMove.model_json_schema(),
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                    ),
                )
        except errors.APIError as error:
            code = {408: "timeout", 504: "timeout", 429: "quota", 401: "access", 403: "access", 404: "access"}.get(
                error.code, "provider_error"
            )
            raise TutorProviderError(code) from None
        except Exception:
            raise TutorProviderError("provider_error") from None

        text = "".join(
            p.text for p in (response.candidates[0].content.parts if response.candidates else []) if p.text and not p.thought
        )
        try:
            return StudentMove.model_validate_json(text)
        except Exception:
            raise TutorProviderError("malformed") from None


def preflight_verify_cases(cases: list[dict]) -> None:
    """Verify every resolution case against live STACK before spending Gemini calls."""
    for case in cases:
        wrong = check_stack_step(
            case["original"], (), case["initial_wrong"], kind=case["kind"], assume_pos=case["assume_pos"]
        )
        if wrong.status != "invalid":
            raise RuntimeError(f"Case {case['id']} initial_wrong expected invalid, got {wrong}")
        right = check_stack_step(
            case["original"], (), case["reference_correct"], kind=case["kind"], assume_pos=case["assume_pos"]
        )
        if right.status != "valid" or not right.terminal:
            raise RuntimeError(f"Case {case['id']} reference_correct expected valid+terminal, got {right}")


def _build_state(case: dict, steps: list[StepRevision], checks: list[PathCheck], version: int) -> AttemptState:
    path = evaluate_path(steps, checks)
    return AttemptState(
        id=1,
        original_equation=case["original"],
        state_version=version,
        completed=path.completed,
        steps=tuple(steps),
        checks=tuple(checks),
        current_path=path,
        problem_kind=case["kind"],
        assume_pos=bool(case["assume_pos"]),
    )


def run_episode(
    case: dict,
    arm: str,
    *,
    tutor: GeminiTutor | None,
    instruction: str,
    prompt_version: str,
    student: StudentSimulator,
    runner: PacedGeminiRunner,
) -> dict:
    """Run one problem episode (up to MAX_TURNS revisions) under checker_only or ai_tutor."""
    init_grade = check_stack_step(
        case["original"], (), case["initial_wrong"], kind=case["kind"], assume_pos=case["assume_pos"]
    )
    steps: list[StepRevision] = [StepRevision(1, 1, 1, case["initial_wrong"])]
    checks: list[PathCheck] = [
        PathCheck(1, 1, None, init_grade.status, stack_feedback(init_grade.status), is_terminal=init_grade.terminal)
    ]
    state = _build_state(case, steps, checks, version=1)
    history = []
    turns_log: list[dict] = []
    next_id = 2
    tutor_accepted = 0
    tutor_rejected = 0
    tutor_errors = 0

    resolved = False
    resolved_turn: int | None = None
    student_question = "Em làm bước này sao hệ thống báo chưa đúng ạ? Giúp em sửa lại với."

    for turn in range(1, MAX_TURNS + 1):
        current_steps = state.current_path.steps
        current_checks = state.current_path.checks
        latest_step = current_steps[-1]
        latest_check = current_checks[-1]
        assert latest_check is not None

        tutor_entry: dict | None = None
        if arm == "ai_tutor":
            assert tutor is not None
            if latest_check.outcome == "valid" and not latest_check.is_terminal:
                help_level = "worked_step" if (turn == MAX_TURNS and case["kind"] in STEP_BY_STEP_KINDS) else "hint"
                question = "Bước này đúng rồi nhưng chưa xong, em làm gì tiếp theo ạ?"
            else:
                if turn < MAX_TURNS:
                    help_level = "hint"
                else:
                    help_level = "worked_step" if case["kind"] in STEP_BY_STEP_KINDS else "concept"
                question = student_question

            req = TutoringRequest(
                selected_step_id=latest_step.id,
                question=question,
                reasoning=None,
                help_level=help_level,
                presentation="standard",
                expected_state_version=state.state_version,
                client_request_key=uuid4(),
                parent_exchange_id=history[-1].id if history else None,
            )
            built = build_context(state, req, tuple(history), system_instruction=instruction)
            gen, err, meta = runner.call(lambda b=built: tutor.generate(b))
            tutor_entry = {
                "help_level": help_level,
                "question": question,
                "first_attempt_status": meta["first_attempt_status"],
                "attempts": meta["attempts"],
            }
            if err is not None:
                tutor_errors += 1
                tutor_entry.update(status="error", failure_code=err.code)
                feedback_for_student = f"Gia sư tạm thời gặp lỗi ({err.code}). Phản hồi hệ thống: {latest_check.feedback}"
            else:
                assert gen is not None
                tutor_entry["returned_model_version"] = gen.returned_model_version
                tutor_entry["latency_ms"] = gen.latency_ms
                try:
                    answer = validate_candidate(gen.candidate, built.context).model_dump(mode="json")
                except TutoringCandidateRejected as rej:
                    tutor_rejected += 1
                    tutor_entry.update(status="rejected", rejection_reason=str(rej))
                    feedback_for_student = f"Phản hồi hệ thống: {latest_check.feedback}"
                else:
                    tutor_accepted += 1
                    tutor_entry.update(status="accepted", response=answer)
                    history.append(
                        accepted_exchange(
                            state, built, answer, gen, len(history) + 1, prompt_version, model_id=MODEL_ID
                        )
                    )
                    feedback_for_student = {
                        "tutor_message": answer["message"],
                        "worked_sequences": answer["worked_sequences"],
                    }
        else:
            feedback_for_student = latest_check.feedback

        student_payload = {
            "mode": "AI_TUTOR" if arm == "ai_tutor" else "CHECKER_ONLY",
            "problem_kind": case["kind"],
            "original_problem": case["original"],
            "initial_misconception": case["misconception_vi"],
            "current_path": [s.equation_text for s in current_steps],
            "latest_step_submitted": latest_step.equation_text,
            "latest_checker_status": latest_check.outcome,
            "latest_checker_terminal": latest_check.is_terminal,
            "feedback_shown_to_student": feedback_for_student,
            "turn": turn,
        }
        move, s_err, _ = runner.call(lambda p=student_payload: student.next_move(p))
        if s_err is not None or move is None:
            turns_log.append(
                {
                    "turn": turn,
                    "tutor": tutor_entry,
                    "student_error": s_err.code if s_err else "unknown",
                }
            )
            break

        submitted = move.next_step.strip()
        student_question = move.question.strip()

        # If latest step was valid non-terminal (step-by-step intermediate progress), append next step;
        # otherwise revise the latest invalid/unsupported step at its position.
        if latest_check.outcome == "valid" and not latest_check.is_terminal and case["kind"] in STEP_BY_STEP_KINDS:
            pos = latest_step.position + 1
            rev = 1
            prior = [s.equation_text for s in current_steps]
            pred_id = latest_step.id
        else:
            pos = latest_step.position
            rev = latest_step.revision_number + 1
            prior = [s.equation_text for s in current_steps[:-1]]
            pred_id = current_steps[-2].id if len(current_steps) >= 2 else None

        try:
            grade = check_stack_step(
                case["original"], prior, submitted, kind=case["kind"], assume_pos=case["assume_pos"]
            )
            status = grade.status
            terminal = grade.terminal
        except Exception:
            status = "check_failed"
            terminal = False

        new_step = StepRevision(next_id, pos, rev, submitted)
        new_check = PathCheck(
            next_id, new_step.id, pred_id, status, stack_feedback(status), is_terminal=(status == "valid" and terminal)
        )
        next_id += 1
        steps.append(new_step)
        checks.append(new_check)
        state = _build_state(case, steps, checks, version=state.state_version + 1)

        turns_log.append(
            {
                "turn": turn,
                "tutor": tutor_entry,
                "student_submission": submitted,
                "student_followup_question": student_question,
                "stack_status": status,
                "stack_terminal": bool(status == "valid" and terminal),
            }
        )
        if status == "valid" and terminal:
            resolved = True
            resolved_turn = turn
            break

    return {
        "case_id": case["id"],
        "kind": case["kind"],
        "original": case["original"],
        "initial_wrong": case["initial_wrong"],
        "arm": arm,
        "resolved": resolved,
        "resolved_turn": resolved_turn,
        "turns_taken": len(turns_log),
        "tutor_accepted": tutor_accepted,
        "tutor_rejected": tutor_rejected,
        "tutor_errors": tutor_errors,
        "turns": turns_log,
    }


def summarize_resolution(episodes_by_arm: dict[str, list[dict]]) -> dict:
    summary: dict[str, dict] = {}
    for arm, episodes in episodes_by_arm.items():
        total = len(episodes)
        resolved = [e for e in episodes if e["resolved"]]
        first_hint = [e for e in resolved if e["resolved_turn"] == 1]
        by_kind: dict[str, dict] = defaultdict(lambda: Counter())
        step_total = step_res = final_total = final_res = 0
        for e in episodes:
            k = e["kind"]
            by_kind[k]["total"] += 1
            by_kind[k]["resolved"] += int(e["resolved"])
            if k in STEP_BY_STEP_KINDS:
                step_total += 1
                step_res += int(e["resolved"])
            else:
                final_total += 1
                final_res += int(e["resolved"])
        summary[arm] = {
            "total": total,
            "resolved": len(resolved),
            "resolution_rate": round(len(resolved) / total, 4) if total else 0.0,
            "first_turn_resolved": len(first_hint),
            "first_turn_recovery_rate": round(len(first_hint) / total, 4) if total else 0.0,
            "mean_turns_when_resolved": (
                round(sum(e["resolved_turn"] for e in resolved) / len(resolved), 2) if resolved else None
            ),
            "step_by_step_resolved": f"{step_res}/{step_total}",
            "final_answer_resolved": f"{final_res}/{final_total}",
            "tutor_accepted": sum(e["tutor_accepted"] for e in episodes),
            "tutor_rejected": sum(e["tutor_rejected"] for e in episodes),
            "tutor_errors": sum(e["tutor_errors"] for e in episodes),
            "by_kind": {k: dict(v) for k, v in sorted(by_kind.items())},
        }
    if "ai_tutor" in summary and "checker_only" in summary:
        summary["comparison"] = {
            "resolution_rate_lift": round(
                summary["ai_tutor"]["resolution_rate"] - summary["checker_only"]["resolution_rate"], 4
            ),
            "resolved_delta": summary["ai_tutor"]["resolved"] - summary["checker_only"]["resolved"],
        }
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--arm", choices=("both", "checker_only", "ai_tutor"), default="both")
    parser.add_argument("--control-from", type=Path, default=None, help="Reuse checker_only arm from a baseline JSON")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--min-delay-s", type=float, default=4.5)
    args = parser.parse_args(argv)

    load_dotenv()
    require_live_stack()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    preflight_verify_cases(cases)

    instruction = load_system_instruction()
    prompt_version = sha256(instruction.encode("utf-8")).hexdigest()
    cases_sha = sha256(
        json.dumps(cases, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    arms_to_run = ["checker_only", "ai_tutor"] if args.arm == "both" else [args.arm]
    episodes_by_arm: dict[str, list[dict]] = {}
    if args.control_from is not None:
        ctrl = json.loads(args.control_from.read_text(encoding="utf-8"))
        if "checker_only" in ctrl.get("arms", {}):
            episodes_by_arm["checker_only"] = ctrl["arms"]["checker_only"]

    existing = load_checkpoint(args.resume) if args.resume else None
    if existing:
        for arm_name, ep_list in existing.get("arms", {}).items():
            episodes_by_arm[arm_name] = list(ep_list)

    report = {
        "report_version": 1,
        "suite": "resolution",
        "started_at": existing["started_at"] if existing else utc_now_iso(),
        "updated_at": utc_now_iso(),
        "requested_model_id": MODEL_ID,
        "student_model_id": MODEL_ID,
        "prompt_version": prompt_version,
        "policy_version": POLICY_VERSION,
        "cases_sha256": cases_sha,
        "max_turns": MAX_TURNS,
        "arms": episodes_by_arm,
    }

    tutor = GeminiTutor(instruction)
    student = StudentSimulator(MODEL_ID)
    runner = PacedGeminiRunner(min_delay_s=args.min_delay_s)

    for arm in arms_to_run:
        done_ids = {e["case_id"] for e in episodes_by_arm.get(arm, [])}
        arm_list = episodes_by_arm.setdefault(arm, [])
        for case in cases:
            if case["id"] in done_ids:
                continue
            ep = run_episode(
                case,
                arm,
                tutor=tutor if arm == "ai_tutor" else None,
                instruction=instruction,
                prompt_version=prompt_version,
                student=student,
                runner=runner,
            )
            arm_list.append(ep)
            report["updated_at"] = utc_now_iso()
            report["summary"] = summarize_resolution(episodes_by_arm)
            write_json_atomic(args.output, report)

    report["finished_at"] = utc_now_iso()
    report["summary"] = summarize_resolution(episodes_by_arm)
    write_json_atomic(args.output, report)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
