"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, BookOpen, ChevronDown, Compass, Info, Keyboard, Pencil, Plus, RotateCcw, Search, SearchX, Trash2, X } from "lucide-react";
import { Button, LinkButton, Tag } from "@/shared/ui/primitives";
import { Modal } from "@/shared/ui/dialog";
import { PageState } from "@/shared/ui/page-state";
import { useAuth } from "@/features/accounts/auth-context";
import { PROBLEM_KIND_LABELS, useLearning, type ExerciseWithProgress, type ProblemKind, type StackPreview } from "@/shared/learning";
import { MaximaMath } from "@/shared/math/math-step-input";
import "./exercise-catalog.css";

const problemKindPlaceholders: Record<ProblemKind, string> = {
  equation: "vd: 2*(x+3)=10, c^2=3^2+4^2, 2^x=8, ln(x)=2",
  evaluate: "vd: S = pi*5^2, 1/2 + 1/3, sqrt(8), gcd(24,36), C(10,3), 5!",
  expand: "vd: (x + 1)^2",
  factor: "vd: x^2 - 4",
  prime_factor: "vd: 360",
  derivative: "vd: x^2*sin(x)",
  integral: "vd: x^2",
  vector: "vd: [1, 2] + [3, 4] hoặc [1, 2] . [3, 4]",
  set: "vd: union({1, 2}, {2, 3})",
};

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
  const { exercises, recommendation, recommendationError, createAttempt, createExercise, updateExercise, deleteExercise, previewExercise, ready, loading, error, reload } = useLearning();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [kind, setKind] = useState("all");
  const [pending, setPending] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [authorOpen, setAuthorOpen] = useState(false);
  const [editingExercise, setEditingExercise] = useState<ExerciseWithProgress | null>(null);
  const [deletingExercise, setDeletingExercise] = useState<ExerciseWithProgress | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [newKey, setNewKey] = useState("");
  const [newEq, setNewEq] = useState("");
  const [newKind, setNewKind] = useState<ProblemKind>("equation");
  const [newAssumePos, setNewAssumePos] = useState(false);
  const [newStatement, setNewStatement] = useState("");
  const [preview, setPreview] = useState<StackPreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [authorError, setAuthorError] = useState<string | null>(null);
  const canAuthor = user?.role === "teacher" || user?.role === "admin";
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

  async function handlePreview() {
    if (!newEq.trim() || previewing) return;
    setPreviewing(true); setAuthorError(null); setPreview(null);
    try {
      setPreview(await previewExercise({
        equationText: newEq,
        problemKind: newKind,
        assumePos: newKind === "equation" ? newAssumePos : false,
      }));
    }
    catch (failure) { setAuthorError(failure instanceof Error ? failure.message : "Chưa thể xem trước đề bài."); }
    finally { setPreviewing(false); }
  }

  function canManageExercise(item: ExerciseWithProgress) {
    return user?.role === "admin" || (user?.role === "teacher" && item.authorId === user.accountId);
  }
  function openCreateModal() {
    setEditingExercise(null);
    setNewKey(""); setNewEq(""); setNewKind("equation"); setNewAssumePos(false); setNewStatement("");
    setPreview(null); setAuthorError(null); setAuthorOpen(true);
  }
  function openEditModal(item: ExerciseWithProgress) {
    setEditingExercise(item);
    setNewKey(item.key);
    setNewEq(item.equation);
    setNewKind(item.problemKind);
    setNewAssumePos(item.assumePos);
    setNewStatement(item.statement ?? "");
    setPreview(null); setAuthorError(null); setAuthorOpen(true);
  }

  async function handleSave() {
    if (!newEq.trim() || saving) return;
    if (!editingExercise && !newKey.trim()) return;
    setSaving(true); setAuthorError(null);
    try {
      const payload = {
        equationText: newEq,
        problemKind: newKind,
        assumePos: newKind === "equation" ? newAssumePos : false,
        statement: newStatement.trim() || null,
      };
      if (editingExercise) {
        await updateExercise(editingExercise.id, payload);
      } else {
        await createExercise({ exerciseKey: newKey, ...payload });
      }
      setAuthorOpen(false);
      setEditingExercise(null);
      setNewKey(""); setNewEq(""); setNewKind("equation"); setNewAssumePos(false); setNewStatement(""); setPreview(null);
    } catch (failure) {
      setAuthorError(failure instanceof Error ? failure.message : (editingExercise ? "Chưa thể cập nhật bài tập." : "Chưa thể tạo bài tập."));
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
    <header className="catalog-intro"><div><h1>Bài tập</h1><p>Chọn một bài và giải từng bước theo cách của bạn.</p></div><div className="flex items-center gap-3"><div className="catalog-subject"><BookOpen size={15} aria-hidden="true" /><span>Đại số &amp; Phương trình</span></div>{canAuthor && <Button size="md" onClick={openCreateModal}><Plus size={15} aria-hidden="true" />Tạo bài tập</Button>}</div></header>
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
        <div className="catalog-card-heading"><span className="catalog-eyebrow"><Compass size={16} aria-hidden="true" />ĐỀ XUẤT CHO BẠN</span></div>
        <h2 id="recommendation-title">{recommendationError ? "Chưa tải được đề xuất" : suggestedDetail?.title || (suggested ? "Bài luyện tiếp theo" : "Chọn bài bạn muốn luyện tiếp")}</h2>
        {suggested && <p className="catalog-featured-equation">{equation(suggested.equation_text)}</p>}
        <p className="catalog-recommendation-copy" role={recommendationError ? "status" : undefined}>{recommendationError || recommendation?.explanation || "Bạn có thể chọn bài trong danh sách bên dưới."}</p>
        <div className="catalog-card-bottom">{recommendationError ? <Button variant="outline" onClick={() => void reload()} disabled={loading}>Tải lại đề xuất</Button> : suggested ? <Button className="catalog-secondary-action" size="md" variant="secondary" disabled={!!pending} onClick={() => void begin(suggested.id)}>{pending === suggested.id ? "Đang mở bài…" : "Bắt đầu bài này"}<ArrowRight size={15} aria-hidden="true" /></Button> : <a className="catalog-row-action" href="#exercise-list" onClick={resetFilters}>Xem danh sách bài tập<ArrowRight size={15} aria-hidden="true" /></a>}</div>
      </section>
    </div>
    <section aria-labelledby="exercise-list-title" id="exercise-list">
      <div className="catalog-section-header"><h2 id="exercise-list-title">Danh sách bài tập</h2><span>{exercises.length} bài tập</span></div>
      <div className="catalog-filters">
        <div className="catalog-search-wrap"><Search size={17} aria-hidden="true" /><label className="sr-only" htmlFor="catalog-search">Tìm bài tập</label><input id="catalog-search" type="search" placeholder="Tìm tên bài hoặc phương trình..." value={query} onChange={event => setQuery(event.target.value)} />{query && <button type="button" aria-label="Xóa từ khóa tìm kiếm" onClick={() => setQuery("")}><X size={15} aria-hidden="true" /></button>}</div>
        <div className="catalog-topic-filter"><label className="sr-only" htmlFor="catalog-topic">Lọc theo dạng bài</label><select id="catalog-topic" value={kind} onChange={event => setKind(event.target.value)}><option value="all">Tất cả dạng bài</option>{kinds.map(value => <option value={value} key={value}>{value}</option>)}</select><ChevronDown size={16} aria-hidden="true" /></div>
      </div>
      <div className="catalog-status-filters" role="group" aria-label="Lọc theo trạng thái bài tập">{statusFilters.map(filter => <button key={filter.value} type="button" aria-pressed={status === filter.value} onClick={() => setStatus(filter.value)}>{filter.label}<span>{filter.value === "all" ? exercises.length : exercises.filter(item => item.status === filter.value).length}</span></button>)}</div>
      <div className="sr-only" role="status" aria-live="polite">Tìm thấy {matching.length} bài tập.</div>
      <div>{matching.length ? <ul className="exercise-grid" aria-labelledby="exercise-list-title">
        {matching.map(item => <li key={item.id} className="exercise-tile">
          <div className="exercise-cover">{equation(item.equation)}</div>
          <div className="exercise-details">
            <div className="exercise-status-row"><StatusTag status={item.status} />{item.status === "completed" && item.openAttemptId && <Tag tone="info">Đang luyện lại</Tag>}</div>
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
      <div className="catalog-table-footer"><p>Hiển thị {matching.length} / {exercises.length} bài tập</p><div className="catalog-keyboard-tip"><Keyboard size={14} aria-hidden="true" /><span>Nhấn Enter để gửi từng bước giải khi luyện tập.</span></div></div>
    </section>
    <aside className="catalog-filters-note"><Info size={16} aria-hidden="true" /><p><strong>Luyện tập theo cách của bạn.</strong> Bài làm được lưu vào tài khoản sau khi máy chủ xác nhận. Khi cần, hãy chọn bước giải đang làm và mức trợ giúp phù hợp.</p></aside>
    <Modal open={authorOpen} onClose={() => { setAuthorOpen(false); setEditingExercise(null); }} title={editingExercise ? "Chỉnh sửa bài tập" : "Tạo bài tập mới"}>
      <div className="flex flex-col gap-3 text-sm">
        <label className="flex flex-col gap-1"><span>Mã bài tập</span><input className="rounded-lg border border-neutral-30 px-3 py-2 disabled:bg-neutral-10" placeholder="vd: quad-irrational-1" value={newKey} disabled={Boolean(editingExercise)} onChange={e => setNewKey(e.target.value)} /></label>
        <label className="flex flex-col gap-1">
          <span>Dạng toán</span>
          <select
            className="rounded-lg border border-neutral-30 px-3 py-2"
            value={newKind}
            onChange={e => {
              const nextKind = e.target.value as ProblemKind;
              setNewKind(nextKind);
              if (nextKind !== "equation") setNewAssumePos(false);
              setPreview(null);
            }}
          >
            {(Object.entries(PROBLEM_KIND_LABELS) as [ProblemKind, string][]).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </label>
        {newKind === "equation" && (
          <label className="flex items-center gap-2 text-xs text-neutral-70">
            <input
              type="checkbox"
              checked={newAssumePos}
              onChange={e => { setNewAssumePos(e.target.checked); setPreview(null); }}
            />
            <span>Giả định biến dương (&gt; 0) — dùng cho bài hình học tính độ dài</span>
          </label>
        )}
        <label className="flex flex-col gap-1">
          <span>Đề bài bằng lời (tùy chọn — chỉ hiển thị, ngữ cảnh chữ chưa được STACK chấm trực tiếp)</span>
          <textarea
            className="rounded-lg border border-neutral-30 px-3 py-2"
            rows={2}
            placeholder="vd: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn."
            value={newStatement}
            onChange={e => setNewStatement(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1"><span>Biểu thức / phương trình gốc (cú pháp Maxima/STACK)</span><input className="rounded-lg border border-neutral-30 px-3 py-2 font-mono" placeholder={problemKindPlaceholders[newKind]} value={newEq} onChange={e => { setNewEq(e.target.value); setPreview(null); }} /></label>
        {newEq.trim() && <div className="rounded-lg bg-neutral-10 px-3 py-2">Hiển thị: <MaximaMath value={newEq} /></div>}
        {preview && <div className="rounded-lg border border-neutral-30 px-3 py-2"><p>Trạng thái: <strong>{preview.status}</strong>{preview.message ? ` — ${preview.message}` : ""}</p>{preview.solution && <p className="mt-1">Kết quả Maxima: <MaximaMath value={preview.solution} /></p>}</div>}
        {authorError && <p role="alert" className="text-rose-600">{authorError}</p>}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" disabled={previewing || !newEq.trim()} onClick={() => void handlePreview()}>{previewing ? "Đang kiểm tra…" : "Xem trước"}</Button>
          <Button disabled={saving || (!editingExercise && !newKey.trim()) || !newEq.trim()} onClick={() => void handleSave()}>{saving ? (editingExercise ? "Đang lưu…" : "Đang tạo…") : (editingExercise ? "Lưu thay đổi" : "Tạo bài tập")}</Button>
        </div>
      </div>
    </Modal>
    <Modal open={Boolean(deletingExercise)} onClose={() => { setDeletingExercise(null); setDeleteError(null); }} title="Xóa bài tập">
      <div className="flex flex-col gap-3 text-sm">
        <p>Bạn có chắc muốn xóa bài tập <strong>{deletingExercise?.title}</strong>? Bài tập đã có người làm vẫn giữ lịch sử nhưng sẽ không hiện trong danh sách mới.</p>
        {deleteError && <p role="alert" className="text-rose-600">{deleteError}</p>}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" disabled={deleting} onClick={() => { setDeletingExercise(null); setDeleteError(null); }}>Hủy</Button>
          <Button disabled={deleting} onClick={() => void handleDelete()}>{deleting ? "Đang xóa…" : "Xóa bài tập"}</Button>
        </div>
      </div>
    </Modal>
  </div>;
}
