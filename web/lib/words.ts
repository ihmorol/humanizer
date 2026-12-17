import mammoth from "mammoth";
import { extractText as extractPdfText } from "unpdf";

export { countWords } from "@/lib/files";

export type Kind = "docx" | "pdf" | "text";

/** All the text in a file: body, headings and tables. Throws on a broken file. */
export async function extractText(bytes: Uint8Array, kind: Kind): Promise<string> {
  if (kind === "docx") return (await mammoth.extractRawText({ buffer: Buffer.from(bytes) })).value;
  if (kind === "pdf") return (await extractPdfText(bytes, { mergePages: true })).text;
  return new TextDecoder().decode(bytes);
}
