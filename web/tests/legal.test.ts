import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test } from "vitest";
import { FAQ } from "@/lib/faq";
import { PRIVACY, REFUNDS, TERMS, type Section } from "@/lib/legal";
import { PAY_DAYS } from "@/lib/orders";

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

test("the privacy policy says that the email address stays with the order record", () => {
  // It stands in the database and in the worker's daily list of orders (worker/queue.py).
  expect(text(PRIVACY)).toMatch(/keep the order record \([^)]*your email address[^)]*\)/);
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

test("the privacy policy names everyone who handles a file, and what each one does with it", () => {
  const t = text(PRIVACY);
  expect(t).toMatch(/Vercel[^.]*\. When you order, it opens your file there for a moment to count the words/); // web/lib/words.ts
  expect(t).toMatch(/Supabase/);
  expect(t).toMatch(/sign in with your Google account/);
  const trust = readFileSync(fileURLToPath(new URL("../app/(site)/trust/page.tsx", import.meta.url)), "utf8");
  for (const who of ["special humanizing model", "large language models", "cloud storage", "website host", "Google"]) {
    expect(trust).toMatch(new RegExp(`\\["[^"]*${who}"`));
  }
  expect(trust).toMatch(/counts the words/);
});

test("the pages say what the worker and the database really delete, and when", () => {
  const t = text(PRIVACY);
  expect(t).toMatch(/so is the file’s name/); // order_changed() in the last migration
  expect(t).toMatch(/without finishing the order is deleted within 15 days/); // _abandoned() looks once a day
});

test("the 14 days are ours: the outside services follow their own rules, and we say so", () => {
  expect(text(PRIVACY)).toMatch(/StealthWriter and Anthropic follow their own rules[^\n]*We can’t delete it there/);
  const trust = readFileSync(fileURLToPath(new URL("../app/(site)/trust/page.tsx", import.meta.url)), "utf8");
  expect(trust.replace(/\s+/g, " ")).toMatch(/The companies behind the models may keep the text longer than we do/);
  expect(FAQ.flatMap((g) => g.items).find((i) => i.q === "How long do you keep it?")!.a).toMatch(/follow their own rules/);
});

test("the payment window and the rule for the file after a refund are the ones in the code", () => {
  expect(text(TERMS)).toContain(`within ${PAY_DAYS} days`);
  expect(FAQ.flatMap((g) => g.items).find((i) => i.q === "How do I pay?")!.a).toContain(`${PAY_DAYS} days`);
  const refunds = text(REFUNDS);
  expect(refunds).toMatch(/After a full refund there is no file to download/);
  expect(refunds).toMatch(/refund a part of the price after the delivery, you keep the file/);
});

test("the price counts words that come back unchanged, and we say so before the order", () => {
  expect(text(TERMS)).toMatch(/tables count too, although they come back as you wrote them/);
  const a = FAQ.flatMap((g) => g.items).find((i) => i.q === "Which words count for the price?")!.a;
  expect(a).toMatch(/tables count too/);
  expect(a).toMatch(/your order page says so before you pay/); // keptNote() in lib/orders.ts
});

test("the terms limit the service to non-academic use", () => {
  const t = text(TERMS);
  expect(t).toMatch(/graded academic work/);
  expect(t).not.toMatch(/Turnitin/i);
});
