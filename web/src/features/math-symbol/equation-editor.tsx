"use client";

import { useEffect, useEffectEvent, useRef, useState, type RefObject } from "react";
import type { MathfieldElement } from "mathlive";
import { createEquationField } from "./field";
import "mathlive/fonts.css";

export type EquationEditorHandle = {
  field: MathfieldElement;
  initialEquation: string;
  initialLatex: string;
};

type Props = {
  id: string;
  label: string;
  editorRef: RefObject<EquationEditorHandle | null>;
  value: string;
  disabled: boolean;
  autoFocus?: boolean;
  onValueChange: (value: string) => void;
  onSubmit: () => void;
};

export function EquationEditor({ id, label, editorRef, value, disabled, autoFocus, onValueChange, onSubmit }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const lastValue = useRef("");
  const [failed, setFailed] = useState(false);

  const initialize = useEffectEvent((field: MathfieldElement) => {
    field.disabled = disabled;
    const hasLatexCommands = value.includes("\\");
    // Keep literal slashes for saved checker syntax. Parsing it as ASCIIMath
    // can change the grouping of an inline division chain.
    const format = hasLatexCommands || /^[0-9xX()+*/=.\s-]*$/.test(value) ? "latex" : "ascii-math";
    field.setValue(hasLatexCommands ? value : value.replace(/\s+/g, " "), { format, silenceNotifications: true });
    editorRef.current = { field, initialEquation: value, initialLatex: field.value };
    lastValue.current = value;
    if (autoFocus) field.focus();
  });
  const updateDraft = useEffectEvent((field: MathfieldElement) => {
    lastValue.current = field.value;
    onValueChange(field.value);
  });
  const submit = useEffectEvent(() => { if (!disabled) onSubmit(); });

  useEffect(() => {
    const container = host.current;
    if (!container) return;
    let mounted = true;
    let editor: MathfieldElement | undefined;
    const handleInput = () => { if (editor) updateDraft(editor); };
    const handleBeforeInput = (event: InputEvent) => {
      // MathLive supplies data as a fallback for WebKit.
      if ((event.inputType || event.data) !== "insertLineBreak" || event.isComposing) return;
      event.preventDefault();
      submit();
    };
    void createEquationField(label).then(field => {
      if (!mounted) return;
      editor = field;
      field.id = id;
      field.className = "practice-equation-editor";
      field.addEventListener("input", handleInput);
      field.addEventListener("beforeinput", handleBeforeInput);
      container.append(field);
      initialize(field);
    }).catch(() => { if (mounted) setFailed(true); });
    return () => {
      mounted = false;
      if (editor) {
        editor.removeEventListener("input", handleInput);
        editor.removeEventListener("beforeinput", handleBeforeInput);
        editor.remove();
      }
      if (editorRef.current?.field === editor) editorRef.current = null;
    };
  }, [id, label, editorRef]);

  useEffect(() => {
    const field = editorRef.current?.field;
    if (!field) return;
    field.disabled = disabled;
    if (value !== lastValue.current) {
      field.setValue(value, { silenceNotifications: true });
      lastValue.current = value;
    }
  }, [disabled, editorRef, value]);

  return <div ref={host}>{failed && <p role="alert">Chưa tải được trình nhập phương trình. Hãy tải lại trang.</p>}</div>;
}
