"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  CalendarClock,
  CheckCircle2,
  ClipboardList,
  Clock3,
  Eye,
  GraduationCap,
  Pencil,
  Plus,
  Search,
  Send,
  Trash2,
  UserCheck,
  Users,
  X,
} from "lucide-react";
import { apiRequest } from "@/shared/api/client";
import { useAuth } from "@/features/accounts/auth-context";
import {
  PROBLEM_KIND_LABELS,
  adaptAttempt,
  adaptSummary,
  resolveExerciseTitle,
  useLearning,
  type Assignment,
  type Attempt,
  type AttemptResponse,
  type AttemptSummary,
  type AttemptSummaryResponse,
  type SkillSummary,
} from "@/shared/learning";
import { MaximaMath } from "@/shared/math/math-step-input";
import { Modal } from "@/shared/ui/dialog";
import { PageState } from "@/shared/ui/page-state";
import { Button, LinkButton, Tag } from "@/shared/ui/primitives";
import { ExerciseAuthorForm, emptyAuthorForm, type AuthorFormValue } from "./exercise-author-form";
import "./teacher-workspace.css";

interface StudentAccount {
  id: string;
  email: string;
  role: string;
  verified?: boolean;
  verified_at?: string | null;
}

function isStudentVerified(student: StudentAccount): boolean {
  return Boolean(student.verified ?? student.verified_at);
}

interface AccountListResponse {
  items: StudentAccount[];
  total: number;
}

type TeacherTab = "assign" | "list" | "students";

const statusLabels: Record<Assignment["status"], string> = {
  not_started: "Chưa bắt đầu",
  in_progress: "Đang làm",
  completed: "Hoàn thành",
};

const stepStatusInfo: Record<string, { label: string; tone: "success" | "danger" | "warning" | "neutral" }> = {
  valid: { label: "Hợp lệ", tone: "success" },
  invalid: { label: "Chưa đúng", tone: "danger" },
  unsupported: { label: "Ngoài phạm vi", tone: "warning" },
  check_failed: { label: "Lỗi kiểm tra", tone: "warning" },
  outdated: { label: "Cần kiểm tra lại", tone: "neutral" },
};

function formatDateTime(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function toDatetimeLocalValue(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function TeacherWorkspace() {
  const { user } = useAuth();
  const { exercises, assignments, ready, error, reload, previewExercise } = useLearning();
  const isStaff = user?.role === "teacher" || user?.role === "admin";

  const [tab, setTab] = useState<TeacherTab>("assign");
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [students, setStudents] = useState<StudentAccount[]>([]);
  const [studentQuery, setStudentQuery] = useState("");
  const [loadingStudents, setLoadingStudents] = useState(false);

  // Tab 1: Create & Assign state
  const [selectedStudents, setSelectedStudents] = useState<StudentAccount[]>([]);
  const [sourceMode, setSourceMode] = useState<"new" | "existing">("new");
  const [authorForm, setAuthorForm] = useState<AuthorFormValue>(() => emptyAuthorForm("assigned"));
  const [bankQuery, setBankQuery] = useState("");
  const [selectedExerciseId, setSelectedExerciseId] = useState<string>("");
  const [note, setNote] = useState("");
  const [dueAtLocal, setDueAtLocal] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [assignError, setAssignError] = useState<string | null>(null);
  const [assignSuccess, setAssignSuccess] = useState<string | null>(null);

  // Tab 2: Manage assignments state
  const [listQuery, setListQuery] = useState("");
  const [listStatus, setListStatus] = useState<"all" | Assignment["status"]>("all");
  const [editingAssignment, setEditingAssignment] = useState<Assignment | null>(null);
  const [editNote, setEditNote] = useState("");
  const [editDueLocal, setEditDueLocal] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const [revokingAssignment, setRevokingAssignment] = useState<Assignment | null>(null);
  const [revoking, setRevoking] = useState(false);
  const [revokeError, setRevokeError] = useState<string | null>(null);

  // Tab 3: Student Attempts Inspector (TG1)
  const [inspectedStudent, setInspectedStudent] = useState<StudentAccount | null>(null);
  const [studentAttempts, setStudentAttempts] = useState<AttemptSummary[]>([]);
  const [loadingAttempts, setLoadingAttempts] = useState(false);
  const [attemptsError, setAttemptsError] = useState<string | null>(null);
  const [inspectedAttempt, setInspectedAttempt] = useState<Attempt | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const fetchStudents = useCallback(async (q: string) => {
    setLoadingStudents(true);
    try {
      const params = new URLSearchParams({ role: "student", limit: "50" });
      if (q.trim()) params.set("q", q.trim());
      const res = await apiRequest<AccountListResponse>(`/accounts?${params.toString()}`);
      setStudents(res.items);
    } catch {
      setStudents([]);
    } finally {
      setLoadingStudents(false);
    }
  }, []);

  useEffect(() => {
    if (!isStaff) return;
    void apiRequest<SkillSummary[]>("/skills").then(setSkills).catch(() => setSkills([]));
  }, [isStaff]);

  useEffect(() => {
    if (!isStaff) return;
    const handle = setTimeout(() => {
      void fetchStudents(studentQuery);
    }, 180);
    return () => clearTimeout(handle);
  }, [isStaff, studentQuery, fetchStudents]);

  const filteredBank = useMemo(() => {
    const q = bankQuery.trim().toLowerCase();
    if (!q) return exercises;
    return exercises.filter((item) =>
      `${item.key} ${item.title} ${item.equation} ${item.statement ?? ""}`.toLowerCase().includes(q),
    );
  }, [exercises, bankQuery]);

  const filteredAssignments = useMemo(() => {
    const q = listQuery.trim().toLowerCase();
    return assignments.filter((item) => {
      if (listStatus !== "all" && item.status !== listStatus) return false;
      if (!q) return true;
      const title =
        exercises.find((ex) => ex.id === item.exerciseId)?.title ??
        resolveExerciseTitle(item.exerciseKey, item.problemKind, item.assumePos);
      return `${item.studentEmail} ${title} ${item.exerciseKey} ${item.equation} ${item.note ?? ""}`
        .toLowerCase()
        .includes(q);
    });
  }, [assignments, exercises, listQuery, listStatus]);

  function toggleStudent(student: StudentAccount) {
    setAssignError(null);
    setSelectedStudents((prev) =>
      prev.some((item) => item.id === student.id)
        ? prev.filter((item) => item.id !== student.id)
        : [...prev, student],
    );
  }

  async function handleAssignSubmit() {
    if (submitting) return;
    setAssignError(null);
    setAssignSuccess(null);

    if (selectedStudents.length === 0) {
      setAssignError("Vui lòng chọn ít nhất một học sinh ở cột bên trái trước khi giao bài.");
      return;
    }
    if (sourceMode === "existing" && !selectedExerciseId) {
      setAssignError("Vui lòng chọn một bài tập từ ngân hàng.");
      return;
    }
    if (sourceMode === "new" && !authorForm.equationText.trim()) {
      setAssignError("Vui lòng nhập biểu thức hoặc phương trình gốc.");
      return;
    }

    setSubmitting(true);
    try {
      const payload: Record<string, unknown> = {
        student_ids: selectedStudents.map((s) => s.id),
        note: note.trim() || null,
        due_at: dueAtLocal ? new Date(dueAtLocal).toISOString() : null,
      };
      if (sourceMode === "existing") {
        payload.exercise_id = selectedExerciseId;
      } else {
        const exercisePayload: Record<string, unknown> = {
          equation_text: authorForm.equationText.trim(),
          problem_kind: authorForm.problemKind,
          assume_pos: authorForm.problemKind === "equation" ? authorForm.assumePos : false,
          statement: authorForm.statement.trim() || null,
          visibility: authorForm.visibility,
          difficulty_rank: authorForm.difficultyRank ? Number(authorForm.difficultyRank) : null,
          primary_skill_key: authorForm.primarySkillKey || null,
        };
        if (authorForm.exerciseKey.trim()) {
          exercisePayload.exercise_key = authorForm.exerciseKey.trim();
        }
        payload.exercise = exercisePayload;
      }

      const created = await apiRequest<unknown[]>("/assignments", {
        method: "POST",
        json: payload,
      });
      await reload();
      setAssignSuccess(`Đã giao bài thành công cho ${created.length} học sinh.`);
      setAuthorForm(emptyAuthorForm("assigned"));
      setSelectedExerciseId("");
      setNote("");
      setDueAtLocal("");
    } catch (failure) {
      setAssignError(failure instanceof Error ? failure.message : "Chưa thể giao bài tập.");
    } finally {
      setSubmitting(false);
    }
  }

  function openEditModal(item: Assignment) {
    setEditingAssignment(item);
    setEditNote(item.note ?? "");
    setEditDueLocal(toDatetimeLocalValue(item.dueAt));
    setEditError(null);
  }

  async function handleSaveAssignmentEdit() {
    if (!editingAssignment || savingEdit) return;
    setSavingEdit(true);
    setEditError(null);
    try {
      await apiRequest(`/assignments/${editingAssignment.id}`, {
        method: "PATCH",
        json: {
          note: editNote.trim() || null,
          due_at: editDueLocal ? new Date(editDueLocal).toISOString() : null,
        },
      });
      setEditingAssignment(null);
      await reload();
    } catch (failure) {
      setEditError(failure instanceof Error ? failure.message : "Chưa thể cập nhật bài giao.");
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleRevokeAssignment() {
    if (!revokingAssignment || revoking) return;
    setRevoking(true);
    setRevokeError(null);
    try {
      await apiRequest(`/assignments/${revokingAssignment.id}`, { method: "DELETE" });
      setRevokingAssignment(null);
      await reload();
    } catch (failure) {
      setRevokeError(failure instanceof Error ? failure.message : "Chưa thể thu hồi bài giao.");
    } finally {
      setRevoking(false);
    }
  }

  async function inspectStudent(student: StudentAccount) {
    setInspectedStudent(student);
    setInspectedAttempt(null);
    setLoadingAttempts(true);
    setAttemptsError(null);
    try {
      const rows = await apiRequest<AttemptSummaryResponse[]>(`/attempts?owner_id=${student.id}`);
      setStudentAttempts(rows.map(adaptSummary));
    } catch (failure) {
      setAttemptsError(failure instanceof Error ? failure.message : "Chưa thể tải danh sách bài làm.");
      setStudentAttempts([]);
    } finally {
      setLoadingAttempts(false);
    }
  }

  async function inspectAttempt(summary: AttemptSummary) {
    if (!inspectedStudent) return;
    setLoadingDetail(true);
    setAttemptsError(null);
    try {
      const detail = await apiRequest<AttemptResponse>(
        `/attempts/${summary.id}?owner_id=${inspectedStudent.id}`,
      );
      setInspectedAttempt(adaptAttempt(detail, summary.exerciseId));
    } catch (failure) {
      setAttemptsError(failure instanceof Error ? failure.message : "Chưa thể tải chi tiết bài làm.");
    } finally {
      setLoadingDetail(false);
    }
  }

  function assignToInspectedStudent(student: StudentAccount) {
    setSelectedStudents((prev) => (prev.some((s) => s.id === student.id) ? prev : [...prev, student]));
    setTab("assign");
  }

  if (!ready) return <PageState loading title="Đang tải không gian giảng viên…" />;
  if (error) return <PageState title="Chưa thể tải dữ liệu" message={error} onRetry={() => void reload()} />;

  if (!isStaff) {
    return (
      <div className="panel mx-auto max-w-lg rounded-2xl p-8 text-center">
        <GraduationCap size={36} className="mx-auto text-primary" aria-hidden="true" />
        <h1 className="mt-3 text-xl font-semibold text-neutral-90">Khu vực dành cho Giảng viên</h1>
        <p className="mt-2 text-sm text-neutral-70">
          Tài khoản hiện tại không có quyền truy cập trang quản lý và giao bài.
        </p>
        <div className="mt-5 flex justify-center">
          <LinkButton href="/exercises">Quay lại danh sách bài tập</LinkButton>
        </div>
      </div>
    );
  }

  return (
    <div className="teacher-workspace">
      <header className="teacher-header">
        <div>
          <h1>Không gian Giảng viên</h1>
          <p>Tạo bài tập thủ công, giao bài cho từng học sinh và theo dõi tiến độ làm bài.</p>
        </div>
        <div className="flex items-center gap-2 text-xs text-neutral-70">
          <Tag tone="primary">{assignments.length} bài đang giao</Tag>
          <Tag tone="neutral">{exercises.length} bài khả dụng</Tag>
        </div>
      </header>

      <div className="teacher-tabs" role="tablist" aria-label="Chức năng giảng viên">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "assign"}
          className={`teacher-tab ${tab === "assign" ? "is-active" : ""}`}
          onClick={() => setTab("assign")}
        >
          <Plus size={16} aria-hidden="true" />
          Tạo &amp; giao bài
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "list"}
          className={`teacher-tab ${tab === "list" ? "is-active" : ""}`}
          onClick={() => setTab("list")}
        >
          <ClipboardList size={16} aria-hidden="true" />
          Bài đã giao ({assignments.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "students"}
          className={`teacher-tab ${tab === "students" ? "is-active" : ""}`}
          onClick={() => setTab("students")}
        >
          <Users size={16} aria-hidden="true" />
          Học sinh &amp; bài làm
        </button>
      </div>

      {tab === "assign" && (
        <div className="teacher-assign-grid">
          <section className="panel rounded-2xl p-5 shadow-xs" aria-labelledby="select-students-title">
            <h2 id="select-students-title" className="flex items-center gap-2 text-base font-semibold text-neutral-90">
              <UserCheck size={18} className="text-primary" aria-hidden="true" />
              1. Chọn học sinh ({selectedStudents.length})
            </h2>
            <p className="mt-1 text-xs text-neutral-60">Chỉ hiển thị tài khoản học sinh đã xác thực email.</p>

            <div className="relative mt-3">
              <Search size={15} className="pointer-events-none absolute top-2.5 left-3 text-neutral-60" aria-hidden="true" />
              <input
                type="search"
                className="w-full rounded-[10px] border border-neutral-50 bg-white py-2 pr-3 pl-9 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
                placeholder="Tìm theo email học sinh..."
                value={studentQuery}
                onChange={(event) => setStudentQuery(event.target.value)}
                aria-label="Tìm theo email học sinh"
              />
            </div>

            {selectedStudents.length > 0 && (
              <div className="teacher-chip-list mt-3">
                {selectedStudents.map((student) => (
                  <span key={student.id} className="teacher-chip">
                    {student.email}
                    <button
                      type="button"
                      aria-label={`Bỏ chọn ${student.email}`}
                      onClick={() => toggleStudent(student)}
                    >
                      <X size={13} aria-hidden="true" />
                    </button>
                  </span>
                ))}
              </div>
            )}

            <div className="teacher-student-list mt-3">
              {loadingStudents ? (
                <p className="py-4 text-center text-xs text-neutral-60">Đang tìm học sinh…</p>
              ) : students.length === 0 ? (
                <p className="py-4 text-center text-xs text-neutral-60">Không tìm thấy học sinh phù hợp.</p>
              ) : (
                students.map((student) => {
                  const checked = selectedStudents.some((s) => s.id === student.id);
                  const verified = isStudentVerified(student);
                  return (
                    <label
                      key={student.id}
                      className={`teacher-student-option ${checked ? "is-selected" : ""} ${!verified ? "opacity-60" : ""}`}
                    >
                      <input
                        type="checkbox"
                        className="ui-checkbox"
                        checked={checked}
                        disabled={!verified}
                        onChange={() => toggleStudent(student)}
                      />
                      <div className="min-w-0 flex-1">
                        <div className="truncate font-medium text-neutral-90">{student.email}</div>
                        <div className="text-xs text-neutral-60">
                          {verified ? "Đã xác thực" : "Chưa xác thực email"}
                        </div>
                      </div>
                    </label>
                  );
                })
              )}
            </div>
          </section>

          <section className="panel rounded-2xl p-5 shadow-xs" aria-labelledby="author-assign-title">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="author-assign-title" className="flex items-center gap-2 text-base font-semibold text-neutral-90">
                <BookOpen size={18} className="text-primary" aria-hidden="true" />
                2. Nội dung bài tập &amp; lời nhắn
              </h2>
              <div className="inline-flex rounded-lg border border-neutral-50 bg-neutral-20 p-0.5 text-xs">
                <button
                  type="button"
                  className={`min-h-[32px] rounded-md px-3 py-1.5 ${sourceMode === "new" ? "bg-white font-medium text-neutral-90 shadow-xs" : "text-neutral-70"}`}
                  onClick={() => { setSourceMode("new"); setAssignError(null); }}
                >
                  Tạo bài mới thủ công
                </button>
                <button
                  type="button"
                  className={`min-h-[32px] rounded-md px-3 py-1.5 ${sourceMode === "existing" ? "bg-white font-medium text-neutral-90 shadow-xs" : "text-neutral-70"}`}
                  onClick={() => { setSourceMode("existing"); setAssignError(null); }}
                >
                  Chọn từ ngân hàng
                </button>
              </div>
            </div>

            <div className="mt-4">
              {sourceMode === "new" ? (
                <ExerciseAuthorForm
                  value={authorForm}
                  onChange={(next) => { setAuthorForm(next); setAssignError(null); }}
                  skills={skills}
                  onPreview={previewExercise}
                  showVisibilityToggle
                  idPrefix="teacher-assign"
                />
              ) : (
                <div className="flex flex-col gap-3">
                  <input
                    type="search"
                    className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
                    placeholder="Tìm bài theo mã, đề bài hoặc phương trình..."
                    value={bankQuery}
                    onChange={(event) => setBankQuery(event.target.value)}
                  />
                  <div className="flex max-h-64 flex-col gap-2 overflow-y-auto">
                    {filteredBank.map((item) => (
                      <label
                        key={item.id}
                        className={`flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2.5 text-sm ${
                          selectedExerciseId === item.id
                            ? "border-primary bg-primary-bg"
                            : "border-neutral-40 bg-white hover:border-primary"
                        }`}
                      >
                        <input
                          type="radio"
                          className="ui-radio"
                          name="bank-exercise"
                          checked={selectedExerciseId === item.id}
                          onChange={() => { setSelectedExerciseId(item.id); setAssignError(null); }}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium text-neutral-90">{item.title}</span>
                            <Tag tone="neutral">{PROBLEM_KIND_LABELS[item.problemKind]}</Tag>
                            {item.visibility === "assigned" && <Tag tone="warning">Riêng tư</Tag>}
                          </div>
                          <div className="mt-1 text-base text-neutral-90">
                            <MaximaMath value={item.equation} />
                          </div>
                          {item.statement && <p className="mt-0.5 text-xs text-neutral-70">{item.statement}</p>}
                        </div>
                      </label>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="mt-4 grid gap-3 border-t border-neutral-40 pt-4 sm:grid-cols-2">
              <label className="flex flex-col gap-1 text-sm">
                <span className="font-medium text-neutral-80">Lời nhắn cho học sinh <small className="font-normal text-neutral-60">(tùy chọn)</small></span>
                <textarea
                  rows={2}
                  className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
                  placeholder="vd: Làm bài này để ôn lại quy tắc chuyển vế nhé."
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                />
              </label>

              <label className="flex flex-col gap-1 text-sm">
                <span className="font-medium text-neutral-80">Hạn hoàn thành <small className="font-normal text-neutral-60">(tùy chọn)</small></span>
                <input
                  type="datetime-local"
                  className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
                  value={dueAtLocal}
                  onChange={(event) => setDueAtLocal(event.target.value)}
                />
              </label>
            </div>

            {assignError && <p role="alert" className="mt-3 text-sm text-rose-600">{assignError}</p>}
            {assignSuccess && <p role="status" className="mt-3 text-sm text-emerald-700">{assignSuccess}</p>}

            <div className="mt-4 flex justify-end">
              <Button
                size="md"
                disabled={submitting}
                onClick={() => void handleAssignSubmit()}
              >
                <Send size={15} aria-hidden="true" />
                {submitting ? "Đang giao bài…" : selectedStudents.length === 0 ? "Chọn học sinh để giao bài" : `Giao bài cho ${selectedStudents.length} học sinh`}
              </Button>
            </div>
          </section>
        </div>
      )}

      {tab === "list" && (
        <section className="panel rounded-2xl p-5 shadow-xs" aria-labelledby="assigned-list-title">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id="assigned-list-title" className="text-base font-semibold text-neutral-90">
              Danh sách bài đã giao
            </h2>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="search"
                className="rounded-[10px] border border-neutral-50 bg-white px-3 py-1.5 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
                placeholder="Lọc theo email hoặc mã bài..."
                value={listQuery}
                onChange={(event) => setListQuery(event.target.value)}
              />
              <select
                className="rounded-[10px] border border-neutral-50 bg-white px-3 py-1.5 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
                value={listStatus}
                onChange={(event) => setListStatus(event.target.value as "all" | Assignment["status"])}
              >
                <option value="all">Tất cả trạng thái</option>
                <option value="not_started">Chưa bắt đầu</option>
                <option value="in_progress">Đang làm</option>
                <option value="completed">Hoàn thành</option>
              </select>
            </div>
          </div>

          {filteredAssignments.length === 0 ? (
            <p className="py-10 text-center text-sm text-neutral-60">
              Chưa có bài giao nào khớp với bộ lọc hiện tại.
            </p>
          ) : (
            <div className="mt-4 divide-y divide-neutral-20">
              {filteredAssignments.map((item) => (
                <article key={item.id} className="flex flex-wrap items-center justify-between gap-4 py-4">
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-neutral-90">{item.studentEmail}</span>
                      <Tag tone={item.status === "completed" ? "success" : item.status === "in_progress" ? "primary" : "neutral"}>
                        {statusLabels[item.status]}
                      </Tag>
                      <Tag tone={item.visibility === "assigned" ? "warning" : "neutral"}>
                        {item.visibility === "assigned" ? "Riêng tư" : "Ngân hàng chung"}
                      </Tag>
                      <span className="text-xs text-neutral-60">{PROBLEM_KIND_LABELS[item.problemKind]}</span>
                    </div>
                    <p className="text-sm font-medium text-neutral-80">
                      {exercises.find((ex) => ex.id === item.exerciseId)?.title ??
                        resolveExerciseTitle(item.exerciseKey, item.problemKind, item.assumePos)}
                    </p>
                    <div className="text-lg text-neutral-90">
                      <MaximaMath value={item.equation} />
                    </div>
                    {item.statement && <p className="text-xs text-neutral-70">{item.statement}</p>}
                    {item.note && <p className="text-xs text-neutral-80">Ghi chú: {item.note}</p>}
                    <div className="flex flex-wrap gap-4 text-xs text-neutral-60">
                      <span>Giao lúc: {formatDateTime(item.assignedAt)}</span>
                      {item.dueAt && (
                        <span className="inline-flex items-center gap-1">
                          <CalendarClock size={13} aria-hidden="true" />
                          Hạn: {formatDateTime(item.dueAt)}
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button variant="outline" size="sm" onClick={() => openEditModal(item)}>
                      <Pencil size={14} aria-hidden="true" />
                      Sửa ghi chú/hạn
                    </Button>
                    <Button
                      variant="text"
                      tone="danger"
                      size="sm"
                      onClick={() => {
                        setRevokeError(null);
                        setRevokingAssignment(item);
                      }}
                    >
                      <Trash2 size={14} aria-hidden="true" />
                      Thu hồi
                    </Button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "students" && (
        <div className="teacher-inspector-grid">
          <section className="panel rounded-2xl p-5 shadow-xs" aria-labelledby="students-browse-title">
            <h2 id="students-browse-title" className="text-base font-semibold text-neutral-90">
              Danh sách học sinh
            </h2>
            <input
              type="search"
              className="mt-3 w-full rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
              placeholder="Tìm email học sinh..."
              value={studentQuery}
              onChange={(event) => setStudentQuery(event.target.value)}
            />
            <div className="teacher-student-list mt-3">
              {students.map((student) => (
                <button
                  key={student.id}
                  type="button"
                  className={`teacher-student-option text-left ${inspectedStudent?.id === student.id ? "is-selected" : ""}`}
                  onClick={() => void inspectStudent(student)}
                >
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium text-neutral-90">{student.email}</div>
                    <div className="text-xs text-neutral-60">
                      {isStudentVerified(student) ? "Đã xác thực" : "Chưa xác thực"}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </section>

          <section className="panel rounded-2xl p-5 shadow-xs" aria-labelledby="student-attempts-title">
            {!inspectedStudent ? (
              <p className="py-12 text-center text-sm text-neutral-60">
                Chọn một học sinh bên trái để xem lịch sử làm bài (chỉ đọc; hội thoại với trợ giảng AI luôn được giữ riêng tư).
              </p>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-20 pb-3">
                  <div>
                    <h2 id="student-attempts-title" className="text-base font-semibold text-neutral-90">
                      Bài làm của {inspectedStudent.email}
                    </h2>
                    <p className="text-xs text-neutral-60">
                      Chế độ chỉ đọc. Bài làm đã ẩn và hội thoại trợ giảng AI không hiển thị.
                    </p>
                  </div>
                  <Button size="sm" variant="outline" onClick={() => assignToInspectedStudent(inspectedStudent)}>
                    <Plus size={14} aria-hidden="true" />
                    Giao bài cho học sinh này
                  </Button>
                </div>

                {attemptsError && <p role="alert" className="text-sm text-rose-600">{attemptsError}</p>}

                {loadingAttempts ? (
                  <p className="py-6 text-center text-sm text-neutral-60">Đang tải bài làm…</p>
                ) : studentAttempts.length === 0 ? (
                  <p className="py-6 text-center text-sm text-neutral-60">Học sinh này chưa có bài làm nào đang hiển thị.</p>
                ) : (
                  <div className="divide-y divide-neutral-20">
                    {studentAttempts.map((attempt) => (
                      <div key={attempt.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="text-xs text-neutral-60">#{attempt.id}</span>
                            <Tag tone={attempt.completed ? "success" : "primary"}>
                              {attempt.completed ? "Hoàn thành" : "Đang làm"}
                            </Tag>
                            <span className="text-xs text-neutral-60">{PROBLEM_KIND_LABELS[attempt.problemKind]}</span>
                          </div>
                          {exercises.find((ex) => ex.id === attempt.exerciseId)?.title && (
                            <p className="mt-1 text-sm font-medium text-neutral-80">
                              {exercises.find((ex) => ex.id === attempt.exerciseId)?.title}
                            </p>
                          )}
                          <div className="mt-1 text-base text-neutral-90">
                            <MaximaMath value={attempt.originalEquation} />
                          </div>
                        </div>
                        <Button size="sm" variant="outline" onClick={() => void inspectAttempt(attempt)}>
                          <Eye size={14} aria-hidden="true" />
                          Xem các bước
                        </Button>
                      </div>
                    ))}
                  </div>
                )}

                {loadingDetail && <p className="text-sm text-neutral-60">Đang tải chi tiết các bước…</p>}

                {inspectedAttempt && !loadingDetail && (
                  <div className="rounded-xl border border-neutral-40 bg-neutral-20/50 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold text-neutral-90">
                        Chi tiết bài làm #{inspectedAttempt.id}
                      </h3>
                      <Tag tone={inspectedAttempt.completed ? "success" : "primary"}>
                        {inspectedAttempt.completed ? (
                          <span className="inline-flex items-center gap-1"><CheckCircle2 size={13} />Hoàn thành</span>
                        ) : (
                          <span className="inline-flex items-center gap-1"><Clock3 size={13} />Đang làm</span>
                        )}
                      </Tag>
                    </div>
                    {inspectedAttempt.statement && (
                      <p className="mt-1 text-xs text-neutral-70">{inspectedAttempt.statement}</p>
                    )}
                    <div className="mt-2 rounded-lg bg-white px-3 py-2 text-sm">
                      <span className="mr-2 text-xs text-neutral-60">Đề bài:</span>
                      <MaximaMath value={inspectedAttempt.originalEquation} />
                    </div>
                    {inspectedAttempt.steps.length === 0 ? (
                      <p className="mt-3 text-xs text-neutral-60">Học sinh chưa gửi bước giải nào.</p>
                    ) : (
                      <ol className="mt-3 space-y-2">
                        {inspectedAttempt.steps.map((step) => {
                          const info = stepStatusInfo[step.status] ?? stepStatusInfo.outdated;
                          return (
                            <li key={step.id} className="rounded-lg border border-neutral-40 bg-white px-3 py-2 text-sm">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex items-center gap-2">
                                  <span className="text-xs font-medium text-neutral-60">Bước {step.position}:</span>
                                  <MaximaMath value={step.equation} />
                                </div>
                                <Tag tone={info.tone}>{info.label}</Tag>
                              </div>
                              {step.feedback && (
                                <p className="mt-1 text-xs text-neutral-70">{step.feedback}</p>
                              )}
                            </li>
                          );
                        })}
                      </ol>
                    )}
                  </div>
                )}
              </div>
            )}
          </section>
        </div>
      )}

      <Modal
        open={Boolean(editingAssignment)}
        onClose={() => { if (!savingEdit) setEditingAssignment(null); }}
        title="Cập nhật bài đã giao"
      >
        <div className="flex flex-col gap-3 text-sm">
          <p className="text-neutral-70">
            Học sinh: <strong>{editingAssignment?.studentEmail}</strong>
          </p>
          <label className="flex flex-col gap-1">
            <span>Lời nhắn cho học sinh</span>
            <textarea
              rows={2}
              className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
              value={editNote}
              onChange={(event) => setEditNote(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>Hạn hoàn thành</span>
            <input
              type="datetime-local"
              className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
              value={editDueLocal}
              onChange={(event) => setEditDueLocal(event.target.value)}
            />
          </label>
          {editError && <p role="alert" className="text-rose-600">{editError}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" disabled={savingEdit} onClick={() => setEditingAssignment(null)}>
              Hủy
            </Button>
            <Button disabled={savingEdit} onClick={() => void handleSaveAssignmentEdit()}>
              {savingEdit ? "Đang lưu…" : "Lưu thay đổi"}
            </Button>
          </div>
        </div>
      </Modal>

      <Modal
        open={Boolean(revokingAssignment)}
        onClose={() => { if (!revoking) setRevokingAssignment(null); }}
        title="Thu hồi bài đã giao"
      >
        <div className="flex flex-col gap-3 text-sm">
          <p>
            Bạn có chắc muốn thu hồi bài giao cho <strong>{revokingAssignment?.studentEmail}</strong>?
            Các bài làm học sinh đã bắt đầu vẫn được giữ nguyên trong lịch sử.
          </p>
          {revokeError && <p role="alert" className="text-rose-600">{revokeError}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" disabled={revoking} onClick={() => setRevokingAssignment(null)}>
              Hủy
            </Button>
            <Button tone="danger" disabled={revoking} onClick={() => void handleRevokeAssignment()}>
              {revoking ? "Đang thu hồi…" : "Thu hồi"}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
