import { MaximaMath } from "@/shared/math/math-step-input";
import { PROBLEM_KIND_LABELS, type SkillSummary } from "@/shared/learning";
import { Button, Checkbox, Tag } from "@/shared/ui/primitives";
import type { BatchDraftRow, GenerationFailure, Proposal, Segment } from "./batch-refine";
import type { BatchPlan } from "./use-ai-assignment-draft";

const segmentLabels: Record<Segment, string> = {
  cold_start: "Chưa có bài làm",
  lapsed: "Lâu chưa luyện tập",
  support_dependent: "Thường cần trợ giúp",
  weak: "Cần củng cố",
  advanced: "Giỏi",
  developing: "Đang phát triển",
};

const confidenceLabels = { low: "Thấp", medium: "Vừa", high: "Cao" };
const evidenceLabels: Record<string, string> = {
  current_error: "Lỗi đang gặp",
  independent_completion: "Hoàn thành độc lập",
  published_help: "Trợ giúp đã gửi",
  cold_start: "Chưa có lượt làm",
  insufficient_skill_evidence: "Chưa đủ dữ liệu ở kỹ năng này",
};

type StudentLabel = (id: string) => string;

function Evidence({ row, skills }: { row: Proposal; skills: SkillSummary[] }) {
  const { reason_code, sample_count, error_label, skill_key } = row.evidence;
  const skill = skills.find(item => item.skill_key === skill_key)?.name_vi;
  return (
    <details className="ai-evidence">
      <summary>Độ tin cậy {confidenceLabels[row.confidence].toLowerCase()}</summary>
      <p>{row.rationale}</p>
      <p><strong>Bằng chứng</strong> · {evidenceLabels[reason_code] ?? "Lịch sử luyện tập"} · {sample_count} lượt làm</p>
      {skill && <p>Kỹ năng · {skill}</p>}
      {error_label && <p>Lỗi ghi nhận · {error_label}</p>}
    </details>
  );
}

export function AiAssignmentPlan({ plan, studentLabel, skills }: {
  plan: BatchPlan; studentLabel: StudentLabel; skills: SkillSummary[];
}) {
  return (
    <>
      {plan.excluded.length > 0 && (
        <div role="status" className="mb-3 rounded-lg bg-neutral-20 p-3">
          <p className="font-medium">Học sinh bị loại khỏi kế hoạch</p>
          <ul className="list-disc pl-5 text-sm">
            {plan.excluded.map(item => (
              <li key={item.student_id}>{studentLabel(item.student_id)} · {item.exclusion.reason}</li>
            ))}
          </ul>
        </div>
      )}
      {plan.specs.length === 0 ? <p>Không có học sinh đủ điều kiện sinh bài.</p> : (
        <div className="ai-cells">
          {plan.specs.map(student => (
            <article key={student.student_id} className="ai-cell">
              <h3 className="font-semibold">{studentLabel(student.student_id)} · {segmentLabels[student.segment]}</h3>
              <ol className="divide-y divide-neutral-30">
                {student.rows.map(row => (
                  <li key={row.spec.row_id} className="py-2">
                    <p>Bài {row.spec.slot} · {PROBLEM_KIND_LABELS[row.spec.problem_kind]} · Mức {row.spec.target_difficulty}</p>
                    <p className="text-neutral-70">{skills.find(skill => skill.skill_key === row.spec.skill_key)?.name_vi ?? row.spec.skill_key}</p>
                    {!row.has_difficulty_anchor && <Tag tone="warning">Chưa có mốc</Tag>}
                    <Evidence row={row} skills={skills} />
                  </li>
                ))}
              </ol>
            </article>
          ))}
        </div>
      )}
    </>
  );
}

export function AiAssignmentReview({ rows, failures, excludedRows, skills, studentLabel, busy, generating, onRetry, onEdit, onRemove, onToggle }: {
  rows: BatchDraftRow[];
  failures: Record<string, GenerationFailure>;
  excludedRows: Set<string>;
  skills: SkillSummary[];
  studentLabel: StudentLabel;
  busy: boolean;
  generating: boolean;
  onRetry: (row: BatchDraftRow) => void;
  onEdit: (row: BatchDraftRow) => void;
  onRemove: (id: string) => void;
  onToggle: (id: string) => void;
}) {
  const ready = rows.filter(row => row.exercise && !failures[row.spec.row_id]).length;
  const failed = rows.filter(row => failures[row.spec.row_id]).length;
  return (
    <>
      <div className="space-y-1" role="status" aria-live="polite">
        <p>{ready + failed}/{rows.length} ô đã xử lý · {ready} sẵn sàng · {failed} lỗi</p>
        {rows.length > 0 && <progress className="w-full" value={ready + failed} max={rows.length} aria-label="Tiến độ sinh bài" />}
      </div>
      {rows.length === 0 && <p className="text-sm text-neutral-70">Bản nháp đã hết ô. Hãy lập kế hoạch mới để thêm bài.</p>}
      <div className="ai-cells">
        {rows.map(row => {
          const { row_id: id, student_id: student, slot } = row.spec;
          const fail = failures[id];
          const label = `${studentLabel(student)} · Bài ${slot}`;
          return (
            <article key={id} aria-label={label} className="ai-cell">
              <h3 className="font-semibold">{label}</h3>
              <p className="text-neutral-70">{segmentLabels[row.segment]} · {PROBLEM_KIND_LABELS[row.spec.problem_kind]}</p>
              <p className="text-neutral-70">{skills.find(skill => skill.skill_key === row.spec.skill_key)?.name_vi ?? row.spec.skill_key}</p>
              <div className="flex flex-wrap items-center gap-2">
                <Tag>Mức {row.exercise?.difficulty_rank ?? row.spec.target_difficulty}</Tag>
                {!row.has_difficulty_anchor && <Tag tone="warning">Chưa có mốc</Tag>}
              </div>
              {row.exercise ? (
                <>
                  <div className="ai-expression"><MaximaMath value={row.exercise.equation_text} /></div>
                  {row.exercise.statement && <p className="whitespace-pre-wrap break-words">{row.exercise.statement}</p>}
                  {!fail && <Checkbox
                    label="Chọn giao"
                    aria-label={`Chọn giao ${label}`}
                    disabled={busy}
                    checked={!excludedRows.has(id)}
                    onChange={() => onToggle(id)}
                  />}
                </>
              ) : !fail && (
                <p className="text-neutral-70">{generating ? "Đang chờ kết quả sinh bài…" : "Chưa sinh bài"}</p>
              )}
              {fail && <p role="alert" className="text-danger">{fail.reason}</p>}
              <Evidence row={row} skills={skills} />
              <div className="flex flex-wrap gap-1">
                {(!row.exercise || fail) && (fail?.retryable ?? true) && (
                  <Button disabled={busy} variant="outline" onClick={() => onRetry(row)}>{fail ? "Thử sinh lại" : "Sinh ô này"}</Button>
                )}
                {row.exercise && <Button disabled={busy} variant="outline" onClick={() => onEdit(row)}>Sửa ô</Button>}
                <Button disabled={busy} tone="danger" variant="text" onClick={() => onRemove(id)}>Xóa ô</Button>
              </div>
            </article>
          );
        })}
      </div>
    </>
  );
}
