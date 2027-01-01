import mammoth from "mammoth";
import { extractText as extractPdfText } from "unpdf";
import { asArchive, openArchive, rewrittenWords } from "@/lib/docx";
import { countWords, UnreadableFile } from "@/lib/files";
import { hasSpaces, MIN_PARAGRAPH, paragraphsFromText, proseWords } from "@/lib/text";

export { countWords, UnreadableFile };

export type Kind = "docx" | "pdf" | "text";

const BROKEN = "We couldn’t read this file. Save it again as .docx or .pdf and retry.";

/** All the text in a file: body, headings and tables. Throws on a broken file. */
export async function extractText(bytes: Uint8Array, kind: Kind, parts = kind === "docx" ? openArchive(bytes) : null): Promise<string> {
  if (parts) {
    // mammoth takes an open archive as `file` (lib/unzip.js). Its types don't say so.
    return (await mammoth.extractRawText({ file: asArchive(parts) } as unknown as { buffer: Buffer })).value;
  }
  // A copy: the PDF reader takes its bytes over, and the caller may still store them.
  if (kind === "pdf") return (await extractPdfText(bytes.slice(), { mergePages: true })).text;
  return new TextDecoder().decode(bytes);
}

/** All the words of a document we can work on, and how many of them come back as they are. That is
 * known for a Word file only. Throws UnreadableFile with the reason when we can't work on it. */
export async function readDocument(bytes: Uint8Array, kind: Kind): Promise<{ words: number; kept: number }> {
  let text: string;
  let rewritten = Infinity;
  try {
    const parts = kind === "docx" ? openArchive(bytes) : null;
    text = await extractText(bytes, kind, parts);
    if (parts) rewritten = rewrittenWords(parts);
  } catch (err) {
    if (err instanceof UnreadableFile) throw err;
    if ((err as Error)?.name === "PasswordException") {
      throw new UnreadableFile("This PDF is locked with a password. Save a copy without the password, or paste the text.");
    }
    throw new UnreadableFile(BROKEN);
  }
  const words = countWords(text);
  if (words === 0) {
    throw new UnreadableFile(
      kind === "pdf"
        ? "This PDF holds only pictures of the pages, so there is no text to read. Send the Word file, or paste the text."
        : "We found no text in this document.",
    );
  }
  if (!looksEnglish(text)) throw new UnreadableFile("We can only work on English text for now.");
  if (!hasSpaces(text)) {
    throw new UnreadableFile(
      "Much of this text has no spaces between the words, so we can’t count them. Add the spaces, or send the Word file if you have one.",
    );
  }
  const nothing = kind === "text" && paragraphsFromText(text).every((p) => proseWords(p) === 0);
  if (rewritten === 0 || words < MIN_PARAGRAPH || nothing) {
    throw new UnreadableFile(
      "There is nothing here that we would rewrite. Text in tables, headings and lines under 8 words stays as you wrote it, and so does a paragraph with a link, a footnote, a comment or a tracked change. In Word, accept the changes and remove the comments, then try again.",
    );
  }
  return { words, kept: Math.max(0, words - rewritten) };
}

const COMMON =
  "the of and to in is for that with on as be are this by from or an we it at was will our your you has have not their its which can all";
const COMMON_WORDS = new Set(COMMON.split(" "));

/** Is this English? Most letters are Latin, and about every third word of English prose is one of
 * the common words above. Text in another language has almost none of them. */
function looksEnglish(text: string): boolean {
  const letters = text.match(/\p{L}/gu)?.length ?? 0;
  const latin = text.match(/[A-Za-z]/g)?.length ?? 0;
  if (latin < 0.7 * letters) return false;
  const words = text.toLowerCase().match(/[\p{L}’']+/gu) ?? [];
  if (words.length < 40) return true; // too short to tell
  return words.filter((w) => COMMON_WORDS.has(w)).length >= 0.1 * words.length;
}
