"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock3,
  History,
  Keyboard,
  RotateCcw,
  Search,
  SearchX,
  Trash2,
  X,
} from "lucide-react";
import { ApiError } from "@/shared/api/client";
import {
  formatDifficultyRank,
  formatRelativeTimeVi,
  PROBLEM_KIND_LABELS,
  resolveExerciseTitle,
  useLearning,
  type ProblemKind,
} from "@/shared/learning";
import { Button, LinkButton, Tag } from "@/shared/ui/primitives";
import { Modal } from "@/shared/ui/dialog";
import { PageState } from "@/shared/ui/page-state";
import { MaximaMath } from "@/shared/math/math-step-input";
import "./practice-history.css";

type StatusFilter = "all" | "in_progress" | "completed";
type SortOption = "newest" | "in_progress_first" | "completed_first";
type FeedbackBanner =
  | { kind: "deleted"; attemptId: string; title: string }
  | { kind: "restored"; title: string };

const PAGE_SIZE = 12;

const statusFilters: { value: StatusFilter; label: string }[] = [
  { value: "all", label: "Tất cả" },
  { value: "in_progress", label: "Đang làm" },
  { value: "completed", label: "Hoàn thành" },
];

const sortLabels: Record<SortOption, string> = {
  newest: "Mới nhất trước",
  in_progress_first: "Đang làm lên đầu",
  completed_first: "Hoàn thành lên đầu",
};

function searchable(value: string) {
  return value
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/[−–]/g, "-")
    .replace(/\s+/g, "");
}

function StatusTag({ completed }: { completed: boolean }) {
  const Icon = completed ? CheckCircle2 : Clock3;
  return (
    <Tag tone={completed ? "success" : "primary"}>
      <Icon size={13} aria-hidden="true" />
      <span>{completed ? "Hoàn thành" : "Đang làm"}</span>
    </Tag>
  );
}

export function PracticeHistory() {
  const { exercises, attemptSummaries, ready, error, reload, hideAttempt, restoreAttempt } = useLearning();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [kind, setKind] = useState<"all" | ProblemKind>("all");
  const [sort, setSort] = useState<SortOption>("newest");
  const [page, setPage] = useState(1);
  const [urlHydrated, setUrlHydrated] = useState(false);
  const [nowMs, setNowMs] = useState<number | null>(null);

  const [confirming, setConfirming] = useState<string | null>(null);
  const [hiding, setHiding] = useState(false);
  const [hideError, setHideError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<FeedbackBanner | null>(null);
  const [restoring, setRestoring] = useState(false);
  const [restoreError, setRestoreError] = useState<string | null>(null);

  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setNowMs(Date.now());
  }, [attemptSummaries]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const qParam = params.get("q");
    const statusParam = params.get("status");
    const kindParam = params.get("kind");
    const sortParam = params.get("sort");
    const pageParam = params.get("page");
    if (qParam) setQuery(qParam);
    if (statusParam === "in_progress" || statusParam === "completed") setStatus(statusParam);
    if (kindParam && Object.hasOwn(PROBLEM_KIND_LABELS, kindParam)) setKind(kindParam as ProblemKind);
    if (sortParam === "in_progress_first" || sortParam === "completed_first") setSort(sortParam);
    if (pageParam && /^[1-9]\d*$/.test(pageParam)) setPage(Number(pageParam));
    setUrlHydrated(true);
  }, []);

  useEffect(() => {
    if (!urlHydrated) return;
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    if (status !== "all") params.set("status", status);
    if (kind !== "all") params.set("kind", kind);
    if (sort !== "newest") params.set("sort", sort);
    if (page > 1) params.set("page", String(page));
    const qs = params.toString();
    const nextUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
    const currentUrl = `${window.location.pathname}${window.location.search}`;
    if (nextUrl !== currentUrl) {
      window.history.replaceState(null, "", nextUrl);
    }
  }, [urlHydrated, query, status, kind, sort, page]);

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

  const exerciseMap = useMemo(() => new Map(exercises.map((item) => [item.id, item])), [exercises]);

  const enrichedAttempts = useMemo(() => {
    return attemptSummaries.map((attempt) => {
      const exercise = exerciseMap.get(attempt.exerciseId);
      const title =
        exercise?.title ||
        resolveExerciseTitle(attempt.problemKind ? `custom-${attempt.problemKind}-000000` : "custom", attempt.problemKind, attempt.assumePos);
      const kindLabel = PROBLEM_KIND_LABELS[attempt.problemKind] ?? exercise?.kind ?? "Luyện tập";
      const diffLabel = formatDifficultyRank(exercise?.difficultyRank);
      return {
        attempt,
        exercise,
        title,
        kindLabel,
        diffLabel,
      };
    });
  }, [attemptSummaries, exerciseMap]);

  const availableKinds = useMemo(() => {
    const present = new Set<ProblemKind>();
    for (const item of attemptSummaries) {
      present.add(item.problemKind);
    }
    return (Object.keys(PROBLEM_KIND_LABELS) as ProblemKind[]).filter((k) => present.has(k));
  }, [attemptSummaries]);

  const normalizedQuery = searchable(query);

  const preStatusMatching = useMemo(() => {
    return enrichedAttempts.filter(({ attempt, exercise, title, kindLabel }) => {
      if (kind !== "all" && attempt.problemKind !== kind) return false;
      if (!normalizedQuery) return true;
      const haystack = searchable(
        `${title} ${kindLabel} ${attempt.originalEquation} ${attempt.statement ?? ""} ${exercise?.primarySkillName ?? ""} bài làm #${attempt.id} ${attempt.id}`,
      );
      return haystack.includes(normalizedQuery);
    });
  }, [enrichedAttempts, kind, normalizedQuery]);

  const statusCounts = useMemo(() => {
    let completed = 0;
    let inProgress = 0;
    for (const { attempt } of preStatusMatching) {
      if (attempt.completed) completed += 1;
      else inProgress += 1;
    }
    return {
      all: preStatusMatching.length,
      in_progress: inProgress,
      completed,
    };
  }, [preStatusMatching]);

  const filteredAndSorted = useMemo(() => {
    const byStatus = preStatusMatching.filter(({ attempt }) => {
      if (status === "completed") return attempt.completed;
      if (status === "in_progress") return !attempt.completed;
      return true;
    });
    if (sort === "newest") return byStatus;
    return [...byStatus].sort((a, b) => {
      if (a.attempt.completed === b.attempt.completed) return 0;
      if (sort === "in_progress_first") return a.attempt.completed ? 1 : -1;
      return a.attempt.completed ? -1 : 1;
    });
  }, [preStatusMatching, status, sort]);

  const totalPages = Math.max(1, Math.ceil(filteredAndSorted.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);

  useEffect(() => {
    if (page !== safePage) setPage(safePage);
  }, [page, safePage]);

  const visibleItems = useMemo(() => {
    const start = (safePage - 1) * PAGE_SIZE;
    return filteredAndSorted.slice(start, start + PAGE_SIZE);
  }, [filteredAndSorted, safePage]);

  const hasActiveFilters = Boolean(query.trim()) || status !== "all" || kind !== "all" || sort !== "newest";

  const resetFilters = useCallback(() => {
    setQuery("");
    setStatus("all");
    setKind("all");
    setSort("newest");
    setPage(1);
  }, []);

  const totalSummary = useMemo(() => {
    const total = attemptSummaries.length;
    const completed = attemptSummaries.filter((item) => item.completed).length;
    const inProgress = total - completed;
    const pct = total > 0 ? Math.round((completed / total) * 100) : 0;
    return { total, completed, inProgress, pct };
  }, [attemptSummaries]);

  const confirmingItem = useMemo(() => {
    if (!confirming) return null;
    return enrichedAttempts.find(({ attempt }) => attempt.id === confirming) ?? null;
  }, [confirming, enrichedAttempts]);

  async function confirmHide() {
    if (!confirming || hiding) return;
    const targetId = confirming;
    const targetTitle = confirmingItem?.title ?? `Bài làm #${targetId}`;
    setHiding(true);
    setHideError(null);
    setRestoreError(null);
    try {
      await hideAttempt(targetId);
      setConfirming(null);
      setFeedback({ kind: "deleted", attemptId: targetId, title: targetTitle });
    } catch (failure) {
      setHideError(
        failure instanceof ApiError && failure.status === 409
          ? "Trợ giảng đang xử lý một câu hỏi của bài làm này. Hãy thử lại sau khi có phản hồi."
          : failure instanceof Error
            ? failure.message
            : "Chưa thể xóa bài làm. Vui lòng thử lại.",
      );
    } finally {
      setHiding(false);
    }
  }

  async function handleUndoDelete() {
    if (!feedback || feedback.kind !== "deleted" || restoring) return;
    setRestoring(true);
    setRestoreError(null);
    try {
      await restoreAttempt(feedback.attemptId);
      setFeedback({ kind: "restored", title: feedback.title });
    } catch (failure) {
      setRestoreError(failure instanceof Error ? failure.message : "Chưa thể khôi phục bài làm. Vui lòng thử lại.");
    } finally {
      setRestoring(false);
    }
  }

  if (!ready) return <PageState loading title="Đang mở lịch sử…" />;
  if (error) return <PageState title="Chưa thể tải lịch sử" message={error} onRetry={() => void reload()} />;

  return (
    <div className="practice-history">
      <div className="history-header">
        <div>
          <h1 className="page-heading">Lịch sử luyện tập</h1>
          <p className="page-description">Mỗi lần luyện được lưu riêng. Mở lại bài làm và các trao đổi với trợ giảng.</p>
        </div>
      </div>

      {attemptSummaries.length > 0 && (
        <div className="history-progress" aria-label="Tổng quan tiến độ luyện tập">
          <div className="history-progress-stats">
            <span>
              Tổng số: <strong>{totalSummary.total}</strong> bài làm
            </span>
            <span>
              Hoàn thành: <strong>{totalSummary.completed}</strong> ({totalSummary.pct}%)
            </span>
            <span>
              Đang làm: <strong>{totalSummary.inProgress}</strong>
            </span>
          </div>
          <div
            className="history-progress-track"
            role="progressbar"
            aria-label="Tỷ lệ hoàn thành bài làm"
            aria-valuenow={totalSummary.pct}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <div className="history-progress-bar" style={{ width: `${totalSummary.pct}%` }} />
          </div>
        </div>
      )}

      {feedback && (
        <div className="history-feedback-banner" role="status">
          <div className="history-feedback-text">
            {feedback.kind === "deleted" ? (
              <>
                <Trash2 size={16} aria-hidden="true" />
                <span>
                  Đã xóa bài làm <strong>{feedback.title}</strong> (#{feedback.attemptId}).
                </span>
              </>
            ) : (
              <>
                <CheckCircle2 size={16} aria-hidden="true" />
                <span>
                  Đã khôi phục bài làm <strong>{feedback.title}</strong>.
                </span>
              </>
            )}
          </div>
          <div className="history-feedback-actions">
            {feedback.kind === "deleted" && (
              <Button variant="outline" size="sm" disabled={restoring} onClick={() => void handleUndoDelete()}>
                <RotateCcw size={14} aria-hidden="true" />
                {restoring ? "Đang khôi phục…" : "Hoàn tác"}
              </Button>
            )}
            <button
              type="button"
              className="history-feedback-dismiss"
              aria-label="Đóng thông báo"
              onClick={() => {
                setFeedback(null);
                setRestoreError(null);
              }}
            >
              <X size={16} aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      {restoreError && (
        <div className="history-error-banner" role="alert">
          <AlertCircle size={16} aria-hidden="true" />
          <span>{restoreError}</span>
        </div>
      )}

      <section className="history-panel" aria-labelledby="history-title">
        <div className="history-panel-header">
          <div className="history-panel-heading">
            <h2 id="history-title">
              <History size={18} aria-hidden="true" />
              Bài làm của bạn
            </h2>
            {attemptSummaries.length > 0 && (
              <span className="history-panel-count">{filteredAndSorted.length} bài làm</span>
            )}
          </div>
          {hasActiveFilters && (
            <Button variant="text" size="sm" className="history-clear-filters" onClick={resetFilters}>
              <RotateCcw size={13} aria-hidden="true" />
              Xóa bộ lọc
            </Button>
          )}
        </div>

        {attemptSummaries.length > 0 && (
          <div className="history-toolbar">
            <div className="history-toolbar-row">
              <div className="history-search-wrap">
                <Search size={16} aria-hidden="true" />
                <input
                  id="history-search"
                  ref={searchInputRef}
                  type="search"
                  aria-label="Tìm kiếm lịch sử bài làm"
                  placeholder="Tìm theo tên bài, phương trình hoặc kỹ năng…"
                  value={query}
                  onChange={(event) => {
                    setQuery(event.target.value);
                    setPage(1);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Escape") {
                      if (query) {
                        setQuery("");
                        setPage(1);
                      } else {
                        event.currentTarget.blur();
                      }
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
                  <kbd className="history-search-kbd" aria-hidden="true">
                    /
                  </kbd>
                )}
              </div>

              <div className="history-filter-controls">
                {availableKinds.length > 1 && (
                  <div className="history-filter-select">
                    <select
                      id="history-kind"
                      aria-label="Lọc theo dạng bài"
                      value={kind}
                      onChange={(event) => {
                        setKind(event.target.value as "all" | ProblemKind);
                        setPage(1);
                      }}
                    >
                      <option value="all">Tất cả dạng bài</option>
                      {availableKinds.map((k) => (
                        <option key={k} value={k}>
                          {PROBLEM_KIND_LABELS[k]}
                        </option>
                      ))}
                    </select>
                    <ChevronDown size={15} aria-hidden="true" />
                  </div>
                )}

                <div className="history-filter-select history-sort-select">
                  <select
                    id="history-sort"
                    aria-label="Sắp xếp lịch sử"
                    value={sort}
                    onChange={(event) => {
                      setSort(event.target.value as SortOption);
                      setPage(1);
                    }}
                  >
                    {(Object.keys(sortLabels) as SortOption[]).map((option) => (
                      <option key={option} value={option}>
                        {sortLabels[option]}
                      </option>
                    ))}
                  </select>
                  <ChevronDown size={15} aria-hidden="true" />
                </div>
              </div>
            </div>

            <div className="history-status-filters" role="group" aria-label="Lọc theo trạng thái bài làm">
              {statusFilters.map((item) => (
                <button
                  key={item.value}
                  type="button"
                  aria-pressed={status === item.value}
                  onClick={() => {
                    setStatus(item.value);
                    setPage(1);
                  }}
                >
                  {item.label}
                  <span>{statusCounts[item.value]}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {attemptSummaries.length === 0 ? (
          <div className="history-empty">
            <BookOpen size={36} aria-hidden="true" />
            <h3>Bạn chưa bắt đầu bài tập nào</h3>
            <p>Chọn một bài tập để bắt đầu luyện tập. Các bước đã gửi sẽ được lưu vào tài khoản.</p>
            <LinkButton href="/exercises">
              Chọn bài tập
              <ArrowRight size={15} aria-hidden="true" />
            </LinkButton>
          </div>
        ) : visibleItems.length === 0 ? (
          <div className="history-empty" role="status">
            <SearchX size={32} aria-hidden="true" />
            <h3>Không tìm thấy bài làm phù hợp</h3>
            <p>Thử đổi từ khóa tìm kiếm hoặc đặt lại bộ lọc để xem toàn bộ bài làm của bạn.</p>
            <Button variant="outline" size="md" onClick={resetFilters}>
              <RotateCcw size={15} aria-hidden="true" />
              Xóa bộ lọc
            </Button>
          </div>
        ) : (
          <div className="history-list">
            {visibleItems.map(({ attempt, exercise, title, kindLabel, diffLabel }) => {
              const timeInfo = formatRelativeTimeVi(attempt.updatedAt, nowMs);
              return (
                <article key={attempt.id} className="history-item">
                  <div className="history-item-main">
                    <span className="history-item-icon" data-completed={attempt.completed} aria-hidden="true">
                      {attempt.completed ? <CheckCircle2 size={20} /> : <Clock3 size={20} />}
                    </span>
                    <div className="history-item-body">
                      <div className="history-item-top">
                        <h3 className="history-item-title">{title}</h3>
                        <StatusTag completed={attempt.completed} />
                        <span className="history-attempt-id">Bài làm #{attempt.id}</span>
                      </div>
                      <p className="math-equation history-equation">
                        <MaximaMath value={attempt.originalEquation} />
                      </p>
                      {attempt.statement && <p className="history-statement">{attempt.statement}</p>}
                      <div className="history-meta-row">
                        <span className="history-meta-chip">{kindLabel}</span>
                        {diffLabel && <span className="history-meta-chip">{diffLabel}</span>}
                        {exercise?.primarySkillName && (
                          <span className="history-meta-chip">{exercise.primarySkillName}</span>
                        )}
                        {timeInfo && (
                          <time
                            className="history-time"
                            dateTime={attempt.updatedAt ?? undefined}
                            title={timeInfo.title}
                          >
                            Cập nhật: {timeInfo.label}
                          </time>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="history-item-actions">
                    <LinkButton
                      href={`/practice/${attempt.id}`}
                      variant={attempt.completed ? "outline" : "primary"}
                      aria-label={`${attempt.completed ? "Xem" : "Tiếp tục"} bài làm #${attempt.id}`}
                    >
                      {attempt.completed ? "Xem bài làm" : "Tiếp tục"}
                      <ArrowRight size={15} aria-hidden="true" />
                    </LinkButton>
                    <div className="history-danger-wrap">
                      <Button
                        variant="text"
                        tone="danger"
                        size="sm"
                        aria-label={`Xóa bài làm #${attempt.id}`}
                        onClick={() => {
                          setHideError(null);
                          setConfirming(attempt.id);
                        }}
                      >
                        <Trash2 size={15} aria-hidden="true" />
                        Xóa
                      </Button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      {totalPages > 1 && (
        <nav className="history-pagination" aria-label="Phân trang lịch sử">
          <Button
            variant="outline"
            size="sm"
            disabled={safePage <= 1}
            onClick={() => setPage((current) => Math.max(1, current - 1))}
          >
            <ChevronLeft size={15} aria-hidden="true" />
            Trang trước
          </Button>
          <span className="history-pagination-status">
            Trang {safePage} / {totalPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={safePage >= totalPages}
            onClick={() => setPage((current) => Math.min(totalPages, current + 1))}
          >
            Trang sau
            <ChevronRight size={15} aria-hidden="true" />
          </Button>
        </nav>
      )}

      <div className="history-footer-note">
        <p>
          Bài làm mới nhất hiển thị ở trên cùng. Giảng viên được phân quyền có thể xem các bài làm đang hiển thị để
          hỗ trợ học tập; bài làm đã xóa và hội thoại với trợ giảng AI luôn được giữ riêng tư.
        </p>
        <div className="history-keyboard-tip">
          <Keyboard size={14} aria-hidden="true" />
          <span>Nhấn / để tìm nhanh, Esc để xóa từ khóa</span>
        </div>
      </div>

      <Modal
        open={confirming !== null}
        onClose={() => {
          if (!hiding) setConfirming(null);
        }}
        title={`Xóa bài làm #${confirming ?? ""}?`}
        actions={
          <>
            <Button variant="outline" size="md" disabled={hiding} onClick={() => setConfirming(null)}>
              Hủy
            </Button>
            <Button tone="danger" size="md" disabled={hiding} onClick={() => void confirmHide()}>
              {hiding ? "Đang xóa…" : "Xóa bài làm"}
            </Button>
          </>
        }
      >
        {confirmingItem && (
          <div className="history-delete-preview">
            <div className="history-delete-preview-top">
              <strong>{confirmingItem.title}</strong>
              <StatusTag completed={confirmingItem.attempt.completed} />
            </div>
            <div className="math-equation history-delete-preview-eq">
              <MaximaMath value={confirmingItem.attempt.originalEquation} />
            </div>
          </div>
        )}
        <p className="history-delete-copy">
          Bài làm và các trao đổi với trợ giảng sẽ được ẩn khỏi lịch sử và danh sách bài tập. Bạn có thể chọn Hoàn tác
          ngay sau khi xóa nếu đổi ý.
        </p>
        {hideError && (
          <p role="alert" className="history-delete-error">
            {hideError}
          </p>
        )}
      </Modal>
    </div>
  );
}
