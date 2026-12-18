import { describe, expect, test } from "vitest";
import { kindOf, MAX_UPLOADS_PER_DAY, overUploadLimit } from "@/lib/files";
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

describe("overUploadLimit", () => {
  const now = new Date("2026-12-18T12:00:00Z");
  const at = (hoursAgo: number) => ({ created_at: new Date(now.getTime() - hoursAgo * 3_600_000).toISOString() });

  test("allows uploads until the daily limit is reached", () => {
    expect(overUploadLimit([], now)).toBe(false);
    expect(overUploadLimit(Array.from({ length: MAX_UPLOADS_PER_DAY - 1 }, () => at(1)), now)).toBe(false);
    expect(overUploadLimit(Array.from({ length: MAX_UPLOADS_PER_DAY }, () => at(1)), now)).toBe(true);
  });

  test("counts only the last 24 hours, and skips entries with no date", () => {
    const old = Array.from({ length: MAX_UPLOADS_PER_DAY }, () => at(25));
    expect(overUploadLimit([...old, at(2), { created_at: null }, {}], now)).toBe(false);
  });
});
