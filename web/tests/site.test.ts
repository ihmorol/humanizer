import { existsSync, readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test } from "vitest";
import robots from "@/app/robots";
import sitemap from "@/app/sitemap";
import { FAQ } from "@/lib/faq";
import { REFUNDS, TERMS } from "@/lib/legal";
import { FOOTER, SITE_NAV } from "@/lib/nav";
import { needsLogin } from "@/lib/paths";
import nextConfig from "@/next.config";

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
  expect(all).not.toMatch(/Turnitin|undetectable|bypass|100%/i);
});

test("what a customer reads describes the method and names no AI tool; only the privacy policy does (G2.4)", () => {
  const TOOLS = /stealth ?writer|claude|anthropic|openai|codex|\bgpt/i;
  const web = fileURLToPath(new URL("../", import.meta.url));
  const files = ["app", "lib"].flatMap((d) =>
    readdirSync(`${web}${d}`, { recursive: true, encoding: "utf8" }).map((f) => `${d}/${f.replaceAll("\\", "/")}`),
  );
  // The admin pages are for the operator. lib/legal.ts holds the privacy policy, so its other two texts are checked below.
  const read = files.filter((f) => /\.tsx?$/.test(f) && !f.startsWith("app/(app)/admin/") && f !== "lib/legal.ts");
  expect(read.length).toBeGreaterThan(40);
  for (const f of read) expect(readFileSync(`${web}${f}`, "utf8"), f).not.toMatch(TOOLS);
  expect(JSON.stringify([TERMS, REFUNDS])).not.toMatch(TOOLS);
});

test("the pages say that outside companies run the models, and where their names are", () => {
  const how = readFileSync(pageFile("site", "/how-it-works"), "utf8");
  expect(how).toMatch(/a mix of frontier large language models and a special model made to humanize text/);
  const sees = FAQ.flatMap((g) => g.items).find((i) => i.q === "Who sees my document?")!.a;
  expect(sees).toMatch(/Outside companies run these models, and our privacy policy names them/);
});

test("the sitemap lists every public page and no private one", () => {
  const folders = readdirSync(fileURLToPath(new URL("../app/(site)/", import.meta.url)), { withFileTypes: true });
  const pages = ["/", ...folders.filter((f) => f.isDirectory()).map((f) => `/${f.name}`)];
  const listed = sitemap().map((e) => new URL(e.url).pathname);
  expect(listed.sort()).toEqual(pages.sort());
  expect(listed.some(needsLogin)).toBe(false);
});

test("search engines are kept out of the signed-in pages", () => {
  const { rules, sitemap: map } = robots();
  const { disallow } = rules as { disallow: string[] };
  for (const path of ["/new", "/orders", "/admin"]) {
    expect(needsLogin(path)).toBe(true);
    expect(disallow).toContain(path);
  }
  expect(map).toMatch(/^https?:.*\/sitemap\.xml$/);
});

test("no other site can frame ours or take our forms, and links out don't leak order pages", async () => {
  const [{ source, headers }] = await nextConfig.headers!();
  expect(source).toBe("/:path*");
  expect(Object.fromEntries(headers.map((h) => [h.key, h.value]))).toMatchObject({
    "Content-Security-Policy": "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
  });
});

test("every admin page checks for itself that an admin asks", () => {
  // Next renders a page beside its layout, so a check in the layout alone still sends the page's content.
  const root = fileURLToPath(new URL("../app/(app)/admin/", import.meta.url));
  const pages = readdirSync(root, { recursive: true, encoding: "utf8" }).filter((f) => f.endsWith("page.tsx"));
  expect(pages.length).toBeGreaterThanOrEqual(3);
  for (const page of pages) expect(readFileSync(`${root}${page}`, "utf8"), page).toMatch(/await requireAdmin\(\);/);
  // The one admin action that uses the secret key itself, not a database function that checks.
  expect(readFileSync(`${root}actions.ts`, "utf8")).toMatch(/function startCorrection[\s\S]{0,160}await requireAdmin\(\);/);
});

test("the development server doesn't print what somebody pastes into an order (G2.2)", () => {
  expect(nextConfig.logging).toMatchObject({ serverFunctions: false });
});
