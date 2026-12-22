"use client";

import { useState, type ReactNode } from "react";
import { useFormStatus } from "react-dom";
import { Check, Copy } from "./icons";

/** A form's submit button that disables itself while the action runs, so nothing is sent twice. */
export function SubmitButton({
  children,
  pending,
  quiet,
  className = "",
}: {
  children: ReactNode;
  pending: string;
  quiet?: boolean;
  className?: string;
}) {
  const status = useFormStatus();
  return (
    <button type="submit" className={`${quiet ? "btn-quiet" : "btn"} ${className}`} disabled={status.pending}>
      {status.pending ? pending : children}
    </button>
  );
}

/** Copies a value people retype in the bKash app (number, amount, reference). */
export function CopyButton({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard blocked (permissions, older browser): the value stays visible to copy by hand.
    }
  }

  return (
    <button
      type="button"
      onClick={copy}
      className="inline-flex size-9 shrink-0 items-center justify-center rounded-(--radius-control) text-fg-3 transition-[background-color,color,scale] duration-150 hover:bg-muted hover:text-fg active:scale-[0.94]"
      aria-label={copied ? `${label} copied` : `Copy ${label}`}
    >
      {copied ? <Check className="text-ok" /> : <Copy />}
    </button>
  );
}
