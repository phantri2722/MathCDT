"use client";

import { ApiError, apiRequest } from "@/shared/api/client";
import type { ProblemKind, StackPreview } from "@/shared/learning/types";

const MAX_CHAT_TURNS = 6;
export const MAX_DRAFT_ROWS = 100;
export const MAX_BATCH_STUDENTS = 5;

export type Rank = 1 | 2 | 3 | 4 | 5;
export type Segment = "cold_start" | "lapsed" | "support_dependent" | "weak" | "advanced" | "developing";

export type RefineScope =
  | { type: "all" }
  | { type: "student_ids"; student_ids: string[] }
  | { type: "row_ids"; row_ids: string[] };

interface ChatTurn {
  instruction: string;
  scope: RefineScope;
  outcome?: { regenerated: number; added: number; removed: number; failed: number } | null;
}

export interface DraftSpec {
  row_id: string;
  student_id: string;
  slot: 1 | 2 | 3;
  skill_key: string;
  problem_kind: ProblemKind;
  target_difficulty: Rank;
  assume_pos: boolean;
  allow_no_solution: boolean;
}

export interface Proposal {
  spec: DraftSpec;
  has_difficulty_anchor: boolean;
  confidence: "low" | "medium" | "high";
  rationale: string;
  evidence: {
    skill_key: string | null;
    sample_count: number;
    reason_code: string;
    error_code: string | null;
    error_label: string | null;
  };
}

export interface BatchExercise {
  equation_text: string;
  problem_kind: ProblemKind;
  assume_pos: boolean;
  statement: string | null;
  primary_skill_key: string;
  target_difficulty: Rank;
  difficulty_rank: Rank;
  estimated_difficulty: Rank;
  anchored_difficulty: Rank | null;
  has_difficulty_anchor: boolean;
  preview: StackPreview;
}

export interface BatchDraftRow extends Proposal {
  segment: Segment;
  exercise?: BatchExercise;
}

export interface BatchDraft {
  draft_revision: string;
  rows: BatchDraftRow[];
  history: ChatTurn[];
}

type GenerationEdit = Proposal & { op: "regenerate" | "add"; spec: DraftSpec & { hint: string } };

interface Patch {
  draft_revision: string;
  operations: (GenerationEdit | { op: "keep" | "remove"; row_id: string })[];
  history_turn: ChatTurn;
}

export interface GenerationFailure {
  row_id: string;
  status: "error";
  code: string;
  reason: string;
  retryable: boolean;
}

export type GenerationResult = GenerationFailure | { row_id: string; status: "ready"; exercise: BatchExercise };

interface StudentEdits {
  remove: string[];
  generate: GenerationEdit[];
}

interface RefineResult {
  draft_revision: string;
  draft: BatchDraft;
  failures: GenerationFailure[];
}

export function rowFailure(row_id: string, code: string, reason: string): GenerationFailure {
  return { row_id, status: "error", code, reason, retryable: true };
}

export async function generateBatchRows(
  rows: (DraftSpec & { hint?: string })[],
  draft: BatchDraftRow[],
  signal?: AbortSignal,
  intent?: string,
): Promise<GenerationResult[]> {
  try {
    const response = await apiRequest<{ rows: GenerationResult[] }>("/exercises/ai-generate-batch", {
      method: "POST",
      signal,
      json: {
        rows,
        intent,
        draft_rows: draft.map(({ spec, exercise }) => ({
          row_id: spec.row_id, student_id: spec.student_id, slot: spec.slot,
          problem_kind: spec.problem_kind, assume_pos: spec.assume_pos, equation_text: exercise?.equation_text,
        })),
      },
    });
    if (!Array.isArray(response?.rows)) throw new ApiError(502, "Dịch vụ chưa trả danh sách bài đã sinh.");
    return response.rows;
  } catch (error) {
    const reason = error instanceof ApiError ? error.message : "Dịch vụ chưa thể sinh bài.";
    return rows.map(spec => rowFailure(spec.row_id, "generation_request_failed", reason));
  }
}

function draftSpec({
  row_id, student_id, slot, skill_key, problem_kind, target_difficulty, assume_pos, allow_no_solution,
}: DraftSpec): DraftSpec {
  return { row_id, student_id, slot, skill_key, problem_kind, target_difficulty, assume_pos, allow_no_solution };
}

function groupEdits(operations: Patch["operations"], rows: Map<string, BatchDraftRow>) {
  const groups = new Map<string, StudentEdits>();
  for (const operation of operations) {
    if (operation.op === "keep") continue;
    const student = "spec" in operation
      ? operation.spec.student_id
      : rows.get(operation.row_id)!.spec.student_id;
    const edits = groups.get(student) ?? { remove: [], generate: [] };
    if ("spec" in operation) edits.generate.push(operation);
    else edits.remove.push(operation.row_id);
    groups.set(student, edits);
  }
  return [...groups.values()];
}

function applyGroup(
  group: StudentEdits,
  replies: Map<string, GenerationResult>,
  rows: Map<string, BatchDraftRow>,
  segments: Map<string, Segment>,
  failures: GenerationFailure[],
): boolean {
  const additions = group.generate.filter(edit => edit.op === "add");
  const replacement = group.remove.length > 0 && additions.length > 0;
  const replacementReady = !replacement || additions.every(edit => replies.get(edit.spec.row_id)?.status === "ready");
  if (replacementReady) group.remove.forEach(id => rows.delete(id));
  let changed = replacementReady && group.remove.length > 0;
  for (const edit of group.generate) {
    const { row_id, student_id } = edit.spec;
    const reply = replies.get(row_id) ?? rowFailure(row_id, "missing_row", "Dịch vụ chưa trả kết quả cho ô này.");
    if (reply.status === "error") {
      failures.push(reply);
    } else if (edit.op === "add" && !replacementReady) {
      failures.push(rowFailure(row_id, "replacement_incomplete", "Gói bài thay thế chưa sinh đủ."));
    } else {
      rows.set(row_id, {
        spec: draftSpec(edit.spec),
        confidence: reply.exercise.has_difficulty_anchor ? edit.confidence : "low",
        rationale: edit.has_difficulty_anchor && !reply.exercise.has_difficulty_anchor
          ? `${edit.rationale} Đề sinh chưa khớp mốc độ khó của đề xuất.`
          : edit.rationale,
        evidence: edit.evidence, segment: segments.get(student_id)!, exercise: reply.exercise,
        has_difficulty_anchor: reply.exercise.has_difficulty_anchor,
      });
      changed = true;
    }
  }
  return changed;
}

export async function refineBatchDraft(
  snapshot: BatchDraft,
  instruction: string,
  scope: RefineScope,
  getCurrentRevision: () => string | undefined,
  signal?: AbortSignal,
): Promise<RefineResult | null> {
  const revision = snapshot.draft_revision;
  const stale = () => signal?.aborted || getCurrentRevision() !== revision;
  if (stale()) return null;
  const patch = await apiRequest<Patch>("/exercises/ai-refine-batch", {
    method: "POST",
    signal,
    json: {
      draft: snapshot.rows.map(({ spec, segment, exercise }) => ({
        ...draftSpec(spec), segment, equation_text: exercise?.equation_text,
      })),
      draft_revision: revision, instruction, scope, history: snapshot.history.slice(-MAX_CHAT_TURNS),
    },
  });
  if (stale() || patch.draft_revision !== revision) return null;

  const original = new Map(snapshot.rows.map(row => [row.spec.row_id, row]));
  const rows = new Map(original);
  const segments = new Map(snapshot.rows.map(row => [row.spec.student_id, row.segment]));
  const failures: GenerationFailure[] = [];
  const groups = groupEdits(patch.operations, rows);
  let changed = false;
  const pending = groups.filter(group => {
    if (group.generate.some(edit => edit.op === "add")) return true;
    group.remove.forEach(id => rows.delete(id));
    changed ||= group.remove.length > 0;
    group.remove = [];
    return group.generate.length > 0;
  });

  // Successful removals can make room for later groups. Keep each learner in one batch.
  const growth = ({ remove, generate }: StudentEdits) => generate.filter(edit => edit.op === "add").length - remove.length;
  pending.sort((a, b) => growth(a) - growth(b));
  while (pending.length > 0) {
    if (stale()) return null;
    const batch: StudentEdits[] = [];
    let remaining = MAX_DRAFT_ROWS - rows.size;
    while (pending.length > 0 && batch.length < MAX_BATCH_STUDENTS) {
      const group = pending[0];
      const slots = group.generate.filter(edit => !rows.has(edit.spec.row_id)).length;
      if (slots > remaining) break;
      batch.push(pending.shift()!);
      remaining -= slots;
    }
    if (!batch.length) {
      const blocked = pending.shift()!;
      const regenerations = blocked.generate.filter(edit => edit.op === "regenerate");
      if (regenerations.length) pending.unshift({ remove: [], generate: regenerations });
      for (const edit of blocked.generate) {
        if (edit.op === "add") {
          failures.push(rowFailure(edit.spec.row_id, "draft_limit", "Các ô cũ đang giữ chỗ trong bản nháp 100 ô."));
        }
      }
      continue;
    }
    const specs = batch.flatMap(group => group.generate.map(edit => edit.spec));
    const results = await generateBatchRows(specs, [...rows.values()], signal);
    if (stale()) return null;
    const replies = new Map(results.map(result => [result.row_id, result]));
    for (const group of batch) {
      if (applyGroup(group, replies, rows, segments, failures)) changed = true;
    }
  }

  const succeeded = changed || failures.length === 0;
  const outcome = { regenerated: 0, added: 0, removed: 0, failed: failures.length };
  for (const edit of patch.operations) {
    if (edit.op === "keep") continue;
    const rowId = "spec" in edit ? edit.spec.row_id : edit.row_id;
    if (original.get(rowId) === rows.get(rowId)) continue;
    if (edit.op === "remove") outcome.removed++;
    if (edit.op === "regenerate") outcome.regenerated++;
    if (edit.op === "add" && rows.has(rowId)) outcome.added++;
  }
  return {
    draft_revision: revision,
    draft: succeeded ? {
      draft_revision: crypto.randomUUID(),
      rows: [...rows.values()],
      history: [...snapshot.history, { ...patch.history_turn, outcome }].slice(-MAX_CHAT_TURNS),
    } : snapshot,
    failures,
  };
}

/** Call from a functional state update so a newer draft wins even after generation completes. */
export function applyBatchRefine(current: BatchDraft, result: RefineResult | null): BatchDraft {
  return result?.draft_revision === current.draft_revision ? result.draft : current;
}
