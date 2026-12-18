"use client";

import { useRef, useState } from "react";
import type { SkillSummary } from "@/shared/learning";
import { Button } from "@/shared/ui/primitives";
import { AiAssignmentChat } from "./ai-assignment-chat";
import { AiAssignmentEdit } from "./ai-assignment-edit";
import { AiAssignmentPublish } from "./ai-assignment-publish";
import { AiAssignmentPlan, AiAssignmentReview } from "./ai-assignment-review";
import { AiAssignmentSetup } from "./ai-assignment-setup";
import type { StudentAccount } from "./teacher-roster";
import { useAiAssignmentDraft } from "./use-ai-assignment-draft";
import { useAiDraftWarning } from "./use-ai-draft-warning";
import "./ai-assignment-workspace.css";

export function AiAssignmentWorkspace({ active, skills, onReload }: {
  active: boolean;
  skills: SkillSummary[];
  onReload: () => Promise<void>;
}) {
  const [selected, setSelected] = useState<StudentAccount[]>([]);
  const [setupDirty, setSetupDirty] = useState(false);
  const [setupVersion, setSetupVersion] = useState(0);
  const [editing, setEditing] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [publishLocked, setPublishLocked] = useState(false);
  const [success, setSuccess] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const planHeading = useRef<HTMLHeadingElement>(null);
  const reviewHeading = useRef<HTMLHeadingElement>(null);
  const editTrigger = useRef<HTMLElement | null>(null);
  const setup = useRef<HTMLDivElement>(null);
  const { plan, draft, started, action, error, failures, refineFailures, excludedRows, reset, requestPlan, generate,
    togglePublishRow, updateRow, markPublishFailure, refine } = useAiAssignmentDraft();
  useAiDraftWarning(Boolean(plan || selected.length || setupDirty));

  const rows = draft?.rows ?? [];
  const included = rows.filter(row => row.exercise && !failures[row.spec.row_id] && !excludedRows.has(row.spec.row_id));
  const editingRow = rows.find(row => row.spec.row_id === editing);
  const busy = Boolean(action || publishLocked);
  const studentLabel = (id: string) => {
    const index = selected.findIndex(student => student.id === id);
    return index < 0 ? "Học sinh" : `Học sinh ${index + 1}`;
  };

  function backToSetup() {
    if (started && !window.confirm("Bạn có muốn bỏ các ô trong bản nháp để sửa mục tiêu giao bài?")) return;
    reset();
    requestAnimationFrame(() => setup.current?.querySelector("input")?.focus());
  }

  function closeEdit() {
    setEditing(null);
    requestAnimationFrame(() => editTrigger.current?.focus());
  }

  function published(count: number, studentCount: number) {
    reset();
    setConfirming(false);
    setSelected([]);
    setSetupDirty(false);
    setSetupVersion(version => version + 1);
    setSuccess(`Đã giao ${count} bài cho ${studentCount} học sinh.`);
    requestAnimationFrame(() => heading.current?.focus());
    void onReload();
  }

  return (
    <div className="ai-assignment-workspace">
      <h2 ref={heading} tabIndex={-1} className="sr-only">Giao bài AI</h2>
      {success && <p role="status" className="teacher-card text-success">{success}</p>}
      {error && <p role="alert" className="teacher-card text-danger">{error}</p>}
      <div ref={setup}>
        <AiAssignmentSetup key={setupVersion} active={active} skills={skills} selected={selected} onSelectionChange={setSelected}
          onDirty={setSetupDirty} planning={action === "plan"} hidden={Boolean(plan)}
          onPlan={async input => {
            setSuccess("");
            await requestPlan(input);
            requestAnimationFrame(() => planHeading.current?.focus());
          }}
        />
      </div>
      {plan && draft && (
        <>
          <div className="teacher-card space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 ref={planHeading} tabIndex={-1} className="font-semibold">Kế hoạch giao bài</h2>
              <Button variant="outline" disabled={publishLocked} onClick={backToSetup}>Sửa mục tiêu</Button>
            </div>
            <details className="ai-evidence">
              <summary>Đối chiếu danh sách học sinh</summary>
              <ul className="break-all">
                {selected.map(student => <li key={student.id}>{studentLabel(student.id)} · {student.email}</li>)}
              </ul>
            </details>
            {started ? (
              <details className="ai-evidence">
                <summary>Xem đề xuất ban đầu</summary>
                <AiAssignmentPlan plan={plan} studentLabel={studentLabel} skills={skills} />
              </details>
            ) : <AiAssignmentPlan plan={plan} studentLabel={studentLabel} skills={skills} />}
            {!started && rows.length > 0 && <Button onClick={() => {
              void generate(rows);
              requestAnimationFrame(() => reviewHeading.current?.focus());
            }}>Sinh {rows.length} bài</Button>}
          </div>
          {started && (
            <>
              <section className="teacher-card space-y-3" aria-labelledby="ai-review-title">
                <h2 id="ai-review-title" ref={reviewHeading} tabIndex={-1} className="font-semibold">Duyệt bài trước khi giao</h2>
                <AiAssignmentReview rows={rows} failures={failures} excludedRows={excludedRows} skills={skills}
                  studentLabel={studentLabel} busy={busy} generating={action === "generate"} onRetry={row => void generate([row])}
                  onEdit={row => {
                    editTrigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
                    setEditing(row.spec.row_id);
                  }} onRemove={id => {
                    updateRow(id);
                    reviewHeading.current?.focus();
                  }} onToggle={togglePublishRow}
                />
              </section>
              <AiAssignmentChat draft={draft} studentLabel={studentLabel} busy={busy} refining={action === "refine"}
                failures={refineFailures} onRefine={refine} />
              <section className="teacher-card flex flex-wrap items-center justify-between gap-3" aria-label="Giao bản nháp">
                <p role="status">{included.length} ô được chọn để giao</p>
                <Button disabled={Boolean(action) || included.length === 0} onClick={() => setConfirming(true)}>
                  {publishLocked ? "Xem lại yêu cầu giao bài" : "Xem lại và giao bài"}
                </Button>
              </section>
              <AiAssignmentPublish open={active && confirming} rows={included} studentLabel={studentLabel} onClose={() => setConfirming(false)}
                onLockChange={setPublishLocked} onRowError={markPublishFailure} onPublished={published}
              />
            </>
          )}
        </>
      )}
      {editingRow?.exercise && (
        <AiAssignmentEdit open={active} row={editingRow} rows={rows} onClose={closeEdit} onSave={exercise => {
          updateRow(editingRow.spec.row_id, exercise);
          closeEdit();
        }} />
      )}
    </div>
  );
}
