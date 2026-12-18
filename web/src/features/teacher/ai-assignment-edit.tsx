import { useEffect, useRef, useState, type FormEvent } from "react";
import { apiRequest, translateApiMessage } from "@/shared/api/client";
import type { StackPreview } from "@/shared/learning/types";
import { MaximaMath } from "@/shared/math/math-step-input";
import { Modal } from "@/shared/ui/dialog";
import { Button } from "@/shared/ui/primitives";
import type { BatchDraftRow, BatchExercise } from "./batch-refine";
import { hasDuplicateExpression } from "./use-ai-assignment-draft";

export function AiAssignmentEdit({ open, row, rows, onClose, onSave }: {
  open: boolean;
  row: BatchDraftRow;
  rows: BatchDraftRow[];
  onClose: () => void;
  onSave: (exercise: BatchExercise) => void;
}) {
  const exercise = row.exercise!;
  const [equation, setEquation] = useState(exercise.equation_text);
  const [statement, setStatement] = useState(exercise.statement ?? "");
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (request.current) return;
    const text = equation.trim();
    if (!text) {
      setError("Hãy nhập biểu thức hoặc phương trình.");
      return;
    }
    const next = { ...exercise, equation_text: text, statement: statement.trim() || null };
    if (hasDuplicateExpression(rows, row.spec.row_id, next)) {
      setError("Biểu thức trùng với ô khác trong bản nháp.");
      return;
    }
    if (text === exercise.equation_text) {
      onSave(next);
      return;
    }

    const controller = new AbortController();
    request.current = controller;
    setError("");
    setChecking(true);
    try {
      const preview = await apiRequest<StackPreview>("/exercises/preview", {
        method: "POST",
        signal: controller.signal,
        json: { equation_text: text, problem_kind: next.problem_kind, assume_pos: next.assume_pos },
      });
      if (controller.signal.aborted) return;
      if (preview.status !== "ok" && !(preview.status === "no_real_solution" && row.spec.allow_no_solution)) {
        setError(preview.message ? translateApiMessage(preview.message) : "STACK chưa xác nhận được biểu thức này.");
        return;
      }
      onSave({ ...next, preview, anchored_difficulty: null, has_difficulty_anchor: false });
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Chưa thể kiểm tra biểu thức.");
    } finally {
      if (!controller.signal.aborted) {
        request.current = null;
        setChecking(false);
      }
    }
  }

  return (
    <Modal open={open} onClose={() => { if (!request.current) onClose(); }} title="Sửa ô bài tập">
      <form className="space-y-3" onSubmit={event => void save(event)}>
        <fieldset disabled={checking} className="space-y-3">
          <label className="ai-field">
            Biểu thức (cú pháp Maxima)
            <input required maxLength={200} value={equation} onChange={event => setEquation(event.target.value)} />
          </label>
          <div className="ai-expression" aria-label="Xem trước biểu thức"><MaximaMath value={equation} /></div>
          <label className="ai-field">
            Lời đề bài
            <textarea rows={4} maxLength={2000} value={statement} onChange={event => setStatement(event.target.value)} />
          </label>
        </fieldset>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button disabled={checking} variant="outline" onClick={onClose}>Hủy</Button>
          <Button type="submit" disabled={checking}>{checking ? "Đang kiểm tra…" : "Lưu ô"}</Button>
        </div>
      </form>
    </Modal>
  );
}
