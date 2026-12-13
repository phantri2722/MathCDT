"use client";

import { AlertCircle, LoaderCircle } from "lucide-react";
import { Button } from "./primitives";

export function PageState({ title, message, loading = false, onRetry }: { title: string; message?: string; loading?: boolean; onRetry?: () => void }) {
  return <section className="panel flex min-h-64 flex-col items-center justify-center gap-4 px-6 py-12 text-center" role={loading ? "status" : "alert"}>
    {loading ? <LoaderCircle size={28} className="animate-spin text-primary motion-reduce:animate-none" aria-hidden="true" /> : <AlertCircle size={28} className="text-primary" aria-hidden="true" />}
    <h2 className="text-lg font-medium text-neutral-90">{title}</h2>
    {message && <p className="max-w-lg text-sm leading-relaxed text-neutral-70">{message}</p>}
    {onRetry && <Button size="md" variant="outline" onClick={onRetry}>Thử lại</Button>}
  </section>;
}
