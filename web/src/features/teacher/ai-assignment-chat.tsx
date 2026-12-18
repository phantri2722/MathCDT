import { useState, type FormEvent } from "react";
import { Button, Checkbox } from "@/shared/ui/primitives";
import type { BatchDraft, RefineScope, GenerationFailure } from "./batch-refine";

export function AiAssignmentChat({ draft, studentLabel, busy, refining, failures, onRefine }: {
  draft: BatchDraft;
  studentLabel: (id: string) => string;
  busy: boolean;
  refining: boolean;
  failures: GenerationFailure[];
  onRefine: (text: string, scope: RefineScope) => Promise<boolean>;
}) {
  const [message, setMessage] = useState("");
  const [scopeType, setScopeType] = useState<RefineScope["type"]>("all");
  const [studentIds, setStudentIds] = useState<string[]>([]);
  const [rowIds, setRowIds] = useState<string[]>([]);
  const [error, setError] = useState("");
  const studentOptions = [...new Set(draft.rows.map(row => row.spec.student_id))];
  const studentSelection = studentOptions.filter(id => studentIds.includes(id));
  const rowSelection = draft.rows.map(row => row.spec.row_id).filter(id => rowIds.includes(id));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!message.trim()) {
      setError("Hãy nhập yêu cầu điều chỉnh.");
      return;
    }
    const scope: RefineScope = scopeType === "all" ? { type: "all" }
      : scopeType === "student_ids" ? { type: "student_ids", student_ids: studentSelection }
        : { type: "row_ids", row_ids: rowSelection };
    if ((scope.type === "student_ids" && !scope.student_ids.length)
      || (scope.type === "row_ids" && !scope.row_ids.length)) {
      setError("Hãy chọn ít nhất một mục trong phạm vi điều chỉnh.");
      return;
    }
    setError("");
    if (await onRefine(message.trim(), scope)) setMessage("");
  }

  function toggle(id: string, selection: string[]) {
    return selection.includes(id) ? selection.filter(item => item !== id) : [...selection, id];
  }

  return (
    <section className="teacher-card space-y-3" aria-labelledby="ai-chat-title">
      <h2 id="ai-chat-title" className="font-semibold">Chat điều chỉnh</h2>
      {draft.history.length > 0 && (
        <ol className="ai-chat-history" role="log" aria-label="Lịch sử điều chỉnh">
          {draft.history.map((turn, index) => (
            <li key={index} className="rounded-lg bg-neutral-20 p-3">
              <p className="whitespace-pre-wrap break-words">{turn.instruction}</p>
              {turn.outcome && (
                <p className="text-sm text-neutral-70">
                  Sinh lại {turn.outcome.regenerated} · Thêm {turn.outcome.added} · Xóa {turn.outcome.removed} · Lỗi {turn.outcome.failed}
                </p>
              )}
            </li>
          ))}
        </ol>
      )}
      {failures.length > 0 && (
        <div role="alert" className="text-sm text-danger">
          <p>Có {failures.length} ô chưa điều chỉnh được.</p>
          <ul className="list-disc pl-5">
            {failures.map(item => {
              const [student, slot] = item.row_id.split(":");
              return <li key={item.row_id}>{studentLabel(student)} · Bài {slot} · {item.reason}</li>;
            })}
          </ul>
        </div>
      )}
      <form onSubmit={event => void submit(event)}>
        <fieldset disabled={busy || draft.rows.length === 0} className="space-y-3">
          <label className="ai-field">
            Phạm vi điều chỉnh
            <select value={scopeType} onChange={event => {
              setScopeType(event.target.value as RefineScope["type"]);
              setError("");
            }}>
              <option value="all">Tất cả</option>
              <option value="student_ids">Học sinh đã chọn</option>
              <option value="row_ids">Ô đã chọn</option>
            </select>
          </label>
          {scopeType === "student_ids" && (
            <div className="ai-scope" role="group" aria-label="Học sinh cần điều chỉnh">
              {studentOptions.map(id => (
                <Checkbox key={id} label={studentLabel(id)} checked={studentSelection.includes(id)}
                  onChange={() => setStudentIds(toggle(id, studentSelection))} />
              ))}
            </div>
          )}
          {scopeType === "row_ids" && (
            <div className="ai-scope" role="group" aria-label="Các ô cần điều chỉnh">
              {draft.rows.map(({ spec }) => (
                <Checkbox key={spec.row_id} label={`${studentLabel(spec.student_id)} · Bài ${spec.slot}`}
                  checked={rowSelection.includes(spec.row_id)} onChange={() => setRowIds(toggle(spec.row_id, rowSelection))} />
              ))}
            </div>
          )}
          <label className="ai-field">
            Yêu cầu điều chỉnh
            <textarea rows={3} required maxLength={2000} value={message} onChange={event => setMessage(event.target.value)}
              placeholder="Ví dụ: hạ độ khó xuống 1" />
          </label>
          {error && <p role="alert" className="text-danger">{error}</p>}
          <Button type="submit">{refining ? "Đang điều chỉnh…" : "Gửi yêu cầu điều chỉnh"}</Button>
        </fieldset>
        {refining && <p role="status" className="sr-only">Đang điều chỉnh bản nháp…</p>}
      </form>
    </section>
  );
}
