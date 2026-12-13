"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, BookOpen, ChevronDown, Compass, Info, Keyboard, RotateCcw, Search, SearchX, X } from "lucide-react";
import { Button, LinkButton, Tag } from "@/shared/ui/primitives";
import { PageState } from "@/shared/ui/page-state";
import { useLearning, type ExerciseWithProgress } from "@/shared/learning";
import { displayMathVariables } from "@/shared/math/format";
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
  return displayMathVariables(value.replace(/\s+/g, "").replace(/-/g, " − ").replace(/\+/g, " + ").replace(/=/g, " = "));
}
function StatusTag({ status }: { status: ExerciseWithProgress["status"] }) {
  return <Tag tone={status === "completed" ? "success" : status === "in_progress" ? "primary" : "neutral"}>{statusLabels[status]}</Tag>;
}

export function ExerciseCatalog() {
  const { exercises, recommendation, recommendationError, createAttempt, ready, loading, error, reload } = useLearning();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [kind, setKind] = useState("all");
  const [pending, setPending] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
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

  if (!ready) return <PageState loading title="Đang tải bài tập…" />;
  if (error) return <PageState title="Chưa thể tải bài tập" message={error} onRetry={() => void reload()} />;

  return <div className="exercise-catalog" aria-busy={loading || !!pending}>
    <header className="catalog-intro"><div><h1>Bài tập</h1><p>Chọn một bài và giải từng bước theo cách của bạn.</p></div><div className="catalog-subject"><BookOpen size={15} aria-hidden="true" /><span>Phương trình bậc nhất một ẩn</span></div></header>
    {actionError && <p className="catalog-action-error" role="alert">{actionError} Bạn có thể nhấn lại để thử cùng yêu cầu.</p>}
    <div className="catalog-featured-grid">
      {continued ? <section className="catalog-featured-card" aria-labelledby="continue-title">
        <div className="catalog-card-heading"><span className="catalog-eyebrow"><RotateCcw size={16} aria-hidden="true" />TIẾP TỤC LUYỆN TẬP</span><StatusTag status="in_progress" /></div>
        <h2 id="continue-title">{continued.title}</h2><p className="catalog-featured-equation">{equation(continued.equation)}</p>
        <div className="catalog-card-bottom"><p>Mở lại các bước đã lưu.<br />Tiếp tục từ phần bạn đang làm.</p><LinkButton className="catalog-primary-action" href={`/practice/${continued.openAttemptId}`}>Tiếp tục bài tập<ArrowRight size={16} aria-hidden="true" /></LinkButton></div>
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
            <StatusTag status={item.status} />
            <h3>{item.title}</h3>
            <p>{item.kind}</p>
          </div>
          <div className="catalog-actions">{item.openAttemptId && <LinkButton variant="text" size="sm" href={`/practice/${item.openAttemptId}`} aria-label={`Tiếp tục: ${item.title}`}>Tiếp tục<ArrowRight size={14} aria-hidden="true" /></LinkButton>}
          {item.completedAttemptId && <LinkButton variant="text" size="sm" href={`/practice/${item.completedAttemptId}`} aria-label={`Xem lại: ${item.title}`}>Xem lại<ArrowRight size={14} aria-hidden="true" /></LinkButton>}
          {!item.openAttemptId && !item.completedAttemptId && <Button variant="text" disabled={!!pending} aria-label={`Bắt đầu: ${item.title}`} onClick={() => void begin(item.id)}>{pending === item.id ? "Đang mở…" : "Bắt đầu"}<ArrowRight size={14} aria-hidden="true" /></Button>}
          {(item.openAttemptId || item.completedAttemptId) && <Button variant="text" disabled={!!pending} onClick={() => void begin(item.id)} aria-label={`Luyện lại: ${item.title}`}>{pending === item.id ? "Đang mở…" : "Luyện lại"}</Button>}</div>
        </li>)}
      </ul> : <div className="catalog-empty"><SearchX size={36} strokeWidth={1.25} aria-hidden="true" /><h3>{exercises.length ? "Không tìm thấy bài tập" : "Chưa có bài tập"}</h3><p>{exercises.length ? "Thử từ khóa khác hoặc đặt lại bộ lọc để xem các bài hiện có." : "Ngân hàng bài tập hiện đang trống. Hãy quay lại sau."}</p>{exercises.length > 0 && <Button variant="outline" size="md" onClick={resetFilters}>Đặt lại bộ lọc</Button>}</div>}</div>
      <div className="catalog-table-footer"><p>Hiển thị {matching.length} / {exercises.length} bài tập</p><div className="catalog-keyboard-tip"><Keyboard size={14} aria-hidden="true" /><span>Nhấn Enter để gửi từng bước giải khi luyện tập.</span></div></div>
    </section>
    <aside className="catalog-filters-note"><Info size={16} aria-hidden="true" /><p><strong>Luyện tập theo cách của bạn.</strong> Bài làm được lưu vào tài khoản sau khi máy chủ xác nhận. Khi cần, hãy chọn bước giải đang làm và mức trợ giúp phù hợp.</p></aside>
  </div>;
}
