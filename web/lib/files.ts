/** What customers may upload. Safe to import in the browser. */
export type FileKind = "docx" | "pdf";

export const MAX_FILE_MB = 10;

/** Documents one customer may send in a day, uploads and pasted text together. Without a cap, a
 * script could fill the storage with 10 MB uploads that never become orders. The database
 * counts them (claim_upload), so many requests at once can't pass it. */
export const MAX_UPLOADS_PER_DAY = 10;

export const MIME: Record<FileKind | "text", string> = {
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  pdf: "application/pdf",
  text: "text/plain",
};

export function kindOf(name: string): FileKind | null {
  const match = /\.(docx|pdf)$/i.exec(name);
  return match ? (match[1].toLowerCase() as FileKind) : null;
}

/** Words as the worker counts them: runs of non-space characters. A space that nobody sees parts them too, or
 * a text glued with those would cost next to nothing. */
export function countWords(text: string): number {
  return text.match(/[^\s\u200b\u2060]+/g)?.length ?? 0;
}

/** A file we can't work on. The message is for the customer, before any payment. */
export class UnreadableFile extends Error {}
