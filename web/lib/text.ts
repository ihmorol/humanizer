/** What the worker rewrites, and how it finds the paragraphs of pasted text: the same rules as in worker/docio.py.
 * web/tests/fixtures/pasted.json holds examples that the tests of both sides read. Safe to import in the browser. */
import { countWords } from "@/lib/files";

/** The shortest paragraph the worker rewrites (MIN_WORDS there). */
export const MIN_PARAGRAPH = 8;
/** More characters than this many per word, and some on top, are no prose. */
export const CHARS_PER_WORD = 20;
export const CHARS_FREE = 2000;

/** A number or a bullet that somebody typed in front of the text (LEAD there). "A. Rahman" and "1.5 million" are none. */
const LEAD =
  /^\s*(?:[-*\u2022\u2013\u2014\u25aa\u25e6\u2023\u00b7]|\(?\d{1,3}[.)]|\(?[a-z][.)]|\([A-Z]\)|\(?[ivxIVX]{2,4}[.)]|\d{1,2}(?:\.\d{1,2})+\.?(?=\s+[A-Z("\u201c]))\s+(?=\S)/;
const ENDS = /[.!?:;]["'\u201d\u2019)]*$/;
/** Not allowed in a Word file, or not visible (HIDDEN in worker/pdftext.py). */
const HIDDEN = /[\x00-\x08\x0b-\x1f\x7f\u00ad\u200b\ufeff\ufffe\uffff]/g;

/** Do the words stand apart? Otherwise nobody can count them. */
export function hasSpaces(text: string): boolean {
  return text.replace(/\s+/g, "").length <= CHARS_PER_WORD * countWords(text) + CHARS_FREE;
}

/** The words of one paragraph that the worker rewrites: all behind a typed number, or none. */
export function proseWords(paragraph: string): number {
  const text = paragraph.replace(LEAD, "");
  const words = countWords(text);
  return words >= MIN_PARAGRAPH && hasSpaces(text) ? words : 0;
}

/** The width at which the text was wrapped, as in an email, or 0 when each line is a paragraph, as in text
 * pasted from Word (_wrap_width there). */
function wrapWidth(blocks: string[][]): number {
  const pairs = blocks.flatMap((lines) => lines.slice(1).map((b, i) => [lines[i], b])).filter(([, b]) => !LEAD.test(b));
  if (pairs.length === 0) return 0;
  const lengths = pairs.map(([a]) => a.length).sort((x, y) => x - y);
  const width = lengths[Math.ceil(0.9 * lengths.length) - 1];
  if (!(width >= 40 && width <= 120) && !(pairs.length === 1 && isLower(pairs[0][1]))) return 0;
  const full = pairs.filter(([a]) => a.length >= 0.6 * width);
  if (full.some(([a, b]) => isLower(b) && !ENDS.test(a))) return width;
  return full.filter(([a]) => !ENDS.test(a)).length * 2 >= full.length ? width : 0;
}

const isLower = (line: string) => /^\p{Ll}/u.test(line);

/** Is line b the rest of line a's paragraph? (_goes_on there) */
function goesOn(a: string, b: string, width: number): boolean {
  if (!width || LEAD.test(b)) return false;
  // A full stop at the end of a full line: the next word had no room.
  if (ENDS.test(a)) return a.length + 1 + b.split(/\s+/)[0].length > 0.9 * width;
  return isLower(b) || a.length >= 0.7 * width;
}

/** The paragraphs of plain text. A blank line always ends one. A single line break ends one too, unless the text
 * was wrapped at a fixed width (paragraphs_from_text there). */
export function paragraphsFromText(text: string): string[] {
  const clean = text.replace(/\r\n?|[\x0b\u2028]/g, "\n").replace(/[\x0c\u2029]/g, "\n\n").replace(HIDDEN, "");
  const blocks = clean.split(/\n\s*\n/).map((part) => part.split("\n").map((line) => line.trim()).filter(Boolean));
  const width = wrapWidth(blocks);
  const out: string[] = [];
  for (const lines of blocks) {
    lines.forEach((line, i) => {
      if (i > 0 && goesOn(lines[i - 1], line, width)) out[out.length - 1] += ` ${line}`;
      else out.push(line);
    });
  }
  return out.map((p) => p.replace(/\s+/g, " "));
}
