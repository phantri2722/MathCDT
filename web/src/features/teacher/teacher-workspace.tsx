"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  BookPlus,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  ClipboardList,
  Clock3,
  Eye,
  GraduationCap,
  LoaderCircle,
  Pencil,
  Plus,
  Search,
  Send,
  Sparkles,
  Trash2,
  TriangleAlert,
  Users,
  X,
} from "lucide-react";
import { apiRequest } from "@/shared/api/client";
import { useAuth } from "@/features/accounts/auth-context";
import {
  PROBLEM_KIND_LABELS,
  STEP_STATUS_LABELS,
  STEP_STATUS_TONES,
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
  type StepStatus,
} from "@/shared/learning";
import { MaximaMath } from "@/shared/math/math-step-input";
import { Modal } from "@/shared/ui/dialog";
import { PageState } from "@/shared/ui/page-state";
import { Button, LinkButton, Tag } from "@/shared/ui/primitives";
import { ExerciseAuthorForm, emptyAuthorForm, type AuthorFormValue } from "./exercise-author-form";
import { AiAssignmentWorkspace } from "./ai-assignment-workspace";
import { formatDateTime } from "./teacher-datetime";
import { fetchStudentRoster, isStudentVerified, type StudentAccount } from "./teacher-roster";
import "./teacher-workspace.css";

type TeacherTab = "assign" | "ai" | "list" | "students";
const TAB_ORDER: TeacherTab[] = ["assign", "ai", "list", "students"];

const statusLabels: Record<Assignment["status"], string> = {
  not_started: "Chưa bắt đầu",
  in_progress: "Đang làm",
  completed: "Hoàn thành",
};

function StepStatusIcon({ status }: { status: StepStatus }) {
  if (status === "valid") return <CheckCircle2 size={12} aria-hidden="true" />;
  if (status === "invalid" || status === "check_failed") return <TriangleAlert size={12} aria-hidden="true" />;
  if (status === "pending") return <LoaderCircle size={12} className="animate-spin motion-reduce:animate-none" aria-hidden="true" />;
  return <CircleHelp size={12} aria-hidden="true" />;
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
  const { exercises, assignments, ready, error, reload, createExercise, previewExercise, aiGenerateExercise, aiClassifyExercise } = useLearning();
  const isStaff = user?.role === "teacher" || user?.role === "admin";

  const [tab, setTab] = useState<TeacherTab>("assign");
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [skillsError, setSkillsError] = useState<string | null>(null);
  const [students, setStudents] = useState<StudentAccount[]>([]);
  const [studentQuery, setStudentQuery] = useState("");
  const [loadingStudents, setLoadingStudents] = useState(false);
  const [studentsError, setStudentsError] = useState<string | null>(null);
  const tabRefs = useRef<Record<TeacherTab, HTMLButtonElement | null>>({ assign: null, ai: null, list: null, students: null });
  const bankSearchRef = useRef<HTMLInputElement>(null);
  const studentSearchRef = useRef<HTMLInputElement>(null);

  // Tab 1: Create & Assign state
  const [selectedStudents, setSelectedStudents] = useState<StudentAccount[]>([]);
  const [sourceMode, setSourceMode] = useState<"new" | "existing">("new");
  const [authorForm, setAuthorForm] = useState<AuthorFormValue>(() => emptyAuthorForm("assigned"));
  const [shareToBank, setShareToBank] = useState(false);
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

  // Tab 3: Student Attempts Inspector
  const [inspectedStudent, setInspectedStudent] = useState<StudentAccount | null>(null);
  const [studentAttempts, setStudentAttempts] = useState<AttemptSummary[]>([]);
  const [loadingAttempts, setLoadingAttempts] = useState(false);
  const [attemptsError, setAttemptsError] = useState<string | null>(null);
  const [inspectedAttempt, setInspectedAttempt] = useState<Attempt | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const fetchStudents = useCallback(async (q: string) => {
    setLoadingStudents(true);
    setStudentsError(null);
    try {
      const res = await fetchStudentRoster(q);
      setStudents(res.items);
    } catch (failure) {
      setStudents([]);
      setStudentsError(failure instanceof Error ? failure.message : "Chưa thể tải danh sách học sinh.");
    } finally {
      setLoadingStudents(false);
    }
  }, []);

  const loadSkills = useCallback(async () => {
    setSkillsError(null);
    try {
      const rows = await apiRequest<SkillSummary[]>("/skills");
      setSkills(rows);
    } catch (failure) {
      setSkills([]);
      setSkillsError(failure instanceof Error ? failure.message : "Chưa thể tải danh sách kỹ năng.");
    }
  }, []);

  useEffect(() => {
    if (!isStaff) return;
    void loadSkills();
  }, [isStaff, loadSkills]);

  useEffect(() => {
    if (!isStaff) return;
    const handle = setTimeout(() => {
      void fetchStudents(studentQuery);
    }, 180);
    return () => clearTimeout(handle);
  }, [isStaff, studentQuery, fetchStudents]);

  const hasUnsavedDraft = Boolean(
    authorForm.equationText.trim() ||
    authorForm.statement.trim() ||
    note.trim() ||
    dueAtLocal.trim(),
  );
  useEffect(() => {
    if (!hasUnsavedDraft) return;
    const warnBeforeLeaving = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warnBeforeLeaving);
    return () => window.removeEventListener("beforeunload", warnBeforeLeaving);
  }, [hasUnsavedDraft]);

  const sortedStudents = useMemo(() => {
    return [...students].sort((a, b) => Number(isStudentVerified(b)) - Number(isStudentVerified(a)));
  }, [students]);

  const verifiedStudents = useMemo(
    () => sortedStudents.filter(isStudentVerified),
    [sortedStudents],
  );

  const filteredBank = useMemo(() => {
    const q = bankQuery.trim().toLowerCase();
    if (!q) return exercises;
    return exercises.filter((item) =>
      `${item.title} ${item.equation} ${item.statement ?? ""}`.toLowerCase().includes(q),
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
      return `${item.studentEmail} ${title} ${item.equation} ${item.note ?? ""}`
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

  function selectAllVerified() {
    setAssignError(null);
    setSelectedStudents((prev) => {
      const existing = new Set(prev.map((s) => s.id));
      const added = verifiedStudents.filter((s) => !existing.has(s.id));
      return [...prev, ...added];
    });
  }

  async function handlePrimarySubmit() {
    if (submitting) return;
    setAssignError(null);
    setAssignSuccess(null);

    if (sourceMode === "existing") {
      if (!selectedExerciseId) {
        setAssignError("Vui lòng chọn một bài tập từ ngân hàng.");
        bankSearchRef.current?.focus();
        return;
      }
      if (selectedStudents.length === 0) {
        setAssignError("Vui lòng chọn ít nhất một học sinh trước khi giao bài.");
        studentSearchRef.current?.focus();
        return;
      }
    } else if (!authorForm.equationText.trim()) {
      setAssignError("Vui lòng nhập biểu thức hoặc phương trình.");
      return;
    }

    setSubmitting(true);
    try {
      // Save directly to public exercise bank when creating a new exercise with no students selected.
      if (sourceMode === "new" && selectedStudents.length === 0) {
        await createExercise({
          equationText: authorForm.equationText.trim(),
          problemKind: authorForm.problemKind,
          assumePos: authorForm.problemKind === "equation" ? authorForm.assumePos : false,
          statement: authorForm.statement.trim() || null,
          visibility: "public",
          difficultyRank: authorForm.difficultyRank ? Number(authorForm.difficultyRank) : null,
          primarySkillKey: authorForm.primarySkillKey || null,
        });
        setAssignSuccess("Đã thêm bài tập mới vào ngân hàng chung.");
        setAuthorForm(emptyAuthorForm("assigned"));
        setShareToBank(false);
        return;
      }

      const payload: Record<string, unknown> = {
        student_ids: selectedStudents.map((s) => s.id),
        note: note.trim() || null,
        due_at: dueAtLocal ? new Date(dueAtLocal).toISOString() : null,
      };
      if (sourceMode === "existing") {
        payload.exercise_id = selectedExerciseId;
      } else {
        payload.exercise = {
          equation_text: authorForm.equationText.trim(),
          problem_kind: authorForm.problemKind,
          assume_pos: authorForm.problemKind === "equation" ? authorForm.assumePos : false,
          statement: authorForm.statement.trim() || null,
          visibility: shareToBank ? "public" : "assigned",
          difficulty_rank: authorForm.difficultyRank ? Number(authorForm.difficultyRank) : null,
          primary_skill_key: authorForm.primarySkillKey || null,
        };
      }

      const created = await apiRequest<unknown[]>("/assignments", {
        method: "POST",
        json: payload,
      });
      await reload();
      setAssignSuccess(`Đã giao bài thành công cho ${created.length} học sinh.`);
      setAuthorForm(emptyAuthorForm("assigned"));
      setShareToBank(false);
      setSelectedExerciseId("");
      setNote("");
      setDueAtLocal("");
    } catch (failure) {
      setAssignError(failure instanceof Error ? failure.message : "Chưa thể thực hiện yêu cầu.");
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
  const loadError = error && <PageState title="Chưa thể tải dữ liệu" message={error} onRetry={() => void reload()} />;

  if (!isStaff) {
    if (loadError) return loadError;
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

  const isBankOnlySave = sourceMode === "new" && selectedStudents.length === 0;
  const primaryButtonLabel = submitting
    ? isBankOnlySave
      ? "Đang lưu bài…"
      : "Đang giao bài…"
    : isBankOnlySave
      ? "Lưu vào ngân hàng chung"
      : selectedStudents.length === 0
        ? "Chọn học sinh để giao bài"
        : `Giao bài cho ${selectedStudents.length} học sinh`;

  return <>
    {loadError}
    <div className="teacher-workspace" hidden={Boolean(error)}>
      <header className="teacher-header">
        <div>
          <h1>Không gian Giảng viên</h1>
          <p>Soạn bài tập, giao cho học sinh và theo dõi tiến độ làm bài.</p>
        </div>
      </header>

      <div
        className="teacher-tabs"
        role="tablist"
        aria-label="Chức năng giảng viên"
        onKeyDown={(event) => {
          const currentIdx = TAB_ORDER.indexOf(tab);
          let nextIdx = -1;
          if (event.key === "ArrowRight") nextIdx = (currentIdx + 1) % TAB_ORDER.length;
          else if (event.key === "ArrowLeft") nextIdx = (currentIdx - 1 + TAB_ORDER.length) % TAB_ORDER.length;
          else if (event.key === "Home") nextIdx = 0;
          else if (event.key === "End") nextIdx = TAB_ORDER.length - 1;
          if (nextIdx >= 0) {
            event.preventDefault();
            const nextTab = TAB_ORDER[nextIdx];
            setTab(nextTab);
            requestAnimationFrame(() => tabRefs.current[nextTab]?.focus());
          }
        }}
      >
        <button
          ref={(el) => { tabRefs.current.assign = el; }}
          id="teacher-tab-assign"
          type="button"
          role="tab"
          aria-selected={tab === "assign"}
          aria-controls="teacher-panel-assign"
          tabIndex={tab === "assign" ? 0 : -1}
          className={`teacher-tab ${tab === "assign" ? "is-active" : ""}`}
          onClick={() => setTab("assign")}
        >
          <Plus size={15} aria-hidden="true" />
          Tạo &amp; giao bài
        </button>
        <button
          ref={(el) => { tabRefs.current.ai = el; }}
          id="teacher-tab-ai"
          type="button"
          role="tab"
          aria-selected={tab === "ai"}
          aria-controls="teacher-panel-ai"
          tabIndex={tab === "ai" ? 0 : -1}
          className={`teacher-tab ${tab === "ai" ? "is-active" : ""}`}
          onClick={() => setTab("ai")}
        >
          <Sparkles size={15} aria-hidden="true" />
          Giao bài AI
        </button>
        <button
          ref={(el) => { tabRefs.current.list = el; }}
          id="teacher-tab-list"
          type="button"
          role="tab"
          aria-selected={tab === "list"}
          aria-controls="teacher-panel-list"
          tabIndex={tab === "list" ? 0 : -1}
          className={`teacher-tab ${tab === "list" ? "is-active" : ""}`}
          onClick={() => setTab("list")}
        >
          <ClipboardList size={15} aria-hidden="true" />
          Bài đã giao
          <span className="teacher-tab-count">({assignments.length})</span>
        </button>
        <button
          ref={(el) => { tabRefs.current.students = el; }}
          id="teacher-tab-students"
          type="button"
          role="tab"
          aria-selected={tab === "students"}
          aria-controls="teacher-panel-students"
          tabIndex={tab === "students" ? 0 : -1}
          className={`teacher-tab ${tab === "students" ? "is-active" : ""}`}
          onClick={() => setTab("students")}
        >
          <Users size={15} aria-hidden="true" />
          Học sinh &amp; bài làm
        </button>
      </div>

      {tab === "assign" && (
        <div
          id="teacher-panel-assign"
          role="tabpanel"
          aria-labelledby="teacher-tab-assign"
          className="teacher-assign-grid"
        >
          {/* Primary column: Exercise content */}
          <section className="teacher-card" aria-labelledby="author-assign-title">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="author-assign-title" className="text-base font-semibold text-neutral-100">
                Nội dung bài tập
              </h2>
              <div className="inline-flex rounded-lg border border-neutral-30 bg-neutral-20 p-0.5 text-xs" role="group" aria-label="Nguồn bài tập">
                <button
                  type="button"
                  aria-pressed={sourceMode === "new"}
                  className={`min-h-[30px] rounded-md px-3 py-1 transition-colors ${
                    sourceMode === "new"
                      ? "bg-surface-elevated font-medium text-neutral-100 shadow-xs"
                      : "text-neutral-70 hover:text-neutral-100"
                  }`}
                  onClick={() => {
                    setSourceMode("new");
                    setAssignError(null);
                  }}
                >
                  Tạo bài mới
                </button>
                <button
                  type="button"
                  aria-pressed={sourceMode === "existing"}
                  className={`min-h-[30px] rounded-md px-3 py-1 transition-colors ${
                    sourceMode === "existing"
                      ? "bg-surface-elevated font-medium text-neutral-100 shadow-xs"
                      : "text-neutral-70 hover:text-neutral-100"
                  }`}
                  onClick={() => {
                    setSourceMode("existing");
                    setAssignError(null);
                  }}
                >
                  Chọn từ ngân hàng ({exercises.length})
                </button>
              </div>
            </div>

            <div className="mt-4">
              {sourceMode === "new" ? (
                <ExerciseAuthorForm
                  value={authorForm}
                  onChange={(next) => {
                    setAuthorForm(next);
                    setAssignError(null);
                  }}
                  skills={skills}
                  skillsError={skillsError}
                  onRetrySkills={() => void loadSkills()}
                  onPreview={previewExercise}
                  onAiGenerate={aiGenerateExercise}
                  onAiClassify={aiClassifyExercise}
                  idPrefix="teacher-assign"
                />
              ) : (
                <div className="flex flex-col gap-3">
                  <div className="relative">
                    <Search
                      size={15}
                      className="pointer-events-none absolute top-2.5 left-3 text-neutral-60"
                      aria-hidden="true"
                    />
                    <input
                      ref={bankSearchRef}
                      type="search"
                      aria-label="Tìm bài tập trong ngân hàng"
                      className="w-full rounded-[10px] border border-neutral-50 bg-surface-input py-2 pr-3 pl-9 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
                      placeholder="Tìm theo tên bài, đề bài hoặc phương trình..."
                      value={bankQuery}
                      onChange={(event) => setBankQuery(event.target.value)}
                    />
                  </div>
                  <div className="flex max-h-80 flex-col gap-2 overflow-y-auto">
                    {filteredBank.length === 0 ? (
                      <p className="py-6 text-center text-xs text-neutral-60">
                        Không tìm thấy bài tập phù hợp.
                      </p>
                    ) : (
                      filteredBank.map((item) => (
                        <label
                          key={item.id}
                          className={`flex cursor-pointer items-center gap-3 rounded-xl border px-3.5 py-2.5 text-sm transition-colors ${
                            selectedExerciseId === item.id
                              ? "border-primary bg-primary-bg"
                              : "border-neutral-40 bg-neutral-10 hover:border-primary"
                          }`}
                        >
                          <input
                            type="radio"
                            className="ui-radio"
                            name="bank-exercise"
                            checked={selectedExerciseId === item.id}
                            onChange={() => {
                              setSelectedExerciseId(item.id);
                              setAssignError(null);
                            }}
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-medium text-neutral-100">{item.title}</span>
                              <Tag tone="neutral">{PROBLEM_KIND_LABELS[item.problemKind]}</Tag>
                              {item.visibility === "assigned" && <Tag tone="warning">Riêng tư</Tag>}
                            </div>
                            <div className="mt-1 text-base text-neutral-90">
                              <MaximaMath value={item.equation} />
                            </div>
                            {item.statement && <p className="mt-0.5 text-xs text-neutral-60">{item.statement}</p>}
                          </div>
                        </label>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Secondary column: Recipients & Delivery */}
          <aside className="teacher-card flex flex-col gap-4" aria-labelledby="select-students-title">
            <div>
              <div className="flex items-center justify-between gap-2">
                <h2 id="select-students-title" className="text-base font-semibold text-neutral-100">
                  Học sinh nhận bài
                  {selectedStudents.length > 0 && (
                    <span className="ml-1.5 text-xs font-normal text-neutral-60">
                      ({selectedStudents.length} đã chọn)
                    </span>
                  )}
                </h2>
                {selectedStudents.length > 0 ? (
                  <button
                    type="button"
                    className="inline-flex min-h-[28px] items-center rounded-md px-2 py-1 text-xs font-medium text-neutral-60 hover:bg-neutral-20 hover:text-neutral-100"
                    onClick={() => setSelectedStudents([])}
                  >
                    Bỏ chọn
                  </button>
                ) : (
                  verifiedStudents.length > 0 && (
                    <button
                      type="button"
                      className="inline-flex min-h-[28px] items-center rounded-md px-2 py-1 text-xs font-medium text-neutral-60 hover:bg-neutral-20 hover:text-neutral-100"
                      onClick={selectAllVerified}
                    >
                      Chọn tất cả
                    </button>
                  )
                )}
              </div>

              <div className="relative mt-2.5">
                <Search
                  size={15}
                  className="pointer-events-none absolute top-2.5 left-3 text-neutral-60"
                  aria-hidden="true"
                />
                <input
                  ref={studentSearchRef}
                  type="search"
                  className="w-full rounded-[10px] border border-neutral-50 bg-surface-input py-2 pr-3 pl-9 text-sm text-neutral-90 placeholder:text-neutral-60 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
                  placeholder="Tìm email học sinh..."
                  value={studentQuery}
                  onChange={(event) => setStudentQuery(event.target.value)}
                  aria-label="Tìm theo email học sinh"
                />
              </div>

              {selectedStudents.length > 0 && (
                <div className="teacher-chip-list mt-2.5">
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

              <div className="teacher-student-list mt-2.5">
                {loadingStudents ? (
                  <p className="py-4 text-center text-xs text-neutral-60">Đang tìm học sinh…</p>
                ) : studentsError ? (
                  <div role="alert" className="flex flex-col items-center gap-2 rounded-lg border border-danger-border bg-danger-bg px-3 py-3 text-center text-xs text-danger">
                    <p>{studentsError}</p>
                    <Button variant="outline" size="sm" onClick={() => void fetchStudents(studentQuery)}>
                      Thử lại
                    </Button>
                  </div>
                ) : sortedStudents.length === 0 ? (
                  <p className="py-4 text-center text-xs text-neutral-60">Không tìm thấy học sinh phù hợp.</p>
                ) : (
                  sortedStudents.map((student) => {
                    const checked = selectedStudents.some((s) => s.id === student.id);
                    const verified = isStudentVerified(student);
                    return (
                      <label
                        key={student.id}
                        className={`teacher-student-option ${checked ? "is-selected" : ""} ${!verified ? "opacity-55" : ""}`}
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
                          {!verified && (
                            <div className="text-xs text-neutral-60">Chưa xác thực email</div>
                          )}
                        </div>
                      </label>
                    );
                  })
                )}
              </div>
            </div>

            {selectedStudents.length > 0 ? (
              <div className="flex flex-col gap-3 border-t border-neutral-30 pt-3.5">
                <label className="flex flex-col gap-1 text-xs">
                  <span className="font-medium text-neutral-70">
                    Lời nhắn <span className="font-normal text-neutral-60">(tùy chọn)</span>
                  </span>
                  <textarea
                    rows={2}
                    className="rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
                    placeholder="vd: Ôn lại quy tắc chuyển vế nhé."
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                  />
                </label>

                <label className="flex flex-col gap-1 text-xs">
                  <span className="font-medium text-neutral-70">
                    Hạn hoàn thành <span className="font-normal text-neutral-60">(tùy chọn)</span>
                  </span>
                  <input
                    type="datetime-local"
                    className="rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
                    value={dueAtLocal}
                    onChange={(event) => setDueAtLocal(event.target.value)}
                  />
                </label>

                {sourceMode === "new" && (
                  <label className="flex items-start gap-2 pt-0.5 text-xs text-neutral-70">
                    <input
                      type="checkbox"
                      className="ui-checkbox mt-0.5"
                      checked={shareToBank}
                      onChange={(event) => setShareToBank(event.target.checked)}
                    />
                    <span>Đồng thời lưu vào ngân hàng bài tập chung</span>
                  </label>
                )}
              </div>
            ) : (
              sourceMode === "new" && (
                <p className="border-t border-neutral-30 pt-3 text-xs leading-relaxed text-neutral-60">
                  Chưa chọn học sinh — bài tập mới sẽ được lưu vào <strong>ngân hàng chung</strong>, hoặc chọn học sinh ở trên để giao ngay.
                </p>
              )
            )}

            {assignError && <p role="alert" className="text-xs text-danger">{assignError}</p>}
            {assignSuccess && <p role="status" className="text-xs text-success">{assignSuccess}</p>}

            <Button
              size="md"
              className="w-full"
              disabled={submitting}
              onClick={() => void handlePrimarySubmit()}
            >
              {isBankOnlySave ? (
                <BookPlus size={15} aria-hidden="true" />
              ) : (
                <Send size={15} aria-hidden="true" />
              )}
              {primaryButtonLabel}
            </Button>
          </aside>
        </div>
      )}

      <section
        id="teacher-panel-ai"
        role="tabpanel"
        aria-labelledby="teacher-tab-ai"
        hidden={tab !== "ai"}
      >
        <AiAssignmentWorkspace key={user?.accountId} active={tab === "ai" && !error} skills={skills} onReload={reload} />
      </section>

      {tab === "list" && (
        <section
          id="teacher-panel-list"
          role="tabpanel"
          aria-labelledby="teacher-tab-list"
          className="teacher-card"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id="assigned-list-title" className="text-base font-semibold text-neutral-100">
              Danh sách bài đã giao
            </h2>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="search"
                aria-label="Lọc bài đã giao theo email hoặc đề bài"
                className="rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-1.5 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
                placeholder="Lọc theo email hoặc đề bài..."
                value={listQuery}
                onChange={(event) => setListQuery(event.target.value)}
              />
              <div className="relative">
                <select
                  aria-label="Lọc bài đã giao theo trạng thái"
                  className="appearance-none rounded-[10px] border border-neutral-50 bg-surface-input py-1.5 pr-9 pl-3 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
                  value={listStatus}
                  onChange={(event) => setListStatus(event.target.value as "all" | Assignment["status"])}
                >
                  <option value="all">Tất cả trạng thái</option>
                  <option value="not_started">Chưa bắt đầu</option>
                  <option value="in_progress">Đang làm</option>
                  <option value="completed">Hoàn thành</option>
                </select>
                <ChevronDown
                  size={15}
                  aria-hidden="true"
                  className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-neutral-60"
                />
              </div>
            </div>
          </div>

          {filteredAssignments.length === 0 ? (
            <p className="py-10 text-center text-sm text-neutral-60">
              Chưa có bài giao nào khớp với bộ lọc hiện tại.
            </p>
          ) : (
            <div className="mt-4 divide-y divide-neutral-30">
              {filteredAssignments.map((item) => (
                <article key={item.id} className="flex flex-wrap items-center justify-between gap-4 py-4">
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-neutral-100">{item.studentEmail}</span>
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
        <div
          id="teacher-panel-students"
          role="tabpanel"
          aria-labelledby="teacher-tab-students"
          className="teacher-inspector-grid"
        >
          <section className="teacher-card" aria-labelledby="students-browse-title">
            <h2 id="students-browse-title" className="text-base font-semibold text-neutral-100">
              Danh sách học sinh
            </h2>
            <input
              type="search"
              aria-label="Tìm học sinh theo email"
              className="mt-3 w-full rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 text-sm text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
              placeholder="Tìm email học sinh..."
              value={studentQuery}
              onChange={(event) => setStudentQuery(event.target.value)}
            />
            <div className="teacher-student-list mt-3">
              {studentsError ? (
                <div role="alert" className="flex flex-col items-center gap-2 rounded-lg border border-danger-border bg-danger-bg px-3 py-3 text-center text-xs text-danger">
                  <p>{studentsError}</p>
                  <Button variant="outline" size="sm" onClick={() => void fetchStudents(studentQuery)}>
                    Thử lại
                  </Button>
                </div>
              ) : sortedStudents.map((student) => (
                <button
                  key={student.id}
                  type="button"
                  className={`teacher-student-option text-left ${inspectedStudent?.id === student.id ? "is-selected" : ""}`}
                  onClick={() => void inspectStudent(student)}
                >
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium text-neutral-90">{student.email}</div>
                    {!isStudentVerified(student) && (
                      <div className="text-xs text-neutral-60">Chưa xác thực</div>
                    )}
                  </div>
                </button>
              ))}
            </div>
          </section>

          <section className="teacher-card" aria-labelledby="student-attempts-title">
            {!inspectedStudent ? (
              <p className="py-12 text-center text-sm text-neutral-60">
                Chọn một học sinh bên trái để xem lịch sử làm bài (hội thoại trợ giảng AI luôn được giữ riêng tư).
              </p>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-30 pb-3">
                  <div>
                    <h2 id="student-attempts-title" className="text-base font-semibold text-neutral-100">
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

                {attemptsError && <p role="alert" className="text-sm text-danger">{attemptsError}</p>}

                {loadingAttempts ? (
                  <p className="py-6 text-center text-sm text-neutral-60">Đang tải bài làm…</p>
                ) : studentAttempts.length === 0 ? (
                  <p className="py-6 text-center text-sm text-neutral-60">Học sinh này chưa có bài làm nào đang hiển thị.</p>
                ) : (
                  <div className="divide-y divide-neutral-30">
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
                      <h3 className="text-sm font-semibold text-neutral-100">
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
                    <div className="mt-2 rounded-lg bg-neutral-10 px-3 py-2 text-sm">
                      <span className="mr-2 text-xs text-neutral-60">Đề bài:</span>
                      <MaximaMath value={inspectedAttempt.originalEquation} />
                    </div>
                    {inspectedAttempt.steps.length === 0 ? (
                      <p className="mt-3 text-xs text-neutral-60">Học sinh chưa gửi bước giải nào.</p>
                    ) : (
                      <ol className="mt-3 space-y-2">
                        {inspectedAttempt.steps.map((step) => {
                          const status: StepStatus = step.status in STEP_STATUS_LABELS ? step.status : "outdated";
                          return (
                            <li key={step.id} className="rounded-lg border border-neutral-40 bg-neutral-10 px-3 py-2 text-sm">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex items-center gap-2">
                                  <span className="text-xs font-medium text-neutral-60">Bước {step.position}:</span>
                                  <MaximaMath value={step.equation} />
                                </div>
                                <Tag tone={STEP_STATUS_TONES[status]}>
                                  <StepStatusIcon status={status} />
                                  {STEP_STATUS_LABELS[status]}
                                </Tag>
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
        open={!error && Boolean(editingAssignment)}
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
              className="rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
              value={editNote}
              onChange={(event) => setEditNote(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>Hạn hoàn thành</span>
            <input
              type="datetime-local"
              className="rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
              value={editDueLocal}
              onChange={(event) => setEditDueLocal(event.target.value)}
            />
          </label>
          {editError && <p role="alert" className="text-danger">{editError}</p>}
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
        open={!error && Boolean(revokingAssignment)}
        onClose={() => { if (!revoking) setRevokingAssignment(null); }}
        title="Thu hồi bài đã giao"
      >
        <div className="flex flex-col gap-3 text-sm">
          <p>
            Bạn có chắc muốn thu hồi bài giao cho <strong>{revokingAssignment?.studentEmail}</strong>?
            Các bài làm học sinh đã bắt đầu vẫn được giữ nguyên trong lịch sử.
          </p>
          {revokeError && <p role="alert" className="text-danger">{revokeError}</p>}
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
  </>;
}
