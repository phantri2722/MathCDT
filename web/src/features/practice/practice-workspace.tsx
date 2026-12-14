"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import {
  ArrowRight, BookOpen, CheckCircle2, CircleHelp, Clock3,
  CornerDownLeft, History, Info, LoaderCircle, MessageCircle, Pencil,
  RefreshCw, Reply, Send, ShieldCheck, Sparkles, Trash2, Trophy, TriangleAlert, X,
} from "lucide-react";
import { Button, Tag } from "@/shared/ui/primitives";
import { Modal } from "@/shared/ui/dialog";
import { displayMathVariables } from "@/shared/math/format";
import { MathStepInput, MaximaMath } from "@/shared/math/math-step-input";
import { ApiError } from "@/shared/api/client";
import { isFinalAnswerKind, PROBLEM_KIND_HINTS, PROBLEM_KIND_LABELS, useLearning } from "@/shared/learning";
import type { HelpLevel, Presentation, StepStatus, TutorExchange, TutorRequestInput } from "@/shared/learning/types";
import "./practice-workspace.css";

type RequestIssue = { message: string; status?: number; code?: string };

const helpLevels: { value: HelpLevel; title: string; description: string }[] = [
  { value: "concept", title: "Giải thích khái niệm", description: "Hiểu quy tắc và các bước đã làm, không tiết lộ phép biến đổi tiếp theo." },
  { value: "hint", title: "Cho mình một gợi ý", description: "Một câu hỏi định hướng để bạn tự tìm bước tiếp theo." },
  { value: "worked_step", title: "Hướng dẫn một bước", description: "Xem đúng một phép biến đổi hoặc sửa bước đang chọn." },
  { value: "full_solution", title: "Xem lời giải đầy đủ", description: "Xem các bước giải từ đề bài đến đáp án khi bạn chủ động chọn mức này." },
];
const presentations: { value: Presentation; title: string }[] = [
  { value: "standard", title: "Giải thích thông thường" },
  { value: "simpler", title: "Giải thích dễ hiểu hơn" },
  { value: "different_explanation", title: "Giải thích theo cách khác" },
  { value: "example", title: "Ví dụ tương tự" },
];
const statusLabels: Record<StepStatus, string> = {
  valid: "Hợp lệ", invalid: "Chưa tương đương", unsupported: "Chưa hỗ trợ",
  check_failed: "Chưa kiểm tra được", pending: "Đang kiểm tra", outdated: "Chưa có kết quả hiện tại",
};
const exchangeLabels = {
  pending: "Yêu cầu đã được lưu, đang chờ phản hồi.",
  published: "Đã có phản hồi",
  failed: "Trợ giảng chưa thể trả lời yêu cầu này. Bạn có thể gửi lại khi sẵn sàng.",
  rejected: "Phản hồi chưa đáp ứng điều kiện để hiển thị. Bạn có thể đặt lại câu hỏi hoặc thử lại.",
  stale: "Bài làm hoặc phiên truy cập đã thay đổi trước khi phản hồi được xuất bản. Hãy gửi yêu cầu mới với bài làm hiện tại.",
};

function issueFrom(error: unknown): RequestIssue {
  if (error instanceof ApiError) {
    if (error.status >= 500 && (!error.message || error.message === "Đã có lỗi xảy ra. Vui lòng thử lại.")) {
      return { message: "Máy chủ gặp sự cố tạm thời khi xử lý. Bản nháp của bạn vẫn được giữ nguyên.", status: error.status, code: error.code };
    }
    return { message: error.message, status: error.status, code: error.code };
  }
  return { message: "Không thể kết nối tới máy chủ chấm bài. Kiểm tra kết nối rồi thử lại." };
}
function isAccessIssue(issue: RequestIssue) { return issue.status === 401 || issue.status === 403; }
function textLength(value: string) { return Array.from(value).length; }
function boundedText(value: string, limit: number) { return Array.from(value).slice(0, limit).join(""); }
function levelTitle(level: HelpLevel) { return helpLevels.find(item => item.value === level)?.title ?? level; }
function FeedbackIcon({ status, size = 14 }: { status: StepStatus; size?: number }) {
  if (status === "valid") return <CheckCircle2 size={size} aria-hidden="true" />;
  if (status === "invalid" || status === "check_failed") return <TriangleAlert size={size} aria-hidden="true" />;
  if (status === "pending") return <LoaderCircle size={size} className="practice-status-spin" aria-hidden="true" />;
  return <CircleHelp size={size} aria-hidden="true" />;
}

export function PracticeWorkspace({ attemptId }: { attemptId: string }) {
  const {
    exercises, ready: learningReady, getAttempt, loadAttempt, submitStep, retryCheck, removeLastStep, tutorHistories,
    loadTutorHistory, askTutor, refreshExchange,
  } = useLearning();
  const attempt = getAttempt(attemptId);
  const exercise = exercises.find(item => item.id === attempt?.exerciseId);
  const tutorHistory = tutorHistories[attemptId];
  const steps = attempt?.steps ?? [];
  const [loading, setLoading] = useState(true);
  const [loadIssue, setLoadIssue] = useState<RequestIssue | null>(null);
  const [accessLost, setAccessLost] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [showExtraComposer, setShowExtraComposer] = useState(false);
  const [editingPosition, setEditingPosition] = useState<number | null>(null);
  const [editingDraft, setEditingDraft] = useState("");
  const [pendingPosition, setPendingPosition] = useState<number | null>(null);
  const [removing, setRemoving] = useState(false);
  const [submitIssue, setSubmitIssue] = useState<RequestIssue | null>(null);
  const [conflictNeedsReload, setConflictNeedsReload] = useState(false);
  const [announcement, setAnnouncement] = useState("");
  const [historyPosition, setHistoryPosition] = useState<number | null>(null);
  const [level, setLevel] = useState<HelpLevel>("hint");
  const [supportDismissed, setSupportDismissed] = useState(false);
  const [presentation, setPresentation] = useState<Presentation>("standard");
  const [question, setQuestion] = useState("");
  const [reasoning, setReasoning] = useState("");
  const [parentExchangeId, setParentExchangeId] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const [tutorLoading, setTutorLoading] = useState(true);
  const [tutorIssue, setTutorIssue] = useState<RequestIssue | null>(null);
  const [pollPaused, setPollPaused] = useState(false);
  const [pollCycle, setPollCycle] = useState(0);
  const generation = useRef(0);
  const submitBusy = useRef(false);
  const tutorBusy = useRef(false);
  const draftInput = useRef<HTMLTextAreaElement>(null);
  const editInput = useRef<HTMLTextAreaElement>(null);
  const questionInput = useRef<HTMLTextAreaElement>(null);
  const chatLog = useRef<HTMLDivElement>(null);

  const handleAccess = useCallback((issue: RequestIssue) => {
    if (isAccessIssue(issue)) setAccessLost(true);
  }, []);

  const reloadTutorHistory = useCallback(async () => {
    const requestGeneration = generation.current;
    setTutorLoading(true);
    try {
      await loadTutorHistory(attemptId);
      if (generation.current === requestGeneration) { setTutorIssue(null); setPollCycle(value => value + 1); }
    } catch (error) {
      if (generation.current === requestGeneration) { const issue = issueFrom(error); setTutorIssue(issue); handleAccess(issue); }
    } finally {
      if (generation.current === requestGeneration) setTutorLoading(false);
    }
  }, [attemptId, handleAccess, loadTutorHistory]);

  useEffect(() => {
    if (!learningReady) return;
    const requestGeneration = ++generation.current;
    setLoading(true); setLoadIssue(null); setAccessLost(false); setSelectedId(null);
    setDraft(""); setShowExtraComposer(false); setEditingPosition(null); setEditingDraft(""); setPendingPosition(null); setRemoving(false);
    setSubmitIssue(null); setConflictNeedsReload(false); setHistoryPosition(null);
    setQuestion(""); setReasoning(""); setParentExchangeId(null); setAsking(false);
    setLevel("hint"); setPresentation("standard"); setTutorLoading(true); setTutorIssue(null);
    setSupportDismissed(false);
    setPollPaused(false); submitBusy.current = false; tutorBusy.current = false;
    void loadAttempt(attemptId).then(() => {
      if (generation.current !== requestGeneration) return;
      setLoading(false);
      void reloadTutorHistory();
    }).catch(error => {
      if (generation.current !== requestGeneration) return;
      const issue = issueFrom(error); setLoadIssue(issue); handleAccess(issue); setLoading(false); setTutorLoading(false);
    });
    return () => { generation.current += 1; };
  }, [attemptId, handleAccess, learningReady, loadAttempt, reloadTutorHistory]);

  useEffect(() => {
    if (selectedId !== null && !steps.some(step => step.id === selectedId)) setSelectedId(null);
    if (editingPosition !== null && !steps.some(step => step.position === editingPosition)) {
      // Keep the draft text available if another tab/device changed the path.
      setConflictNeedsReload(true);
    }
  }, [steps, selectedId, editingPosition]);
  useEffect(() => {
    const log = chatLog.current;
    if (log && tutorHistory?.exchanges.length) log.scrollTo({ top: log.scrollHeight, behavior: "smooth" });
  }, [tutorHistory?.exchanges.length]);
  const editedSavedStep = steps.find(step => step.position === editingPosition);
  const hasUnsentEquation = Boolean(draft.trim()) || editingPosition !== null && editingDraft.trim() !== editedSavedStep?.equation.trim();
  useEffect(() => {
    if (!hasUnsentEquation) return;
    const warnBeforeLeaving = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warnBeforeLeaving);
    return () => window.removeEventListener("beforeunload", warnBeforeLeaving);
  }, [hasUnsentEquation]);

  const pendingExchangeIds = (tutorHistory?.exchanges ?? []).filter(exchange => exchange.status === "pending").map(exchange => exchange.exchange_id).join(",");
  useEffect(() => {
    if (!pendingExchangeIds || accessLost) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let rounds = 0;
    const requestGeneration = generation.current;
    setPollPaused(false);
    async function poll() {
      if (!active || generation.current !== requestGeneration) return;
      try {
        await Promise.all(pendingExchangeIds.split(",").map(id => refreshExchange(attemptId, id)));
        if (!active || generation.current !== requestGeneration) return;
        setTutorIssue(null);
        rounds += 1;
        if (rounds < 40) timer = setTimeout(() => void poll(), 2500);
        else setPollPaused(true);
      } catch (error) {
        if (!active || generation.current !== requestGeneration) return;
        const issue = issueFrom(error); setTutorIssue(issue); handleAccess(issue); setPollPaused(true);
      }
    }
    timer = setTimeout(() => void poll(), 1200);
    return () => { active = false; if (timer) clearTimeout(timer); };
  }, [pendingExchangeIds, pollCycle, attemptId, accessLost, refreshExchange, handleAccess]);

  async function reloadCurrentAttempt() {
    const requestGeneration = generation.current;
    setLoading(true);
    try {
      await loadAttempt(attemptId);
      if (generation.current !== requestGeneration) return;
      setLoadIssue(null); setConflictNeedsReload(false); setSubmitIssue(null);
      setAnnouncement("Đã tải bản bài làm mới nhất. Bản nháp của bạn vẫn được giữ để kiểm tra trước khi gửi lại.");
      void reloadTutorHistory();
    } catch (error) {
      if (generation.current === requestGeneration) { const issue = issueFrom(error); setLoadIssue(issue); handleAccess(issue); }
    } finally { if (generation.current === requestGeneration) setLoading(false); }
  }

  async function commitStep(value: string, position?: number) {
    if (!attempt || !value.trim() || submitBusy.current || conflictNeedsReload || accessLost || loading || loadIssue) return;
    const requestGeneration = generation.current;
    const target = position ?? steps.length + 1;
    submitBusy.current = true; setPendingPosition(target); setSubmitIssue(null);
    try {
      const committed = await submitStep(attemptId, value.trim(), position);
      if (generation.current !== requestGeneration) return;
      if (position === undefined) setDraft("");
      else { setEditingPosition(null); setEditingDraft(""); }
      if (committed.completed) setShowExtraComposer(false);
      setSelectedId(committed.steps.find(step => step.position === target)?.id ?? null);
      setAnnouncement(`Đã lưu bước ${target} trên máy chủ. Các kết quả liên quan đã được cập nhật.`);
      void reloadTutorHistory();
      if (position === undefined) requestAnimationFrame(() => { if (generation.current === requestGeneration) draftInput.current?.focus(); });
    } catch (error) {
      if (generation.current !== requestGeneration) return;
      const issue = issueFrom(error); setSubmitIssue(issue); handleAccess(issue);
      if (issue.status === 409) setConflictNeedsReload(true);
    } finally {
      if (generation.current === requestGeneration) { submitBusy.current = false; setPendingPosition(null); }
    }
  }

  async function retryStepCheck(stepId: string) {
    if (!attempt || submitBusy.current || conflictNeedsReload || accessLost || loading || loadIssue) return;
    const requestGeneration = generation.current;
    submitBusy.current = true; setSubmitIssue(null);
    try {
      await retryCheck(attemptId, stepId);
      if (generation.current !== requestGeneration) return;
      setAnnouncement("Đã kiểm tra lại bước giải.");
    } catch (error) {
      if (generation.current !== requestGeneration) return;
      const issue = issueFrom(error); setSubmitIssue(issue); handleAccess(issue);
      if (issue.status === 409) setConflictNeedsReload(true);
    } finally {
      if (generation.current === requestGeneration) submitBusy.current = false;
    }
  }

  function handleStepKey(event: KeyboardEvent<HTMLTextAreaElement>, value: string, position?: number) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault(); void commitStep(value, position);
    }
  }

  async function removeLast() {
    if (!attempt || !steps.length || submitBusy.current || conflictNeedsReload || accessLost || loading || loadIssue) return;
    const requestGeneration = generation.current;
    const removed = steps[steps.length - 1];
    submitBusy.current = true; setRemoving(true); setSubmitIssue(null);
    try {
      await removeLastStep(attemptId);
      if (generation.current !== requestGeneration) return;
      if (selectedId === removed.id) setSelectedId(null);
      if (editingPosition === removed.position) { setEditingPosition(null); setEditingDraft(""); }
      setAnnouncement(`Đã xóa bước ${removed.position}. Lịch sử phiên bản vẫn được lưu trên máy chủ.`);
      void reloadTutorHistory();
    } catch (error) {
      if (generation.current !== requestGeneration) return;
      const issue = issueFrom(error); setSubmitIssue(issue); handleAccess(issue);
      if (issue.status === 409) setConflictNeedsReload(true);
    } finally {
      if (generation.current === requestGeneration) { submitBusy.current = false; setRemoving(false); }
    }
  }

  async function sendQuestion() {
    if (!attempt || !question.trim() || tutorBusy.current || submitBusy.current || conflictNeedsReload || accessLost || loading || loadIssue) return;
    if (presentation === "example" && level !== "concept" && level !== "hint") return;
    const requestGeneration = generation.current;
    const input: TutorRequestInput = {
      selectedStepId: selectedId, question: question.trim(), reasoning: reasoning.trim() || null,
      level, presentation, parentExchangeId,
    };
    tutorBusy.current = true; setAsking(true); setTutorIssue(null);
    try {
      await askTutor(attemptId, input);
      if (generation.current !== requestGeneration) return;
      setQuestion(""); setReasoning("");
      setAnnouncement("Câu hỏi đã được máy chủ xác nhận. Bạn có thể theo dõi phản hồi trong hội thoại.");
    } catch (error) {
      if (generation.current !== requestGeneration) return;
      const issue = issueFrom(error); setTutorIssue(issue); handleAccess(issue);
      // A timed-out POST may have reserved an exchange: recover it by reading,
      // while the provider keeps the original idempotency key for explicit retry.
      if (!isAccessIssue(issue)) void Promise.resolve().then(() => loadTutorHistory(attemptId)).catch(() => undefined);
    } finally {
      if (generation.current === requestGeneration) { tutorBusy.current = false; setAsking(false); }
    }
  }

  function changeLevel(value: HelpLevel) {
    setLevel(value);
    if (presentation === "example" && value !== "concept" && value !== "hint") setPresentation("standard");
  }
  function isHistorical(exchange: TutorExchange) {
    return exchange.historical || Boolean(attempt && exchange.attempt_state_version !== attempt.stateVersion);
  }
  function exchangeContext(exchange: TutorExchange) {
    if (exchange.selected_step_id === null) {
      return <>Đề bài gốc · <MaximaMath value={attempt?.originalEquation ?? ""} /></>;
    }
    const revision = attempt?.allRevisions.find(item => item.id === exchange.selected_step_id);
    return revision
      ? <>Bước {revision.position}, phiên bản {revision.revision_number} · <MaximaMath value={revision.equation_text} /></>
      : <>Bước đã lưu trong lịch sử bài làm</>;
  }
  function prepareTutorRetry(exchange: TutorExchange) {
    setQuestion(exchange.question); setReasoning(exchange.reasoning ?? "");
    setLevel(exchange.help_level); setPresentation(exchange.presentation);
    setParentExchangeId(exchange.parent_exchange_id);
    if (exchange.selected_step_id === null) setSelectedId(null);
    else {
      const previous = attempt?.allRevisions.find(item => item.id === exchange.selected_step_id);
      setSelectedId(steps.find(step => step.position === previous?.position)?.id ?? null);
    }
    setAnnouncement("Đã điền lại câu hỏi. Kiểm tra bước đang chọn và mức trợ giúp trước khi gửi.");
    questionInput.current?.focus();
  }

  const pending = pendingPosition !== null || removing;
  const selectedStep = steps.find(step => step.id === selectedId);
  const selectedLabel = selectedStep ? `Bước ${selectedStep.position}` : "Đề bài gốc";
  const selectedEquation = selectedStep?.equation ?? attempt?.originalEquation ?? "";
  const historyStep = steps.find(step => step.position === historyPosition);
  const exchanges = tutorHistory?.exchanges ?? [];
  const publishedExchanges = exchanges.filter(exchange => exchange.status === "published" && exchange.published_response);
  const parentExchange = publishedExchanges.find(exchange => exchange.exchange_id === parentExchangeId);
  const inputBlocked = pending || loading || conflictNeedsReload || accessLost || Boolean(loadIssue);
  const suggestion = tutorHistory?.support_suggestion;
  const showSuggestion = suggestion && !supportDismissed && !attempt?.completed &&
    suggestion.attempt_state_version === attempt?.stateVersion && !inputBlocked;
  const loginUrl = `/login?next=${encodeURIComponent(`/practice/${attemptId}`)}`;

  if (accessLost) return <section className="practice-session-state" aria-labelledby="practice-access-title"><ShieldCheck size={30} className="text-primary" /><h1 id="practice-access-title">Phiên truy cập cần được xác thực lại</h1><p>Đăng nhập lại để mở bài làm cá nhân. Các bước đã được máy chủ xác nhận vẫn được giữ trong tài khoản.</p><Link href={loginUrl} className="ui-button" data-size="md">Đăng nhập lại<ArrowRight size={14} /></Link></section>;
  if (!attempt && loading) return <div className="practice-loading" role="status"><LoaderCircle size={20} className="practice-status-spin" />Đang mở bài làm đã lưu…</div>;
  if (!attempt) return <section className="practice-session-state" aria-labelledby="practice-load-title"><BookOpen size={30} className="text-primary" /><h1 id="practice-load-title">{loadIssue?.status === 404 ? "Bài làm không khả dụng" : "Chưa mở được bài làm"}</h1><p>{loadIssue?.status === 404 ? "Bài làm không tồn tại hoặc không thuộc tài khoản đang đăng nhập." : loadIssue?.message ?? "Hãy thử kết nối lại với máy chủ."}</p><div className="practice-session-actions"><Button size="md" onClick={() => void reloadCurrentAttempt()}><RefreshCw size={14} />Thử lại</Button><Link href="/exercises" className="ui-button" data-variant="secondary" data-size="md">Đến thư viện bài tập</Link></div></section>;

  return <div className="practice-workspace">
    <div className="practice-page-heading"><div><h1>{exercise?.title ?? "Luyện tập từng bước"}</h1><p>Viết từng bước biến đổi. Hiểu rõ cách bạn đi đến đáp án.</p></div><div className="practice-heading-meta">{attempt.completed && <Tag tone="success">Đã hoàn thành</Tag>}<Tag tone="primary">{exercise?.kind ?? PROBLEM_KIND_LABELS[attempt.problemKind]}</Tag>{exercise?.topic && exercise.topic !== (exercise?.kind ?? PROBLEM_KIND_LABELS[attempt.problemKind]) && <Tag tone="neutral">{exercise.topic}</Tag>}{attempt.assumePos && <Tag tone="primary">Ẩn dương</Tag>}{isFinalAnswerKind(attempt.problemKind) && <Tag tone="neutral">Chấm đáp án cuối</Tag>}<Tag>Bài làm #{attempt.id}</Tag></div></div>
    {(loadIssue || conflictNeedsReload) && <div className={`practice-sync-error ${conflictNeedsReload ? "practice-conflict" : ""}`} role="alert"><div><p>{conflictNeedsReload ? "Bài làm đã thay đổi trên máy chủ. Bản nháp của bạn vẫn được giữ; hãy tải bản mới nhất và kiểm tra trước khi gửi lại." : loadIssue?.message}</p><Button size="sm" variant="outline" disabled={loading} onClick={() => void reloadCurrentAttempt()}><RefreshCw size={13} />{loading ? "Đang tải…" : "Tải bản mới nhất"}</Button></div></div>}
    <div className="practice-columns">
      <div className="practice-main-column">
        <button className={`practice-original ${selectedId === null ? "is-selected" : ""}`} onClick={() => setSelectedId(null)} aria-pressed={selectedId === null} aria-label={`Chọn đề bài gốc: ${attempt.originalEquation}`}>
          <div className="practice-original-top"><span className="practice-eyebrow">BÀI TOÁN CỦA BẠN</span><BookOpen size={18} color="#8b7abc" /></div>
          {(attempt.statement || (exercise?.description && exercise.description !== PROBLEM_KIND_HINTS[attempt.problemKind])) && (
            <p>{attempt.statement ?? exercise?.description}</p>
          )}
          <span className="practice-equation"><MaximaMath value={attempt.originalEquation} /></span>
          <p>{PROBLEM_KIND_HINTS[attempt.problemKind]}{attempt.assumePos ? " (Giả định các ẩn đều dương.)" : ""}</p>
        </button>
        <section className="practice-card" aria-labelledby="practice-work-heading">
          <div className="practice-card-heading"><div><h2 id="practice-work-heading">Lời giải của bạn</h2><p>Mỗi phép biến đổi là một bước tiến.</p></div><span className="practice-save-state">{pending ? <><LoaderCircle size={13} className="practice-status-spin" />Đang gửi và kiểm tra…</> : loading ? <><RefreshCw size={13} />Đang đồng bộ…</> : loadIssue || conflictNeedsReload ? <><TriangleAlert size={13} />Cần đồng bộ lại</> : submitIssue ? <><TriangleAlert size={13} />Chưa xác nhận bước vừa gửi</> : <><ShieldCheck size={14} />Đã lưu trên máy chủ</>}</span></div>
          {steps.length ? <div className="practice-step-list">{steps.map(step => {
            const status: StepStatus = pendingPosition !== null && step.position >= pendingPosition ? step.position === pendingPosition ? "pending" : "outdated" : step.status;
            const isEditing = editingPosition === step.position;
            return <article key={step.position} className={`practice-step ${selectedId === step.id ? "is-selected" : ""} ${isEditing ? "is-editing" : ""}`} data-status={status} data-step-id={step.id} data-check-id={step.checkId ?? undefined}>
              <div className="practice-step-top"><button className="practice-step-select" onClick={() => setSelectedId(step.id)} aria-pressed={selectedId === step.id} aria-label={`Chọn bước ${step.position}: ${step.equation}`}><span className="practice-step-number">{step.position}</span><span className="practice-equation"><MaximaMath value={step.equation} /></span></button><span className="practice-step-status" data-status={status}><FeedbackIcon status={status} size={11} />{attempt.completed && step.position === steps.length && status === "valid" ? "Đáp án cuối" : statusLabels[status]}</span><div className="practice-step-actions"><button className="practice-icon-button" aria-label={`Sửa bước ${step.position}`} title="Sửa bước" disabled={inputBlocked} onClick={() => {
                setSelectedId(step.id);
                setEditingPosition(step.position);
                setEditingDraft(step.equation);
                setSubmitIssue(null);
              }}><Pencil size={14} /></button><button className="practice-icon-button" aria-label={`Lịch sử bước ${step.position}`} title="Lịch sử phiên bản" onClick={() => setHistoryPosition(step.position)}><History size={15} /></button>{step.position === steps.length && <button className="practice-icon-button" aria-label={`Xóa bước ${step.position}`} title="Xóa bước cuối" disabled={inputBlocked} onClick={() => void removeLast()}><Trash2 size={14} /></button>}</div></div>
              <p className="practice-step-feedback"><FeedbackIcon status={status} />{status === "pending" ? "Đang gửi phiên bản mới và chờ máy chủ xác nhận…" : status === "outdated" && pending ? "Phản hồi trước không còn là kết quả hiện tại. Máy chủ sẽ kiểm tra lại bước này." : step.feedback || "Máy chủ chưa cung cấp phản hồi cho phiên bản này."}</p>
              <p className="practice-step-interpreted">Phương trình đã gửi: <MaximaMath value={step.equation} /> · Phiên bản {step.revision}</p>
              {step.status === "check_failed" && !isEditing && !pending && <div className="practice-step-edit"><Button variant="outline" size="sm" disabled={inputBlocked} onClick={() => void retryStepCheck(step.id)}><RefreshCw size={13} />Thử kiểm tra lại</Button></div>}
              {isEditing && <div className="practice-step-edit">
                <p className="practice-draft-note">Bản nháp đang sửa · Phản hồi ở trên dành cho phiên bản đã gửi.</p>
                <label className="sr-only" htmlFor={`practice-edit-${step.position}`}>Sửa phương trình bước {step.position}</label>
                <MathStepInput id={`practice-edit-${step.position}`} value={editingDraft} onChange={val => setEditingDraft(boundedText(val, 1024))} onEnter={value => void commitStep(value, step.position)} readOnly={pending || loading} ariaLabel={`Sửa phương trình bước ${step.position}`} fallback={<textarea ref={editInput} id={`practice-edit-${step.position}`} className="practice-textarea" rows={2} value={editingDraft} disabled={pending || loading} onChange={event => setEditingDraft(boundedText(event.target.value, 1024))} onKeyDown={event => handleStepKey(event, editingDraft, step.position)} />} />
                <div className="practice-input-help"><span>Enter để gửi bản sửa và kiểm tra lại các bước sau</span><span>{textLength(editingDraft)}/1024</span></div>
                <div className="practice-edit-actions">
                  <Button variant="text" disabled={pending} onClick={() => { setEditingPosition(null); setEditingDraft(""); }}>Hủy sửa</Button>
                  <Button disabled={inputBlocked || !editingDraft.trim()} onClick={() => void commitStep(editingDraft, step.position)}>{pending ? "Đang gửi…" : "Gửi bản sửa"}<CornerDownLeft size={13} /></Button>
                </div>
              </div>}
            </article>;
          })}</div> : <p className="practice-empty-steps">Bắt đầu bằng một phép biến đổi bạn đã biết. Không cần vội.</p>}
          {attempt.completed && !pending && !conflictNeedsReload && <section className="practice-complete" aria-labelledby="practice-complete-title"><Trophy size={28} /><div><h2 id="practice-complete-title">Bạn đã hoàn thành bài này!</h2><p>Máy chủ đã xác nhận chuỗi bước hợp lệ tương đương với dạng đáp án cuối.{tutorHistory ? tutorHistory.completed_without_tutoring ? " Bài làm hoàn thành chưa nhận trợ giúp gia sư." : tutorHistory.has_published_tutoring ? " Bài làm có nhận trợ giúp gia sư." : "" : ""}</p><div className="practice-complete-actions"><Link href="/exercises" className="ui-button" data-size="md">Chọn bài luyện tập tiếp theo<ArrowRight size={14} /></Link>{!showExtraComposer && <Button type="button" variant="outline" size="md" onClick={() => setShowExtraComposer(true)}>+ Thử thêm cách biến đổi khác</Button>}</div></div></section>}
          <div className="practice-composer" hidden={attempt.completed && !showExtraComposer}>
            <label htmlFor="practice-next-step"><span>{steps.length + 1}</span>{attempt.completed ? "Thử tiếp một phép biến đổi khác nếu bạn muốn" : "Bước tiếp theo của bạn"}</label>
            <MathStepInput id="practice-next-step" value={draft} onChange={val => setDraft(boundedText(val, 1024))} onEnter={value => void commitStep(value)} readOnly={pending || loading || editingPosition !== null} ariaLabel="Bước tiếp theo của bạn" fallback={<textarea ref={draftInput} id="practice-next-step" className="practice-textarea" rows={2} placeholder="Nhập phép biến đổi toán học, ví dụ: x^2 = 2 hoặc x = sqrt(2) hoặc x = -sqrt(2)" value={draft} disabled={pending || loading || editingPosition !== null} onChange={event => setDraft(boundedText(event.target.value, 1024))} onKeyDown={event => handleStepKey(event, draft)} />} />
            <div className="practice-input-help"><span>Enter để gửi · Shift + Enter để xuống dòng{draft ? " · Bản nháp chưa gửi" : ""}</span><span>{textLength(draft)}/1024</span></div>
            <div className="practice-composer-bottom">
              <span className="text-xs text-neutral-70">Nhập công thức toán trực tiếp (hoặc gõ <code>sqrt(...)</code>, <code>abs(...)</code>, <code>and</code>, <code>or</code>)</span>
              <div className="practice-edit-actions">
                {attempt.completed && <Button type="button" variant="text" onClick={() => setShowExtraComposer(false)}>Thu gọn</Button>}
                <Button size="md" disabled={inputBlocked || !draft.trim() || editingPosition !== null} onClick={() => void commitStep(draft)}>{pending ? <LoaderCircle size={14} className="practice-status-spin" /> : <CornerDownLeft size={14} />}Gửi bước</Button>
              </div>
            </div>
            {submitIssue && <div className="practice-error" role="alert"><TriangleAlert size={15} /><div><p>{submitIssue.message}</p><p>Nội dung chưa được xác nhận vẫn được giữ trong bản nháp.{submitIssue.status === 409 ? " Tải lại bài làm trước khi gửi lại." : " Bạn có thể gửi lại bằng Enter hoặc nút gửi."}</p></div></div>}
            <details className="practice-input-instructions"><summary>Cách nhập phương trình được hỗ trợ</summary><p>Hỗ trợ biến <code>x</code>, <code>y</code>, lũy thừa nguyên <code>0–10</code>, <code>sqrt(...)</code>, <code>abs(...)</code>, quan hệ <code>= &lt; &gt; &lt;= &gt;=</code> và <code>and</code> / <code>or</code>.</p></details>
          </div><div className="practice-checker-note">Bản nháp chưa gửi không thay đổi kết quả đã lưu. Kết quả và hoàn thành được xác nhận từ máy chủ theo đúng phiên bản bước giải.</div>
        </section>
        <div className="practice-note"><Info size={15} /><p>Chọn một bước để trao đổi cùng trợ giảng. “Chưa hỗ trợ” không có nghĩa là phép toán sai. Bạn vẫn có thể tiếp tục luyện tập khi trợ giảng tạm thời không hoạt động.</p></div>
      </div>
      <aside className="practice-card practice-tutor" aria-labelledby="practice-tutor-title">
        <div className="practice-card-heading"><div className="practice-tutor-heading"><span className="practice-tutor-mark"><Sparkles size={20} /></span><div><h2 id="practice-tutor-title">Trợ giảng của bạn</h2><p>Cùng hiểu rõ từng phép biến đổi.</p></div></div><MessageCircle size={17} color="#bcb0f5" /></div>
        <div className="practice-tutor-context"><strong>ĐANG TRAO ĐỔI VỀ · {selectedLabel.toLocaleUpperCase("vi-VN")}</strong><span className="practice-equation"><MaximaMath value={selectedEquation} /></span>{editingPosition === selectedStep?.position && <p>Đang dùng phiên bản đã gửi, không dùng bản nháp.</p>}</div>
        <div className="practice-help-level practice-tutor-controls"><div><label htmlFor="practice-help-level">Mức trợ giúp<span>Bạn chủ động lựa chọn</span></label><select id="practice-help-level" className="practice-select" value={level} onChange={event => changeLevel(event.target.value as HelpLevel)} disabled={asking}>{helpLevels.map(item => <option value={item.value} key={item.value}>{item.title}</option>)}</select><p className="practice-help-description">{helpLevels.find(item => item.value === level)?.description}</p></div><div><label htmlFor="practice-presentation">Cách giải thích</label><select id="practice-presentation" className="practice-select" value={presentation} disabled={asking} onChange={event => setPresentation(event.target.value as Presentation)}>{presentations.map(item => <option value={item.value} key={item.value} disabled={item.value === "example" && level !== "concept" && level !== "hint"}>{item.title}</option>)}</select>{level !== "concept" && level !== "hint" && <p className="practice-help-description">Ví dụ tương tự chỉ dùng với mức khái niệm hoặc gợi ý.</p>}</div></div>
        {showSuggestion && <div className="practice-tutor-context">
          <p>{suggestion.label}</p>
          <Button type="button" variant="outline" size="sm" disabled={asking} onClick={() => {
            changeLevel(suggestion.help_level);
            setSupportDismissed(true);
            questionInput.current?.focus();
          }}>Chọn mức này</Button>
          <Button type="button" variant="text" size="sm" onClick={() => setSupportDismissed(true)}>Bỏ qua đề xuất</Button>
        </div>}
        {tutorIssue && <div className="practice-tutor-error" role="alert"><p>{tutorIssue.message}</p><p>Bạn vẫn có thể tiếp tục nhập và kiểm tra bước giải.</p><Button variant="text" tone="danger" size="sm" disabled={tutorLoading || loading} onClick={() => { if (tutorIssue.status === 409) void reloadCurrentAttempt(); else void reloadTutorHistory(); }}><RefreshCw size={12} />{tutorIssue.status === 409 ? "Đồng bộ lại bài làm" : "Tải lại hội thoại"}</Button></div>}
        <div ref={chatLog} className="practice-chat" role="log" aria-label="Trao đổi với trợ giảng" aria-live="polite" aria-busy={tutorLoading}>
          {tutorLoading && !exchanges.length ? <p className="practice-chat-status" role="status"><LoaderCircle size={14} className="practice-status-spin" />Đang tải hội thoại đã lưu…</p> : !exchanges.length ? <div className="practice-chat-message"><div className="practice-chat-author"><Sparkles size={12} />MathCDT</div><div className="practice-chat-bubble"><p>Chọn một bước và mức trợ giúp, rồi đặt câu hỏi của bạn. Hội thoại được lưu cùng bài làm để bạn có thể tiếp tục sau.</p></div></div> : exchanges.map(exchange => <div className="practice-exchange" key={exchange.exchange_id}>
            <div className="practice-chat-message is-student"><div className="practice-chat-author">Bạn · {levelTitle(exchange.help_level)}</div><div className="practice-chat-bubble"><p>{displayMathVariables(exchange.question)}</p>{exchange.reasoning && <p className="practice-chat-reasoning">Suy nghĩ của bạn: {displayMathVariables(exchange.reasoning)}</p>}</div><span className="practice-chat-context">{exchangeContext(exchange)}</span>{isHistorical(exchange) && <span className="practice-chat-historical"><Clock3 size={10} />Trao đổi thuộc phiên bản bài làm trước</span>}</div>
            {exchange.status === "published" && exchange.published_response ? <div className="practice-chat-message"><div className="practice-chat-author"><Sparkles size={12} />Trợ giảng MathCDT{exchange.published_response.kind === "clarification" && <span>· Cần làm rõ</span>}</div><div className="practice-chat-bubble"><p>{displayMathVariables(exchange.published_response.message)}</p>{exchange.published_response.worked_sequences.map((sequence, index) => <div className="practice-chat-sequence" key={index}><span className="practice-chat-sequence-label">{sequence.target === "example" ? "Ví dụ tương tự" : "Phép biến đổi được hướng dẫn"}</span><div className="practice-equation"><MaximaMath value={sequence.root} /></div>{sequence.equations.map((equation, equationIndex) => <div className="practice-equation" key={equationIndex}>→ <MaximaMath value={equation} /></div>)}</div>)}</div><button className="practice-chat-reply" disabled={asking} onClick={() => { setParentExchangeId(exchange.exchange_id); questionInput.current?.focus(); }}><Reply size={11} className="inline" />Hỏi tiếp về phản hồi này</button></div> : <div><p className="practice-chat-status" role={exchange.status === "pending" ? "status" : undefined}>{exchange.status === "pending" ? <LoaderCircle size={13} className="practice-status-spin" /> : <Info size={13} />}{exchangeLabels[exchange.status]}</p>{exchange.status !== "pending" && <button type="button" className="practice-chat-reply" disabled={asking} onClick={() => prepareTutorRetry(exchange)}><RefreshCw size={11} className="inline" />Chuẩn bị gửi lại câu hỏi</button>}</div>}
          </div>)}
          {asking && <p className="practice-chat-status" role="status"><LoaderCircle size={14} className="practice-status-spin" />Đang gửi câu hỏi và chờ phản hồi…</p>}
        </div>
        {pendingExchangeIds && pollPaused && <div className="practice-tutor-error"><p>Yêu cầu vẫn đang được xử lý hoặc kết nối đã gián đoạn. Kiểm tra trạng thái để tiếp tục nhận phản hồi.</p><Button variant="outline" size="sm" disabled={tutorLoading} onClick={() => void reloadTutorHistory()}><RefreshCw size={12} />Kiểm tra trạng thái</Button></div>}
        <form className="practice-chat-composer" onSubmit={event => { event.preventDefault(); void sendQuestion(); }}>
          {parentExchange && <div className="practice-followup"><Reply size={13} /><span>Hỏi tiếp yêu cầu #{parentExchange.exchange_id}{isHistorical(parentExchange) ? " · Hội thoại trước khi sửa bài" : ""}</span><button type="button" aria-label="Bắt đầu trao đổi mới" disabled={asking} onClick={() => setParentExchangeId(null)}><X size={13} /></button></div>}
          {(publishedExchanges.length > 0 || parentExchangeId !== null) && <div className="practice-followup-picker"><label className="sr-only" htmlFor="practice-parent-exchange">Tiếp nối phản hồi</label><select id="practice-parent-exchange" className="practice-select" disabled={asking} value={parentExchangeId ?? ""} onChange={event => setParentExchangeId(event.target.value || null)}><option value="">Trao đổi mới</option>{publishedExchanges.map(exchange => <option key={exchange.exchange_id} value={exchange.exchange_id}>Hỏi tiếp #{exchange.exchange_id}{isHistorical(exchange) ? " · Lịch sử" : ""}</option>)}</select></div>}
          <label className="sr-only" htmlFor="practice-tutor-question">Câu hỏi cho trợ giảng</label><textarea ref={questionInput} id="practice-tutor-question" className="practice-textarea" rows={2} placeholder="Bạn đang băn khoăn ở đâu?" value={question} disabled={asking} onChange={event => setQuestion(boundedText(event.target.value, 2000))} onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void sendQuestion(); } }} />
          <details className="practice-tutor-extra"><summary>Thêm suy nghĩ của bạn (không bắt buộc)</summary><label className="sr-only" htmlFor="practice-reasoning">Suy nghĩ hoặc cách làm của bạn</label><textarea id="practice-reasoning" className="practice-textarea" rows={2} placeholder="Mình đã thử cách này vì…" value={reasoning} disabled={asking} onChange={event => setReasoning(boundedText(event.target.value, 2000))} /><p className="practice-privacy-note">{textLength(reasoning)}/2000 ký tự</p></details>
          <div className="practice-chat-composer-bottom"><span>{textLength(question)}/2000 · Enter để gửi</span><Button type="submit" size="sm" disabled={asking || inputBlocked || !question.trim()} aria-label="Gửi câu hỏi cho trợ giảng"><Send size={13} />{asking ? "Đang gửi…" : "Gửi"}</Button></div><p className="practice-tutor-disclaimer">Mức trợ giúp chỉ áp dụng cho yêu cầu hiện tại. Bạn có thể chọn lại cho mỗi câu hỏi.</p>
        </form>
      </aside>
    </div>
    <p className="sr-only" role="status">{announcement}</p>
    <Modal open={historyPosition !== null} onClose={() => setHistoryPosition(null)} title={`Lịch sử bước ${historyPosition ?? ""}`}>
      <p className="practice-privacy-note">Mỗi kết quả gắn với đúng phiên bản và bước liền trước đã được kiểm tra.</p><div className="practice-history-list">{historyStep?.revisions.map(revision => <article className="practice-history-revision" key={revision.id}><div className="practice-history-revision-top"><span>Phiên bản {revision.revision}{revision.id === historyStep.id ? " · Hiện tại" : " · Lịch sử"}</span><span className="practice-step-status" data-status={revision.status}><FeedbackIcon status={revision.status} size={11} />{statusLabels[revision.status]}</span></div><div className="practice-equation"><MaximaMath value={revision.equation} /></div><p className="practice-history-predecessor">Biểu thức gốc: {displayMathVariables(revision.equation)}</p><div className="practice-history-checks">{revision.checks.length ? revision.checks.map(check => {
        const predecessor = check.predecessor_step_id === null ? attempt.originalEquation : attempt.allRevisions.find(item => item.id === check.predecessor_step_id)?.equation_text;
        const isCurrent = check.id === historyStep.checkId && revision.id === historyStep.id;
        return <div className="practice-history-check" key={check.id}><div className="practice-history-check-top"><span>Kết quả kiểm tra{isCurrent ? " · Đang áp dụng" : " · Lịch sử"}</span><span>{statusLabels[check.outcome as StepStatus] ?? "Chưa xác định"}</span></div><p className="practice-history-predecessor">So với: {predecessor ? <MaximaMath value={predecessor} /> : "Bước đã lưu trong lịch sử"}</p><p>{check.feedback || "Máy chủ không cung cấp nội dung phản hồi."}</p></div>;
      }) : <p>Kết quả chưa có hoặc không còn khớp với bước liền trước.</p>}</div></article>)}</div>
    </Modal>
  </div>;
}
