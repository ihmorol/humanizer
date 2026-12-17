/** What customers may upload. Safe to import in the browser. */
export type FileKind = "docx" | "pdf";

export const MAX_FILE_MB = 10;

export const MIME: Record<FileKind | "text", string> = {
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  pdf: "application/pdf",
  text: "text/plain",
};

export function kindOf(name: string): FileKind | null {
  const match = /\.(docx|pdf)$/i.exec(name);
  return match ? (match[1].toLowerCase() as FileKind) : null;
}
