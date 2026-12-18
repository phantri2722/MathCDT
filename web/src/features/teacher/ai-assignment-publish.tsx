import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, apiRequest } from "@/shared/api/client";
import type { AssignmentResponse } from "@/shared/learning/types";
import { Modal } from "@/shared/ui/dialog";
import { Button } from "@/shared/ui/primitives";
import type { BatchDraftRow } from "./batch-refine";
import { formatDateTime } from "./teacher-datetime";

function publishRow({ spec, exercise }: BatchDraftRow) {
  const { row_id, student_id, slot, allow_no_solution } = spec;
  const { equation_text, problem_kind, assume_pos, statement, primary_skill_key, difficulty_rank } = exercise!;
  return { row_id, student_id, slot, allow_no_solution, equation_text, problem_kind, assume_pos, statement, primary_skill_key, difficulty_rank };
}

export function AiAssignmentPublish({ open, rows, studentLabel, onClose, onLockChange, onRowError, onPublished }: {
  open: boolean;
  rows: BatchDraftRow[];
  studentLabel: (id: string) => string;
  onClose: () => void;
  onLockChange: (value: boolean) => void;
  onRowError: (rowId: string, message: string) => void;
  onPublished: (count: number, studentCount: number) => void;
}) {
  const [due, setDue] = useState("");
  const [note, setNote] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [canceling, setCanceling] = useState(false);
  const pending = useRef<{
    batch_key: string;
    rows: ReturnType<typeof publishRow>[];
    due_at: string;
    note: string | null;
  } | null>(null);
  const request = useRef<AbortController | null>(null);
  const dueRef = useRef<HTMLInputElement>(null);
  const studentCount = new Set(rows.map(row => row.spec.student_id)).size;
  useEffect(() => () => request.current?.abort(), []);

  function close() {
    if (request.current) return;
    setCanceling(false);
    onClose();
  }

  function cancelPending() {
    if (request.current || !pending.current) return;
    pending.current = null;
    onLockChange(false);
    setError("");
    close();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (request.current || rows.length === 0) return;
    if (!pending.current) {
      const deadline = new Date(due);
      if (!due || Number.isNaN(deadline.getTime())) {
        setError("Hãy chọn hạn hoàn thành hợp lệ.");
        dueRef.current?.focus();
        return;
      }
      pending.current = {
        batch_key: crypto.randomUUID(), rows: rows.map(publishRow), due_at: deadline.toISOString(), note: note.trim() || null,
      };
      onLockChange(true);
    }
    const payload = pending.current;
    const controller = new AbortController();
    request.current = controller;
    setSending(true);
    setCanceling(false);
    setError("");
    try {
      const created = await apiRequest<AssignmentResponse[]>("/assignments/batch", {
        method: "POST", signal: controller.signal, json: payload,
      });
      if (controller.signal.aborted) return;
      const expected = new Map(payload.rows.map(row => [`ai-${payload.batch_key}-${row.row_id}`, row.student_id]));
      if (!Array.isArray(created) || created.length !== expected.size || !created.every(item =>
        typeof item?.id === "string" && expected.get(item.exercise_key) === item.student_id && expected.delete(item.exercise_key)
      )) {
        throw new ApiError(502, "Dịch vụ chưa trả đủ thông tin xác nhận giao bài.", "invalid_response");
      }
      pending.current = null;
      onLockChange(false);
      onPublished(created.length, studentCount);
    } catch (failure) {
      if (controller.signal.aborted) return;
      const message = failure instanceof Error ? failure.message : "Chưa thể xác nhận kết quả giao bài.";
      if (failure instanceof ApiError && [400, 409, 413, 422].includes(failure.status)) {
        pending.current = null;
        onLockChange(false);
        if (failure.status === 422 && typeof failure.detail === "string") {
          const rowId = /^Ô (\d+:\d+)(?=[:\s]|$)/.exec(failure.detail)?.[1];
          if (rowId && payload.rows.some(row => row.row_id === rowId)) onRowError(rowId, message);
        }
        setError(message);
      } else {
        setError(`${message} Hãy thử lại để kiểm tra kết quả với cùng mã giao bài.`);
      }
    } finally {
      if (!controller.signal.aborted) {
        request.current = null;
        setSending(false);
      }
    }
  }

  return (
    <Modal open={open} onClose={close} title="Xác nhận giao bài AI">
      <form className="space-y-4" onSubmit={event => void submit(event)}>
        <p>Giao {rows.length} ô cho {studentCount} học sinh</p>
        <ul className="ai-confirm-list" aria-label="Các ô sẽ giao">
          {rows.map(row => (
            <li key={row.spec.row_id}>{studentLabel(row.spec.student_id)} · Bài {row.spec.slot} · Mức {row.exercise?.difficulty_rank}</li>
          ))}
        </ul>
        <fieldset disabled={Boolean(pending.current)} className="space-y-3">
          <label className="ai-field">
            Hạn hoàn thành
            <input ref={dueRef} type="datetime-local" required value={due} onChange={event => setDue(event.target.value)} />
          </label>
          <label className="ai-field">
            Ghi chú chung cho học sinh
            <textarea rows={3} maxLength={1000} value={note} onChange={event => setNote(event.target.value)} />
          </label>
        </fieldset>
        {pending.current && <p className="text-sm text-neutral-70">Hạn hoàn thành · {formatDateTime(pending.current.due_at)}</p>}
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        {sending && <p role="status" className="text-sm">Đang giao bài…</p>}
        {canceling && <p role="alert" className="text-sm text-danger">Lần giao trước có thể đã thành công. Hãy kiểm tra tab Bài đã giao trước khi giao lại.</p>}
        <div className="flex flex-wrap justify-end gap-2">
          <Button disabled={sending} variant="outline" onClick={close}>Quay lại</Button>
          {pending.current && !sending && (
            <Button variant="outline" aria-expanded={canceling} onClick={() => setCanceling(!canceling)}>
              {canceling ? "Giữ mã giao bài" : "Hủy mã giao bài để chỉnh sửa"}
            </Button>
          )}
          {canceling && <Button tone="danger" onClick={cancelPending}>Xác nhận hủy mã giao bài</Button>}
          <Button type="submit" disabled={sending || rows.length === 0}>
            {sending ? "Đang giao…" : pending.current ? "Thử giao lại" : "Xác nhận giao bài"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
