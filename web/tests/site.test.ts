import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test } from "vitest";
import { FAQ } from "@/lib/faq";
import { REFUNDS } from "@/lib/legal";
import { FOOTER, SITE_NAV } from "@/lib/nav";
import { needsLogin } from "@/lib/paths";

const pageFile = (group: string, href: string) =>
  fileURLToPath(new URL(`../app/(${group})${href}/page.tsx`, import.meta.url));

test("every link in the site header and footer opens a page that exists", () => {
  for (const { href } of [...SITE_NAV, ...FOOTER.flatMap((g) => g.links)]) {
    const group = needsLogin(href) ? "app" : "site";
    expect(existsSync(pageFile(group, href)), href).toBe(true);
  }
});

test("the header and footer lead to pricing, trust, refunds, privacy and terms", () => {
  const hrefs = [...SITE_NAV, ...FOOTER.flatMap((g) => g.links)].map((l) => l.href);
  for (const h of ["/pricing", "/trust", "/refunds", "/privacy", "/terms", "/contact"]) expect(hrefs).toContain(h);
});

test("questions and refund rules stay inside what the service promises (G1.1, G7)", () => {
  const all = [
    ...FAQ.flatMap((g) => [g.title, ...g.items.flatMap((i) => [i.q, i.a])]),
    ...REFUNDS.flatMap((s) => [s.title, ...s.body]),
  ].join("\n");
  expect(all).toMatch(/graded academic work/);
  expect(all).toMatch(/bKash number you paid from/);
  expect(all).toMatch(/StealthWriter/);
  expect(all).toMatch(/Anthropic/);
  expect(all).not.toMatch(/Turnitin|undetectable|bypass|100%/i);
});
