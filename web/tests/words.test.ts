import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { strToU8, unzipSync, zipSync } from "fflate";
import { describe, expect, test } from "vitest";
import { IN_PARAGRAPH, IN_RUN } from "@/lib/docx";
import { kindOf } from "@/lib/files";
import { CHARS_FREE, CHARS_PER_WORD, MIN_PARAGRAPH, paragraphsFromText } from "@/lib/text";
import { countWords, extractText, readDocument, UnreadableFile } from "@/lib/words";
import pasted from "./fixtures/pasted.json";
import { makeDocx, makePdf } from "./helpers/files";

const PARAGRAPHS = ["Quarterly revenue rose by twelve percent.", "Costs fell."];

describe("countWords", () => {
  test("counts runs of non-space characters, like the worker", () => {
    expect(countWords("Revenue rose 12% in Q3 — costs fell.")).toBe(8);
    expect(countWords("  one\ttwo\n\nthree  ")).toBe(3);
    expect(countWords("")).toBe(0);
    expect(countWords("Revenue\u200brose\u2060by")).toBe(3); // spaces that nobody sees
  });
});

describe("kindOf", () => {
  test("accepts .docx and .pdf in any case, nothing else", () => {
    expect(kindOf("Q3 Report.DOCX")).toBe("docx");
    expect(kindOf("proposal.final.pdf")).toBe("pdf");
    expect(kindOf("notes.doc")).toBeNull();
    expect(kindOf("docx")).toBeNull();
  });
});

describe("extractText", () => {
  test("reads every word of a DOCX", async () => {
    expect(countWords(await extractText(makeDocx(PARAGRAPHS), "docx"))).toBe(8);
  });

  test("reads every word of a PDF", async () => {
    expect(countWords(await extractText(makePdf(PARAGRAPHS), "pdf"))).toBe(8);
  });

  test("reads pasted text as UTF-8", async () => {
    expect(await extractText(new TextEncoder().encode("৳500 budget approved"), "text")).toBe("৳500 budget approved");
  });

  test("rejects a file that is not what its name says", async () => {
    await expect(extractText(new TextEncoder().encode("not a zip"), "docx")).rejects.toThrow();
  });
});

const LONG = "The quarterly report shows that revenue grew by twelve percent while costs stayed flat in the north.";
const text = (t: string) => new TextEncoder().encode(t);

/** A DOCX with these paragraphs, and after them this XML in the body. */
function withXml(paragraphs: string[], xml: string, more: Record<string, Uint8Array> = {}) {
  const files = unzipSync(makeDocx(paragraphs));
  const body = new TextDecoder().decode(files["word/document.xml"]).replace("</w:body>", `${xml}</w:body>`);
  return zipSync({ ...files, "word/document.xml": strToU8(body), ...more });
}
const run = (t: string) => `<w:r><w:t xml:space="preserve">${t}</w:t></w:r>`;
const TABLE = `<w:tbl><w:tr><w:tc><w:p>${run(LONG)}</w:p></w:tc></w:tr></w:tbl>`;
/** The worker leaves a paragraph with one of these as it is (NOT_PLAIN in worker/docio.py). */
const NOT_PLAIN: [string, string][] = [
  ["a link", `<w:p>${run(LONG)}<w:hyperlink w:anchor="x">${run("here")}</w:hyperlink></w:p>`],
  ["a footnote", `<w:p>${run(LONG)}<w:r><w:rPr><w:b/></w:rPr><w:footnoteReference w:id="1"/></w:r></w:p>`],
  ["a comment", `<w:p><w:commentRangeStart w:id="0"/>${run(LONG)}<w:commentRangeEnd w:id="0"/></w:p>`],
  ["a tracked change", `<w:p>${run(LONG)}<w:ins w:id="1" w:author="Ana">${run("and more")}</w:ins></w:p>`],
  ["a line break", `<w:p>${run(LONG)}<w:r><w:br/><w:t>and more</w:t></w:r></w:p>`],
  ["a field", `<w:p>${run(LONG)}<w:fldSimple w:instr="PAGE">${run("7")}</w:fldSimple></w:p>`],
  ["a content control around it", `<w:sdt><w:sdtContent><w:p>${run(LONG)}</w:p></w:sdtContent></w:sdt>`],
];

/** The message a customer gets for a file, before any payment. */
async function refusal(bytes: Uint8Array, kind: "docx" | "pdf" | "text") {
  const error = await readDocument(bytes, kind).then(
    () => null,
    (e) => e,
  );
  expect(error).toBeInstanceOf(UnreadableFile);
  return error.message as string;
}

describe("readDocument", () => {
  test("gives the word count of a document we can work on", async () => {
    expect((await readDocument(makeDocx(["Report", LONG]), "docx")).words).toBe(18);
    expect((await readDocument(makePdf([LONG]), "pdf")).words).toBe(17);
    expect((await readDocument(text(LONG), "text")).words).toBe(17);
  });

  test("counts the words of a Word file that come back as they are: headings, short lines and tables", async () => {
    expect(await readDocument(withXml(["Report", LONG], TABLE), "docx")).toEqual({ words: 35, kept: 18 });
    expect(await readDocument(makeDocx([LONG, LONG]), "docx")).toEqual({ words: 34, kept: 0 });
    // In a PDF or a paste only the worker can tell a table from the text.
    expect(await readDocument(text(`Report\n\n${LONG}`), "text")).toEqual({ words: 18, kept: 0 });
  });

  test.each(NOT_PLAIN)("the worker keeps a paragraph with %s, so its words count as kept", async (_, xml) => {
    const { words, kept } = await readDocument(withXml([LONG], xml), "docx");
    expect(words - kept).toBe(17); // only the plain paragraph is rewritten
    expect(kept).toBeGreaterThanOrEqual(17);
    expect(await refusal(withXml([], xml), "docx")).toMatch(/tracked change/);
  });

  test("the site and the worker have the same rule", () => {
    const worker = readFileSync(fileURLToPath(new URL("../../worker/docio.py", import.meta.url)), "utf8");
    const [inParagraph, inRun] = worker.match(/^NOT_PLAIN = [\s\S]*?\n\n/m)![0].split("./w:r/*");
    const names = (rule: string) => [...rule.matchAll(/self::(w:\w+)/g)].map((m) => m[1]).sort();
    expect([...IN_PARAGRAPH].sort()).toEqual(names(inParagraph));
    expect([...IN_RUN].sort()).toEqual(names(inRun));
    expect(worker).toMatch(new RegExp(`^MIN_WORDS = ${MIN_PARAGRAPH}$`, "m"));
    expect(worker).toContain('KEEP_STYLES = ("Heading", "Title", "Subtitle", "Caption", "TOC")');
  });

  test("what Word adds to a plain paragraph changes nothing", async () => {
    const plain = `<w:p w:rsidR="00A1"><w:pPr><w:spacing w:after="0"/><w:rPr><w:b/></w:rPr></w:pPr><w:proofErr w:type="spellStart"/>
      <w:bookmarkStart w:id="0" w:name="a>b"/><w:r><w:rPr><w:i/></w:rPr><w:lastRenderedPageBreak/><w:t>${LONG}</w:t><w:tab/></w:r><w:bookmarkEnd w:id="0"/></w:p>`;
    expect(await readDocument(withXml([], `<w:p/><!-- <w:p> -->${plain}`), "docx")).toEqual({ words: 17, kept: 0 });
  });

  test("a heading is known by the name of its style, in any language of Word", async () => {
    const styles = strToU8(`<w:styles xmlns:w="x"><w:style w:type="paragraph" w:styleId="berschrift1"><w:name w:val="heading 1"/></w:style>
      <w:style w:type="paragraph" w:styleId="Heading9x"><w:name w:val="Body text"/></w:style></w:styles>`);
    const styled = (id: string) => `<w:p><w:pPr><w:pStyle w:val="${id}"/></w:pPr>${run(LONG)}</w:p>`;
    const file = (id: string) => withXml([LONG], styled(id), { "word/styles.xml": styles });
    expect(await readDocument(file("berschrift1"), "docx")).toEqual({ words: 34, kept: 17 });
    expect(await readDocument(file("Heading9x"), "docx")).toEqual({ words: 34, kept: 0 });
  });

  test("a file from another program is taken, and nothing is said about kept words", async () => {
    // Its main part has another name, or its tags have another prefix. The worker reads both.
    const files = unzipSync(makeDocx([LONG]));
    const odd = new TextDecoder().decode(files["word/document.xml"]).replaceAll("w:", "ns0:").replace("xmlns:w=", "xmlns:ns0=");
    expect(await readDocument(zipSync({ ...files, "word/document.xml": strToU8(odd) }), "docx")).toEqual({ words: 17, kept: 0 });
  });

  test("refuses a Word file whose text stands only in tables, headings and short lines", async () => {
    // The worker keeps those as they are, so the customer would pay for nothing.
    expect(await refusal(withXml(["Report", "Prepared by Ana"], TABLE), "docx")).toMatch(/tables/);
  });

  // worker/tests/test_docio.py reads the same examples, so the site and the worker can't drift apart.
  test.each(pasted)("pasted text has the worker's paragraphs: $name", async ({ text: t, paragraphs, rewritten }) => {
    expect(paragraphsFromText(t)).toEqual(paragraphs);
    if (rewritten) expect((await readDocument(text(t), "text")).words).toBe(countWords(t));
    else expect(await refusal(text(t), "text")).toMatch(/lines under 8 words/);
  });

  test("a typed number does not make a short line long enough", async () => {
    expect(await refusal(makeDocx(["1. Send the signed offer to the client", "2) Ask the bank for the final letter"]), "docx")).toMatch(/nothing here/);
    expect(await readDocument(makeDocx([`1. ${LONG}`]), "docx")).toEqual({ words: 18, kept: 1 });
  });

  test("refuses text without spaces: its words can't be counted, so the price would be wrong", async () => {
    const glued = `This is the plan for the next year. ${LONG.replaceAll(" ", "\u00ad").repeat(30)}`;
    expect(await refusal(text(glued), "text")).toMatch(/no spaces/);
    expect(await refusal(text(`The plan for the year is in the list: ${"1,".repeat(5000)}`), "text")).toMatch(/no spaces/);
    // A few long web addresses are fine.
    const links = Array.from({ length: 12 }, (_, i) => `https://example.com/reports/2026/${"a".repeat(110)}/${i}`).join("\n");
    expect((await readDocument(text(`${LONG} ${LONG} ${LONG}\n\n${links}`), "text")).words).toBe(63);
    const worker = readFileSync(fileURLToPath(new URL("../../worker/docio.py", import.meta.url)), "utf8");
    expect(worker).toMatch(new RegExp(`^CHARS_PER_WORD, CHARS_FREE = ${CHARS_PER_WORD}, ${CHARS_FREE}$`, "m"));
  });

  test("refuses a locked PDF and a scan, and says what to do", async () => {
    expect(await refusal(makePdf([]), "pdf")).toMatch(/pictures.*Word file/);
    expect(await refusal(makePdf([LONG], { locked: true }), "pdf")).toMatch(/password/);
  });

  test("refuses a file that is not what its name says", async () => {
    expect(await refusal(text("not a zip"), "docx")).toMatch(/couldn’t read/);
    expect(await refusal(text("%PDF-1.4 nothing"), "pdf")).toMatch(/couldn’t read/);
  });

  test("refuses text in another language before anyone pays", async () => {
    expect(await refusal(text("আমাদের কোম্পানি এই বছর ভালো করেছে এবং আগামী বছর আরও ভালো করবে বলে আশা করছে।"), "text")).toMatch(/English/);
    const french =
      "Notre entreprise a connu une forte croissance cette année et les ventes ont augmenté dans toutes les régions du pays. ";
    expect(await refusal(text(french.repeat(3)), "text")).toMatch(/English/);
  });

  test("takes English with names, numbers and some Bangla in it", async () => {
    const mixed = text(`${LONG} The shop in ঢাকা sold 1,200 units for ৳500 each in the first week of the year.`);
    expect((await readDocument(mixed, "text")).words).toBe(34);
  });

  test("refuses a small archive that unpacks to a huge size", async () => {
    const files = unzipSync(makeDocx([LONG]));
    const huge = new Uint8Array(60 * 1024 * 1024).fill(32);
    const bomb = zipSync({ ...files, "word/styles.xml": huge });
    expect(bomb.length).toBeLessThan(200_000);
    expect(await refusal(bomb, "docx")).toMatch(/too large/);
  });

  test("refuses a small archive with millions of tags: each one costs memory", async () => {
    const bomb = withXml([LONG], "<w:p><w:r/></w:p>".repeat(350_000));
    expect(bomb.length).toBeLessThan(200_000);
    expect(await refusal(bomb, "docx")).toMatch(/too large/);
  });

  test("takes a long document in which every word has its own look", async () => {
    const word = (t: string) => `<w:r w:rsidRPr="00A1"><w:rPr><w:rFonts w:ascii="Arial"/><w:b/><w:color w:val="112233"/><w:sz w:val="22"/></w:rPr><w:t xml:space="preserve">${t} </w:t></w:r>`;
    const p = `<w:p>${LONG.split(" ").map(word).join("")}</w:p>`;
    expect(await readDocument(withXml([], p.repeat(1200)), "docx")).toEqual({ words: 20_400, kept: 0 });
  });

  test("the reader sees no part that was not measured", async () => {
    // A file may give its main part any name. Word calls it .xml, and only those parts are unpacked with a limit.
    const files = unzipSync(makeDocx([LONG]));
    const text = (name: string) => strToU8(new TextDecoder().decode(files[name]).replaceAll("word/document.xml", "word/document.bin"));
    const { "word/document.xml": main, ...rest } = files;
    const odd = zipSync({ ...rest, "[Content_Types].xml": text("[Content_Types].xml"), "_rels/.rels": text("_rels/.rels"), "word/document.bin": main });
    expect(await refusal(odd, "docx")).toMatch(/couldn’t read/);
  });

  test("refuses an archive that lies about its size", async () => {
    const files = unzipSync(makeDocx([LONG]));
    const bomb = zipSync({ ...files, "word/styles.xml": new Uint8Array(3 * 1024 * 1024).fill(32) });
    // Write 100 bytes as the unpacked size of every part in the archive's table of contents.
    const view = new DataView(bomb.buffer, bomb.byteOffset, bomb.byteLength);
    for (let i = 0; i < bomb.length - 4; i++) if (view.getUint32(i, true) === 0x02014b50) view.setUint32(i + 24, 100, true);
    expect(await refusal(bomb, "docx")).toMatch(/couldn’t read/);
  });
});
