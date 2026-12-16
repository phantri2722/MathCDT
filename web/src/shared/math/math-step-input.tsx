"use client";

import "katex/dist/katex.min.css";
import katex from "katex";
import type { MathfieldElement } from "mathlive";
import React, { useEffect, useRef, useState } from "react";
import { mathliveToMaxima, maximaToTex } from "./maxima";

export function MaximaMath({
  value,
  className,
}: {
  value: string;
  className?: string;
}) {
  const tex = maximaToTex(value);
  if (tex === null) {
    return <span className={`font-mono ${className ?? ""}`}>{value}</span>;
  }
  const html = katex.renderToString(tex, {
    throwOnError: false,
    strict: false,
  });
  return (
    <span
      className={className}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}

type MathStepInputProps = {
  id: string;
  value: string;
  onChange: (maxima: string) => void;
  onEnter: (value: string) => void;
  readOnly?: boolean;
  ariaLabel: string;
  fallback: React.ReactNode;
  keyLabels?: { or: string; and: string };
  focusRef?: React.MutableRefObject<(() => void) | null>;
};

let keyboardSet = false;

function setVirtualKeyboardContainer(target: HTMLElement) {
  const vk = typeof window !== "undefined"
    ? (window.mathVirtualKeyboard as (typeof window.mathVirtualKeyboard & { container?: HTMLElement | null }) | undefined)
    : undefined;
  if (!vk) return;
  if (vk.container !== target) {
    vk.container = target;
  }
}
const VIETNAMESE_CHARS_RE = /[\u00C0-\u024F\u1E00-\u1EFF]/;
const DELIMITED_MATH_RE = /(`[^`\n]+`|\$(?!\d+(?:[.,]\d+)?(?:\s|$))[^$\n]+\$)/g;
const INLINE_MATH_RE = /(?<![\w/])((?:(?:gcd|lcm|sqrt|abs|binomial|C|ln|lg|logbase|sin|cos|tan|exp|union|intersection|setdifference)\([^()\n]+\)|[A-Za-z0-9_()^*/+\-.[\]{}]+(?:\s*(?:<=|>=|[=<>])\s*[A-Za-z0-9_()^*/+\-.[\]{}]+)+|[A-Za-z0-9_()]+\^[A-Za-z0-9_()]+))(?![\w])/g;

function renderInlineMathSpan(raw: string, key: string): React.ReactNode {
  if (raw.startsWith("`") && raw.endsWith("`")) {
    const inner = raw.slice(1, -1).trim();
    if (inner && !VIETNAMESE_CHARS_RE.test(inner) && !inner.includes(".") && maximaToTex(inner) !== null) {
      return <MaximaMath key={key} value={inner} />;
    }
    return <code key={key}>{inner}</code>;
  }
  if (raw.startsWith("$") && raw.endsWith("$")) {
    const inner = raw.slice(1, -1).trim();
    if (inner && maximaToTex(inner) !== null) {
      return <MaximaMath key={key} value={inner} />;
    }
    const html = katex.renderToString(inner, { throwOnError: false, strict: false });
    return <span key={key} dangerouslySetInnerHTML={{ __html: html }} />;
  }
  return raw;
}

function renderProseSegment(segment: string, keyPrefix: string): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  let lastIndex = 0;
  INLINE_MATH_RE.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = INLINE_MATH_RE.exec(segment)) !== null) {
    const expr = match[1];
    const hasOperators = /[=<>^*+/]|^[A-Za-z]+\(/.test(expr);
    if (!hasOperators || VIETNAMESE_CHARS_RE.test(expr) || maximaToTex(expr) === null) {
      continue;
    }
    if (match.index > lastIndex) {
      parts.push(segment.slice(lastIndex, match.index));
    }
    parts.push(<MaximaMath key={`${keyPrefix}-m-${match.index}`} value={expr} />);
    lastIndex = match.index + expr.length;
  }
  if (lastIndex < segment.length) {
    parts.push(segment.slice(lastIndex));
  }
  return parts;
}

/** Renders Vietnamese prose with inline KaTeX for delimited (`...`, $...$) and standalone math expressions. */
export function MathRichText({ text }: { text: string }) {
  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  DELIMITED_MATH_RE.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = DELIMITED_MATH_RE.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(...renderProseSegment(text.slice(lastIndex, match.index), `p-${lastIndex}`));
    }
    nodes.push(renderInlineMathSpan(match[0], `d-${match.index}`));
    lastIndex = match.index + match[0].length;
  }
  if (lastIndex < text.length) {
    nodes.push(...renderProseSegment(text.slice(lastIndex), `p-${lastIndex}`));
  }
  return <>{nodes}</>;
}

const keyboardLayouts = (k: { or: string; and: string }) => [
  {
    label: "Cơ bản",
    rows: [
      ["7", "8", "9", "+", "-", "x", "y", "[backspace]"],
      [
        "4",
        "5",
        "6",
        "\\times",
        { label: "÷", insert: "\\frac{#@}{#?}" },
        "#@^{#?}",
        "\\sqrt{#0}",
        "\\left|#0\\right|",
      ],
      ["1", "2", "3", "(", ")", "=", "<", ">"],
      [
        "0",
        ".",
        ",",
        "\\le",
        "\\ge",
        { label: k.or, insert: "\\lor " },
        { label: k.and, insert: "\\land " },
        "[left]",
        "[right]",
      ],
    ],
  },
  {
    label: "Hàm & Ký hiệu",
    rows: [
      [
        { label: "sin", insert: "\\sin\\left(#0\\right)" },
        { label: "cos", insert: "\\cos\\left(#0\\right)" },
        { label: "tan", insert: "\\tan\\left(#0\\right)" },
        { label: "ln", insert: "\\ln\\left(#0\\right)" },
        { label: "lg", insert: "\\lg\\left(#0\\right)" },
        { label: "log_b", insert: "\\mathrm{logbase}\\left(#?,#?\\right)" },
        { label: "e^x", insert: "e^{#0}" },
        "[backspace]",
      ],
      ["a", "b", "c", "n", "k", "t", "z", "\\pi"],
      [
        { label: "C(n,k)", insert: "\\mathrm{C}\\left(#?,#?\\right)" },
        { label: "n!", insert: "!" },
        { label: "gcd", insert: "\\mathrm{gcd}\\left(#?,#?\\right)" },
        { label: "lcm", insert: "\\mathrm{lcm}\\left(#?,#?\\right)" },
        { label: "{ }", insert: "\\left\\{#0\\right\\}" },
        { label: "[ ]", insert: "\\left[#0\\right]" },
        { label: "∪", insert: "\\mathrm{union}\\left(#?,#?\\right)" },
        { label: "∩", insert: "\\mathrm{intersection}\\left(#?,#?\\right)" },
      ],
      ["e", ",", "(", ")", "+", "-", "[left]", "[right]"],
    ],
  },
];

/** MathLive field for one STACK step; reports Maxima strings and falls back until loaded. */
export function MathStepInput({
  id,
  value,
  onChange,
  onEnter,
  readOnly = false,
  ariaLabel,
  fallback,
  keyLabels = { or: "hoặc", and: "và" },
  focusRef,
}: MathStepInputProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const fieldRef = useRef<MathfieldElement | null>(null);
  const [ready, setReady] = useState(false);
  const [incomplete, setIncomplete] = useState(false);
  const shown = useRef("");
  const handlers = useRef({ onChange, onEnter, keyLabels });
  useEffect(() => {
    handlers.current = { onChange, onEnter, keyLabels };
  });

  useEffect(() => {
    let cancelled = false;
    let mf: MathfieldElement | null = null;
    const onInput = () => {
      shown.current = mathliveToMaxima(mf!.getValue("ascii-math"));
      setIncomplete(false);
      handlers.current.onChange(shown.current);
    };
    const submit = () => {
      if (!mf || mf.readOnly) return;
      if (mf.getValue("latex").includes("\\placeholder")) {
        setIncomplete(true);
        return;
      }
      handlers.current.onEnter(mathliveToMaxima(mf.getValue("ascii-math")));
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
      e.preventDefault();
      e.stopPropagation();
      submit();
    };
    const onBeforeInput = (event: InputEvent) => {
      if (event.inputType !== "insertLineBreak") return;
      event.preventDefault();
      submit();
    };
    const syncKeyboardContainer = () => {
      const dialog = hostRef.current?.closest("dialog");
      setVirtualKeyboardContainer(dialog instanceof HTMLElement ? dialog : document.body);
    };
    (async () => {
      try {
        const { MathfieldElement } = await import("mathlive");
        await import("mathlive/fonts.css");
        if (cancelled || !hostRef.current) return;
        MathfieldElement.soundsDirectory = null;
        MathfieldElement.fontsDirectory = null;
        mf = new MathfieldElement();
        mf.id = id;
        mf.smartSuperscript = false;
        mf.className = "w-full outline-none";
        mf.mathVirtualKeyboardPolicy = "auto";
        if (!keyboardSet) {
          keyboardSet = true;
          window.mathVirtualKeyboard.layouts = keyboardLayouts(handlers.current.keyLabels);
        }
        mf.addEventListener("input", onInput);
        mf.addEventListener("keydown", onKeyDown, true);
        mf.addEventListener("beforeinput", onBeforeInput);
        mf.addEventListener("focus", syncKeyboardContainer);
        hostRef.current.appendChild(mf);
        syncKeyboardContainer();
        mf.inlineShortcuts = {
          ...mf.inlineShortcuts,
          abs: "\\left|#?\\right|",
        };
        fieldRef.current = mf;
        setReady(true);
      } catch {
        // Keep the fallback textarea.
      }
    })();
    return () => {
      cancelled = true;
      mf?.removeEventListener("input", onInput);
      mf?.removeEventListener("keydown", onKeyDown, true);
      mf?.removeEventListener("beforeinput", onBeforeInput);
      mf?.removeEventListener("focus", syncKeyboardContainer);
      mf?.remove();
      const vk = typeof window !== "undefined"
        ? (window.mathVirtualKeyboard as (typeof window.mathVirtualKeyboard & { container?: HTMLElement | null }) | undefined)
        : undefined;
      if (vk && vk.container instanceof HTMLDialogElement) {
        vk.hide();
        vk.container = document.body;
      }
    };
  }, [id]);

  useEffect(() => {
    if (!focusRef) return;
    focusRef.current = ready ? () => { fieldRef.current?.focus(); } : null;
    return () => { focusRef.current = null; };
  }, [ready, focusRef]);

  useEffect(() => {
    const field = fieldRef.current;
    if (!ready || !field) return;
    field.readOnly = readOnly;
    field.setAttribute("aria-label", ariaLabel);
    if (value !== shown.current) {
      shown.current = value;
      field.setValue(value.replace(/\s+/g, " "), { format: "ascii-math" });
    }
  }, [ready, value, readOnly, ariaLabel]);

  return (
    <>
      {!ready && fallback}
      <div
        ref={hostRef}
        hidden={!ready}
        data-readonly={readOnly || undefined}
        className="practice-equation-editor"
      />
      {incomplete && (
        <p role="alert" className="practice-input-alert">
          Hãy điền đầy đủ các ô trong biểu thức.
        </p>
      )}
    </>
  );
}
