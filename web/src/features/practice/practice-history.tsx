"use client";

import { useState } from "react";
import { ArrowRight, BookOpen, CircleCheck, Clock3, History, Trash2 } from "lucide-react";
import { ApiError } from "@/shared/api/client";
import { useLearning } from "@/shared/learning";
import { Button, LinkButton, Tag } from "@/shared/ui/primitives";
import { Modal } from "@/shared/ui/dialog";
import { PageState } from "@/shared/ui/page-state";
import { MaximaMath } from "@/shared/math/math-step-input";

export function PracticeHistory() {
  const { exercises, attemptSummaries, ready, error, reload, hideAttempt } = useLearning();
  const [filter, setFilter] = useState("all");
  const [confirming, setConfirming] = useState<string | null>(null);
  const [hiding, setHiding] = useState(false);
  const [hideError, setHideError] = useState<string | null>(null);
  async function confirmHide() {
    if (!confirming || hiding) return;
    setHiding(true); setHideError(null);
    try { await hideAttempt(confirming); setConfirming(null); }
    catch (failure) {
      setHideError(failure instanceof ApiError && failure.status === 409 ? "Trợ giảng đang xử lý một câu hỏi của bài làm này. Hãy thử lại sau khi có phản hồi." : failure instanceof Error ? failure.message : "Chưa thể xóa bài làm. Vui lòng thử lại.");
    } finally { setHiding(false); }
  }
  if (!ready) return <PageState loading title="Đang mở lịch sử…" />;
  if (error) return <PageState title="Chưa thể tải lịch sử" message={error} onRetry={() => void reload()} />;
  const shown = attemptSummaries.filter(item => filter === "all" || (filter === "completed" ? item.completed : !item.completed));
  return <div className="space-y-7">
    <div><h1 className="page-heading">Lịch sử luyện tập</h1><p className="page-description">Mỗi lần luyện được lưu riêng. Mở lại bài làm và các trao đổi với trợ giảng.</p></div>
    <section className="panel overflow-hidden rounded-2xl shadow-sm" aria-labelledby="history-title">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-30 px-6 py-5"><h2 id="history-title" className="flex items-center gap-2 text-base font-medium text-neutral-90"><History size={18} className="text-primary" aria-hidden="true" />Bài làm của bạn</h2><label className="flex items-center gap-3 text-xs text-neutral-70">Trạng thái<select className="rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 text-neutral-90" aria-label="Lọc lịch sử" value={filter} onChange={event => setFilter(event.target.value)}><option value="all">Tất cả ({attemptSummaries.length})</option><option value="in_progress">Đang làm</option><option value="completed">Hoàn thành</option></select></label></div>
      {attemptSummaries.length === 0 ? <div className="flex flex-col items-center gap-4 px-6 py-16 text-center"><BookOpen size={36} className="text-primary-border" aria-hidden="true" /><h3 className="text-lg text-neutral-90">Bạn chưa bắt đầu bài tập nào</h3><p className="max-w-md text-sm text-neutral-70">Chọn một phương trình để bắt đầu luyện tập. Các bước đã gửi sẽ được lưu vào tài khoản.</p><LinkButton href="/exercises">Chọn bài tập<ArrowRight size={15} aria-hidden="true" /></LinkButton></div> : shown.length === 0 ? <p role="status" className="p-8 text-center text-sm text-neutral-70">Chưa có bài làm ở trạng thái này.</p> : <div className="divide-y divide-neutral-30">{shown.map(attempt => {
        const exercise = exercises.find(item => item.id === attempt.exerciseId);
        return <article key={attempt.id} className="flex flex-wrap items-center justify-between gap-5 px-5 py-4 hover:bg-primary-bg/40"><div className="flex min-w-0 items-start gap-4"><span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary-bg text-primary">{attempt.completed ? <CircleCheck size={20} aria-hidden="true" /> : <Clock3 size={20} aria-hidden="true" />}</span><div className="min-w-0"><div className="mb-2 flex flex-wrap items-center gap-3"><span className="text-xs text-neutral-60">Bài làm #{attempt.id}</span><Tag tone={attempt.completed ? "success" : "primary"}>{attempt.completed ? "Hoàn thành" : "Đang làm"}</Tag></div><h3 className="text-sm font-medium text-neutral-90">{exercise?.title || "Bài tập đã lưu"}</h3><p className="math-equation mt-2 break-words text-xl text-neutral-90"><MaximaMath value={attempt.originalEquation} /></p><p className="mt-2 text-xs text-neutral-70">{exercise?.kind || "Đề bài được giữ nguyên từ lúc bắt đầu."}</p></div></div><div className="flex items-center gap-2"><LinkButton href={`/practice/${attempt.id}`} variant="outline" aria-label={`${attempt.completed ? "Xem" : "Tiếp tục"} bài làm #${attempt.id}`}>{attempt.completed ? "Xem bài làm" : "Tiếp tục"}<ArrowRight size={15} aria-hidden="true" /></LinkButton><Button variant="text" tone="danger" size="sm" aria-label={`Xóa bài làm #${attempt.id}`} onClick={() => { setHideError(null); setConfirming(attempt.id); }}><Trash2 size={15} aria-hidden="true" />Xóa</Button></div></article>;
      })}</div>}
    </section>
    <p className="text-xs leading-relaxed text-neutral-60">Các bài làm được hiển thị theo thứ tự máy chủ trả về, với bài mới nhất ở trên. Giảng viên được phân quyền có thể xem các bài làm đang hiển thị của bạn để hỗ trợ học tập; bài làm đã xóa và hội thoại với trợ giảng AI luôn được giữ riêng tư.</p>
    <Modal open={confirming !== null} onClose={() => { if (!hiding) setConfirming(null); }} title={`Xóa bài làm #${confirming ?? ""}?`} actions={<><Button variant="outline" size="md" disabled={hiding} onClick={() => setConfirming(null)}>Hủy</Button><Button tone="danger" size="md" disabled={hiding} onClick={() => void confirmHide()}>{hiding ? "Đang xóa…" : "Xóa bài làm"}</Button></>}>
      <p className="text-sm text-neutral-70">Bài làm và các trao đổi với trợ giảng sẽ không còn hiển thị trong lịch sử và danh sách bài tập. Bạn không thể hoàn tác thao tác này.</p>
      {hideError && <p role="alert" className="mt-3 text-sm text-danger">{hideError}</p>}
    </Modal>
  </div>;
}
