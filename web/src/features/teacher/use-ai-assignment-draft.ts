import { useEffect, useRef, useState } from "react";
import { apiRequest, MAX_BATCH_GENERATION_REQUESTS } from "@/shared/api/client";
import type { PlanInput } from "./ai-assignment-setup";
import {
  MAX_BATCH_STUDENTS, applyBatchRefine, generateBatchRows, refineBatchDraft, rowFailure,
  type BatchDraft, type BatchDraftRow, type BatchExercise, type GenerationFailure,
  type GenerationResult, type Proposal, type RefineScope, type Segment,
} from "./batch-refine";

export interface BatchPlan {
  intent: string;
  specs: { student_id: string; segment: Segment; rows: Proposal[] }[];
  excluded: { student_id: string; exclusion: { reason: string } }[];
}

type Action = "plan" | "generate" | "refine";

function generationBatches(rows: BatchDraftRow[]) {
  const students = new Map<string, BatchDraftRow[]>();
  for (const row of rows) {
    const id = row.spec.student_id;
    const group = students.get(id);
    if (group) group.push(row);
    else students.set(id, [row]);
  }
  const groups = [...students.values()];
  const batches: BatchDraftRow[][] = [];
  for (let start = 0; start < groups.length; start += MAX_BATCH_STUDENTS) {
    batches.push(groups.slice(start, start + MAX_BATCH_STUDENTS).flat());
  }
  return batches;
}

function expressionKey(text: string) {
  return text.trim().replace(/\s+/g, " ").replace(/\s*([=<>+*/^(),{}\[\]-])\s*/g, "$1");
}

export function hasDuplicateExpression(rows: BatchDraftRow[], rowId: string, exercise: BatchExercise) {
  return rows.some(row => row.spec.row_id !== rowId && row.exercise
    && row.exercise.problem_kind === exercise.problem_kind
    && expressionKey(row.exercise.equation_text) === expressionKey(exercise.equation_text));
}

export function useAiAssignmentDraft() {
  const [draft, setDraft] = useState<BatchDraft | null>(null);
  const currentDraft = useRef<BatchDraft | null>(null);
  const [plan, setPlan] = useState<BatchPlan | null>(null);
  const [started, setStarted] = useState(false);
  const [failures, setFailures] = useState<Record<string, GenerationFailure>>({});
  const [refineFailures, setRefineFailures] = useState<GenerationFailure[]>([]);
  const [excludedRows, setExcludedRows] = useState<Set<string>>(() => new Set());
  const [action, setAction] = useState<Action | null>(null);
  const [error, setError] = useState("");
  const operation = useRef<AbortController | null>(null);

  useEffect(() => () => operation.current?.abort(), []);

  function saveDraft(next: BatchDraft | null) {
    currentDraft.current = next;
    setDraft(next);
  }

  function begin(next: Action) {
    if (operation.current) return null;
    const controller = new AbortController();
    operation.current = controller;
    setAction(next);
    setError("");
    return controller;
  }

  function finish(controller: AbortController) {
    if (operation.current !== controller || controller.signal.aborted) return;
    operation.current = null;
    setAction(null);
  }

  function reset() {
    operation.current?.abort();
    operation.current = null;
    setAction(null);
    setError("");
    setFailures({});
    setRefineFailures([]);
    setExcludedRows(new Set());
    setPlan(null);
    setStarted(false);
    saveDraft(null);
  }

  async function requestPlan(input: PlanInput) {
    const controller = begin("plan");
    if (!controller) return;
    try {
      const result = await apiRequest<BatchPlan>("/exercises/ai-plan-batch", {
        method: "POST", signal: controller.signal, json: input,
      });
      if (controller.signal.aborted) return;
      setPlan(result);
      saveDraft({
        draft_revision: crypto.randomUUID(),
        history: [],
        rows: result.specs.flatMap(student => student.rows.map(row => ({ ...row, segment: student.segment }))),
      });
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Chưa thể lập kế hoạch.");
    } finally {
      finish(controller);
    }
  }

  async function generate(rows: BatchDraftRow[]) {
    const snapshot = currentDraft.current;
    if (!snapshot || rows.length === 0) return;
    const controller = begin("generate");
    if (!controller) return;
    const revision = crypto.randomUUID();
    saveDraft({ ...snapshot, draft_revision: revision });
    setStarted(true);
    setFailures(previous => {
      const next = { ...previous };
      rows.forEach(row => { delete next[row.spec.row_id]; });
      return next;
    });

    const batches = generationBatches(rows);
    const { signal } = controller;
    async function generateGroup(batch: BatchDraftRow[], context: BatchDraftRow[]) {
      const results = await generateBatchRows(batch.map(row => row.spec), context, signal, plan?.intent);
      const current = currentDraft.current;
      if (signal.aborted || current?.draft_revision !== revision) return;
      const replies = new Map<string, GenerationResult>(results.map(result => [result.row_id, result]));
      const rowErrors: Record<string, GenerationFailure> = {};
      const next = current.rows.map(row => {
        const id = row.spec.row_id;
        if (!batch.some(item => item.spec.row_id === id)) return row;
        const result = replies.get(id) ?? rowFailure(id, "missing_row", "Dịch vụ chưa trả kết quả cho ô này.");
        if (result.status === "error") {
          rowErrors[id] = result;
          return row;
        }
        const exercise = result.exercise;
        if (hasDuplicateExpression(current.rows, id, exercise)) {
          rowErrors[id] = rowFailure(id, "duplicate_draft", "Đề trùng với ô khác trong bản nháp.");
          return row;
        }
        return {
          ...row, exercise, has_difficulty_anchor: exercise.has_difficulty_anchor,
          confidence: exercise.has_difficulty_anchor ? row.confidence : "low" as const,
          rationale: row.has_difficulty_anchor && !exercise.has_difficulty_anchor
            ? `${row.rationale} Đề sinh chưa khớp mốc độ khó của đề xuất.` : row.rationale,
        };
      });
      saveDraft({ ...current, rows: next });
      setFailures(previous => ({ ...previous, ...rowErrors }));
    }

    try {
      for (let i = 0; i < batches.length; i += MAX_BATCH_GENERATION_REQUESTS) {
        const current = currentDraft.current;
        if (controller.signal.aborted || current?.draft_revision !== revision) break;
        await Promise.all(batches.slice(i, i + MAX_BATCH_GENERATION_REQUESTS).map(batch => generateGroup(batch, current.rows)));
      }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Chưa thể sinh bài.");
    } finally {
      finish(controller);
    }
  }

  function togglePublishRow(id: string) {
    setExcludedRows(previous => {
      const next = new Set(previous);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  }

  function markPublishFailure(id: string, message: string) {
    setFailures(previous => ({ ...previous, [id]: rowFailure(id, "publish_invalid", message) }));
  }

  function updateRow(id: string, exercise?: BatchExercise) {
    const current = currentDraft.current;
    if (!current || operation.current) return;
    const row = current.rows.find(item => item.spec.row_id === id);
    if (!row) return;
    const next = exercise ? {
      ...row, exercise, has_difficulty_anchor: exercise.has_difficulty_anchor,
      confidence: exercise.has_difficulty_anchor ? row.confidence : "low" as const,
      rationale: row.exercise?.equation_text === exercise.equation_text
        ? row.rationale : "Giáo viên đã sửa biểu thức. Độ khó chưa được đối chiếu lại với mốc.",
    } : null;
    saveDraft({
      ...current,
      draft_revision: crypto.randomUUID(),
      rows: current.rows.flatMap(item => item !== row ? [item] : next ? [next] : []),
    });
    setFailures(previous => {
      if (exercise && previous[id]?.code === "publish_invalid" && exercise.equation_text === row.exercise?.equation_text) return previous;
      const updated = { ...previous };
      delete updated[id];
      return updated;
    });
    if (!next) setExcludedRows(previous => {
      const updated = new Set(previous);
      updated.delete(id);
      return updated;
    });
  }

  async function refine(instruction: string, scope: RefineScope) {
    const snapshot = currentDraft.current;
    if (!snapshot) return false;
    const controller = begin("refine");
    if (!controller) return false;
    setRefineFailures([]);
    try {
      const result = await refineBatchDraft(snapshot, instruction, scope,
        () => currentDraft.current?.draft_revision, controller.signal);
      if (!result || controller.signal.aborted || currentDraft.current?.draft_revision !== snapshot.draft_revision) return false;

      const updated = applyBatchRefine(currentDraft.current, result);
      // A replacement can reuse a removed row's ID. Only untouched rows keep their selection and errors.
      const originalRows = new Set(snapshot.rows);
      const unchangedRows = new Set(updated.rows.filter(row => originalRows.has(row)).map(row => row.spec.row_id));
      saveDraft(updated);
      setFailures(previous => Object.fromEntries(Object.entries(previous)
        .filter(([id]) => unchangedRows.has(id))));
      setExcludedRows(previous => new Set([...previous].filter(id => unchangedRows.has(id))));
      setRefineFailures(result.failures);
      return updated !== snapshot;
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Chưa thể điều chỉnh bản nháp.");
      return false;
    } finally {
      finish(controller);
    }
  }

  return {
    plan, draft, started, action, error, failures, refineFailures, excludedRows,
    reset, requestPlan, generate, togglePublishRow, updateRow, markPublishFailure, refine,
  };
}
