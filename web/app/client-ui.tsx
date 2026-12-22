"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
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
      className="inline-flex size-9 shrink-0 items-center justify-center rounded-lg bg-raised text-fg-2 shadow-(--shadow-chip) transition-[background-color,color,box-shadow] duration-150 hover:bg-raised-hover hover:text-fg active:shadow-(--shadow-tray)"
      aria-label={copied ? `${label} copied` : `Copy ${label}`}
    >
      {copied ? <Check className="text-accent" /> : <Copy />}
    </button>
  );
}

/** Link that marks the section you are in (with `exact`, only that page). */
export function NavLink({ href, exact, children }: { href: string; exact?: boolean; children: ReactNode }) {
  const path = usePathname();
  const current = path === href || (!exact && path.startsWith(`${href}/`));
  return (
    <Link
      href={href}
      aria-current={current ? "page" : undefined}
      className={`rounded-[10px] px-3 py-1.5 font-medium transition-colors duration-150 ${
        current ? "bg-sunken text-fg shadow-(--shadow-tray)" : "text-fg-2 hover:text-fg"
      }`}
    >
      {children}
    </Link>
  );
}
