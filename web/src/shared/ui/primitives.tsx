"use client";

import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type ComponentProps, type InputHTMLAttributes, type ReactNode } from "react";
import Link from "next/link";
import { Heart } from "lucide-react";

export type InteractionState = "default" | "hover" | "pressed" | "focused";
export type Tone = "primary" | "danger" | "success" | "warning" | "info";

type ButtonStyleProps = { variant?: "primary" | "secondary" | "outline" | "text"; size?: "sm" | "md"; state?: InteractionState; iconOnly?: boolean; tone?: Tone };

export function Button({ variant = "primary", size = "sm", state = "default", iconOnly = false, tone = "primary", className = "", type = "button", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "outline" | "text"; size?: "sm" | "md"; state?: InteractionState; iconOnly?: boolean; tone?: Tone }) {
  return <button type={type} className={`ui-button ${className}`} data-variant={variant} data-size={size} data-state={state} data-icon-only={iconOnly || undefined} data-tone={tone} {...props} />;
}

export function LinkButton({ variant = "primary", size = "md", state = "default", iconOnly = false, tone = "primary", className = "", ...props }: ComponentProps<typeof Link> & ButtonStyleProps) {
  return <Link className={`ui-button ${className}`} data-variant={variant} data-size={size} data-state={state} data-icon-only={iconOnly || undefined} data-tone={tone} {...props} />;
}

export function Tag({ tone = "neutral", withIcon = false, children = "Tag" }: { tone?: Tone | "neutral"; withIcon?: boolean; children?: ReactNode }) {
  return <span className="ui-tag" data-tone={tone}>{children}{withIcon && <Heart size={12} strokeWidth={1.5} aria-hidden="true" />}</span>;
}

type ChoiceProps = Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & { label?: string; state?: InteractionState; indeterminate?: boolean };

export function Checkbox({ label, state = "default", indeterminate = false, className = "", id, ...props }: ChoiceProps) {
  const generatedId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  useEffect(() => { if (inputRef.current) inputRef.current.indeterminate = indeterminate; }, [indeterminate]);
  return <label className={`ui-choice ${className}`} data-disabled={props.disabled || undefined}><input ref={inputRef} type="checkbox" className="ui-checkbox" data-state={state} id={id || generatedId} {...props} />{label && <span>{label}</span>}</label>;
}

export function Radio({ label, state = "default", className = "", id, indeterminate: _indeterminate, ...props }: ChoiceProps) {
  const generatedId = useId();
  return <label className={`ui-choice ${className}`} data-disabled={props.disabled || undefined}><input type="radio" className="ui-radio" data-state={state} id={id || generatedId} {...props} />{label && <span>{label}</span>}</label>;
}

export function Toggle({ checked, defaultChecked = false, onCheckedChange, label, disabled = false, state = "default", "aria-label": ariaLabel }: { checked?: boolean; defaultChecked?: boolean; onCheckedChange?: (checked: boolean) => void; label?: string; disabled?: boolean; state?: InteractionState; "aria-label"?: string }) {
  const [localChecked, setLocalChecked] = useState(defaultChecked);
  const value = checked ?? localChecked;
  return <label className="ui-choice" data-disabled={disabled || undefined}><button type="button" role="switch" aria-checked={value} aria-label={ariaLabel || label || "Toggle switch"} disabled={disabled} className="ui-toggle" data-state={state} onClick={() => { setLocalChecked(!value); onCheckedChange?.(!value); }}><span /></button>{label && <span>{label}</span>}</label>;
}
