"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Check, ChevronDown, Search, X } from "lucide-react";
import { PROBLEM_KIND_LABELS, type ProblemKind, type SkillSummary } from "@/shared/learning";

const SKILL_KIND_MAP: Record<string, ProblemKind> = {
  "linear-equation-balance": "equation",
  "linear-equation-distribution": "equation",
  "linear-equation-both-sides": "equation",
  "linear-equation-fractions": "equation",
  "linear-equation-decimals": "equation",
  "linear-equation-solution-cases": "equation",
  "quadratic-equation": "equation",
  "rational-equation": "equation",
  "absolute-value-equation": "equation",
  "inequality-solution-set": "equation",
  "linear-system": "equation",
  "pythagorean-length": "equation",
  "arithmetic-sequence-system": "equation",
  "exponential-equation": "equation",
  "logarithmic-equation": "equation",
  "circle-area": "evaluate",
  "arithmetic-sequence-term": "evaluate",
  "fraction-arithmetic": "evaluate",
  "greatest-common-divisor": "evaluate",
  "least-common-multiple": "evaluate",
  "radical-simplification": "evaluate",
  "radical-rationalization": "evaluate",
  "radical-combination": "evaluate",
  "combination-count": "evaluate",
  "factorial-evaluation": "evaluate",
  "combination-probability": "evaluate",
  "polynomial-expansion": "expand",
  "polynomial-factorization": "factor",
  "prime-factorization": "prime_factor",
  "polynomial-derivative": "derivative",
  "product-rule-derivative": "derivative",
  "polynomial-antiderivative": "integral",
  "trigonometric-antiderivative": "integral",
  "vector-addition": "vector",
  "vector-dot-product": "vector",
  "set-union": "set",
  "set-intersection": "set",
};

function inferSkillKind(skillKey: string): ProblemKind | null {
  if (skillKey in SKILL_KIND_MAP) return SKILL_KIND_MAP[skillKey];
  if (skillKey.includes("equation") || skillKey.includes("inequality") || skillKey.includes("system")) return "equation";
  if (skillKey.includes("derivative") && !skillKey.includes("antiderivative")) return "derivative";
  if (skillKey.includes("antiderivative") || skillKey.includes("integral")) return "integral";
  if (skillKey.startsWith("vector-")) return "vector";
  if (skillKey.startsWith("set-")) return "set";
  if (skillKey.includes("prime-factor")) return "prime_factor";
  if (skillKey.includes("factor")) return "factor";
  if (skillKey.includes("expan")) return "expand";
  return null;
}

function normalizeSearch(value: string): string {
  return value
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .trim();
}

export function SkillPicker({
  id,
  skills,
  value,
  problemKind,
  onChange,
  error,
  onRetry,
}: {
  id: string;
  skills: SkillSummary[];
  value: string;
  problemKind: ProblemKind;
  onChange: (skillKey: string) => void;
  error?: string | null;
  onRetry?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const optionRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const selectedSkill = useMemo(
    () => skills.find((s) => s.skill_key === value) ?? null,
    [skills, value],
  );

  const { recommended, others } = useMemo(() => {
    const q = normalizeSearch(query);
    const matching = q
      ? skills.filter((s) =>
          normalizeSearch(`${s.name_vi} ${s.description_vi ?? ""} ${s.skill_key}`).includes(q),
        )
      : skills;

    const rec: SkillSummary[] = [];
    const rest: SkillSummary[] = [];
    for (const skill of matching) {
      if (inferSkillKind(skill.skill_key) === problemKind) {
        rec.push(skill);
      } else {
        rest.push(skill);
      }
    }
    return { recommended: rec, others: rest };
  }, [skills, query, problemKind]);

  const hasQuery = Boolean(query.trim());
  const includeOthers = hasQuery || showAll || recommended.length === 0;
  const visibleOptions = useMemo(
    () => [...recommended, ...(includeOthers ? others : [])],
    [recommended, includeOthers, others],
  );

  useEffect(() => {
    if (!open) {
      setShowAll(false);
      setQuery("");
      setActiveIndex(-1);
      return;
    }
    searchInputRef.current?.focus();

    const handleClickOutside = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        setOpen(false);
        requestAnimationFrame(() => triggerRef.current?.focus());
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKeyDown, true);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    setActiveIndex(hasQuery && visibleOptions.length > 0 ? 0 : -1);
  }, [open, hasQuery, visibleOptions.length]);

  useEffect(() => {
    if (!open || activeIndex < 0) return;
    optionRefs.current[activeIndex]?.scrollIntoView({ block: "nearest" });
  }, [open, activeIndex]);

  function selectSkill(skillKey: string) {
    onChange(skillKey);
    setOpen(false);
    requestAnimationFrame(() => triggerRef.current?.focus());
  }

  function renderOption(skill: SkillSummary, index: number) {
    const active = skill.skill_key === value;
    const highlighted = index === activeIndex;
    return (
      <button
        key={skill.skill_key}
        id={`${id}-option-${index}`}
        ref={(el) => {
          optionRefs.current[index] = el;
        }}
        type="button"
        role="option"
        aria-selected={active}
        onClick={() => selectSkill(skill.skill_key)}
        className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition-colors ${
          active
            ? "bg-primary-bg font-medium text-neutral-100"
            : "text-neutral-90 hover:bg-neutral-20"
        } ${highlighted ? "bg-neutral-20 ring-1 ring-primary" : ""}`}
      >
        <span className="truncate leading-snug">{skill.name_vi}</span>
        {active && <Check size={14} className="shrink-0 text-primary" aria-hidden="true" />}
      </button>
    );
  }

  return (
    <div ref={containerRef} className="relative">
      <div className="relative flex items-center">
        <button
          ref={triggerRef}
          id={id}
          type="button"
          role="combobox"
          aria-expanded={open}
          aria-haspopup="listbox"
          aria-controls={`${id}-listbox`}
          onClick={() => setOpen((prev) => !prev)}
          onKeyDown={(event) => {
            if (!open && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
              event.preventDefault();
              setOpen(true);
              setActiveIndex(0);
            }
          }}
          className={`flex min-h-[38px] w-full items-center rounded-[10px] border border-neutral-50 bg-surface-input py-2 pl-3 text-left text-sm transition-colors hover:border-primary focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring ${
            selectedSkill ? "pr-14" : "pr-9"
          }`}
        >
          <span className={`truncate ${selectedSkill ? "text-neutral-90" : "text-neutral-60"}`}>
            {selectedSkill ? selectedSkill.name_vi : "Chọn kỹ năng…"}
          </span>
        </button>

        {selectedSkill && (
          <button
            type="button"
            aria-label="Bỏ chọn kỹ năng"
            onClick={(event) => {
              event.stopPropagation();
              onChange("");
            }}
            className="absolute top-1/2 right-8 inline-flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-full text-neutral-60 hover:bg-neutral-20 hover:text-neutral-90"
          >
            <X size={13} aria-hidden="true" />
          </button>
        )}

        <ChevronDown
          size={15}
          aria-hidden="true"
          className={`pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-neutral-60 transition-transform ${open ? "rotate-180" : ""}`}
        />
      </div>

      {open && (
        <div
          className="absolute bottom-full left-0 z-30 mb-1.5 w-full min-w-[260px] overflow-hidden rounded-xl border border-neutral-40 bg-neutral-10 shadow-lg"
          role="dialog"
          aria-label="Chọn kỹ năng"
        >
          <div className="border-b border-neutral-30 p-2">
            <div className="relative">
              <Search
                size={14}
                aria-hidden="true"
                className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-neutral-60"
              />
              <input
                ref={searchInputRef}
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "ArrowDown" && visibleOptions.length > 0) {
                    event.preventDefault();
                    setActiveIndex((prev) => (prev + 1) % visibleOptions.length);
                  } else if (event.key === "ArrowUp" && visibleOptions.length > 0) {
                    event.preventDefault();
                    setActiveIndex((prev) => (prev <= 0 ? visibleOptions.length - 1 : prev - 1));
                  } else if (event.key === "Enter") {
                    event.preventDefault();
                    if (activeIndex >= 0 && visibleOptions[activeIndex]) {
                      selectSkill(visibleOptions[activeIndex].skill_key);
                    } else if (visibleOptions.length === 1) {
                      selectSkill(visibleOptions[0].skill_key);
                    }
                  }
                }}
                placeholder="Tìm kỹ năng..."
                aria-label="Tìm kỹ năng"
                aria-controls={`${id}-listbox`}
                aria-activedescendant={activeIndex >= 0 ? `${id}-option-${activeIndex}` : undefined}
                className="w-full rounded-lg border border-neutral-40 bg-neutral-20/60 py-1.5 pr-3 pl-8 text-xs text-neutral-90 focus:border-primary focus:bg-surface-input focus:outline-none focus:ring-2 focus:ring-primary-focus focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus-ring"
              />
            </div>
          </div>

          <div
            id={`${id}-listbox`}
            role="listbox"
            className="max-h-52 overflow-y-auto p-1.5"
          >
            {error && skills.length === 0 ? (
              <div role="alert" className="flex flex-col items-center gap-2 py-4 text-center text-xs text-danger">
                <p>{error}</p>
                {onRetry && (
                  <button
                    type="button"
                    onClick={onRetry}
                    className="min-h-[28px] rounded-md border border-neutral-50 bg-surface-elevated px-2.5 py-1 text-xs font-medium text-neutral-90 hover:bg-neutral-20"
                  >
                    Thử lại
                  </button>
                )}
              </div>
            ) : recommended.length === 0 && (!includeOthers || others.length === 0) ? (
              <p className="py-4 text-center text-xs text-neutral-60">
                Không tìm thấy kỹ năng phù hợp.
              </p>
            ) : (
              <>
                {recommended.length > 0 && (
                  <div>
                    <div className="px-2 py-1 text-xs font-medium text-neutral-60">
                      {PROBLEM_KIND_LABELS[problemKind]} ({recommended.length})
                    </div>
                    <div className="flex flex-col gap-0.5">
                      {recommended.map((skill, idx) => renderOption(skill, idx))}
                    </div>
                  </div>
                )}

                {includeOthers && others.length > 0 && (
                  <div className={recommended.length > 0 ? "mt-1.5 border-t border-neutral-30 pt-1.5" : ""}>
                    <div className="px-2 py-1 text-xs font-medium text-neutral-60">
                      {recommended.length > 0 ? "Kỹ năng khác" : "Tất cả kỹ năng"}
                    </div>
                    <div className="flex flex-col gap-0.5">
                      {others.map((skill, idx) => renderOption(skill, recommended.length + idx))}
                    </div>
                  </div>
                )}
              </>
            )}
          </div>

          {!hasQuery && !showAll && recommended.length > 0 && others.length > 0 && (
            <div className="border-t border-neutral-30 bg-neutral-20/40 px-2 py-1.5">
              <button
                type="button"
                onClick={() => setShowAll(true)}
                className="w-full rounded-md py-1 text-center text-xs font-medium text-neutral-70 transition-colors hover:bg-neutral-20 hover:text-neutral-100"
              >
                Xem thêm {others.length} kỹ năng khác
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
