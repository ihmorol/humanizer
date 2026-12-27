"use client";

import { useState, useTransition, type FormEvent } from "react";
import { finishCorrection, finishHandIn, startUpload } from "@/app/(app)/admin/actions";
import { kindOf, MAX_FILE_MB, MIME } from "@/lib/files";
import { ERRORS, parseScore } from "@/lib/orders";
import { createClient } from "@/lib/supabase/browser";

/** Returns what went wrong, or null when the file is in place and the order knows it. */
async function upload(id: string, form: FormData, finish: () => Promise<{ error: string } | null>): Promise<string | null> {
  const file = form.get("result") as File;
  if (kindOf(file.name) !== "docx") return "Choose a .docx file.";
  if (file.size > MAX_FILE_MB * 1024 * 1024) return `Files can be up to ${MAX_FILE_MB} MB.`;
  if (parseScore(String(form.get("score") ?? "")) === undefined) return ERRORS.bad_score;
  const slot = await startUpload(id);
  if ("error" in slot) return slot.error;
  const { error } = await createClient()
    .storage.from("outputs")
    .uploadToSignedUrl(slot.path, slot.token, file, { contentType: MIME.docx, upsert: true });
  if (error) return "The upload failed. Please try again.";
  return (await finish())?.error ?? null;
}

function useUpload(id: string, finish: (form: FormData) => Promise<{ error: string } | null>) {
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const element = e.currentTarget;
    const form = new FormData(element);
    setDone(false);
    setError(null);
    startTransition(async () => {
      const problem = await upload(id, form, () => finish(form)).catch(
        () => "Something went wrong. Check your connection and try again.",
      );
      setError(problem);
      setDone(!problem);
      if (!problem) element.reset();
    });
  }
  return { done, error, pending, onSubmit };
}

function FileField({ id }: { id: string }) {
  return (
    <input
      id={id}
      name="result"
      type="file"
      accept=".docx"
      required
      className="max-w-full text-sm text-fg-2 file:mr-3 file:cursor-pointer file:rounded-(--radius-control) file:border file:border-solid file:border-line-strong file:bg-surface file:px-3 file:py-1.5 file:font-medium file:text-fg"
    />
  );
}

/** Version 1: the operator humanized the document outside the system and puts the finished file on the order. */
export function HandIn({ id }: { id: string }) {
  const { error, pending, onSubmit } = useUpload(id, (form) => finishHandIn(id, String(form.get("score") ?? "")));
  return (
    <form onSubmit={onSubmit} className="space-y-4 border-t border-line pt-4" aria-busy={pending} aria-labelledby="hand-in">
      <div className="space-y-1">
        <h3 id="hand-in" className="text-sm font-medium text-fg">
          Upload the finished document
        </h3>
        <p className="max-w-[38rem] text-sm text-fg-2">
          Download the original, humanize it, and compare every number and name with the original. Then upload the
          finished Word file here. The customer gets nothing before you approve it in the next step.
        </p>
      </div>
      <div className="space-y-2">
        <label htmlFor="finished" className="block text-sm font-medium text-fg">
          Word file (.docx)
        </label>
        <FileField id="finished" />
      </div>
      <div className="space-y-2">
        <label htmlFor="score" className="block text-sm font-medium text-fg">
          Human score, % <span className="text-fg-3">(may stay empty)</span>
        </label>
        <input id="score" name="score" inputMode="decimal" autoComplete="off" className="input figure w-28" aria-describedby="score-note" />
        <p id="score-note" className="text-sm text-fg-3">
          Only a score that you measured on this file. The customer sees it.
        </p>
      </div>
      <button type="submit" className="btn" disabled={pending}>
        {pending ? "Uploading…" : "Upload for review"}
      </button>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </form>
  );
}

/** The operator fixes a small mistake in Word and puts the corrected file in place of the result: before the
 * delivery, or after it when the customer found the mistake. */
export function CorrectResult({ id, delivered }: { id: string; delivered: boolean }) {
  const { done, error, pending, onSubmit } = useUpload(id, () => finishCorrection(id));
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
          <FileField id="corrected" />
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
