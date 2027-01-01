import { inflateRawSync } from "node:zlib";
import { UnreadableFile } from "@/lib/files";
import { proseWords } from "@/lib/text";

const MAX_XML_MB = 20; // a book of text is under 5 MB of XML
const MAX_TAGS = 1_000_000; // the reader keeps an object for each: a million need about 400 MB
const MAX_UNPACKED_MB = 300; // the worker refuses more (MAX_UNPACKED_MB in worker/docio.py)
const MB = 1024 * 1024;
const WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";

export type Parts = Map<string, Uint8Array>;

const LESS_THAN = 60; // "<"

/** The archive as mammoth reads it, with only the parts that openArchive() measured. A file may give its main
 * part any name, and mammoth would unpack that one without a limit. */
export function asArchive(parts: Parts) {
  return {
    exists: (name: string) => parts.has(name),
    read: async (name: string, encoding?: string) => {
      const bytes = parts.get(name);
      if (!bytes) throw new Error("no such part");
      return encoding ? new TextDecoder(encoding).decode(bytes) : bytes;
    },
  };
}

/** The XML parts of a Word file. Refuses a zip that unpacks to a huge size: a 10 MB file can hold
 * gigabytes. It reads the archive's table of contents, then unpacks each XML part no further than
 * the size it states, and counts the tags. Throws on a broken file. */
export function openArchive(bytes: Uint8Array): Parts {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const parts: Parts = new Map();
  let end = bytes.length - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error("no zip");
  let at = view.getUint32(end + 16, true);
  let total = 0;
  let xml = 0;
  let tags = 0;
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
      const raw = bytes.subarray(data, data + packed);
      const part = method === 8 ? inflateRawSync(raw, { maxOutputLength: Math.max(size, 1) }) : raw;
      for (let i = part.indexOf(LESS_THAN); i >= 0; i = part.indexOf(LESS_THAN, i + 1)) tags++;
      if (tags > MAX_TAGS) throw new UnreadableFile("This document is too large to open.");
      parts.set(name, part);
    }
    at += 46 + nameLength + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
  }
  if (total > MAX_UNPACKED_MB * MB) throw new UnreadableFile("This document is too large to open.");
  return parts;
}

// What a paragraph and its runs may hold when the worker rewrites it: NOT_PLAIN in worker/docio.py.
export const IN_PARAGRAPH = new Set(["w:pPr", "w:r", "w:proofErr", "w:bookmarkStart", "w:bookmarkEnd"]);
export const IN_RUN = new Set(["w:rPr", "w:t", "w:tab", "w:lastRenderedPageBreak"]);
const KEEP_STYLES = /^(heading|title|subtitle|caption|toc)/i; // KEEP_STYLES there

/** How many words the worker will rewrite: those in plain paragraphs of the body with 8 words or more (proseWords).
 * Tables, headings and paragraphs with a link, a footnote, a comment, a tracked change or a line break
 * come back as they are. The same rule as _kind() in worker/docio.py. Infinity: nobody can tell. */
export function rewrittenWords(parts: Parts): number {
  const main = part(parts, "wordprocessingml.document.main+xml");
  if (!main) return Infinity;
  const styles = styleNames(part(parts, "wordprocessingml.styles+xml") ?? parts.get("word/styles.xml"));
  const path: string[] = [];
  let p: { depth: number; plain: boolean; style: string; text: string } | null = null;
  let words = 0;
  let body = false;
  for (const { open, close, attrs, text } of walk(main)) {
    if (open) {
      const parent = path.at(-1);
      if (open === "w:body") body = true;
      if (!p && open === "w:p" && parent === "w:body") p = { depth: path.length, plain: true, style: "", text: "" };
      else if (p) {
        const level = path.length - p.depth;
        if ((level === 1 && !IN_PARAGRAPH.has(open)) || (level === 2 && parent === "w:r" && !IN_RUN.has(open))) p.plain = false;
        if (open === "w:pStyle" && parent === "w:pPr") p.style = attrs["w:val"] ?? "";
        if (open === "w:tab" && parent === "w:r") p.text += "\t";
      }
      path.push(open);
    } else if (text && p && path.at(-1) === "w:t") {
      p.text += text;
    }
    if (close) {
      path.pop();
      if (p && path.length === p.depth) {
        if (p.plain && !KEEP_STYLES.test(styles.get(p.style) ?? "")) words += proseWords(p.text);
        p = null;
      }
    }
  }
  return body ? words : Infinity;
}

/** The part with this content type. */
function part(parts: Parts, type: string): Uint8Array | undefined {
  for (const { open, attrs } of walk(parts.get("[Content_Types].xml"))) {
    if (open?.endsWith("Override") && attrs.ContentType?.endsWith(type)) return parts.get((attrs.PartName ?? "").slice(1));
  }
}

/** Style id -> name. Word translates the ids of its headings, but not the names. */
function styleNames(bytes: Uint8Array | undefined): Map<string, string> {
  const names = new Map<string, string>();
  let id = "";
  for (const { open, attrs } of walk(bytes)) {
    if (open === "w:style") id = attrs["w:styleId"] ?? "";
    if (open === "w:name" && id && !names.has(id)) names.set(id, attrs["w:val"] ?? "");
  }
  return names;
}

type Token = { open?: string; close?: boolean; attrs: Record<string, string>; text?: string };
const NAME = /<(\/?)([^\s/>]+)/y;
const ATTRIBUTE = /\s+([^\s=/>]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/y;
const END = /\s*(\/?)>/y;

/** XML, one tag or text after the other, in one pass. Whatever prefix the file has for Word's own
 * tags, here it is w. It stops at the first thing that is not XML. */
function* walk(bytes: Uint8Array | undefined): Generator<Token> {
  const xml = new TextDecoder().decode(bytes);
  const prefix = xml.match(new RegExp(`xmlns:([\\w.-]+)=["']${WORD}["']`))?.[1];
  const own = (name: string) => (prefix && name.startsWith(`${prefix}:`) ? `w:${name.slice(prefix.length + 1)}` : name);
  for (let at = 0; at < xml.length; ) {
    const start = xml.indexOf("<", at);
    if (start !== at) yield { text: xml.slice(at, start < 0 ? undefined : start), attrs: {} };
    if (start < 0) return;
    const [, stop] = [["<!--", "-->"], ["<?", "?>"], ["<!", ">"]].find(([mark]) => xml.startsWith(mark, start)) ?? [];
    if (stop) {
      const end = xml.indexOf(stop, start);
      if (end < 0) return;
      at = end + stop.length;
      continue;
    }
    NAME.lastIndex = start;
    const tag = NAME.exec(xml);
    if (!tag) return;
    at = NAME.lastIndex;
    const attrs: Record<string, string> = {};
    for (ATTRIBUTE.lastIndex = at; ; at = ATTRIBUTE.lastIndex) {
      const found = ATTRIBUTE.exec(xml);
      if (!found) break;
      attrs[own(found[1])] = found[2] ?? found[3];
    }
    END.lastIndex = at;
    const end = END.exec(xml);
    if (!end) return;
    at = END.lastIndex;
    yield tag[1] ? { close: true, attrs } : { open: own(tag[2]), close: end[1] === "/", attrs };
  }
}
