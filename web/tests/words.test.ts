import { strToU8, unzipSync, zipSync } from "fflate";
import { describe, expect, test } from "vitest";
import { kindOf } from "@/lib/files";
import { countWords, extractText, readDocument, UnreadableFile } from "@/lib/words";
import { makeDocx, makePdf } from "./helpers/files";

const PARAGRAPHS = ["Quarterly revenue rose by twelve percent.", "Costs fell."];

describe("countWords", () => {
  test("counts runs of non-space characters, like the worker", () => {
    expect(countWords("Revenue rose 12% in Q3 — costs fell.")).toBe(8);
    expect(countWords("  one\ttwo\n\nthree  ")).toBe(3);
    expect(countWords("")).toBe(0);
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
    expect(await readDocument(makeDocx(["Report", LONG]), "docx")).toBe(18);
    expect(await readDocument(makePdf([LONG]), "pdf")).toBe(17);
    expect(await readDocument(text(LONG), "text")).toBe(17);
  });

  test("refuses a Word file whose text stands only in tables, headings and short lines", async () => {
    // The worker keeps those as they are, so the customer would pay for nothing.
    const cell = `<w:tbl><w:tr><w:tc><w:p><w:r><w:t>${LONG}</w:t></w:r></w:p></w:tc></w:tr></w:tbl>`;
    const files = unzipSync(makeDocx(["Report", "Prepared by Ana"]));
    const xml = new TextDecoder().decode(files["word/document.xml"]).replace("</w:body>", `${cell}</w:body>`);
    expect(await refusal(zipSync({ ...files, "word/document.xml": strToU8(xml) }), "docx")).toMatch(/tables/);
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
    expect(await readDocument(text(`${LONG} The shop in ঢাকা sold 1,200 units for ৳500 each in the first week of the year.`), "text")).toBe(34);
  });

  test("refuses a small archive that unpacks to a huge size", async () => {
    const files = unzipSync(makeDocx([LONG]));
    const huge = new Uint8Array(60 * 1024 * 1024).fill(32);
    const bomb = zipSync({ ...files, "word/styles.xml": huge });
    expect(bomb.length).toBeLessThan(200_000);
    expect(await refusal(bomb, "docx")).toMatch(/too large/);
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
