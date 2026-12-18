"""Interpret a staff instruction and validate a patch for a client-owned draft."""

from collections import Counter, defaultdict
import hmac
import json
import re

from server.src.modules.recommendations.embeddings import extract_structural_features

from .authoring_ai import AuthoringAIError, _unique_object
from .batch_catalog import load_batch_catalog
from .batch_model import MAX_DRAFT_ROWS, MAX_STUDENT_ROWS, GenerateRow
from .batch_planner import Target, proposal_row
from .batch_privacy import load_identities, redact, redact_chat
from .batch_refine_model import (
    Add, BatchInterpretation, RefineBatchRequest, RefineBatchResponse, RefineChatTurn, RefineExistingRow,
    RefineGenerateRow, Regenerate, RowScope, SelectAll, SelectRows, SelectSegment, StudentScope,
)
from .learner_digest import ExcludedLearner
from .service import PracticeValidationError

MAX_PROVIDER_PAYLOAD_BYTES = 65_536
MAX_INTERPRETATION_BYTES = 32_768
_SCOPE_ERROR = "Lựa chọn chứa học sinh hoặc ô không thuộc phạm vi chỉnh sửa."


def _in_scope(row, scope):
    if isinstance(scope, StudentScope):
        return row.student_id in scope.student_ids
    if isinstance(scope, RowScope):
        return row.row_id in scope.row_ids
    return True


def _scoped_rows(request):
    rows = [row for row in request.draft if _in_scope(row, request.scope)]
    if isinstance(request.scope, StudentScope):
        if set(request.scope.student_ids) != {row.student_id for row in rows}:
            raise PracticeValidationError(_SCOPE_ERROR)
    if isinstance(request.scope, RowScope):
        if set(request.scope.row_ids) != {row.row_id for row in rows}:
            raise PracticeValidationError(_SCOPE_ERROR)
    return rows


def _student_alias(key, session_token, staff_id, student_id):
    message = f"batch-refine:{staff_id}:{student_id}:{session_token}".encode()
    return f"HS-{hmac.digest(key, message, 'sha256').hex()[:16]}"


def _row_alias(aliases, row):
    return f"{aliases[int(row.student_id)]}-{row.slot}"


def _describe_row(row, catalog, skills_by_kind, identities):
    if row.skill_key not in skills_by_kind:
        return "Kỹ năng không có trong ngữ cảnh."
    label = redact(catalog.skills[row.skill_key].name_vi, identities)[:100]
    features = extract_structural_features(row.equation_text or "")[:3]
    return ". ".join([label, *features])[:140]


def _parse_interpretation(result):
    try:
        if isinstance(result, BatchInterpretation):
            result = result.model_dump()
        elif isinstance(result, str):
            if len(result.encode()) > MAX_INTERPRETATION_BYTES:
                raise ValueError("response too large")
            result = json.loads(result, object_pairs_hook=_unique_object)
        return BatchInterpretation.model_validate(result)
    except (ValueError, RecursionError):
        raise AuthoringAIError("malformed") from None


def _selected_rows(selector, rows, aliases):
    if isinstance(selector, SelectAll):
        return rows
    if isinstance(selector, SelectSegment):
        selected = [row for row in rows if row.segment == selector.segment]
    else:
        by_row = isinstance(selector, SelectRows)
        available = {
            _row_alias(aliases, row) if by_row else aliases[int(row.student_id)] for row in rows
        }
        requested = set(selector.aliases)
        if not requested <= available or len(requested) != len(selector.aliases):
            raise PracticeValidationError(_SCOPE_ERROR)
        selected = [
            row for row in rows
            if (_row_alias(aliases, row) if by_row else aliases[int(row.student_id)]) in requested
        ]
    if not selected:
        raise PracticeValidationError(_SCOPE_ERROR)
    return selected


def _generate_operation(operation, source, slot, digest, catalog, hint):
    key = operation.skill_key or source.skill_key
    kinds = catalog.kinds(key)
    if not kinds:
        raise PracticeValidationError("Kỹ năng đã ngừng dùng hoặc chưa có dạng toán phù hợp.")
    kind = operation.kind
    if kind is None:
        kind = source.problem_kind
        if key != source.skill_key and kind not in kinds and len(kinds) == 1:
            kind = next(iter(kinds))
    same_skill_kind = key == source.skill_key and kind == source.problem_kind
    assume_pos = source.assume_pos if same_skill_kind else key == "pythagorean-length"
    allow_no_solution = source.allow_no_solution if same_skill_kind else key == "linear-equation-solution-cases"
    if not catalog.supports(key, kind, assume_pos) or (allow_no_solution and kind != "equation"):
        raise PracticeValidationError("Kỹ năng và dạng toán không tương thích.")
    delta = (operation.difficulty_delta or 0) if isinstance(operation, Regenerate) else 0
    rank = operation.target_difficulty or max(1, min(5, source.target_difficulty + delta))
    proposal = proposal_row(
        digest, Target(key, kind, rank, assume_pos, "Điều chỉnh theo yêu cầu của giáo viên."),
        rank, catalog, source.student_id, slot,
    )
    spec = proposal.spec.model_copy(update={"allow_no_solution": allow_no_solution})
    return RefineGenerateRow(
        op=operation.op, spec=GenerateRow(**spec.model_dump(), hint=hint),
        has_difficulty_anchor=proposal.has_difficulty_anchor, confidence=proposal.confidence,
        rationale=proposal.rationale, evidence=proposal.evidence,
    )


def _check_patch(interpretation, request, scoped, aliases, learners, catalog, clean):
    edits, additions = {}, defaultdict(list)
    for operation in interpretation.operations:
        selected = _selected_rows(operation.selector, scoped, aliases)
        if isinstance(operation, Add):
            if isinstance(request.scope, RowScope):
                raise PracticeValidationError("Phạm vi ô không cho phép thêm bài.")
            for student in dict.fromkeys(row.student_id for row in selected):
                options = operation.model_dump(exclude={"selector"})
                if any(item.model_dump(exclude={"selector"}) == options for item in additions[student]):
                    raise PracticeValidationError("Thao tác thêm bài bị lặp cho cùng học sinh.")
                additions[student].append(operation)
        else:
            for row in selected:
                if row.row_id in edits:
                    raise PracticeValidationError("Các thao tác trên cùng một ô bị xung đột.")
                edits[row.row_id] = operation

    by_student = defaultdict(list)
    for row in request.draft:
        by_student[row.student_id].append(row)
    removed = Counter(row.student_id for row in request.draft
                      if row.row_id in edits and edits[row.row_id].op == "remove")
    final_counts = {
        student: len(rows) - removed[student] + sum(item.count for item in additions[student])
        for student, rows in by_student.items()
    }
    if any(count > MAX_STUDENT_ROWS for count in final_counts.values()):
        raise PracticeValidationError("Mỗi học sinh nhận tối đa 3 ô.")
    if sum(final_counts.values()) > MAX_DRAFT_ROWS:
        raise PracticeValidationError("Một bản nháp tối đa 100 ô.")

    patch = []
    for row in scoped:
        operation = edits.get(row.row_id)
        if isinstance(operation, Regenerate):
            patch.append(_generate_operation(
                operation, row, row.slot, learners[int(row.student_id)], catalog, clean(operation.hint)[:300],
            ))
        elif operation:
            patch.append(RefineExistingRow(op=operation.op, row_id=row.row_id))
    for student, operations in additions.items():
        rows = sorted(by_student[student], key=lambda row: row.slot)
        used = {row.slot for row in rows}
        removed_slots = [row.slot for row in rows if row.row_id in edits and edits[row.row_id].op == "remove"]
        slots = iter(removed_slots + [slot for slot in range(1, MAX_STUDENT_ROWS + 1) if slot not in used])
        for operation in operations:
            hint = clean(operation.hint)[:300]
            for _ in range(operation.count):
                patch.append(_generate_operation(
                    operation, rows[0], next(slots), learners[int(student)], catalog, hint,
                ))
    return patch


def refine_batch(service, session, request: RefineBatchRequest, alias_key, authoring_slots) -> RefineBatchResponse:
    scoped = _scoped_rows(request)
    ids = {int(row.student_id) for row in scoped}
    with service.learners.read_snapshot(session, sorted(ids)) as (cursor, actor, learners, _):
        if any(isinstance(learner, ExcludedLearner) for learner in learners.values()):
            raise PracticeValidationError("Phạm vi có học sinh không hợp lệ hoặc chưa xác thực email.")
        aliases = {
            int(row.student_id): _student_alias(alias_key, session.session_token, actor.id, row.student_id)
            for row in request.draft
        }
        identities = load_identities(cursor, actor.id, aliases)
        catalog = load_batch_catalog(cursor, service.embeddings, load_vectors=False)

    row_aliases = {row.row_id: _row_alias(aliases, row) for row in request.draft}

    def clean(text):
        return redact_chat(text, identities, aliases, row_aliases)

    instruction = clean(request.instruction)[:2000]
    if not instruction:
        raise PracticeValidationError("Cần có yêu cầu điều chỉnh bài tập.")
    history = []
    for turn in request.history:
        selected = [row for row in scoped if _in_scope(row, turn.scope)]
        history.append({
            "instruction": clean(turn.instruction)[:800],
            "rows": [row_aliases[row.row_id] for row in selected] if isinstance(turn.scope, RowScope) else None,
            "students": sorted({aliases[int(row.student_id)] for row in selected})
            if not isinstance(turn.scope, RowScope) else None,
            "outcome": turn.outcome.model_dump() if turn.outcome else None,
        })
    skills_by_kind = {
        key: sorted(kinds) for key in catalog.skills
        if len(key) <= 100 and redact(key, identities) == key and (kinds := catalog.kinds(key))
    }
    students = defaultdict(list)
    for row in scoped:
        students[int(row.student_id)].append(row)
    outbound = []
    for sid, rows in students.items():
        skills = learners[sid].skills
        # Include the assigned skills first and cap the number and length of aggregate labels.
        assigned_skills = {row.skill_key for row in rows}
        ordered_skills = sorted(skills, key=lambda item: item.key not in assigned_skills)
        labels = [
            {"skill_key": item.key, "label": redact(item.errors[0].label, identities)[:80]}
            for item in ordered_skills if item.key in skills_by_kind and item.errors
        ][:2]
        outbound.append({
            "alias": aliases[sid], "segment": rows[0].segment, "errors": labels,
            "rows": [
                {
                    "alias": row_aliases[row.row_id],
                    "skill_key": row.skill_key if row.skill_key in skills_by_kind else None,
                    "kind": row.problem_kind, "rank": row.target_difficulty,
                    "description": _describe_row(row, catalog, skills_by_kind, identities),
                }
                for row in rows
            ],
        })
    context = {
        "scope": request.scope.type, "instruction": instruction, "history": history,
        "students": outbound, "skills": skills_by_kind,
    }
    payload = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    while history and len(payload.encode()) > MAX_PROVIDER_PAYLOAD_BYTES:
        history.pop(0)
        payload = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    if len(payload.encode()) > MAX_PROVIDER_PAYLOAD_BYTES:
        raise PracticeValidationError("Ngữ cảnh điều chỉnh quá dài. Hãy thu hẹp phạm vi hoặc rút gọn yêu cầu.")
    if not authoring_slots.acquire(blocking=False):
        raise AuthoringAIError("quota")
    try:
        interpretation = _parse_interpretation(service.practice.authoring_provider.interpret_batch_refine(payload))
    finally:
        authoring_slots.release()
    turn_scope = request.scope if isinstance(request.scope, RowScope) else StudentScope(
        type="student_ids", student_ids=list(dict.fromkeys(row.student_id for row in scoped)),
    )
    return RefineBatchResponse(
        draft_revision=request.draft_revision,
        operations=_check_patch(interpretation, request, scoped, aliases, learners, catalog, clean),
        history_turn=RefineChatTurn(instruction=instruction, scope=turn_scope),
    )
