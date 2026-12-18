/** What customers may upload. Safe to import in the browser. */
export type FileKind = "docx" | "pdf";

export const MAX_FILE_MB = 10;

/** Files one customer may store in a day, uploads and pasted text together. Without a cap,
 * a script could fill the storage with 10 MB uploads that never become orders. */
export const MAX_UPLOADS_PER_DAY = 10;

export function overUploadLimit(files: { created_at?: string | null }[], now: Date): boolean {
  const since = now.getTime() - 86_400_000;
  return files.filter((f) => f.created_at && Date.parse(f.created_at) > since).length >= MAX_UPLOADS_PER_DAY;
}

export const MIME: Record<FileKind | "text", string> = {
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  pdf: "application/pdf",
  text: "text/plain",
};

export function kindOf(name: string): FileKind | null {
  const match = /\.(docx|pdf)$/i.exec(name);
  return match ? (match[1].toLowerCase() as FileKind) : null;
}

/** Words as the worker counts them: runs of non-space characters. */
export function countWords(text: string): number {
  return text.match(/\S+/g)?.length ?? 0;
}
