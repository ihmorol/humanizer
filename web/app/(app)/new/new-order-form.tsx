"use client";

import { unstable_rethrow } from "next/navigation";
import { useEffect, useRef, useState, useTransition, type FormEvent } from "react";
import { countWords, kindOf, MAX_FILE_MB, MIME } from "@/lib/files";
import { num, priceBdt, taka } from "@/lib/orders";
import { createClient } from "@/lib/supabase/browser";
import { FileUp, TextLines } from "@/app/icons";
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

const MODES = [
  { id: "file", label: "Upload a file", Icon: FileUp },
  { id: "text", label: "Paste text", Icon: TextLines },
] as const;

export function NewOrderForm({ per1000, maxWords }: { per1000: number; maxWords: number }) {
  const [mode, setMode] = useState<"file" | "text">("file");
  const [fileName, setFileName] = useState<string | null>(null);
  const [words, setWords] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const form = useRef<HTMLFormElement>(null);

  // On a slow connection people tap before this script runs. The browser then already changed the
  // radio button or holds a file, and no event tells React: the tab would stay dead. Take it over once.
  useEffect(() => {
    const early = new FormData(form.current!);
    if (early.get("mode") === "text") setMode("text");
    else setFileName((early.get("file") as File | null)?.name || null);
  }, []);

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
    <form ref={form} onSubmit={onSubmit} className="card space-y-5 p-5 sm:p-6" aria-busy={pending}>
      <fieldset>
        <legend className="sr-only">What are you sending?</legend>
        <div className="flex w-fit max-w-full gap-1 rounded-xl bg-muted p-1">
          {MODES.map(({ id, label, Icon }) => (
            <label
              key={id}
              className={`flex h-9 cursor-pointer items-center gap-2 rounded-lg px-2.5 text-sm font-medium whitespace-nowrap sm:px-3.5 transition-colors duration-150 has-focus-visible:outline-2 has-focus-visible:outline-offset-1 has-focus-visible:outline-ring ${
                mode === id ? "bg-surface text-fg" : "text-fg-2 hover:text-fg"
              }`}
            >
              <input
                type="radio"
                name="mode"
                value={id}
                checked={mode === id}
                onChange={() => setMode(id)}
                className="sr-only"
              />
              <Icon className={`max-[24rem]:hidden ${mode === id ? "text-fg-2" : "text-fg-3"}`} />
              {label}
            </label>
          ))}
        </div>
      </fieldset>

      {mode === "file" ? (
        <div className="space-y-2">
          <div className="dots relative flex min-h-60 flex-col items-center justify-center gap-2 px-3 py-10 text-center sm:px-6 rounded-(--radius-card) border border-dashed border-line-strong bg-page transition-colors duration-150 hover:border-ring has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring">
            <span className="mb-1 flex size-11 items-center justify-center rounded-xl border border-line bg-surface">
              <FileUp width={20} height={20} />
            </span>
            <p className={`max-w-full rounded bg-page px-2 text-base font-semibold text-fg ${fileName ? "truncate" : "text-balance"}`}>
              {fileName ?? "Choose a file or drop it here"}
            </p>
            <p className="rounded bg-page px-2 text-sm text-fg-3">.docx or .pdf in English, up to {MAX_FILE_MB} MB</p>
            <label htmlFor="file" className="sr-only">
              Document in English, .docx or .pdf, up to {MAX_FILE_MB} MB
            </label>
            <input
              id="file"
              name="file"
              type="file"
              accept=".docx,.pdf"
              required
              onChange={(e) => setFileName(e.currentTarget.files?.[0]?.name ?? null)}
              className="absolute inset-0 cursor-pointer opacity-0"
            />
          </div>
          <p className="text-sm text-fg-3">We count the words after the upload and show the price before you pay.</p>
        </div>
      ) : (
        <div className="space-y-2">
          <label htmlFor="text" className="block text-sm font-medium text-fg">
            Your text
          </label>
          <textarea
            id="text"
            name="text"
            rows={12}
            required
            onChange={(e) => setWords(countWords(e.currentTarget.value))}
            className="input"
            placeholder="Paste a report, proposal or email. Leave a blank line between paragraphs."
            aria-describedby="word-count"
          />
          <p id="word-count" aria-live="polite" className="text-sm text-fg-3">
            {words === 0 ? (
              "We count every word."
            ) : words > maxWords ? (
              <span className="text-bad">
                {num(words)} words, over the {num(maxWords)}-word limit
              </span>
            ) : (
              <>
                <span className="figure text-fg-2">{num(words)}</span> words, about{" "}
                <span className="figure text-fg-2">{taka(priceBdt(words, per1000))}</span>
              </>
            )}
          </p>
        </div>
      )}

      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-x-5 gap-y-3 border-t border-line pt-5">
        <button type="submit" className="btn" disabled={pending}>
          {pending ? "Counting words…" : "Continue to price"}
        </button>
        <p className="text-sm text-fg-3">Nothing is charged until you pay by bKash.</p>
      </div>
    </form>
  );
}
