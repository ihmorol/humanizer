import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test } from "vitest";
import { PRIVACY, TERMS, type Section } from "@/lib/legal";

const text = (sections: Section[]) => sections.flatMap((s) => [s.title, ...s.body]).join("\n");

// The worker's parity record: which fusion engines may touch customer text (G9.1).
const PARITY = fileURLToPath(new URL("../../worker/evals/parity.json", import.meta.url));
type ParityEntry = { engine: string; provider: string; passed: boolean };

test("the privacy policy says where documents go and when they are deleted", () => {
  const t = text(PRIVACY);
  expect(t).toMatch(/StealthWriter/);
  expect(t).toMatch(/Anthropic/);
  expect(t).toMatch(/deleted 14 days after/);
});

test("the privacy policy says what we email, through whom, and that the document stays out", () => {
  const t = text(PRIVACY);
  expect(t).toMatch(/email you about your order/);
  expect(t).toMatch(/Gmail/); // smtp_host in worker/config.toml: change both together
  expect(t).toMatch(/never hold your document/);
});

test("the privacy policy names every provider in the parity record", () => {
  // Only a passing entry lets an engine see customer text, so its provider must be named
  // before the pass is committed (G2.4).
  const record = JSON.parse(readFileSync(PARITY, "utf8")) as { entries: ParityEntry[] };
  expect(Array.isArray(record.entries)).toBe(true);
  const t = text(PRIVACY);
  const providers = [...new Set(record.entries.filter((e) => e.passed).map((e) => e.provider))];
  for (const provider of providers) {
    expect(t, `the privacy policy must name ${provider}`).toContain(provider);
  }
});

test("the terms limit the service to non-academic use", () => {
  const t = text(TERMS);
  expect(t).toMatch(/graded academic work/);
  expect(t).not.toMatch(/Turnitin/i);
});
