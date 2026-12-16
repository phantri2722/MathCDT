"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleDashed,
  ClipboardCheck,
  Clock,
  Compass,
  Info,
  Keyboard,
  Loader2,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  SearchX,
  Trash2,
  X,
} from "lucide-react";
import { apiRequest } from "@/shared/api/client";
import { Button, LinkButton, Tag } from "@/shared/ui/primitives";
import { Modal } from "@/shared/ui/dialog";
import { PageState } from "@/shared/ui/page-state";
import { useAuth } from "@/features/accounts/auth-context";
import { ExerciseAuthorForm, emptyAuthorForm, type AuthorFormValue } from "@/features/teacher/exercise-author-form";
import {
  exerciseCoverGroup,
  formatDifficultyRank,
  PROBLEM_KIND_LABELS,
  resolveExerciseTitle,
  useLearning,
  type ExerciseWithProgress,
  type SkillSummary,
} from "@/shared/learning";
import { MaximaMath } from "@/shared/math/math-step-input";
import "./exercise-catalog.css";

type StatusFilter = "all" | ExerciseWithProgress["status"];
type SortOption = "default" | "difficulty_asc" | "difficulty_desc" | "in_progress_first";

const PAGE_SIZE = 18;
const DUE_SOON_MS = 48 * 3600 * 1000;

const statusLabels = { not_started: "Chưa bắt đầu", in_progress: "Đang làm", completed: "Hoàn thành" } as const;
const statusFilters: { value: StatusFilter; label: string }[] = [
  { value: "all", label: "Tất cả" },
  { value: "not_started", label: "Chưa bắt đầu" },
  { value: "in_progress", label: "Đang làm" },
  { value: "completed", label: "Hoàn thành" },
];
const sortLabels: Record<SortOption, string> = {
  default: "Mặc định",
  in_progress_first: "Đang làm lên đầu",
  difficulty_asc: "Độ khó tăng dần",
  difficulty_desc: "Độ khó giảm dần",
};

function searchable(value: string) {
  return value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/[−–]/g, "-").replace(/\s+/g, "");
}
function equation(value: string) {
  return <MaximaMath value={value} />;
}
function StatusTag({ status }: { status: ExerciseWithProgress["status"] }) {
  const Icon = status === "completed" ? CheckCircle2 : status === "in_progress" ? Clock : CircleDashed;
  return (
    <Tag tone={status === "completed" ? "success" : status === "in_progress" ? "primary" : "neutral"}>
      <Icon size={13} aria-hidden="true" />
      <span>{statusLabels[status]}</span>
    </Tag>
  );
}

function isSameAuthorForm(a: AuthorFormValue, b: AuthorFormValue): boolean {
  return (
    a.equationText === b.equationText &&
    a.problemKind === b.problemKind &&
    a.assumePos === b.assumePos &&
    a.statement === b.statement &&
    a.visibility === b.visibility &&
    a.difficultyRank === b.difficultyRank &&
    a.primarySkillKey === b.primarySkillKey
  );
}

function compareDifficulty(a: number | null, b: number | null, asc: boolean): number {
  if (a === null && b === null) return 0;
  if (a === null) return 1;
  if (b === null) return -1;
  return asc ? a - b : b - a;
}

export function ExerciseCatalog() {
  const { user } = useAuth();
  const {
    exercises,
    assignments,
    assignmentsError,
    recommendation,
    recommendationError,
    createAttempt,
    updateExercise,
    deleteExercise,
    previewExercise,
    aiClassifyExercise,
    ready,
    loading,
    error,
    reload,
  } = useLearning();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [kind, setKind] = useState("all");
  const [difficulty, setDifficulty] = useState("all");
  const [sort, setSort] = useState<SortOption>("default");
  const [page, setPage] = useState(1);
  const [urlHydrated, setUrlHydrated] = useState(false);
  const [nowMs, setNowMs] = useState<number | null>(null);
  const [pending, setPending] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [editingExercise, setEditingExercise] = useState<ExerciseWithProgress | null>(null);
  const [editSnapshot, setEditSnapshot] = useState<AuthorFormValue | null>(null);
  const [confirmDiscardEdit, setConfirmDiscardEdit] = useState(false);
  const [deletingExercise, setDeletingExercise] = useState<ExerciseWithProgress | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [authorForm, setAuthorForm] = useState<AuthorFormValue>(() => emptyAuthorForm("public"));
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [skillsError, setSkillsError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [authorError, setAuthorError] = useState<string | null>(null);
  const [recommendationDismissed, setRecommendationDismissed] = useState(false);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const listSectionRef = useRef<HTMLElement>(null);
  const canAuthor = user?.role === "teacher" || user?.role === "admin";
  const recStorageKey = user?.accountId ? `mathcdt:rec-dismissed:${user.accountId}` : null;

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
    if (!canAuthor) return;
    void loadSkills();
  }, [canAuthor, loadSkills]);

  useEffect(() => {
    setNowMs(Date.now());
  }, [assignments.length]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const qParam = params.get("q");
    const statusParam = params.get("status");
    const kindParam = params.get("kind");
    const diffParam = params.get("difficulty");
    const sortParam = params.get("sort");
    const pageParam = params.get("page");
    if (qParam) setQuery(qParam);
    if (statusParam === "not_started" || statusParam === "in_progress" || statusParam === "completed") setStatus(statusParam);
    if (kindParam) setKind(kindParam);
    if (diffParam && /^[1-5]$/.test(diffParam)) setDifficulty(diffParam);
    if (sortParam === "difficulty_asc" || sortParam === "difficulty_desc" || sortParam === "in_progress_first") setSort(sortParam);
    if (pageParam && /^[1-9]\d*$/.test(pageParam)) setPage(Number(pageParam));
    setUrlHydrated(true);
  }, []);

  useEffect(() => {
    if (!urlHydrated) return;
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    if (status !== "all") params.set("status", status);
    if (kind !== "all") params.set("kind", kind);
    if (difficulty !== "all") params.set("difficulty", difficulty);
    if (sort !== "default") params.set("sort", sort);
    if (page > 1) params.set("page", String(page));
    const qs = params.toString();
    const nextUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
    const currentUrl = `${window.location.pathname}${window.location.search}`;
    if (nextUrl !== currentUrl) {
      window.history.replaceState(null, "", nextUrl);
    }
  }, [urlHydrated, query, status, kind, difficulty, sort, page]);

  useEffect(() => {
    if (!recStorageKey) {
      setRecommendationDismissed(false);
      return;
    }
    try {
      setRecommendationDismissed(window.localStorage.getItem(recStorageKey) === "1");
    } catch {
      setRecommendationDismissed(false);
    }
  }, [recStorageKey]);

  const updateRecommendationDismissed = useCallback(
    (next: boolean) => {
      setRecommendationDismissed(next);
      if (!recStorageKey) return;
      try {
        if (next) window.localStorage.setItem(recStorageKey, "1");
        else window.localStorage.removeItem(recStorageKey);
      } catch {
        // Ignore storage quota / privacy mode restrictions.
      }
    },
    [recStorageKey],
  );

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      if (document.querySelector("dialog[open]")) return;
      const editable = event.composedPath().some((node) => {
        if (!(node instanceof HTMLElement)) return false;
        const tag = node.tagName;
        return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tag === "MATH-FIELD" || node.isContentEditable;
      });
      if (editable) return;
      event.preventDefault();
      searchInputRef.current?.focus();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const kinds = useMemo(() => Array.from(new Set(exercises.map((item) => item.kind))), [exercises]);
  const difficultyRanks = useMemo(
    () =>
      Array.from(new Set(exercises.map((item) => item.difficultyRank).filter((r): r is number => r !== null))).sort(
        (a, b) => a - b,
      ),
    [exercises],
  );

  const preStatusMatching = useMemo(() => {
    const needle = query.trim() ? searchable(query.trim()) : "";
    return exercises.filter((item) => {
      if (kind !== "all" && item.kind !== kind) return false;
      if (difficulty !== "all" && String(item.difficultyRank ?? "") !== difficulty) return false;
      if (!needle) return true;
      const diffLabel = formatDifficultyRank(item.difficultyRank) ?? "";
      return searchable(
        `${item.title} ${item.equation} ${item.topic} ${item.kind} ${item.description} ${item.primarySkillName ?? ""} ${diffLabel}`,
      ).includes(needle);
    });
  }, [exercises, query, kind, difficulty]);

  const matching = useMemo(() => {
    const filtered = status === "all" ? preStatusMatching : preStatusMatching.filter((item) => item.status === status);
    if (sort === "default") return filtered;
    const statusOrder: Record<ExerciseWithProgress["status"], number> = { in_progress: 0, not_started: 1, completed: 2 };
    return [...filtered].sort((a, b) => {
      if (sort === "in_progress_first") return statusOrder[a.status] - statusOrder[b.status];
      return compareDifficulty(a.difficultyRank, b.difficultyRank, sort === "difficulty_asc");
    });
  }, [preStatusMatching, status, sort]);

  const totalPages = Math.max(1, Math.ceil(matching.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pagedMatching = useMemo(
    () => matching.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE),
    [matching, safePage],
  );

  const hasActiveFilters =
    query.trim() !== "" || status !== "all" || kind !== "all" || difficulty !== "all" || sort !== "default";

  const completedCount = useMemo(() => exercises.filter((item) => item.status === "completed").length, [exercises]);
  const inProgressCount = useMemo(() => exercises.filter((item) => item.status === "in_progress").length, [exercises]);
  const progressPercent = exercises.length ? Math.round((completedCount / exercises.length) * 100) : 0;

  const sortedAssignments = useMemo(() => {
    return [...assignments].sort((a, b) => {
      const aDone = a.status === "completed" ? 1 : 0;
      const bDone = b.status === "completed" ? 1 : 0;
      if (aDone !== bDone) return aDone - bDone;
      if (a.dueAt && b.dueAt) return new Date(a.dueAt).getTime() - new Date(b.dueAt).getTime();
      if (a.dueAt) return -1;
      if (b.dueAt) return 1;
      return 0;
    });
  }, [assignments]);
  const pendingAssignmentsCount = useMemo(
    () => assignments.filter((item) => item.status !== "completed").length,
    [assignments],
  );

  const continued = exercises.find((item) => item.openAttemptId);
  const fresh = exercises.find((item) => !item.hasAttempt);
  const suggested = recommendation?.exercise;
  const suggestedDetail = exercises.find((item) => item.id === suggested?.id);
  const suggestedDiffLabel = suggestedDetail ? formatDifficultyRank(suggestedDetail.difficultyRank) : null;

  const isEditDirty = Boolean(editingExercise && editSnapshot && !isSameAuthorForm(authorForm, editSnapshot));

  async function begin(id: string) {
    if (pending) return;
    setPending(id);
    setActionError(null);
    try {
      const attempt = await createAttempt(id);
      router.push(`/practice/${attempt.id}`);
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : "Chưa thể mở bài mới. Vui lòng thử lại.");
    } finally {
      setPending(null);
    }
  }

  function resetFilters() {
    setQuery("");
    setStatus("all");
    setKind("all");
    setDifficulty("all");
    setSort("default");
    setPage(1);
  }

  function goToPage(nextPage: number) {
    const clamped = Math.max(1, Math.min(nextPage, totalPages));
    setPage(clamped);
    listSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function canManageExercise(item: ExerciseWithProgress) {
    return user?.role === "admin" || (user?.role === "teacher" && item.authorId === user.accountId);
  }

  function openEditModal(item: ExerciseWithProgress) {
    const initial: AuthorFormValue = {
      equationText: item.equation,
      problemKind: item.problemKind,
      assumePos: item.assumePos,
      statement: item.statement ?? "",
      visibility: item.visibility,
      difficultyRank: item.difficultyRank ? String(item.difficultyRank) : "",
      primarySkillKey: item.primarySkillKey ?? "",
    };
    setEditingExercise(item);
    setEditSnapshot(initial);
    setAuthorForm(initial);
    setConfirmDiscardEdit(false);
    setAuthorError(null);
  }

  function closeEditModalForce() {
    setEditingExercise(null);
    setEditSnapshot(null);
    setConfirmDiscardEdit(false);
    setAuthorError(null);
    setAuthorForm(emptyAuthorForm("public"));
  }

  function requestCloseEditModal() {
    if (saving) return;
    if (isEditDirty) {
      setConfirmDiscardEdit(true);
      return;
    }
    closeEditModalForce();
  }

  async function handleSave() {
    if (!editingExercise || !authorForm.equationText.trim() || saving) return;
    setSaving(true);
    setAuthorError(null);
    try {
      const payload = {
        equationText: authorForm.equationText,
        problemKind: authorForm.problemKind,
        assumePos: authorForm.problemKind === "equation" ? authorForm.assumePos : false,
        statement: authorForm.statement.trim() || null,
        visibility: authorForm.visibility,
        difficultyRank: authorForm.difficultyRank ? Number(authorForm.difficultyRank) : null,
        primarySkillKey: authorForm.primarySkillKey || null,
      };
      await updateExercise(editingExercise.id, payload);
      closeEditModalForce();
    } catch (failure) {
      setAuthorError(failure instanceof Error ? failure.message : "Chưa thể cập nhật bài tập.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!deletingExercise || deleting) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteExercise(deletingExercise.id);
      setDeletingExercise(null);
    } catch (failure) {
      setDeleteError(failure instanceof Error ? failure.message : "Chưa thể xóa bài tập.");
    } finally {
      setDeleting(false);
    }
  }

  if (!ready) return <PageState loading title="Đang tải bài tập…" />;
  if (error) return <PageState title="Chưa thể tải bài tập" message={error} onRetry={() => void reload()} />;

  return (
    <div className="exercise-catalog" aria-busy={loading || !!pending}>
      <header className="catalog-intro">
        <div>
          <h1>Bài tập</h1>
          <p>Chọn một bài và giải từng bước theo cách của bạn.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div className="catalog-subject">
            <BookOpen size={15} aria-hidden="true" />
            <span>{kind === "all" ? "Ngân hàng Toán học" : kind}</span>
          </div>
          {canAuthor && (
            <LinkButton size="md" href="/teacher">
              <Plus size={15} aria-hidden="true" />
              Tạo &amp; giao bài
            </LinkButton>
          )}
        </div>
      </header>

      {exercises.length > 0 && (
        <div className="catalog-progress" aria-label="Tổng quan tiến độ">
          <div className="catalog-progress-stats">
            <span>
              Đã hoàn thành <strong>{completedCount} / {exercises.length}</strong> bài ({progressPercent}%)
            </span>
            <span>{inProgressCount} đang làm</span>
            {user?.role === "student" && pendingAssignmentsCount > 0 && (
              <span>{pendingAssignmentsCount} bài giao cần làm</span>
            )}
          </div>
          <div
            className="catalog-progress-track"
            role="progressbar"
            aria-label="Tiến độ hoàn thành bài tập"
            aria-valuenow={completedCount}
            aria-valuemin={0}
            aria-valuemax={exercises.length}
          >
            <div className="catalog-progress-bar" style={{ width: `${progressPercent}%` }} />
          </div>
        </div>
      )}

      {actionError && (
        <p className="catalog-action-error" role="alert">
          {actionError} Bạn có thể nhấn lại để thử cùng yêu cầu.
        </p>
      )}

      <div className="catalog-featured-grid">
        {continued ? (
          <section className="catalog-featured-card" aria-labelledby="continue-title">
            <div className="catalog-card-heading">
              <span className="catalog-eyebrow">
                <RotateCcw size={16} aria-hidden="true" />
                TIẾP TỤC LUYỆN TẬP
              </span>
              {continued.completedAttemptId ? <Tag tone="info">Đang luyện lại</Tag> : <StatusTag status="in_progress" />}
            </div>
            <h2 id="continue-title">{continued.title}</h2>
            <p className="catalog-featured-equation">{equation(continued.equation)}</p>
            <div className="catalog-card-bottom">
              <p>
                {continued.completedAttemptId ? (
                  <>
                    Bạn đã hoàn thành bài này trước đó.
                    <br />
                    Tiếp tục lượt luyện lại đang mở.
                  </>
                ) : (
                  <>
                    Mở lại các bước đã lưu.
                    <br />
                    Tiếp tục từ phần bạn đang làm.
                  </>
                )}
              </p>
              <LinkButton className="catalog-primary-action" href={`/practice/${continued.openAttemptId}`}>
                Tiếp tục bài tập
                <ArrowRight size={16} aria-hidden="true" />
              </LinkButton>
            </div>
          </section>
        ) : (
          <section className="catalog-featured-card catalog-no-resume" aria-labelledby="new-title">
            <span className="catalog-eyebrow">
              <BookOpen size={16} aria-hidden="true" />
              LUYỆN TẬP TỪNG BƯỚC
            </span>
            <h2 id="new-title">Sẵn sàng cho một bài luyện mới?</h2>
            <p>Nhập từng phương trình, xem phản hồi và chỉnh sửa lời giải bất cứ lúc nào.</p>
            {fresh && (
              <Button size="md" disabled={!!pending} onClick={() => void begin(fresh.id)}>
                {pending === fresh.id && <Loader2 size={15} className="catalog-spin" aria-hidden="true" />}
                {pending === fresh.id ? "Đang mở bài…" : "Bắt đầu luyện tập"}
                {pending !== fresh.id && <ArrowRight size={16} aria-hidden="true" />}
              </Button>
            )}
          </section>
        )}

        <section className="catalog-featured-card catalog-recommendation" aria-labelledby="recommendation-title">
          <div className="catalog-card-heading">
            <span className="catalog-eyebrow">
              <Compass size={16} aria-hidden="true" />
              ĐỀ XUẤT CHO BẠN
            </span>
            {suggested && !recommendationError && !recommendationDismissed && (
              <Button
                variant="text"
                size="sm"
                className="catalog-dismiss-rec"
                onClick={() => updateRecommendationDismissed(true)}
              >
                Ẩn đề xuất
              </Button>
            )}
          </div>
          {recommendationDismissed ? (
            <>
              <h2 id="recommendation-title">Đã tạm ẩn đề xuất</h2>
              <p className="catalog-recommendation-copy">
                Bạn đã tạm ẩn đề xuất bài tập. Bạn có thể tự chọn bài trong danh sách bên dưới.
              </p>
              <div className="catalog-card-bottom">
                <Button variant="outline" size="sm" onClick={() => updateRecommendationDismissed(false)}>
                  Hiện lại đề xuất
                </Button>
              </div>
            </>
          ) : (
            <>
              <h2 id="recommendation-title">
                {recommendationError
                  ? "Chưa tải được đề xuất"
                  : suggestedDetail?.title || (suggested ? "Bài luyện tiếp theo" : "Chọn bài bạn muốn luyện tiếp")}
              </h2>
              {suggested && <p className="catalog-featured-equation">{equation(suggested.equation_text)}</p>}
              {suggestedDetail && (suggestedDetail.primarySkillName || suggestedDiffLabel) && (
                <div className="catalog-rec-tags">
                  {suggestedDiffLabel && <Tag tone="neutral">{suggestedDiffLabel}</Tag>}
                  {suggestedDetail.primarySkillName && <Tag tone="info">{suggestedDetail.primarySkillName}</Tag>}
                </div>
              )}
              <p className="catalog-recommendation-copy" role={recommendationError ? "status" : undefined}>
                {recommendationError || recommendation?.explanation || "Bạn có thể chọn bài trong danh sách bên dưới."}
              </p>
              <div className="catalog-card-bottom">
                {recommendationError ? (
                  <Button variant="outline" onClick={() => void reload()} disabled={loading}>
                    Tải lại đề xuất
                  </Button>
                ) : suggested ? (
                  <Button
                    className="catalog-secondary-action"
                    size="md"
                    variant="secondary"
                    disabled={!!pending}
                    onClick={() => void begin(suggested.id)}
                  >
                    {pending === suggested.id && <Loader2 size={15} className="catalog-spin" aria-hidden="true" />}
                    {pending === suggested.id ? "Đang mở bài…" : "Bắt đầu bài này"}
                    {pending !== suggested.id && <ArrowRight size={15} aria-hidden="true" />}
                  </Button>
                ) : (
                  <a className="catalog-row-action" href="#exercise-list" onClick={resetFilters}>
                    Xem danh sách bài tập
                    <ArrowRight size={15} aria-hidden="true" />
                  </a>
                )}
              </div>
            </>
          )}
        </section>
      </div>

      {user?.role === "student" && assignmentsError && (
        <section className="catalog-assignments-error" role="alert" aria-live="polite">
          <div className="catalog-assignments-error-copy">
            <AlertTriangle size={18} aria-hidden="true" />
            <div>
              <strong>Chưa thể tải danh sách bài giảng viên giao</strong>
              <p>{assignmentsError}</p>
            </div>
          </div>
          <Button variant="outline" size="sm" onClick={() => void reload()} disabled={loading}>
            Thử lại
          </Button>
        </section>
      )}

      {user?.role === "student" && !assignmentsError && sortedAssignments.length > 0 && (
        <section className="panel rounded-2xl p-5 shadow-xs" aria-labelledby="assigned-section-title">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="assigned-section-title" className="flex items-center gap-2 text-base font-semibold text-neutral-90">
              <ClipboardCheck size={18} className="text-primary" aria-hidden="true" />
              Bài giảng viên giao ({sortedAssignments.length})
            </h2>
            <span className="text-xs text-neutral-60">Hoàn thành các bài tập được giao riêng cho bạn</span>
          </div>
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {sortedAssignments.map((item) => {
              const dueMs = item.dueAt ? new Date(item.dueAt).getTime() : null;
              const isOverdue = Boolean(dueMs !== null && nowMs !== null && item.status !== "completed" && dueMs < nowMs);
              const isDueSoon = Boolean(
                dueMs !== null &&
                  nowMs !== null &&
                  item.status !== "completed" &&
                  !isOverdue &&
                  dueMs - nowMs <= DUE_SOON_MS,
              );
              return (
                <article
                  key={item.id}
                  className="catalog-assigned-card flex flex-col justify-between gap-3 rounded-xl border border-neutral-40 bg-neutral-10 p-4"
                >
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusTag status={item.status} />
                      <Tag tone="neutral">{PROBLEM_KIND_LABELS[item.problemKind]}</Tag>
                      {isOverdue && (
                        <Tag tone="danger">
                          <AlertTriangle size={12} aria-hidden="true" />
                          Quá hạn
                        </Tag>
                      )}
                      {isDueSoon && (
                        <Tag tone="warning">
                          <CalendarClock size={12} aria-hidden="true" />
                          Sắp hết hạn
                        </Tag>
                      )}
                      {item.dueAt && (
                        <span className="inline-flex items-center gap-1 text-xs text-neutral-60">
                          <CalendarClock size={13} aria-hidden="true" />
                          Hạn:{" "}
                          {new Date(item.dueAt).toLocaleString("vi-VN", {
                            day: "2-digit",
                            month: "2-digit",
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>
                      )}
                    </div>
                    <p className="text-sm font-medium text-neutral-80">
                      {exercises.find((ex) => ex.id === item.exerciseId)?.title ??
                        resolveExerciseTitle(item.exerciseKey, item.problemKind, item.assumePos)}
                    </p>
                    <div className="select-none text-lg text-neutral-90">{equation(item.equation)}</div>
                    {item.statement && <p className="text-xs text-neutral-70">{item.statement}</p>}
                    {item.note && (
                      <p className="rounded-lg bg-primary-bg/60 px-2.5 py-1.5 text-xs text-neutral-80">
                        Lời nhắn giảng viên: {item.note}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center justify-between gap-2 border-t border-neutral-40 pt-2.5 text-xs text-neutral-60">
                    <span>{item.assignedByEmail ? `Giao bởi ${item.assignedByEmail}` : "Giảng viên giao"}</span>
                    {item.openAttemptId ? (
                      <LinkButton size="sm" className="catalog-card-stretched-action" href={`/practice/${item.openAttemptId}`}>
                        Tiếp tục
                        <ArrowRight size={14} aria-hidden="true" />
                      </LinkButton>
                    ) : item.completedAttemptId ? (
                      <LinkButton
                        size="sm"
                        variant="outline"
                        className="catalog-card-stretched-action"
                        href={`/practice/${item.completedAttemptId}`}
                      >
                        Xem lại
                        <ArrowRight size={14} aria-hidden="true" />
                      </LinkButton>
                    ) : (
                      <Button
                        size="sm"
                        className="catalog-card-stretched-action"
                        disabled={!!pending}
                        onClick={() => void begin(item.exerciseId)}
                      >
                        {pending === item.exerciseId && <Loader2 size={14} className="catalog-spin" aria-hidden="true" />}
                        {pending === item.exerciseId ? "Đang mở…" : "Bắt đầu"}
                        {pending !== item.exerciseId && <ArrowRight size={14} aria-hidden="true" />}
                      </Button>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      <section ref={listSectionRef} aria-labelledby="exercise-list-title" id="exercise-list">
        <div className="catalog-section-header">
          <div className="catalog-section-heading">
            <h2 id="exercise-list-title">Danh sách bài tập</h2>
            <span>
              {hasActiveFilters
                ? `Hiển thị ${matching.length} / ${exercises.length} bài tập`
                : `${exercises.length} bài tập`}
            </span>
          </div>
          {hasActiveFilters && (
            <Button variant="outline" size="sm" className="catalog-clear-filters" onClick={resetFilters}>
              <X size={14} aria-hidden="true" />
              Xóa bộ lọc
            </Button>
          )}
        </div>

        <div className="catalog-filters">
          <div className="catalog-search-wrap">
            <Search size={17} aria-hidden="true" />
            <label className="sr-only" htmlFor="catalog-search">
              Tìm bài tập
            </label>
            <input
              ref={searchInputRef}
              id="catalog-search"
              type="search"
              placeholder="Tìm tên bài, kỹ năng hoặc phương trình..."
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setPage(1);
              }}
              onKeyDown={(event) => {
                if (event.key !== "Escape") return;
                event.preventDefault();
                if (query) {
                  setQuery("");
                  setPage(1);
                } else {
                  event.currentTarget.blur();
                }
              }}
            />
            {query ? (
              <button
                type="button"
                aria-label="Xóa từ khóa tìm kiếm"
                onClick={() => {
                  setQuery("");
                  setPage(1);
                  searchInputRef.current?.focus();
                }}
              >
                <X size={15} aria-hidden="true" />
              </button>
            ) : (
              <kbd className="catalog-search-kbd" aria-hidden="true">
                /
              </kbd>
            )}
          </div>

          <div className="catalog-filter-controls">
            <div className="catalog-topic-filter">
              <label className="sr-only" htmlFor="catalog-topic">
                Lọc theo dạng bài
              </label>
              <select
                id="catalog-topic"
                value={kind}
                onChange={(event) => {
                  setKind(event.target.value);
                  setPage(1);
                }}
              >
                <option value="all">Tất cả dạng bài</option>
                {kinds.map((value) => (
                  <option value={value} key={value}>
                    {value}
                  </option>
                ))}
              </select>
              <ChevronDown size={16} aria-hidden="true" />
            </div>

            {difficultyRanks.length > 0 && (
              <div className="catalog-topic-filter catalog-difficulty-filter">
                <label className="sr-only" htmlFor="catalog-difficulty">
                  Lọc theo độ khó
                </label>
                <select
                  id="catalog-difficulty"
                  value={difficulty}
                  onChange={(event) => {
                    setDifficulty(event.target.value);
                    setPage(1);
                  }}
                >
                  <option value="all">Tất cả độ khó</option>
                  {difficultyRanks.map((rank) => (
                    <option value={String(rank)} key={rank}>
                      {rank} — {formatDifficultyRank(rank)}
                    </option>
                  ))}
                </select>
                <ChevronDown size={16} aria-hidden="true" />
              </div>
            )}

            <div className="catalog-topic-filter catalog-sort-filter">
              <label className="sr-only" htmlFor="catalog-sort">
                Sắp xếp bài tập
              </label>
              <select
                id="catalog-sort"
                value={sort}
                onChange={(event) => {
                  setSort(event.target.value as SortOption);
                  setPage(1);
                }}
              >
                {(Object.keys(sortLabels) as SortOption[]).map((key) => (
                  <option value={key} key={key}>
                    Sắp xếp: {sortLabels[key]}
                  </option>
                ))}
              </select>
              <ChevronDown size={16} aria-hidden="true" />
            </div>
          </div>
        </div>

        <div className="catalog-status-filters" role="group" aria-label="Lọc theo trạng thái bài tập">
          {statusFilters.map((filter) => {
            const count =
              filter.value === "all"
                ? preStatusMatching.length
                : preStatusMatching.filter((item) => item.status === filter.value).length;
            return (
              <button
                key={filter.value}
                type="button"
                aria-pressed={status === filter.value}
                onClick={() => {
                  setStatus(filter.value);
                  setPage(1);
                }}
              >
                {filter.label}
                <span>{count}</span>
              </button>
            );
          })}
        </div>

        <div className="sr-only" role="status" aria-live="polite">
          Tìm thấy {matching.length} bài tập.
        </div>

        <div>
          {pagedMatching.length ? (
            <ul className="exercise-grid" aria-labelledby="exercise-list-title">
              {pagedMatching.map((item) => {
                const diffLabel = formatDifficultyRank(item.difficultyRank);
                return (
                  <li key={item.id} className="exercise-tile">
                    <div className="exercise-cover" data-cover-group={exerciseCoverGroup(item.problemKind)}>
                      {equation(item.equation)}
                    </div>
                    <div className="exercise-details">
                      <div className="exercise-status-row">
                        <StatusTag status={item.status} />
                        {item.status === "completed" && item.openAttemptId && <Tag tone="info">Đang luyện lại</Tag>}
                        {item.visibility === "assigned" && <Tag tone="warning">Riêng tư</Tag>}
                      </div>
                      <h3>{item.title}</h3>
                      <p>{item.statement || item.kind}</p>
                      {(diffLabel || item.primarySkillName) && (
                        <div className="exercise-meta-row">
                          {diffLabel && <span className="exercise-meta-chip">{diffLabel}</span>}
                          {item.primarySkillName && <span className="exercise-meta-chip">{item.primarySkillName}</span>}
                        </div>
                      )}
                    </div>
                    <div className="catalog-actions">
                      {item.openAttemptId && (
                        <LinkButton
                          variant="text"
                          size="sm"
                          className="catalog-card-stretched-action"
                          href={`/practice/${item.openAttemptId}`}
                          aria-label={`Tiếp tục: ${item.title}`}
                        >
                          Tiếp tục
                          <ArrowRight size={14} aria-hidden="true" />
                        </LinkButton>
                      )}
                      {item.completedAttemptId && (
                        <LinkButton
                          variant="text"
                          size="sm"
                          className={item.openAttemptId ? "catalog-secondary-link" : "catalog-card-stretched-action"}
                          href={`/practice/${item.completedAttemptId}`}
                          aria-label={`Xem lại: ${item.title}`}
                        >
                          Xem lại
                          <ArrowRight size={14} aria-hidden="true" />
                        </LinkButton>
                      )}
                      {!item.openAttemptId && !item.completedAttemptId && (
                        <Button
                          variant="text"
                          className="catalog-card-stretched-action"
                          disabled={!!pending}
                          aria-label={`Bắt đầu: ${item.title}`}
                          onClick={() => void begin(item.id)}
                        >
                          {pending === item.id && <Loader2 size={14} className="catalog-spin" aria-hidden="true" />}
                          {pending === item.id ? "Đang mở…" : "Bắt đầu"}
                          {pending !== item.id && <ArrowRight size={14} aria-hidden="true" />}
                        </Button>
                      )}
                      {(item.openAttemptId || item.completedAttemptId) && (
                        <Button
                          variant="text"
                          className="catalog-secondary-action-item"
                          disabled={!!pending}
                          onClick={() => void begin(item.id)}
                          aria-label={`Luyện lại: ${item.title}`}
                        >
                          {pending === item.id && <Loader2 size={14} className="catalog-spin" aria-hidden="true" />}
                          {pending === item.id ? "Đang mở…" : "Luyện lại"}
                        </Button>
                      )}
                      {canManageExercise(item) && (
                        <Button
                          variant="text"
                          size="sm"
                          className="catalog-secondary-action-item"
                          onClick={() => openEditModal(item)}
                          aria-label={`Sửa: ${item.title}`}
                        >
                          <Pencil size={14} aria-hidden="true" />
                          Sửa
                        </Button>
                      )}
                      {canManageExercise(item) && (
                        <Button
                          variant="text"
                          size="sm"
                          tone="danger"
                          className="catalog-secondary-action-item catalog-danger-action"
                          onClick={() => {
                            setDeletingExercise(item);
                            setDeleteError(null);
                          }}
                          aria-label={`Xóa: ${item.title}`}
                        >
                          <Trash2 size={14} aria-hidden="true" />
                          Xóa
                        </Button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="catalog-empty">
              <SearchX size={36} strokeWidth={1.25} aria-hidden="true" />
              <h3>{exercises.length ? "Không tìm thấy bài tập" : "Chưa có bài tập"}</h3>
              <p>
                {exercises.length
                  ? "Thử từ khóa khác hoặc đặt lại bộ lọc để xem các bài hiện có."
                  : "Ngân hàng bài tập hiện đang trống. Hãy quay lại sau."}
              </p>
              {exercises.length > 0 && (
                <Button variant="outline" size="md" onClick={resetFilters}>
                  Đặt lại bộ lọc
                </Button>
              )}
            </div>
          )}
        </div>

        {totalPages > 1 && (
          <nav aria-label="Phân trang bài tập" className="catalog-pagination">
            <Button variant="outline" size="sm" disabled={safePage <= 1} onClick={() => goToPage(safePage - 1)}>
              <ChevronLeft size={15} aria-hidden="true" />
              Trang trước
            </Button>
            <span className="catalog-pagination-status">
              Trang {safePage} / {totalPages}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={safePage >= totalPages}
              onClick={() => goToPage(safePage + 1)}
            >
              Trang sau
              <ChevronRight size={15} aria-hidden="true" />
            </Button>
          </nav>
        )}

        <div className="catalog-table-footer">
          <p>
            Hiển thị {pagedMatching.length} / {matching.length} bài khớp
            {matching.length !== exercises.length ? ` (trên tổng ${exercises.length} bài)` : ""}
          </p>
          <div className="catalog-keyboard-tip">
            <Keyboard size={14} aria-hidden="true" />
            <span>Nhấn / để tìm nhanh bài tập · Esc để xóa hoặc rời ô tìm kiếm · ? để mở hướng dẫn.</span>
          </div>
        </div>
      </section>

      <aside className="catalog-filters-note">
        <Info size={16} aria-hidden="true" />
        <p>
          <strong>Luyện tập theo cách của bạn.</strong> Bài làm được lưu vào tài khoản sau khi máy chủ xác nhận. Khi
          cần, hãy chọn bước giải đang làm và mức trợ giúp phù hợp.
        </p>
      </aside>

      <Modal open={Boolean(editingExercise)} onClose={requestCloseEditModal} title="Chỉnh sửa bài tập">
        <div className="flex flex-col gap-3 text-sm">
          <ExerciseAuthorForm
            value={authorForm}
            onChange={(next) => {
              setAuthorForm(next);
              if (confirmDiscardEdit) setConfirmDiscardEdit(false);
            }}
            skills={skills}
            skillsError={skillsError}
            onRetrySkills={() => void loadSkills()}
            onPreview={previewExercise}
            onAiClassify={aiClassifyExercise}
            editing
            idPrefix="catalog-author"
          />
          {authorError && (
            <p role="alert" className="text-danger">
              {authorError}
            </p>
          )}
          {confirmDiscardEdit && (
            <div role="alert" className="catalog-dirty-confirm">
              <p>Bạn có thay đổi chưa lưu. Bạn có muốn bỏ thay đổi và đóng hộp thoại?</p>
              <div className="flex flex-wrap justify-end gap-2">
                <Button variant="outline" size="sm" onClick={() => setConfirmDiscardEdit(false)}>
                  Tiếp tục sửa
                </Button>
                <Button tone="danger" size="sm" onClick={closeEditModalForce}>
                  Bỏ thay đổi
                </Button>
              </div>
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" disabled={saving} onClick={requestCloseEditModal}>
              Hủy
            </Button>
            <Button disabled={saving || !authorForm.equationText.trim()} onClick={() => void handleSave()}>
              {saving ? "Đang lưu…" : "Lưu thay đổi"}
            </Button>
          </div>
        </div>
      </Modal>

      <Modal
        open={Boolean(deletingExercise)}
        onClose={() => {
          setDeletingExercise(null);
          setDeleteError(null);
        }}
        title="Xóa bài tập"
      >
        <div className="flex flex-col gap-3 text-sm">
          <p>
            Bạn có chắc muốn xóa bài tập <strong>{deletingExercise?.title}</strong>? Bài tập đã có người làm vẫn giữ
            lịch sử nhưng sẽ không hiện trong danh sách mới.
          </p>
          {deleteError && (
            <p role="alert" className="text-danger">
              {deleteError}
            </p>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button
              variant="outline"
              disabled={deleting}
              onClick={() => {
                setDeletingExercise(null);
                setDeleteError(null);
              }}
            >
              Hủy
            </Button>
            <Button tone="danger" disabled={deleting} onClick={() => void handleDelete()}>
              {deleting ? "Đang xóa…" : "Xóa bài tập"}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
