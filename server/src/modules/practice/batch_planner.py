"""Deterministic assignment planning from the verified learner snapshot."""

from dataclasses import dataclass

from server.src.modules.adaptation.digest import AttemptSummary, LearnerDigest, assess_proposal
from server.src.modules.adaptation.model import EvidenceSnapshot
from server.src.modules.mathematics import ProblemKind

from .batch_catalog import BatchCatalog
from .batch_model import (
    MAX_DRAFT_ROWS, BatchRowSpec, ExcludedStudent, PlanBatchRequest, PlanBatchResponse, PlanRow, StudentPlan,
)
from .learner_digest import ExcludedLearner
from .service import PracticeValidationError

TRY_BEFORE_TUTOR = "Thử tự làm trước khi dùng trợ giảng."

DIAGNOSTICS: tuple[tuple[str, ProblemKind], ...] = (
    ("linear-equation-balance", "equation"),
    ("fraction-arithmetic", "evaluate"),
    ("linear-equation-distribution", "equation"),
)


@dataclass(frozen=True)
class Target:
    skill: str
    kind: ProblemKind
    rank: int = 1
    assume_pos: bool = False
    rationale: str = ""


def latest_for_skill(history: EvidenceSnapshot, key: str) -> AttemptSummary | None:
    attempt = max(
        (attempt for attempt in history.attempts if (primary := attempt.metadata.primary_skill) is not None and primary.key == key),
        key=lambda attempt: (attempt.updated_at, attempt.id),
        default=None,
    )
    if attempt is None:
        return None
    return AttemptSummary(
        attempt.exercise_id, attempt.problem_kind, attempt.metadata.difficulty,
        attempt.assume_pos, key, attempt.updated_at,
    )


def _from_attempt(attempt: AttemptSummary, delta: int = 0, rationale: str = "") -> Target:
    return Target(
        attempt.skill_key, attempt.problem_kind, max(1, min(5, (attempt.difficulty or 2) + delta)),
        attempt.assume_pos, rationale,
    )


def _diagnostics(catalog: BatchCatalog) -> list[Target]:
    return [Target(key, kind) for key, kind in DIAGNOSTICS if catalog.supports(key, kind, False)]


def _targets(
    digest: LearnerDigest,
    history: EvidenceSnapshot,
    catalog: BatchCatalog,
    request: PlanBatchRequest,
    reviewed_successors: dict[str, tuple[str, ...]],
) -> list[Target]:
    latest = digest.latest_attempt
    valid_latest = latest and latest.skill_key and catalog.supports(latest.skill_key, latest.problem_kind, latest.assume_pos)
    if digest.segment == "support_dependent" and digest.support:
        ref = digest.support.reference
        if ref.skill_key and catalog.supports(ref.skill_key, ref.problem_kind, ref.assume_pos):
            return [_from_attempt(ref, rationale=TRY_BEFORE_TUTOR)]
    if digest.segment == "lapsed":
        for attempt in sorted(history.attempts, key=lambda item: (item.updated_at, item.id), reverse=True):
            primary = attempt.metadata.primary_skill
            key = primary.key if primary else None
            if key and catalog.supports(key, attempt.problem_kind, attempt.assume_pos):
                ref = AttemptSummary(attempt.exercise_id, attempt.problem_kind, attempt.metadata.difficulty,
                                     attempt.assume_pos, key, attempt.updated_at)
                text = "Ôn lại kỹ năng gần nhất sau thời gian gián đoạn."
                if digest.overdue:
                    text += f" Có {len(digest.overdue)} bài đang quá hạn cần tránh lặp."
                return [_from_attempt(ref, -1, text)]
    if digest.segment == "advanced" and valid_latest:
        practiced = {skill.key for attempt in history.attempts for skill in attempt.metadata.skills}
        increased = _from_attempt(latest, 1)
        for key in reviewed_successors.get(latest.skill_key, ()):
            levels = catalog.levels(key, latest.problem_kind, latest.assume_pos)
            if (key not in practiced and catalog.supports(key, latest.problem_kind, latest.assume_pos)
                    and any(level >= increased.rank for level in levels)):
                return [Target(key, latest.problem_kind, increased.rank, latest.assume_pos,
                               "Luyện kỹ năng kế tiếp theo quan hệ chương trình đã duyệt.")]
        levels = catalog.levels(latest.skill_key, latest.problem_kind, latest.assume_pos)
        return [Target(
            latest.skill_key, latest.problem_kind, max(levels, default=increased.rank), latest.assume_pos,
            "Chưa có bước kế tiếp tương thích đã duyệt. Chọn thử thách cao nhất phù hợp ở kỹ năng gần nhất."
            if levels else "Chưa có bước kế tiếp hoặc mốc tương thích. Ước lượng thử thách ở kỹ năng gần nhất.",
        )]
    if digest.segment in ("weak", "developing"):
        for gap in digest.skills:
            if not gap.errors and gap.mastery.count < 2:
                continue
            reference = latest_for_skill(history, gap.key)
            if reference and catalog.supports(gap.key, reference.problem_kind, reference.assume_pos):
                delta = -1 if digest.segment == "weak" else 0
                return [_from_attempt(reference, delta)]
            # An observed error may belong to a secondary skill.
            kinds = catalog.kinds(gap.key)
            if kinds:
                kind = latest.problem_kind if latest and latest.problem_kind in kinds else min(kinds)
                rank = (latest.difficulty or 2) if latest and latest.problem_kind == kind else 2
                return [Target(gap.key, kind, max(1, min(5, rank - (digest.segment == "weak"))))]
    diagnostics = _diagnostics(catalog)
    return diagnostics


def proposal_row(
    digest: LearnerDigest, target: Target, requested_rank: int | None, catalog: BatchCatalog,
    student_id: str, slot: int,
) -> PlanRow:
    key, kind, assume_pos = target.skill, target.kind, target.assume_pos
    if not catalog.supports(key, kind, assume_pos):
        if kind == "equation" and catalog.supports(key, kind, True):
            assume_pos = True
        else:
            raise PracticeValidationError("Kỹ năng và dạng toán không tương thích.")
    levels = catalog.levels(key, kind, assume_pos)
    rank = requested_rank or target.rank
    matched_rank = rank
    if requested_rank is None and rank not in levels:
        if digest.segment in ("weak", "lapsed"):
            matched_rank = max((level for level in levels if level <= rank), default=rank)
        elif digest.segment == "advanced":
            matched_rank = min((level for level in levels if level >= rank), default=rank)
        elif digest.segment == "developing" and rank > 1 and levels:
            matched_rank = min(levels, key=lambda level: (abs(level - rank), level))
    skill = next((item for item in digest.skills if item.key == key), None)
    error = skill.errors[0] if skill and skill.errors else None
    support = digest.segment == "support_dependent" and digest.support and digest.support.reference.skill_key == key
    signal = "support" if support else "error" if error else "mastery" if skill else "diagnostic"
    anchored = matched_rank in levels
    direct = anchored and matched_rank == rank
    assessment = assess_proposal(
        digest, skill_key=key, signal=signal, anchor="direct" if direct else "indirect" if anchored else "weak",
        error_code=error.code if error else None,
    )
    rationale = " ".join(filter(None, (assessment.rationale, target.rationale)))
    if matched_rank != rank:
        rationale += f" Dùng mốc mức {matched_rank} gần mức {rank} theo hướng ôn luyện."
    if not anchored:
        rationale += f" Chưa có mốc mức {matched_rank} cho kỹ năng và dạng toán này."
    return PlanRow(
        spec=BatchRowSpec(
            student_id=student_id, slot=slot, row_id=f"{student_id}:{slot}",
            skill_key=key, problem_kind=kind, target_difficulty=matched_rank, assume_pos=assume_pos,
            allow_no_solution=key == "linear-equation-solution-cases",
        ),
        has_difficulty_anchor=anchored, confidence=assessment.confidence, rationale=rationale, evidence=assessment.evidence,
    )


def plan_batch(
    request: PlanBatchRequest,
    learners: dict[int, LearnerDigest | ExcludedLearner],
    histories: dict[int, EvidenceSnapshot],
    catalog: BatchCatalog,
    *,
    reviewed_successors: dict[str, tuple[str, ...]] | None = None,
) -> PlanBatchResponse:
    if request.skill_key is not None and not catalog.kinds(request.skill_key):
        raise PracticeValidationError("Kỹ năng đã ngừng dùng hoặc chưa có dạng toán phù hợp.")
    excluded, specs = [], []
    if sum(isinstance(item, LearnerDigest) for item in learners.values()) * request.count_per_student > MAX_DRAFT_ROWS:
        raise PracticeValidationError("Một bản nháp tối đa 100 ô. Hãy giảm số học sinh hoặc số bài.")
    for student, digest in learners.items():
        student_id = str(student)
        if isinstance(digest, ExcludedLearner):
            excluded.append(ExcludedStudent(student_id=student_id, exclusion=digest))
            continue
        history = histories[student]
        targets = _targets(digest, history, catalog, request, reviewed_successors or {})
        if request.skill_key or request.problem_kind:
            keys = [request.skill_key] if request.skill_key else list(dict.fromkeys(
                [target.skill for target in targets] + [skill.key for skill in digest.skills] + sorted(catalog.skills)
            ))
            key = next((key for key in keys if catalog.kinds(key)
                        and (request.problem_kind is None or request.problem_kind in catalog.kinds(key))), None)
            if key is None:
                raise PracticeValidationError("Kỹ năng và dạng toán không tương thích.")
            ref = latest_for_skill(history, key)
            kind = request.problem_kind or (ref.problem_kind if ref and ref.problem_kind in catalog.kinds(key)
                                            else min(catalog.kinds(key)))
            matching = [target for target in targets if (target.skill, target.kind) == (key, kind)]
            targets = matching or [Target(key, kind, targets[0].rank if targets else 1,
                                          rationale="Dùng kỹ năng hoặc dạng toán do giáo viên chọn.")]
        if not targets:
            raise PracticeValidationError("Chưa có kỹ năng chẩn đoán đang hoạt động phù hợp.")
        rows = [
            proposal_row(digest, targets[(slot - 1) % len(targets)], request.target_difficulty, catalog, student_id, slot)
            for slot in range(1, request.count_per_student + 1)
        ]
        first = rows[0]
        specs.append(StudentPlan(
            student_id=student_id, segment=digest.segment, skill_key=first.spec.skill_key,
            problem_kind=first.spec.problem_kind, target_difficulty=first.spec.target_difficulty,
            count=request.count_per_student, confidence=first.confidence, rationale=first.rationale,
            evidence=first.evidence, rows=rows,
        ))
    return PlanBatchResponse(intent=request.intent, specs=specs, excluded=excluded)
