import { useEffect, useRef, useState, type FormEvent } from "react";
import { PROBLEM_KIND_LABELS, type ProblemKind, type SkillSummary } from "@/shared/learning";
import { Button } from "@/shared/ui/primitives";
import { AiAssignmentRoster } from "./ai-assignment-roster";
import type { Rank } from "./batch-refine";
import { isStudentVerified, type StudentAccount } from "./teacher-roster";

export interface PlanInput {
  student_ids: string[];
  intent: string;
  count_per_student: 1 | 2 | 3;
  skill_key: string | null;
  problem_kind: ProblemKind | null;
  target_difficulty: Rank | null;
}

export function AiAssignmentSetup({ skills, selected, onSelectionChange, onPlan, onDirty, planning, hidden, active }: {
  skills: SkillSummary[];
  selected: StudentAccount[];
  onSelectionChange: (students: StudentAccount[]) => void;
  onPlan: (input: PlanInput) => Promise<void>;
  onDirty: (dirty: boolean) => void;
  planning: boolean;
  hidden: boolean;
  active: boolean;
}) {
  const [intent, setIntent] = useState("");
  const [count, setCount] = useState<PlanInput["count_per_student"]>(1);
  const [skill, setSkill] = useState("");
  const [kind, setKind] = useState<ProblemKind | "">("");
  const [rank, setRank] = useState<Rank | null>(null);
  const [error, setError] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);
  const intentRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    onDirty(Boolean(intent.trim() || count !== 1 || skill || kind || rank));
  }, [onDirty, intent, count, skill, kind, rank]);

  function toggleStudent(student: StudentAccount) {
    if (!isStudentVerified(student)) return;
    onSelectionChange(selected.some(item => item.id === student.id)
      ? selected.filter(item => item.id !== student.id)
      : [...selected, student]);
    setError("");
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected.length) {
      setError("Hãy chọn ít nhất một học sinh.");
      searchRef.current?.focus();
      return;
    }
    if (!intent.trim()) {
      setError("Hãy nhập mục tiêu giao bài.");
      intentRef.current?.focus();
      return;
    }

    setError("");
    void onPlan({
      student_ids: selected.map(student => student.id),
      intent: intent.trim(),
      count_per_student: count,
      skill_key: skill || null,
      problem_kind: kind || null,
      target_difficulty: rank,
    });
  }

  return (
    <form hidden={hidden} onSubmit={submit}>
      <fieldset disabled={planning} className="ai-columns">
        <section className="teacher-card space-y-3" aria-labelledby="ai-roster-title">
          <h2 id="ai-roster-title" className="font-semibold">Chọn học sinh</h2>
          <AiAssignmentRoster selected={selected} onToggle={toggleStudent} searchRef={searchRef} active={active && !hidden} />
        </section>
        <section className="teacher-card space-y-3" aria-labelledby="ai-intent-title">
          <h2 id="ai-intent-title" className="font-semibold">Mục tiêu giao bài</h2>
          <label className="ai-field">
            Ý định
            <textarea ref={intentRef} rows={4} maxLength={2000} value={intent} onChange={event => setIntent(event.target.value)} placeholder="Ví dụ: Ôn lại phép biến đổi hai vế, ưu tiên bài vừa sức." />
          </label>
          <label className="ai-field">
            Số bài mỗi học sinh
            <select value={count} onChange={event => setCount(Number(event.target.value) as PlanInput["count_per_student"])}>
              <option value={1}>1 bài</option>
              <option value={2}>2 bài</option>
              <option value={3}>3 bài</option>
            </select>
          </label>
          <div className="ai-columns">
            <label className="ai-field">
              Kỹ năng
              <select value={skill} onChange={event => setSkill(event.target.value)}>
                <option value="">Tự đề xuất</option>
                {skills.map(item => <option key={item.skill_key} value={item.skill_key}>{item.name_vi}</option>)}
              </select>
            </label>
            <label className="ai-field">
              Dạng toán
              <select value={kind} onChange={event => setKind(event.target.value as ProblemKind | "")}>
                <option value="">Tự đề xuất</option>
                {Object.entries(PROBLEM_KIND_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
          </div>
          <label className="ai-field">
            Độ khó mục tiêu
            <select value={rank ?? ""} onChange={event => setRank(event.target.value ? Number(event.target.value) as Rank : null)}>
              <option value="">Tự đề xuất</option>
              {[1, 2, 3, 4, 5].map(value => <option key={value} value={value}>Mức {value}</option>)}
            </select>
          </label>
          {error && <p role="alert" className="text-danger">{error}</p>}
          <Button type="submit">{planning ? "Đang lập kế hoạch…" : "Lập kế hoạch"}</Button>
          {planning && <p role="status" className="sr-only">Đang lập kế hoạch…</p>}
        </section>
      </fieldset>
    </form>
  );
}
