import mammoth from "mammoth";
import { extractText as extractPdfText } from "unpdf";

export type Kind = "docx" | "pdf" | "text";

/** Words as the worker counts them: runs of non-space characters. */
export function countWords(text: string): number {
  return text.match(/\S+/g)?.length ?? 0;
}

/** All the text in a file: body, headings and tables. Throws on a broken file. */
export async function extractText(bytes: Uint8Array, kind: Kind): Promise<string> {
  if (kind === "docx") return (await mammoth.extractRawText({ buffer: Buffer.from(bytes) })).value;
  if (kind === "pdf") return (await extractPdfText(bytes, { mergePages: true })).text;
  return new TextDecoder().decode(bytes);
}
