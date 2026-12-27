"use client";

import { useState, useTransition, type FormEvent } from "react";
import { finishCorrection, startCorrection } from "@/app/(app)/admin/actions";
import { kindOf, MAX_FILE_MB, MIME } from "@/lib/files";
import { createClient } from "@/lib/supabase/browser";

/** Returns what went wrong, or null when the corrected file is in place. */
async function replaceResult(id: string, file: File): Promise<string | null> {
  if (kindOf(file.name) !== "docx") return "Choose a .docx file.";
  if (file.size > MAX_FILE_MB * 1024 * 1024) return `Files can be up to ${MAX_FILE_MB} MB.`;
  const slot = await startCorrection(id);
  if ("error" in slot) return slot.error;
  const { error } = await createClient()
    .storage.from("outputs")
    .uploadToSignedUrl(slot.path, slot.token, file, { contentType: MIME.docx, upsert: true });
  if (error) return "The upload failed. Please try again.";
  return (await finishCorrection(id))?.error ?? null;
}

/** The operator fixes a small mistake in Word and puts the corrected file in place of the result: before the
 * delivery, or after it when the customer found the mistake. */
export function CorrectResult({ id, delivered }: { id: string; delivered: boolean }) {
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const file = new FormData(form).get("corrected") as File;
    setDone(false);
    setError(null);
    startTransition(async () => {
      const problem = await replaceResult(id, file).catch(() => "Something went wrong. Check your connection and try again.");
      setError(problem);
      setDone(!problem);
      if (!problem) form.reset();
    });
  }

  return (
    <details className="border-t border-line pt-4">
      <summary className="cursor-pointer text-sm font-medium text-fg marker:text-fg-3">Correct the result</summary>
      <form onSubmit={onSubmit} className="mt-3 space-y-3" aria-busy={pending}>
        <label htmlFor="corrected" className="block max-w-[38rem] text-sm text-fg-2">
          For a small mistake: download the result, fix it in Word and upload it here. It replaces the result. The score
          stays as it was measured.
          {delivered && " The customer gets an email that a corrected document is ready, so check the file before you upload it."}
        </label>
        <div className="flex flex-wrap items-center gap-3">
          <input
            id="corrected"
            name="corrected"
            type="file"
            accept=".docx"
            required
            className="max-w-full text-sm text-fg-2 file:mr-3 file:cursor-pointer file:rounded-(--radius-control) file:border file:border-solid file:border-line-strong file:bg-surface file:px-3 file:py-1.5 file:font-medium file:text-fg"
          />
          <button type="submit" className="btn-quiet" disabled={pending}>
            {pending ? "Uploading…" : "Replace the result"}
          </button>
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {done && (
          <p role="status" className="notice">
            {delivered
              ? "Replaced. The customer gets an email in a few minutes."
              : "Replaced. Download the result once more to check it, then approve it."}
          </p>
        )}
      </form>
    </details>
  );
}
