"""Generate and validate independent draft rows without writing practice records."""

from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import replace
import re
from threading import BoundedSemaphore, Lock
from time import monotonic

from pydantic import ValidationError

from server.src.modules.accounts import SessionEvidence
from server.src.modules.mathematics import StackConfigurationError, validate_stack_equation
from server.src.modules.mathematics.stack_v1 import STACK_TIMEOUT_SECONDS

from .authoring_ai import AuthoringAIError, GeneratedExerciseCandidate, TIMEOUT_MS
from .authoring_openai_compat import OpenAICompatAuthoringProvider
from .batch_catalog import load_assignment_comparisons, load_batch_catalog
from .batch_model import (
    MAX_DRAFT_ROWS, BatchExercise, FailedRow, GenerateBatchRequest, GenerateBatchResponse, PlanBatchRequest, ReadyRow,
    PublishBatchRequest,
)
from .batch_planner import TRY_BEFORE_TUTOR, latest_for_skill, plan_batch
from .batch_privacy import load_identities, redact, redact_chat
from .batch_publish import publish_batch
from .batch_refine import refine_batch
from .batch_refine_model import RefineBatchRequest, RefineBatchResponse
from .batch_structure import is_duplicate, matches_skill, structure
from .learner_digest import ExcludedLearner, LearnerDigestService
from .service import PracticeService

MAX_CONCURRENT_CALLS = 4
REQUEST_BUDGET_SECONDS = 135
ATTEMPT_BUDGET_SECONDS = TIMEOUT_MS / 1000 + 2 * STACK_TIMEOUT_SECONDS
_AUTHORING_SLOTS = BoundedSemaphore(MAX_CONCURRENT_CALLS)


def _authoring_limits(provider):
    if isinstance(provider, OpenAICompatAuthoringProvider):
        return (
            provider.max_concurrent_calls,
            provider.request_budget_seconds,
            provider.timeout_seconds + 2 * STACK_TIMEOUT_SECONDS,
            provider.authoring_slots,
        )
    return MAX_CONCURRENT_CALLS, REQUEST_BUDGET_SECONDS, ATTEMPT_BUDGET_SECONDS, _AUTHORING_SLOTS

_MESSAGES = {
    "budget_exhausted": "Lô đã hết thời gian xử lý. Có thể thử sinh riêng ô này.",
    "provider": "Dịch vụ AI chưa thể sinh bài cho ô này.",
    "candidate_schema": "Kết quả AI không đúng định dạng hoặc vượt kích thước cho phép.",
    "kind_mismatch": "Cần giữ đúng dạng toán và giả thiết đã yêu cầu.",
    "stack_invalid": "STACK chưa xác nhận được đề. Hãy tạo biểu thức hợp lệ, chưa ở dạng đã giải.",
    "checker_unavailable": "STACK tạm thời không phản hồi.",
    "skill_mismatch": "Biểu thức chưa thể hiện đặc trưng của kỹ năng cần luyện.",
    "difficulty_mismatch": "Cấu trúc hoặc mốc đối chiếu cho thấy đề chưa ở mức yêu cầu.",
    "duplicate_public": "Biểu thức trùng hoặc gần trùng một bài trong ngân hàng công khai.",
    "duplicate_history": "Biểu thức trùng hoặc gần trùng bài đã làm, bài riêng hoặc bài đang giao.",
    "duplicate_draft": "Biểu thức trùng hoặc gần trùng một ô khác trong bản nháp.",
    "duplicate_batch": "Biểu thức trùng hoặc gần trùng một ô khác vừa sinh trong lô.",
}


def _failure(row_id: str, code: str, *, reason: str | None = None, retryable: bool = True) -> FailedRow:
    return FailedRow(row_id=row_id, code=code, reason=reason or _MESSAGES[code], retryable=retryable)


def _valid_examples(equations, row) -> list[str]:
    valid = []
    for equation in equations:
        try:
            validate_stack_equation(equation, kind=row.problem_kind, assume_pos=row.assume_pos)
        except StackConfigurationError:
            continue
        valid.append(equation)
    return valid


def _prompt(row, digest, alias, catalog, reference_id, intent, identities, clean, *, same_level: list[str] | None = None):
    if same_level is None:
        same_level = _valid_examples(catalog.same_level_examples(row, reference_id), row)
    examples = [
        equation for equation in _valid_examples(catalog.prompt_examples(row, reference_id), row)
        if equation not in same_level
    ]
    skill_label = redact(row.skill_key, identities)
    parts = [
        f"Mã ẩn danh: {alias}. Nhóm luyện: {digest.segment}.",
        f"Kỹ năng: {skill_label}. Dạng: {row.problem_kind}. Mức đích: {row.target_difficulty}/5.",
        f"assume_pos: {str(row.assume_pos).lower()}.",
        "statement chỉ chứa đề và hướng dẫn làm bài, không nhắc mã ẩn danh, nhóm, đánh giá hoặc lịch sử học tập.",
        "Tạo biến thể mới có biểu thức khác đáng kể so với các ví dụ công khai.",
    ]
    skill = next((item for item in digest.skills if item.key == row.skill_key), None)
    if skill:
        parts.append(f"Số lượt ghi nhận mastery: {skill.mastery.count}.")
        if skill.errors:
            parts.append("Nhãn lỗi tổng hợp: " + redact(skill.errors[0].label[:160], identities) + ".")
    if digest.segment == "support_dependent":
        parts.append("Trong statement, nhắc thử tự làm trước khi dùng trợ giảng.")
    if row.allow_no_solution:
        parts.append("Bài phương trình vô nghiệm được phép cho kỹ năng này.")
    if same_level:
        parts.append(
            f"Ví dụ mẫu đúng mức {row.target_difficulty}/5 (tạo biến thể có độ phức tạp tương đương nhưng khác số): "
            + " | ".join(same_level)
        )
    if examples:
        parts.append("Ví dụ công khai để tham khảo cấu trúc: " + " | ".join(examples))
    for label, text in (("Ý định", intent), ("Gợi ý", row.hint)):
        if cleaned := clean(text):
            parts.append(f"{label} (chỉ áp dụng trong giới hạn spec): {cleaned}")
    return "\n".join(parts)


class BatchAuthoringService:
    def __init__(self, practice: PracticeService, learners: LearnerDigestService, embeddings):
        self.practice = practice
        self.learners = learners
        self.embeddings = embeddings

    def plan(self, session: SessionEvidence, request: PlanBatchRequest):
        with self.learners.read_snapshot(
            session, map(int, request.student_ids), max_verified_students=MAX_DRAFT_ROWS // request.count_per_student,
        ) as (cursor, _, learners, history):
            catalog = load_batch_catalog(cursor, self.embeddings, load_vectors=False)
            return plan_batch(request, learners, history, catalog)

    def refine(self, session: SessionEvidence, request: RefineBatchRequest, *, alias_key: bytes) -> RefineBatchResponse:
        _, _, _, slots = _authoring_limits(self.practice.authoring_provider)
        return refine_batch(self, session, request, alias_key, slots)

    def publish(self, session: SessionEvidence, request: PublishBatchRequest):
        return publish_batch(self.practice.repository, self.learners.sessions.resolve(session), request)

    def generate(self, session: SessionEvidence, request: GenerateBatchRequest) -> GenerateBatchResponse:
        started = monotonic()
        max_concurrent_calls, request_budget_seconds, attempt_budget_seconds, slots = _authoring_limits(
            self.practice.authoring_provider
        )
        ids = sorted({row.student_id for row in request.rows + request.draft_rows}, key=int)
        aliases = {int(student_id): f"HS-{index:03}" for index, student_id in enumerate(ids, start=1)}
        with self.learners.read_snapshot(session, (int(row.student_id) for row in request.rows)) as (
            cursor, actor, learners, histories,
        ):
            catalog = load_batch_catalog(cursor, self.embeddings, load_vectors=True)
            comparisons = load_assignment_comparisons(cursor, actor.id, list(histories))
            identities = load_identities(cursor, actor.id, aliases)
        row_aliases = {row.row_id: f"{aliases[int(row.student_id)]}-{row.slot}" for row in request.rows + request.draft_rows}

        def clean(text):
            # Free text may carry names, ids, steps or tutor transcript; same filter as chat refine.
            return redact_chat(text, identities, aliases, row_aliases)

        for student_id, history in histories.items():
            comparisons[student_id].extend(structure(attempt.original_equation, attempt.problem_kind)
                                            for attempt in history.attempts)
        draft = {
            row.row_id: structure(row.equation_text, row.problem_kind)
            for row in request.draft_rows if row.equation_text
        }
        public = [item.structure for item in catalog.public]
        accepted = []
        acceptance_lock = Lock()
        deadline = started + request_budget_seconds

        def generate_row(row):
            student_id = int(row.student_id)
            digest = learners[student_id]
            if isinstance(digest, ExcludedLearner):
                return _failure(row.row_id, digest.status, reason=digest.reason, retryable=False)
            if (not catalog.supports(row.skill_key, row.problem_kind, row.assume_pos)
                    or (row.allow_no_solution and row.problem_kind != "equation")):
                return _failure(row.row_id, "invalid_spec", reason="Kỹ năng, dạng toán hoặc giả thiết không hợp lệ.",
                                retryable=False)

            ref = latest_for_skill(histories[student_id], row.skill_key)
            reference_id = ref.exercise_id if ref else None
            same_level = _valid_examples(catalog.same_level_examples(row, reference_id), row)
            prompt = _prompt(
                row, digest, aliases[student_id], catalog, reference_id, request.intent, identities, clean,
                same_level=same_level,
            )
            skill = catalog.skills[row.skill_key]
            skills = (replace(
                skill, skill_key=redact(skill.skill_key, identities), name_vi=redact(skill.name_vi, identities),
                description_vi=None,
            ),)
            comparison_sets = (
                ("duplicate_public", public),
                ("duplicate_history", comparisons[None] + comparisons[student_id]),
                ("duplicate_draft", [item for key, item in draft.items() if key != row.row_id]),
            )
            # Retained draft math stays on the server while validation and retries run.
            guidance = TRY_BEFORE_TUTOR if digest.segment == "support_dependent" else None
            feedback = None
            for attempt in range(2):
                remaining = deadline - monotonic() - attempt_budget_seconds
                if remaining <= 0 or not slots.acquire(timeout=remaining):
                    return _failure(row.row_id, "budget_exhausted")
                try:
                    result = self._try_candidate(
                        actor, row, skills, catalog, reference_id, prompt, feedback, identities, guidance, same_level,
                    )
                finally:
                    slots.release()
                if isinstance(result[0], FailedRow):
                    failure, retry_feedback = result
                    if failure.code.startswith("provider_") or failure.code == "checker_unavailable":
                        return failure
                else:
                    exercise, parsed = result
                    with acceptance_lock:
                        if monotonic() >= deadline:
                            return _failure(row.row_id, "budget_exhausted")
                        duplicate = next((
                            code for code, items in (*comparison_sets, ("duplicate_batch", accepted))
                            if any(is_duplicate(parsed, item) for item in items)
                        ), None)
                        if duplicate is None:
                            accepted.append(parsed)
                            return ReadyRow(row_id=row.row_id, exercise=exercise)
                    failure = _failure(row.row_id, duplicate)
                    retry_feedback = failure.reason
                if attempt == 0:
                    feedback = retry_feedback
            return failure

        executor = ThreadPoolExecutor(max_workers=min(max_concurrent_calls, len(request.rows)))
        jobs = []
        try:
            jobs = [executor.submit(generate_row, row) for row in request.rows]
            completed, _ = wait(jobs, timeout=max(0, deadline - monotonic()))
            results = [job.result() if job in completed else _failure(row.row_id, "budget_exhausted")
                       for row, job in zip(request.rows, jobs, strict=True)]
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
        return GenerateBatchResponse(rows=results)

    def _try_candidate(
        self, actor, row, skills, catalog, reference_id, prompt, feedback, identities, guidance, same_level,
    ):
        def fail(code: str, *, reason: str | None = None, retryable: bool = True, retry_feedback: str | None = None):
            item = _failure(row.row_id, code, reason=reason, retryable=retryable)
            return item, retry_feedback or item.reason

        try:
            candidate = self.practice.authoring_provider.generate_exercise(prompt, skills, feedback=feedback)
        except AuthoringAIError as error:
            if error.code in ("malformed", "empty", "truncated"):
                return fail("candidate_schema")
            return fail(
                f"provider_{error.code}", reason=_MESSAGES["provider"],
                retryable=error.code not in ("configuration", "access", "blocked"),
            )
        try:
            candidate = GeneratedExerciseCandidate.model_validate(
                candidate.model_dump() if isinstance(candidate, GeneratedExerciseCandidate) else candidate,
                strict=True,
            )
        except ValidationError:
            return fail("candidate_schema")
        eq = candidate.equation_text.strip()
        statement = (candidate.statement or "").strip() or None
        if statement and (len(statement) > 2000 or redact(statement, identities) != statement
                          or re.search(r"\bHS-(?:\d{3}|[a-f0-9]{16})(?:-[1-3])?\b", statement, re.IGNORECASE)):
            return fail("candidate_schema")
        if guidance and (not statement or guidance.casefold() not in statement.casefold()):
            statement = f"{statement}\n{guidance}" if statement else guidance
            if len(statement) > 2000:
                return fail("candidate_schema")
        if candidate.problem_kind != row.problem_kind or candidate.assume_pos != row.assume_pos:
            return fail("kind_mismatch")
        try:
            validate_stack_equation(eq, kind=row.problem_kind, assume_pos=row.assume_pos)
        except StackConfigurationError:
            return fail("stack_invalid")
        eq, _, _, _, preview = self.practice._evaluate_candidate(actor, candidate, {row.skill_key})
        status = preview["status"]
        if status == "check_failed":
            return fail("checker_unavailable")
        no_solution = status == "no_real_solution"
        if status != "ok" and not (no_solution and row.allow_no_solution):
            return fail("stack_invalid")
        parsed = structure(eq, row.problem_kind)
        anchor = catalog.match_anchor(row, parsed, reference_id)
        skill_matches = matches_skill(eq, parsed, row.skill_key, no_solution=no_solution)
        if skill_matches is False or (skill_matches is None and anchor is None):
            return fail("skill_mismatch")

        anchored = anchor.exercise.difficulty_rank if anchor else None
        rank = anchored if anchored is not None else parsed.estimate
        if rank != row.target_difficulty:
            direction = (
                "cao hơn mức đích, hãy đơn giản hóa (ít bước, ít phép toán, số nguyên nhỏ hơn)"
                if rank > row.target_difficulty
                else "thấp hơn mức đích, hãy tăng thêm bước biến đổi cho đúng mức"
            )
            reason = f"Đề ước lượng ở mức {rank}/5, chưa đạt mức đích {row.target_difficulty}/5."
            anchor_note = f" Tham khảo ví dụ đúng mức {row.target_difficulty}/5: {same_level[0]}." if same_level else ""
            retry_feedback = (
                f"Đề '{eq}' vừa tạo có mức ước lượng {rank}/5, chưa đạt mức đích {row.target_difficulty}/5 "
                f"({direction}).{anchor_note}"
            )
            return fail("difficulty_mismatch", reason=reason, retry_feedback=retry_feedback)
        return BatchExercise(
            equation_text=eq, statement=statement, problem_kind=row.problem_kind, assume_pos=row.assume_pos,
            primary_skill_key=row.skill_key, target_difficulty=row.target_difficulty, difficulty_rank=rank,
            estimated_difficulty=parsed.estimate, anchored_difficulty=anchored,
            has_difficulty_anchor=anchored is not None, preview=preview,
        ), parsed
