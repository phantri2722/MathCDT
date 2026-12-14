"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, Eye, Keyboard, Sigma } from "lucide-react";
import { translateApiMessage } from "@/shared/api/client";
import { PROBLEM_KIND_LABELS, type ExerciseVisibility, type ProblemKind, type SkillSummary, type StackPreview } from "@/shared/learning";
import { MathStepInput, MaximaMath } from "@/shared/math/math-step-input";
import { Button } from "@/shared/ui/primitives";

export const PROBLEM_KIND_PLACEHOLDERS: Record<ProblemKind, string> = {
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

export interface AuthorFormValue {
  exerciseKey: string;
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
    exerciseKey: "",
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
  if (preview.status === "ok") return { label: "Hợp lệ — sẵn sàng giao cho học sinh", warn: false };
  if (preview.reason === "already_solved") {
    return { label: "Không hợp lệ để xuất bản: bài toán đang ở dạng đáp án/nghiệm cuối cùng.", warn: true };
  }
  if (preview.reason === "identity") {
    return { label: "Cảnh báo: phương trình nghiệm đúng với mọi giá trị (đồng nhất thức).", warn: true };
  }
  if (preview.status === "no_real_solution" || preview.reason === "no_real_solution") {
    return { label: "Cảnh báo: phương trình vô nghiệm trên tập số thực.", warn: true };
  }
  if (preview.status === "check_failed") {
    return { label: "Chưa kết nối được máy chủ STACK để giải thử.", warn: true };
  }
  return { label: preview.message || "Chưa thể giải tự động biểu thức này.", warn: true };
}

export function ExerciseAuthorForm({
  value,
  onChange,
  skills,
  onPreview,
  editing = false,
  showVisibilityToggle = false,
  idPrefix = "author",
}: {
  value: AuthorFormValue;
  onChange: (next: AuthorFormValue) => void;
  skills: SkillSummary[];
  onPreview: (input: { equationText: string; problemKind: ProblemKind; assumePos: boolean }) => Promise<StackPreview>;
  editing?: boolean;
  showVisibilityToggle?: boolean;
  idPrefix?: string;
}) {
  const [inputMode, setInputMode] = useState<"maxima" | "mathlive">("maxima");
  const [preview, setPreview] = useState<StackPreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  function patch(partial: Partial<AuthorFormValue>, clearPreview = false) {
    if (clearPreview) {
      setPreview(null);
      setPreviewError(null);
    }
    onChange({ ...value, ...partial });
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
      setPreviewError(failure instanceof Error ? failure.message : "Chưa thể xem trước đề bài.");
    } finally {
      setPreviewing(false);
    }
  }

  const previewInfo = preview ? previewStatusLabel(preview) : null;
  const previewMessage = preview?.message ? translateApiMessage(preview.message) : null;
  const isDuplicatePreviewMsg = previewMessage && previewInfo && previewMessage === previewInfo.label;

  const optionalSummaryParts = [
    value.exerciseKey.trim() ? `Mã: ${value.exerciseKey.trim()}` : null,
    value.primarySkillKey ? skills.find((s) => s.skill_key === value.primarySkillKey)?.name_vi ?? value.primarySkillKey : null,
    value.difficultyRank ? `Độ khó ${value.difficultyRank}` : null,
    showVisibilityToggle && value.visibility === "public" ? "Ngân hàng chung" : null,
  ].filter(Boolean);

  return (
    <div className="flex flex-col gap-3 text-sm">
      <label className="flex flex-col gap-1">
        <span className="font-medium text-neutral-80">Dạng toán</span>
        <select
          id={`${idPrefix}-kind`}
          className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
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
      </label>

      {value.problemKind === "equation" && (
        <label className="flex items-center gap-2 text-xs text-neutral-70">
          <input
            type="checkbox"
            className="ui-checkbox"
            checked={value.assumePos}
            onChange={(event) => patch({ assumePos: event.target.checked }, true)}
          />
          <span>Giả định biến dương (&gt; 0) — dùng cho bài hình học tính độ dài</span>
        </label>
      )}

      <div className="flex flex-col gap-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-medium text-neutral-80">Biểu thức / phương trình gốc</span>
          <div className="inline-flex rounded-lg border border-neutral-50 bg-neutral-20 p-0.5 text-xs" role="group" aria-label="Chế độ nhập công thức">
            <button
              type="button"
              className={`inline-flex min-h-[30px] items-center gap-1 rounded-md px-2.5 py-1 ${inputMode === "maxima" ? "bg-white font-medium text-neutral-90 shadow-xs" : "text-neutral-70"}`}
              onClick={() => setInputMode("maxima")}
            >
              <Keyboard size={13} aria-hidden="true" />
              Cú pháp Maxima
            </button>
            <button
              type="button"
              className={`inline-flex min-h-[30px] items-center gap-1 rounded-md px-2.5 py-1 ${inputMode === "mathlive" ? "bg-white font-medium text-neutral-90 shadow-xs" : "text-neutral-70"}`}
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
            ariaLabel="Biểu thức hoặc phương trình gốc"
            fallback={
              <input
                className="w-full rounded-[10px] border border-neutral-50 bg-white px-3 py-2 font-mono text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
                placeholder={PROBLEM_KIND_PLACEHOLDERS[value.problemKind]}
                value={value.equationText}
                onChange={(event) => patch({ equationText: event.target.value }, true)}
              />
            }
          />
        ) : (
          <input
            id={`${idPrefix}-equation`}
            className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 font-mono text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
            placeholder={PROBLEM_KIND_PLACEHOLDERS[value.problemKind]}
            value={value.equationText}
            onChange={(event) => patch({ equationText: event.target.value }, true)}
          />
        )}

        <div className="flex flex-wrap items-center justify-between gap-2">
          {value.equationText.trim() ? (
            <div className="flex-1 rounded-lg bg-neutral-20/70 px-3 py-2 text-neutral-90">
              <span className="mr-2 text-xs text-neutral-60">Hiển thị:</span>
              <MaximaMath value={value.equationText} />
            </div>
          ) : (
            <span className="text-xs text-neutral-60">{PROBLEM_KIND_PLACEHOLDERS[value.problemKind]}</span>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={previewing || !value.equationText.trim()}
            onClick={() => void runPreview()}
          >
            <Eye size={14} aria-hidden="true" />
            {previewing ? "Đang kiểm tra…" : "Xem trước STACK"}
          </Button>
        </div>
      </div>

      {preview && previewInfo && (
        <div
          className={`rounded-lg border px-3 py-2.5 text-xs ${
            previewInfo.warn
              ? "border-amber-300 bg-amber-50 text-amber-900"
              : "border-emerald-300 bg-emerald-50 text-emerald-900"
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
                  Kết quả Maxima: <MaximaMath value={preview.solution} />
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      {previewError && (
        <p role="alert" className="text-xs text-rose-600">{previewError}</p>
      )}

      <label className="flex flex-col gap-1">
        <span className="font-medium text-neutral-80">
          Đề bài bằng lời <small className="font-normal text-neutral-60">(tùy chọn — chỉ hiển thị)</small>
        </span>
        <textarea
          id={`${idPrefix}-statement`}
          className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
          rows={2}
          placeholder="vd: Cho hình tròn bán kính r = 5. Tính diện tích S của hình tròn."
          value={value.statement}
          onChange={(event) => patch({ statement: event.target.value })}
        />
      </label>

      <details
        className="rounded-[10px] border border-neutral-40 bg-neutral-20/40 px-3 py-2.5"
        open={editing || undefined}
      >
        <summary className="cursor-pointer select-none text-xs font-medium text-neutral-80">
          Tùy chọn phân loại &amp; hiển thị (không bắt buộc)
          {optionalSummaryParts.length > 0 && (
            <span className="font-normal text-neutral-60"> · {optionalSummaryParts.join(" · ")}</span>
          )}
        </summary>
        <div className="mt-3 flex flex-col gap-3">
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="flex flex-col gap-1">
              <span className="font-medium text-neutral-80">
                Mã bài tập {!editing && <small className="font-normal text-neutral-60">(tùy chọn)</small>}
              </span>
              <input
                id={`${idPrefix}-key`}
                className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus disabled:bg-neutral-20"
                placeholder={editing ? "" : "Để trống tự tạo"}
                value={value.exerciseKey}
                disabled={editing}
                onChange={(event) => patch({ exerciseKey: event.target.value })}
              />
            </label>

            <label className="flex flex-col gap-1">
              <span className="font-medium text-neutral-80">Kỹ năng</span>
              <select
                id={`${idPrefix}-skill`}
                className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
                value={value.primarySkillKey}
                onChange={(event) => patch({ primarySkillKey: event.target.value })}
              >
                <option value="">Chưa gắn kỹ năng</option>
                {skills.map((skill) => (
                  <option key={skill.skill_key} value={skill.skill_key}>
                    {skill.name_vi}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex flex-col gap-1">
              <span className="font-medium text-neutral-80">Độ khó (1–5)</span>
              <select
                id={`${idPrefix}-difficulty`}
                className="rounded-[10px] border border-neutral-50 bg-white px-3 py-2 text-neutral-90 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus"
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
            </label>
          </div>

          {showVisibilityToggle && (
            <label className="flex items-center gap-2 rounded-lg border border-neutral-40 bg-white px-3 py-2 text-xs text-neutral-80">
              <input
                type="checkbox"
                className="ui-checkbox"
                checked={value.visibility === "public"}
                onChange={(event) => patch({ visibility: event.target.checked ? "public" : "assigned" })}
              />
              <span>
                Đồng thời thêm vào ngân hàng bài tập chung (mặc định chỉ học sinh được giao mới nhìn thấy bài này)
              </span>
            </label>
          )}
        </div>
      </details>
    </div>
  );
}
