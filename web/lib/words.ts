import { inflateRawSync } from "node:zlib";
import mammoth from "mammoth";
import { extractText as extractPdfText } from "unpdf";
import { countWords } from "@/lib/files";

export { countWords };

export type Kind = "docx" | "pdf" | "text";

/** A file we can't work on. The message is for the customer, before any payment. */
export class UnreadableFile extends Error {}

const BROKEN = "We couldn’t read this file. Save it again as .docx or .pdf and retry.";
/** The shortest paragraph the worker rewrites (MIN_WORDS in worker/docio.py). */
const MIN_PARAGRAPH = 8;
const MAX_XML_MB = 50; // a book of text is under 5 MB of XML
const MAX_UNPACKED_MB = 300; // the worker refuses more (MAX_UNPACKED_MB in worker/docio.py)
const MB = 1024 * 1024;

/** All the text in a file: body, headings and tables. Throws on a broken file. */
export async function extractText(bytes: Uint8Array, kind: Kind): Promise<string> {
  if (kind === "docx") return (await mammoth.extractRawText({ buffer: Buffer.from(bytes) })).value;
  // A copy: the PDF reader takes its bytes over, and the caller may still store them.
  if (kind === "pdf") return (await extractPdfText(bytes.slice(), { mergePages: true })).text;
  return new TextDecoder().decode(bytes);
}

/** The word count of a document we can work on. Throws UnreadableFile with the reason when we can't. */
export async function readDocument(bytes: Uint8Array, kind: Kind): Promise<number> {
  let text: string;
  let paragraphs = Infinity;
  try {
    if (kind === "docx") checkArchive(bytes);
    text = await extractText(bytes, kind);
    if (kind === "docx") paragraphs = await longParagraphs(bytes);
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
  if (paragraphs === 0 || words < MIN_PARAGRAPH) {
    throw new UnreadableFile(
      "There is nothing here that we would rewrite. Text in tables, headings and lines under 8 words stays as you wrote it.",
    );
  }
  return words;
}

/** Paragraphs the worker would rewrite: long enough, and not in a table or a heading. */
async function longParagraphs(bytes: Uint8Array): Promise<number> {
  const noPictures = mammoth.images.imgElement(async () => ({ src: "" }));
  let { value: html } = await mammoth.convertToHtml({ buffer: Buffer.from(bytes) }, { convertImage: noPictures });
  // Tables can stand inside tables: take the innermost ones out until none is left.
  for (let before = ""; before !== html; ) {
    before = html;
    html = html.replace(/<table>(?:(?!<table>)[\s\S])*?<\/table>/g, "");
  }
  const blocks = html.split(/<\/?(?:p|li|ul|ol|h[1-6])>/);
  return blocks.filter((b) => countWords(b.replace(/<[^>]*>/g, "")) >= MIN_PARAGRAPH).length;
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

/** Refuse a zip that unpacks to a huge size: a 10 MB file can hold gigabytes. Reads the archive's
 * table of contents, then unpacks each XML part no further than the size it states. */
function checkArchive(bytes: Uint8Array) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let end = bytes.length - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error("no zip");
  let at = view.getUint32(end + 16, true);
  let total = 0;
  let xml = 0;
  for (let left = view.getUint16(end + 10, true); left > 0; left--) {
    if (view.getUint32(at, true) !== 0x02014b50) throw new Error("broken zip");
    const method = view.getUint16(at + 10, true);
    const packed = view.getUint32(at + 20, true);
    const size = view.getUint32(at + 24, true);
    const nameLength = view.getUint16(at + 28, true);
    const name = new TextDecoder().decode(bytes.subarray(at + 46, at + 46 + nameLength));
    total += size;
    if (/\.(xml|rels)$/i.test(name)) {
      xml += size;
      if (xml > MAX_XML_MB * MB) throw new UnreadableFile("This document is too large to open.");
      const local = view.getUint32(at + 42, true);
      const data = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
      if (method === 8) inflateRawSync(bytes.subarray(data, data + packed), { maxOutputLength: Math.max(size, 1) });
    }
    at += 46 + nameLength + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
  }
  if (total > MAX_UNPACKED_MB * MB) throw new UnreadableFile("This document is too large to open.");
}
