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
  value: string;
  onChange: (maxima: string) => void;
  onEnter: () => void;
  readOnly?: boolean;
  ariaLabel: string;
  fallback: React.ReactNode;
  keyLabels?: { or: string; and: string };
};

let keyboardSet = false;
const keyboardLayout = (k: { or: string; and: string }) => ({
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
      "-",
      "\\le",
      "\\ge",
      { label: k.or, insert: "\\lor " },
      { label: k.and, insert: "\\land " },
      "[left]",
      "[right]",
    ],
  ],
});

/** MathLive field for one STACK step; reports Maxima strings and falls back until loaded. */
export function MathStepInput({
  value,
  onChange,
  onEnter,
  readOnly = false,
  ariaLabel,
  fallback,
  keyLabels = { or: "hoặc", and: "và" },
}: MathStepInputProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const fieldRef = useRef<MathfieldElement | null>(null);
  const [ready, setReady] = useState(false);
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
      handlers.current.onChange(shown.current);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== "Enter") return;
      e.preventDefault();
      handlers.current.onEnter();
    };
    (async () => {
      try {
        const { MathfieldElement } = await import("mathlive");
        await import("mathlive/fonts.css");
        if (cancelled || !hostRef.current) return;
        MathfieldElement.soundsDirectory = null;
        MathfieldElement.fontsDirectory = null;
        mf = new MathfieldElement();
        mf.smartSuperscript = false;
        mf.className = "w-full outline-none";
        mf.mathVirtualKeyboardPolicy = "auto";
        if (!keyboardSet) {
          keyboardSet = true;
          window.mathVirtualKeyboard.layouts = [
            keyboardLayout(handlers.current.keyLabels),
          ];
        }
        mf.addEventListener("input", onInput);
        mf.addEventListener("keydown", onKeyDown);
        hostRef.current.appendChild(mf);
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
      mf?.removeEventListener("keydown", onKeyDown);
      mf?.remove();
    };
  }, []);

  useEffect(() => {
    const field = fieldRef.current;
    if (!ready || !field) return;
    field.readOnly = readOnly;
    field.setAttribute("aria-label", ariaLabel);
    if (value !== shown.current) {
      shown.current = value;
      field.setValue(value, { format: "ascii-math" });
    }
  }, [ready, value, readOnly, ariaLabel]);

  return (
    <>
      {!ready && fallback}
      <div
        ref={hostRef}
        hidden={!ready}
        className="rounded-lg border border-neutral-30 bg-white px-3 py-2 text-base focus-within:border-primary"
      />
    </>
  );
}
