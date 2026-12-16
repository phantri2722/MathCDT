"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, Eye, Keyboard, LoaderCircle, Sigma, Sparkles } from "lucide-react";
import { translateApiMessage } from "@/shared/api/client";
import {
  PROBLEM_KIND_LABELS,
  type AIClassifyExerciseResponse,
  type AIGenerateExerciseResponse,
  type ExerciseVisibility,
  type ProblemKind,
  type SkillSummary,
  type StackPreview,
} from "@/shared/learning";
import { MathStepInput, MaximaMath } from "@/shared/math/math-step-input";
import { Button } from "@/shared/ui/primitives";
import { SkillPicker } from "./skill-picker";

export const PROBLEM_KIND_PLACEHOLDERS: Record<ProblemKind, string> = {
  equation: "vd: 2*(x+3)=10, c^2=3^2+4^2, 2^x=8",
  evaluate: "vd: S = pi*5^2, 1/2 + 1/3, sqrt(8), C(10,3)",
  expand: "vd: (x + 1)^2",
  factor: "vd: x^2 - 4",
  prime_factor: "vd: 360",
  derivative: "vd: x^2*sin(x)",
  integral: "vd: x^2",
  vector: "vd: [1, 2] + [3, 4]",
  set: "vd: union({1, 2}, {2, 3})",
};

export interface AuthorFormValue {
  equationText: string;
  problemKind: ProblemKind;
  assumePos: boolean;
  statement: string;
  visibility: ExerciseVisibility;
  difficultyRank: string;
  primarySkillKey: string;
}

export function emptyAuthorForm(visibility: ExerciseVisibility = "public"): AuthorFormValue {
  return {
    equationText: "",
    problemKind: "equation",
    assumePos: false,
    statement: "",
    visibility,
    difficultyRank: "",
    primarySkillKey: "",
  };
}

function previewStatusLabel(preview: StackPreview): { label: string; warn: boolean } {
  if (preview.status === "ok") return { label: "Hợp lệ — sẵn sàng sử dụng", warn: false };
  if (preview.reason === "already_solved") {
    return { label: "Không hợp lệ: bài toán đang ở dạng đáp án/nghiệm cuối cùng.", warn: true };
  }
  if (preview.reason === "identity") {
    return { label: "Cảnh báo: phương trình nghiệm đúng với mọi giá trị (đồng nhất thức).", warn: true };
  }
  if (preview.status === "no_real_solution" || preview.reason === "no_real_solution") {
    return { label: "Cảnh báo: phương trình vô nghiệm trên tập số thực.", warn: true };
  }
  if (preview.status === "check_failed") {
    return { label: "Chưa kết nối được máy chủ STACK để kiểm tra.", warn: true };
  }
  return { label: preview.message || "Chưa thể giải tự động biểu thức này.", warn: true };
}

const AI_PROMPT_SUGGESTIONS = [
  "Phương trình bậc nhất có phân số, độ khó trung bình",
  "Tính đạo hàm của tích đa thức và sin(x)",
  "Bài toán thực tế dùng định lý Pythagore",
];

export function ExerciseAuthorForm({
  value,
  onChange,
  skills,
  skillsError,
  onRetrySkills,
  onPreview,
  onAiGenerate,
  onAiClassify,
  editing = false,
  idPrefix = "author",
}: {
  value: AuthorFormValue;
  onChange: (next: AuthorFormValue) => void;
  skills: SkillSummary[];
  skillsError?: string | null;
  onRetrySkills?: () => void;
  onPreview: (input: { equationText: string; problemKind: ProblemKind; assumePos: boolean }) => Promise<StackPreview>;
  onAiGenerate?: (prompt: string) => Promise<AIGenerateExerciseResponse>;
  onAiClassify?: (input: { equationText: string; statement?: string | null }) => Promise<AIClassifyExerciseResponse>;
  editing?: boolean;
  idPrefix?: string;
}) {
  const [inputMode, setInputMode] = useState<"maxima" | "mathlive">("maxima");
  const [preview, setPreview] = useState<StackPreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [classificationOpen, setClassificationOpen] = useState(editing);
  const [aiPrompt, setAiPrompt] = useState("");
  const [aiGenerating, setAiGenerating] = useState(false);
  const [aiClassifying, setAiClassifying] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [aiNotice, setAiNotice] = useState<string | null>(null);

  const aiBusy = aiGenerating || aiClassifying;

  function patch(partial: Partial<AuthorFormValue>, clearPreview = false) {
    if (clearPreview) {
      setPreview(null);
      setPreviewError(null);
    }
    setAiError(null);
    setAiNotice(null);
    onChange({ ...value, ...partial });
  }

  async function runAiGenerate() {
    if (!onAiGenerate || !aiPrompt.trim() || aiBusy || previewing) return;
    setAiGenerating(true);
    setAiError(null);
    setAiNotice(null);
    setPreviewError(null);
    try {
      const result = await onAiGenerate(aiPrompt.trim());
      onChange({
        ...value,
        equationText: result.equation_text,
        problemKind: result.problem_kind,
        assumePos: result.problem_kind === "equation" ? result.assume_pos : false,
        statement: result.statement ?? "",
        primarySkillKey: result.primary_skill_key ?? "",
        difficultyRank: result.difficulty_rank ? String(result.difficulty_rank) : "",
      });
      setPreview(result.preview);
      setClassificationOpen(true);
      setAiNotice("AI đã tạo bản nháp và phân loại bên dưới. Bạn có thể chỉnh sửa lại trước khi lưu hoặc giao bài.");
    } catch (failure) {
      setAiError(failure instanceof Error ? failure.message : "Chưa thể tạo bài tập bằng AI.");
    } finally {
      setAiGenerating(false);
    }
  }

  async function runAiClassify() {
    if (!onAiClassify || !value.equationText.trim() || aiBusy || previewing) return;
    setAiClassifying(true);
    setAiError(null);
    setAiNotice(null);
    setPreviewError(null);
    try {
      const result = await onAiClassify({
        equationText: value.equationText,
        statement: value.statement.trim() || null,
      });
      onChange({
        ...value,
        problemKind: result.problem_kind,
        assumePos: result.problem_kind === "equation" ? result.assume_pos : false,
        primarySkillKey: result.primary_skill_key ?? "",
        difficultyRank: result.difficulty_rank ? String(result.difficulty_rank) : "",
      });
      setPreview(result.preview);
      setClassificationOpen(true);
      setAiNotice(
        result.preview.status === "invalid"
          ? "AI đã phân loại dạng toán, kỹ năng và độ khó. Hãy kiểm tra cảnh báo cú pháp bên dưới."
          : "AI đã tự phân loại dạng toán, kỹ năng và độ khó cho bài tập này.",
      );
    } catch (failure) {
      setAiError(failure instanceof Error ? failure.message : "Chưa thể phân loại tự động.");
    } finally {
      setAiClassifying(false);
    }
  }

  async function runPreview() {
    if (!value.equationText.trim() || previewing) return;
    setPreviewing(true);
    setPreviewError(null);
    setPreview(null);
    try {
      const result = await onPreview({
        equationText: value.equationText,
        problemKind: value.problemKind,
        assumePos: value.problemKind === "equation" ? value.assumePos : false,
      });
      setPreview(result);
    } catch (failure) {
      setPreviewError(failure instanceof Error ? failure.message : "Chưa thể kiểm tra đề bài.");
    } finally {
      setPreviewing(false);
    }
  }

  const previewInfo = preview ? previewStatusLabel(preview) : null;
  const previewMessage = preview?.message ? translateApiMessage(preview.message) : null;
  const isDuplicatePreviewMsg = previewMessage && previewInfo && previewMessage === previewInfo.label;

  const selectedSkillName = value.primarySkillKey
    ? skills.find((s) => s.skill_key === value.primarySkillKey)?.name_vi ?? value.primarySkillKey
    : null;
  const optionalSummaryParts = [
    selectedSkillName,
    value.difficultyRank ? `Độ khó ${value.difficultyRank}/5` : null,
  ].filter(Boolean);

  return (
    <div className="flex flex-col gap-4 text-sm">
      {!editing && onAiGenerate && (
        <div className="rounded-xl border border-primary/25 bg-primary-bg/50 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor={`${idPrefix}-ai-prompt`} className="inline-flex items-center gap-1.5 text-xs font-semibold text-neutral-100">
              <Sparkles size={14} className="text-primary" aria-hidden="true" />
              Tạo nhanh bằng AI
            </label>
            <span className="text-[11px] text-neutral-60">Tự sinh công thức, dạng toán, kỹ năng &amp; độ khó</span>
          </div>
          <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-start">
            <textarea
              id={`${idPrefix}-ai-prompt`}
              rows={2}
              disabled={aiBusy}
              className="w-full flex-1 rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 text-sm text-neutral-90 placeholder:text-neutral-60 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
              placeholder="Mô tả bài toán muốn tạo (vd: Tạo bài phương trình bậc hai nghiệm đẹp, độ khó trung bình)..."
              value={aiPrompt}
              onChange={(event) => {
                setAiPrompt(event.target.value);
                setAiError(null);
              }}
              onKeyDown={(event) => {
                if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                  event.preventDefault();
                  void runAiGenerate();
                }
              }}
            />
            <Button
              type="button"
              size="sm"
              className="shrink-0 sm:mt-0.5"
              disabled={aiBusy || previewing || !aiPrompt.trim()}
              onClick={() => void runAiGenerate()}
            >
              {aiGenerating ? (
                <LoaderCircle size={14} className="animate-spin motion-reduce:animate-none" aria-hidden="true" />
              ) : (
                <Sparkles size={14} aria-hidden="true" />
              )}
              {aiGenerating ? "Đang tạo…" : "Tạo bài bằng AI"}
            </Button>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {AI_PROMPT_SUGGESTIONS.map((suggestion) => (
              <button
                key={suggestion}
                type="button"
                disabled={aiBusy}
                onClick={() => {
                  setAiPrompt(suggestion);
                  setAiError(null);
                }}
                className="rounded-full border border-neutral-40 bg-surface-elevated px-2.5 py-0.5 text-[11px] text-neutral-80 transition-colors hover:border-primary hover:text-neutral-100 disabled:opacity-50"
              >
                {suggestion}
              </button>
            ))}
          </div>
        </div>
      )}

      {aiError && (
        <p role="alert" className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger">
          {aiError}
        </p>
      )}
      {aiNotice && (
        <p role="status" className="rounded-lg border border-primary/25 bg-primary-bg/40 px-3 py-2 text-xs text-neutral-90">
          {aiNotice}
        </p>
      )}

      <div className="flex flex-col gap-2">
        <label className="flex flex-col gap-1.5" htmlFor={`${idPrefix}-kind`}>
          <span className="text-xs font-medium text-neutral-70">Dạng toán</span>
          <div className="relative">
            <select
              id={`${idPrefix}-kind`}
              className="w-full appearance-none rounded-[10px] border border-neutral-50 bg-surface-input py-2 pr-9 pl-3 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
              value={value.problemKind}
              onChange={(event) => {
                const nextKind = event.target.value as ProblemKind;
                patch(
                  {
                    problemKind: nextKind,
                    assumePos: nextKind === "equation" ? value.assumePos : false,
                  },
                  true,
                );
              }}
            >
              {(Object.entries(PROBLEM_KIND_LABELS) as [ProblemKind, string][]).map(([key, label]) => (
                <option key={key} value={key}>{label}</option>
              ))}
            </select>
            <ChevronDown
              size={15}
              aria-hidden="true"
              className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-neutral-60"
            />
          </div>
        </label>

        {value.problemKind === "equation" && (
          <label className="flex items-center gap-2 text-xs text-neutral-60">
            <input
              type="checkbox"
              className="ui-checkbox"
              checked={value.assumePos}
              onChange={(event) => patch({ assumePos: event.target.checked }, true)}
            />
            <span>Giả định biến dương (&gt; 0)</span>
          </label>
        )}
      </div>

      <div className="flex flex-col gap-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-medium text-neutral-70">Biểu thức / phương trình</span>
          <div
            className="inline-flex rounded-lg border border-neutral-30 bg-neutral-20 p-0.5 text-xs"
            role="group"
            aria-label="Chế độ nhập công thức"
          >
            <button
              type="button"
              aria-pressed={inputMode === "maxima"}
              className={`inline-flex min-h-[28px] items-center gap-1 rounded-md px-2.5 py-1 transition-colors ${
                inputMode === "maxima"
                  ? "bg-surface-elevated font-medium text-neutral-100 shadow-xs"
                  : "text-neutral-70 hover:text-neutral-100"
              }`}
              onClick={() => setInputMode("maxima")}
            >
              <Keyboard size={13} aria-hidden="true" />
              Cú pháp
            </button>
            <button
              type="button"
              aria-pressed={inputMode === "mathlive"}
              className={`inline-flex min-h-[28px] items-center gap-1 rounded-md px-2.5 py-1 transition-colors ${
                inputMode === "mathlive"
                  ? "bg-surface-elevated font-medium text-neutral-100 shadow-xs"
                  : "text-neutral-70 hover:text-neutral-100"
              }`}
              onClick={() => setInputMode("mathlive")}
            >
              <Sigma size={13} aria-hidden="true" />
              Nhập công thức
            </button>
          </div>
        </div>

        {inputMode === "mathlive" ? (
          <MathStepInput
            id={`${idPrefix}-mathlive`}
            value={value.equationText}
            onChange={(nextEq) => patch({ equationText: nextEq }, true)}
            onEnter={() => void runPreview()}
            ariaLabel="Biểu thức hoặc phương trình"
            fallback={
              <input
                className="w-full rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 font-mono text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
                placeholder={PROBLEM_KIND_PLACEHOLDERS[value.problemKind]}
                value={value.equationText}
                onChange={(event) => patch({ equationText: event.target.value }, true)}
              />
            }
          />
        ) : (
          <input
            id={`${idPrefix}-equation`}
            className="rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 font-mono text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
            placeholder={PROBLEM_KIND_PLACEHOLDERS[value.problemKind]}
            value={value.equationText}
            onChange={(event) => patch({ equationText: event.target.value }, true)}
          />
        )}

        <div className="flex flex-wrap items-center justify-end gap-2 pt-0.5">
          {value.equationText.trim() && (
            <div className="flex-1 rounded-lg bg-neutral-20/60 px-3 py-1.5 text-neutral-90">
              <MaximaMath value={value.equationText} />
            </div>
          )}
          {onAiClassify && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={aiBusy || previewing || !value.equationText.trim()}
              onClick={() => void runAiClassify()}
            >
              {aiClassifying ? (
                <LoaderCircle size={14} className="animate-spin motion-reduce:animate-none" aria-hidden="true" />
              ) : (
                <Sparkles size={14} aria-hidden="true" />
              )}
              {aiClassifying ? "Đang phân loại…" : "AI tự phân loại"}
            </Button>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={aiBusy || previewing || !value.equationText.trim()}
            onClick={() => void runPreview()}
          >
            <Eye size={14} aria-hidden="true" />
            {previewing ? "Đang kiểm tra…" : "Kiểm tra đề"}
          </Button>
        </div>
      </div>

      {preview && previewInfo && (
        <div
          className={`rounded-lg border px-3 py-2.5 text-xs ${
            previewInfo.warn
              ? "border-warning-border bg-warning-bg text-warning"
              : "border-success-border bg-success-bg text-success"
          }`}
          role="status"
        >
          <div className="flex items-start gap-2">
            {previewInfo.warn ? (
              <AlertTriangle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
            ) : (
              <CheckCircle2 size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
            )}
            <div>
              <p className="font-medium">{previewInfo.label}</p>
              {previewMessage && !isDuplicatePreviewMsg && <p className="mt-0.5 opacity-85">{previewMessage}</p>}
              {preview.solution && (
                <p className="mt-1">
                  Đáp án: <MaximaMath value={preview.solution} />
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      {previewError && (
        <p role="alert" className="text-xs text-danger">{previewError}</p>
      )}

      <label className="flex flex-col gap-1.5" htmlFor={`${idPrefix}-statement`}>
        <span className="text-xs font-medium text-neutral-70">
          Đề bài bằng lời <span className="font-normal text-neutral-60">(tùy chọn)</span>
        </span>
        <textarea
          id={`${idPrefix}-statement`}
          className="rounded-[10px] border border-neutral-50 bg-surface-input px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
          rows={2}
          placeholder="vd: Cho hình tròn bán kính r = 5. Tính diện tích S."
          value={value.statement}
          onChange={(event) => patch({ statement: event.target.value })}
        />
      </label>

      <div className="border-t border-neutral-30 pt-3">
        <button
          type="button"
          aria-expanded={classificationOpen}
          onClick={() => setClassificationOpen((prev) => !prev)}
          className="flex min-h-[32px] w-full items-center justify-between gap-2 py-1 text-left text-xs font-medium text-neutral-80 hover:text-neutral-100"
        >
          <span>
            Phân loại kỹ năng &amp; độ khó <span className="font-normal text-neutral-60">(tùy chọn)</span>
            {optionalSummaryParts.length > 0 && (
              <span className="font-normal text-neutral-60"> · {optionalSummaryParts.join(" · ")}</span>
            )}
          </span>
          <ChevronDown
            size={15}
            aria-hidden="true"
            className={`shrink-0 text-neutral-60 transition-transform ${classificationOpen ? "rotate-180" : ""}`}
          />
        </button>

        {classificationOpen && (
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <label htmlFor={`${idPrefix}-skill`} className="text-xs font-medium text-neutral-70">
                Kỹ năng
              </label>
              <SkillPicker
                id={`${idPrefix}-skill`}
                skills={skills}
                error={skillsError}
                onRetry={onRetrySkills}
                value={value.primarySkillKey}
                problemKind={value.problemKind}
                onChange={(skillKey) => patch({ primarySkillKey: skillKey })}
              />
            </div>

            <label className="flex flex-col gap-1.5" htmlFor={`${idPrefix}-difficulty`}>
              <span className="text-xs font-medium text-neutral-70">Độ khó</span>
              <div className="relative">
                <select
                  id={`${idPrefix}-difficulty`}
                  className="min-h-[38px] w-full appearance-none rounded-[10px] border border-neutral-50 bg-surface-input py-2 pr-9 pl-3 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
                  value={value.difficultyRank}
                  onChange={(event) => patch({ difficultyRank: event.target.value })}
                >
                  <option value="">Chưa phân loại</option>
                  <option value="1">1 — Rất cơ bản</option>
                  <option value="2">2 — Cơ bản</option>
                  <option value="3">3 — Trung bình</option>
                  <option value="4">4 — Khá</option>
                  <option value="5">5 — Nâng cao</option>
                </select>
                <ChevronDown
                  size={15}
                  aria-hidden="true"
                  className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-neutral-60"
                />
              </div>
            </label>
          </div>
        )}
      </div>
    </div>
  );
}
