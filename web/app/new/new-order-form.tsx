"use client";

import { unstable_rethrow } from "next/navigation";
import { useState, useTransition, type FormEvent } from "react";
import { kindOf, MAX_FILE_MB, MIME } from "@/lib/files";
import { createClient } from "@/lib/supabase/browser";
import { orderText, orderUpload, startUpload } from "./actions";

type Result = { error: string } | undefined;

async function uploadAndOrder(file: File | null): Promise<Result> {
  if (!file || file.size === 0) return { error: "Choose a file." };
  const kind = kindOf(file.name);
  if (!kind) return { error: "Upload a .docx or .pdf file." };
  if (file.size > MAX_FILE_MB * 1024 * 1024) return { error: `Files can be up to ${MAX_FILE_MB} MB.` };
  const slot = await startUpload(file.name);
  if ("error" in slot) return slot;
  const { error } = await createClient()
    .storage.from("inputs")
    .uploadToSignedUrl(slot.path, slot.token, file, { contentType: MIME[kind] });
  if (error) return { error: "The upload failed. Please try again." };
  return orderUpload(slot.path, file.name);
}

export function NewOrderForm() {
  const [mode, setMode] = useState<"file" | "text">("file");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    setError(null);
    startTransition(async () => {
      try {
        const result =
          mode === "file"
            ? await uploadAndOrder(data.get("file") as File | null)
            : await orderText(String(data.get("text") ?? ""));
        if (result?.error) setError(result.error);
      } catch (err) {
        // A redirecting server action rejects with a redirect error; let Next handle it and show only real failures.
        unstable_rethrow(err);
        setError("Something went wrong. Check your connection and try again.");
      }
    });
  }

  return (
    <form onSubmit={onSubmit} className="card max-w-2xl space-y-5">
      <fieldset className="flex gap-2">
        <legend className="sr-only">What are you sending?</legend>
        {(["file", "text"] as const).map((m) => (
          <label
            key={m}
            className={`cursor-pointer rounded-md border px-3 py-1.5 text-sm has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-zinc-900 ${
              mode === m ? "border-zinc-900 bg-zinc-900 text-white" : "border-zinc-300 bg-white"
            }`}
          >
            <input type="radio" name="mode" value={m} checked={mode === m} onChange={() => setMode(m)} className="sr-only" />
            {m === "file" ? "Upload a file" : "Paste text"}
          </label>
        ))}
      </fieldset>
      {mode === "file" ? (
        <div className="space-y-2">
          <label htmlFor="file" className="block text-sm font-medium">
            Document (.docx or .pdf, up to {MAX_FILE_MB} MB)
          </label>
          <input id="file" name="file" type="file" accept=".docx,.pdf" required className="block w-full text-sm" />
          <p className="text-sm text-zinc-600">
            A DOCX comes back with its headings, tables and styles. A PDF comes back as a plain DOCX.
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          <label htmlFor="text" className="block text-sm font-medium">
            Your text
          </label>
          <textarea
            id="text"
            name="text"
            rows={12}
            required
            className="input"
            placeholder="Paste a report, proposal or email. Leave a blank line between paragraphs."
          />
        </div>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <button type="submit" className="btn" disabled={pending}>
        {pending ? "Counting words…" : "Continue to price"}
      </button>
    </form>
  );
}
