import { describe, expect, test } from "vitest";
import { kindOf } from "@/lib/files";
import { countWords, extractText } from "@/lib/words";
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
