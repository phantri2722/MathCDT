"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, BookOpen, CalendarClock, ChevronDown, ClipboardCheck, Compass, Info, Keyboard, Pencil, Plus, RotateCcw, Search, SearchX, Trash2, X } from "lucide-react";
import { apiRequest } from "@/shared/api/client";
import { Button, LinkButton, Tag } from "@/shared/ui/primitives";
import { Modal } from "@/shared/ui/dialog";
import { PageState } from "@/shared/ui/page-state";
import { useAuth } from "@/features/accounts/auth-context";
import { ExerciseAuthorForm, emptyAuthorForm, type AuthorFormValue } from "@/features/teacher/exercise-author-form";
import { PROBLEM_KIND_LABELS, resolveExerciseTitle, useLearning, type ExerciseWithProgress, type SkillSummary } from "@/shared/learning";
import { MaximaMath } from "@/shared/math/math-step-input";
import "./exercise-catalog.css";

type StatusFilter = "all" | ExerciseWithProgress["status"];
const statusLabels = { not_started: "Chưa bắt đầu", in_progress: "Đang làm", completed: "Hoàn thành" } as const;
const statusFilters: { value: StatusFilter; label: string }[] = [
  { value: "all", label: "Tất cả" }, { value: "not_started", label: "Chưa bắt đầu" },
  { value: "in_progress", label: "Đang làm" }, { value: "completed", label: "Hoàn thành" },
];
function searchable(value: string) {
  return value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/[−–]/g, "-").replace(/\s+/g, "");
}
function equation(value: string) {
  return <MaximaMath value={value} />;
}
function StatusTag({ status }: { status: ExerciseWithProgress["status"] }) {
  return <Tag tone={status === "completed" ? "success" : status === "in_progress" ? "primary" : "neutral"}>{statusLabels[status]}</Tag>;
}

export function ExerciseCatalog() {
  const { user } = useAuth();
  const { exercises, assignments, recommendation, recommendationError, createAttempt, updateExercise, deleteExercise, previewExercise, aiClassifyExercise, ready, loading, error, reload } = useLearning();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [kind, setKind] = useState("all");
  const [pending, setPending] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [editingExercise, setEditingExercise] = useState<ExerciseWithProgress | null>(null);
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
  const canAuthor = user?.role === "teacher" || user?.role === "admin";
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
  const kinds = useMemo(() => Array.from(new Set(exercises.map(item => item.kind))), [exercises]);
  const matching = useMemo(() => exercises.filter(item =>
    (status === "all" || item.status === status) && (kind === "all" || item.kind === kind)
    && (!query.trim() || searchable(`${item.title} ${item.equation} ${item.topic} ${item.kind} ${item.description}`).includes(searchable(query.trim()))),
  ), [exercises, query, status, kind]);
  const continued = exercises.find(item => item.openAttemptId);
  const fresh = exercises.find(item => !item.hasAttempt);
  const suggested = recommendation?.exercise;
  const suggestedDetail = exercises.find(item => item.id === suggested?.id);

  async function begin(id: string) {
    if (pending) return;
    setPending(id); setActionError(null);
    try { const attempt = await createAttempt(id); router.push(`/practice/${attempt.id}`); }
    catch (failure) { setActionError(failure instanceof Error ? failure.message : "Chưa thể mở bài mới. Vui lòng thử lại."); }
    finally { setPending(null); }
  }
  function resetFilters() { setQuery(""); setStatus("all"); setKind("all"); }

  function canManageExercise(item: ExerciseWithProgress) {
    return user?.role === "admin" || (user?.role === "teacher" && item.authorId === user.accountId);
  }
  function openEditModal(item: ExerciseWithProgress) {
    setEditingExercise(item);
    setAuthorForm({
      equationText: item.equation,
      problemKind: item.problemKind,
      assumePos: item.assumePos,
      statement: item.statement ?? "",
      visibility: item.visibility,
      difficultyRank: item.difficultyRank ? String(item.difficultyRank) : "",
      primarySkillKey: item.primarySkillKey ?? "",
    });
    setAuthorError(null);
  }

  async function handleSave() {
    if (!editingExercise || !authorForm.equationText.trim() || saving) return;
    setSaving(true); setAuthorError(null);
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
      setEditingExercise(null);
      setAuthorForm(emptyAuthorForm("public"));
    } catch (failure) {
      setAuthorError(failure instanceof Error ? failure.message : "Chưa thể cập nhật bài tập.");
    } finally { setSaving(false); }
  }

  async function handleDelete() {
    if (!deletingExercise || deleting) return;
    setDeleting(true); setDeleteError(null);
    try {
      await deleteExercise(deletingExercise.id);
      setDeletingExercise(null);
    } catch (failure) {
      setDeleteError(failure instanceof Error ? failure.message : "Chưa thể xóa bài tập.");
    } finally { setDeleting(false); }
  }

  if (!ready) return <PageState loading title="Đang tải bài tập…" />;
  if (error) return <PageState title="Chưa thể tải bài tập" message={error} onRetry={() => void reload()} />;

  return <div className="exercise-catalog" aria-busy={loading || !!pending}>
    <header className="catalog-intro"><div><h1>Bài tập</h1><p>Chọn một bài và giải từng bước theo cách của bạn.</p></div><div className="flex flex-wrap items-center gap-3"><div className="catalog-subject"><BookOpen size={15} aria-hidden="true" /><span>Đại số &amp; Phương trình</span></div>{canAuthor && <LinkButton size="md" href="/teacher"><Plus size={15} aria-hidden="true" />Tạo &amp; giao bài</LinkButton>}</div></header>
    {actionError && <p className="catalog-action-error" role="alert">{actionError} Bạn có thể nhấn lại để thử cùng yêu cầu.</p>}
    <div className="catalog-featured-grid">
      {continued ? <section className="catalog-featured-card" aria-labelledby="continue-title">
        <div className="catalog-card-heading"><span className="catalog-eyebrow"><RotateCcw size={16} aria-hidden="true" />TIẾP TỤC LUYỆN TẬP</span>{continued.completedAttemptId ? <Tag tone="info">Đang luyện lại</Tag> : <StatusTag status="in_progress" />}</div>
        <h2 id="continue-title">{continued.title}</h2><p className="catalog-featured-equation">{equation(continued.equation)}</p>
        <div className="catalog-card-bottom"><p>{continued.completedAttemptId ? <>Bạn đã hoàn thành bài này trước đó.<br />Tiếp tục lượt luyện lại đang mở.</> : <>Mở lại các bước đã lưu.<br />Tiếp tục từ phần bạn đang làm.</>}</p><LinkButton className="catalog-primary-action" href={`/practice/${continued.openAttemptId}`}>Tiếp tục bài tập<ArrowRight size={16} aria-hidden="true" /></LinkButton></div>
      </section> : <section className="catalog-featured-card catalog-no-resume" aria-labelledby="new-title">
        <span className="catalog-eyebrow"><BookOpen size={16} aria-hidden="true" />LUYỆN TẬP TỪNG BƯỚC</span><h2 id="new-title">Sẵn sàng cho một bài luyện mới?</h2><p>Nhập từng phương trình, xem phản hồi và chỉnh sửa lời giải bất cứ lúc nào.</p>
        {fresh && <Button size="md" disabled={!!pending} onClick={() => void begin(fresh.id)}>{pending ? "Đang mở bài…" : "Bắt đầu luyện tập"}<ArrowRight size={16} aria-hidden="true" /></Button>}
      </section>}
      <section className="catalog-featured-card catalog-recommendation" aria-labelledby="recommendation-title">
        <div className="catalog-card-heading"><span className="catalog-eyebrow"><Compass size={16} aria-hidden="true" />ĐỀ XUẤT CHO BẠN</span>{suggested && !recommendationError && !recommendationDismissed && <Button variant="text" size="sm" className="catalog-dismiss-rec" onClick={() => setRecommendationDismissed(true)}>Ẩn đề xuất</Button>}</div>
        {recommendationDismissed ? (
          <>
            <h2 id="recommendation-title">Đã tạm ẩn đề xuất</h2>
            <p className="catalog-recommendation-copy">Bạn đã tạm ẩn đề xuất bài tập. Bạn có thể tự chọn bài trong danh sách bên dưới.</p>
            <div className="catalog-card-bottom"><Button variant="outline" size="sm" onClick={() => setRecommendationDismissed(false)}>Hiện lại đề xuất</Button></div>
          </>
        ) : (
          <>
            <h2 id="recommendation-title">{recommendationError ? "Chưa tải được đề xuất" : suggestedDetail?.title || (suggested ? "Bài luyện tiếp theo" : "Chọn bài bạn muốn luyện tiếp")}</h2>
            {suggested && <p className="catalog-featured-equation">{equation(suggested.equation_text)}</p>}
            <p className="catalog-recommendation-copy" role={recommendationError ? "status" : undefined}>{recommendationError || recommendation?.explanation || "Bạn có thể chọn bài trong danh sách bên dưới."}</p>
            <div className="catalog-card-bottom">{recommendationError ? <Button variant="outline" onClick={() => void reload()} disabled={loading}>Tải lại đề xuất</Button> : suggested ? <Button className="catalog-secondary-action" size="md" variant="secondary" disabled={!!pending} onClick={() => void begin(suggested.id)}>{pending === suggested.id ? "Đang mở bài…" : "Bắt đầu bài này"}<ArrowRight size={15} aria-hidden="true" /></Button> : <a className="catalog-row-action" href="#exercise-list" onClick={resetFilters}>Xem danh sách bài tập<ArrowRight size={15} aria-hidden="true" /></a>}</div>
          </>
        )}
      </section>
    </div>
    {user?.role === "student" && assignments.length > 0 && (
      <section className="panel rounded-2xl p-5 shadow-xs" aria-labelledby="assigned-section-title">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="assigned-section-title" className="flex items-center gap-2 text-base font-semibold text-neutral-90">
            <ClipboardCheck size={18} className="text-primary" aria-hidden="true" />
            Bài giảng viên giao ({assignments.length})
          </h2>
          <span className="text-xs text-neutral-60">Hoàn thành các bài tập được giao riêng cho bạn</span>
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          {assignments.map(item => (
            <article key={item.id} className="catalog-assigned-card flex flex-col justify-between gap-3 rounded-xl border border-neutral-40 bg-neutral-10 p-4">
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusTag status={item.status} />
                  <Tag tone="neutral">{PROBLEM_KIND_LABELS[item.problemKind]}</Tag>
                  {item.dueAt && (
                    <span className="inline-flex items-center gap-1 text-xs text-neutral-60">
                      <CalendarClock size={13} aria-hidden="true" />
                      Hạn: {new Date(item.dueAt).toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
                    </span>
                  )}
                </div>
                <p className="text-sm font-medium text-neutral-80">
                  {exercises.find((ex) => ex.id === item.exerciseId)?.title ??
                    resolveExerciseTitle(item.exerciseKey, item.problemKind, item.assumePos)}
                </p>
                <div className="select-none text-lg text-neutral-90">{equation(item.equation)}</div>
                {item.statement && <p className="text-xs text-neutral-70">{item.statement}</p>}
                {item.note && <p className="rounded-lg bg-primary-bg/60 px-2.5 py-1.5 text-xs text-neutral-80">Lời nhắn giảng viên: {item.note}</p>}
              </div>
              <div className="flex items-center justify-between gap-2 border-t border-neutral-40 pt-2.5 text-xs text-neutral-60">
                <span>{item.assignedByEmail ? `Giao bởi ${item.assignedByEmail}` : "Giảng viên giao"}</span>
                {item.openAttemptId ? (
                  <LinkButton size="sm" className="catalog-card-stretched-action" href={`/practice/${item.openAttemptId}`}>Tiếp tục<ArrowRight size={14} aria-hidden="true" /></LinkButton>
                ) : item.completedAttemptId ? (
                  <LinkButton size="sm" variant="outline" className="catalog-card-stretched-action" href={`/practice/${item.completedAttemptId}`}>Xem lại<ArrowRight size={14} aria-hidden="true" /></LinkButton>
                ) : (
                  <Button size="sm" className="catalog-card-stretched-action" disabled={!!pending} onClick={() => void begin(item.exerciseId)}>
                    {pending === item.exerciseId ? "Đang mở…" : "Bắt đầu"}<ArrowRight size={14} aria-hidden="true" />
                  </Button>
                )}
              </div>
            </article>
          ))}
        </div>
      </section>
    )}
    <section aria-labelledby="exercise-list-title" id="exercise-list">
      <div className="catalog-section-header"><h2 id="exercise-list-title">Danh sách bài tập</h2><span>{exercises.length} bài tập</span></div>
      <div className="catalog-filters">
        <div className="catalog-search-wrap"><Search size={17} aria-hidden="true" /><label className="sr-only" htmlFor="catalog-search">Tìm bài tập</label><input ref={searchInputRef} id="catalog-search" type="search" placeholder="Tìm tên bài hoặc phương trình..." value={query} onChange={event => setQuery(event.target.value)} />{query && <button type="button" aria-label="Xóa từ khóa tìm kiếm" onClick={() => setQuery("")}><X size={15} aria-hidden="true" /></button>}</div>
        <div className="catalog-topic-filter"><label className="sr-only" htmlFor="catalog-topic">Lọc theo dạng bài</label><select id="catalog-topic" value={kind} onChange={event => setKind(event.target.value)}><option value="all">Tất cả dạng bài</option>{kinds.map(value => <option value={value} key={value}>{value}</option>)}</select><ChevronDown size={16} aria-hidden="true" /></div>
      </div>
      <div className="catalog-status-filters" role="group" aria-label="Lọc theo trạng thái bài tập">{statusFilters.map(filter => <button key={filter.value} type="button" aria-pressed={status === filter.value} onClick={() => setStatus(filter.value)}>{filter.label}<span>{filter.value === "all" ? exercises.length : exercises.filter(item => item.status === filter.value).length}</span></button>)}</div>
      <div className="sr-only" role="status" aria-live="polite">Tìm thấy {matching.length} bài tập.</div>
      <div>{matching.length ? <ul className="exercise-grid" aria-labelledby="exercise-list-title">
        {matching.map(item => <li key={item.id} className="exercise-tile">
          <div className="exercise-cover">{equation(item.equation)}</div>
          <div className="exercise-details">
            <div className="exercise-status-row">
              <StatusTag status={item.status} />
              {item.status === "completed" && item.openAttemptId && <Tag tone="info">Đang luyện lại</Tag>}
              {item.visibility === "assigned" && <Tag tone="warning">Riêng tư</Tag>}
            </div>
            <h3>{item.title}</h3>
            <p>{item.statement || item.kind}</p>
          </div>
          <div className="catalog-actions">{item.openAttemptId && <LinkButton variant="text" size="sm" className="catalog-card-stretched-action" href={`/practice/${item.openAttemptId}`} aria-label={`Tiếp tục: ${item.title}`}>Tiếp tục<ArrowRight size={14} aria-hidden="true" /></LinkButton>}
          {item.completedAttemptId && <LinkButton variant="text" size="sm" className={item.openAttemptId ? "catalog-secondary-link" : "catalog-card-stretched-action"} href={`/practice/${item.completedAttemptId}`} aria-label={`Xem lại: ${item.title}`}>Xem lại<ArrowRight size={14} aria-hidden="true" /></LinkButton>}
          {!item.openAttemptId && !item.completedAttemptId && <Button variant="text" className="catalog-card-stretched-action" disabled={!!pending} aria-label={`Bắt đầu: ${item.title}`} onClick={() => void begin(item.id)}>{pending === item.id ? "Đang mở…" : "Bắt đầu"}<ArrowRight size={14} aria-hidden="true" /></Button>}
          {(item.openAttemptId || item.completedAttemptId) && <Button variant="text" className="catalog-secondary-action-item" disabled={!!pending} onClick={() => void begin(item.id)} aria-label={`Luyện lại: ${item.title}`}>{pending === item.id ? "Đang mở…" : "Luyện lại"}</Button>}
          {canManageExercise(item) && <Button variant="text" size="sm" className="catalog-secondary-action-item" onClick={() => openEditModal(item)} aria-label={`Sửa: ${item.title}`}><Pencil size={14} aria-hidden="true" />Sửa</Button>}
          {canManageExercise(item) && <Button variant="text" size="sm" className="catalog-secondary-action-item" onClick={() => { setDeletingExercise(item); setDeleteError(null); }} aria-label={`Xóa: ${item.title}`}><Trash2 size={14} aria-hidden="true" />Xóa</Button>}</div>
        </li>)}
      </ul> : <div className="catalog-empty"><SearchX size={36} strokeWidth={1.25} aria-hidden="true" /><h3>{exercises.length ? "Không tìm thấy bài tập" : "Chưa có bài tập"}</h3><p>{exercises.length ? "Thử từ khóa khác hoặc đặt lại bộ lọc để xem các bài hiện có." : "Ngân hàng bài tập hiện đang trống. Hãy quay lại sau."}</p>{exercises.length > 0 && <Button variant="outline" size="md" onClick={resetFilters}>Đặt lại bộ lọc</Button>}</div>}</div>
      <div className="catalog-table-footer"><p>Hiển thị {matching.length} / {exercises.length} bài tập</p><div className="catalog-keyboard-tip"><Keyboard size={14} aria-hidden="true" /><span>Nhấn / để tìm nhanh bài tập · Enter để gửi từng bước giải.</span></div></div>
    </section>
    <aside className="catalog-filters-note"><Info size={16} aria-hidden="true" /><p><strong>Luyện tập theo cách của bạn.</strong> Bài làm được lưu vào tài khoản sau khi máy chủ xác nhận. Khi cần, hãy chọn bước giải đang làm và mức trợ giúp phù hợp.</p></aside>
    <Modal open={Boolean(editingExercise)} onClose={() => { setEditingExercise(null); }} title="Chỉnh sửa bài tập">
      <div className="flex flex-col gap-3 text-sm">
        <ExerciseAuthorForm
          value={authorForm}
          onChange={setAuthorForm}
          skills={skills}
          skillsError={skillsError}
          onRetrySkills={() => void loadSkills()}
          onPreview={previewExercise}
          onAiClassify={aiClassifyExercise}
          editing
          idPrefix="catalog-author"
        />
        {authorError && <p role="alert" className="text-danger">{authorError}</p>}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" disabled={saving} onClick={() => { setEditingExercise(null); }}>Hủy</Button>
          <Button disabled={saving || !authorForm.equationText.trim()} onClick={() => void handleSave()}>{saving ? "Đang lưu…" : "Lưu thay đổi"}</Button>
        </div>
      </div>
    </Modal>
    <Modal open={Boolean(deletingExercise)} onClose={() => { setDeletingExercise(null); setDeleteError(null); }} title="Xóa bài tập">
      <div className="flex flex-col gap-3 text-sm">
        <p>Bạn có chắc muốn xóa bài tập <strong>{deletingExercise?.title}</strong>? Bài tập đã có người làm vẫn giữ lịch sử nhưng sẽ không hiện trong danh sách mới.</p>
        {deleteError && <p role="alert" className="text-danger">{deleteError}</p>}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" disabled={deleting} onClick={() => { setDeletingExercise(null); setDeleteError(null); }}>Hủy</Button>
          <Button tone="danger" disabled={deleting} onClick={() => void handleDelete()}>{deleting ? "Đang xóa…" : "Xóa bài tập"}</Button>
        </div>
      </div>
    </Modal>
  </div>;
}
