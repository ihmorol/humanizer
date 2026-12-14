# Web Orders App (Plan 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A customer signs in with Google, uploads a DOCX/PDF or pastes text, sees the word count and price, pays by bKash and enters the TrxID, then downloads the humanized DOCX with its score; the operator checks payments, reviews results per chunk, and delivers or refunds.

**Architecture:** Next.js 16.5 App Router in `web/` on Vercel, Supabase for Postgres, Storage and Auth (Google only). Browsers only read the database, through row-level security. Every write is either the server inserting an order with the secret key after it has computed the price, or a security-definer Postgres function that checks who is calling (customer TrxID, admin payment check, deliver, refund, retry). Files live in private buckets and move only through signed URLs the server makes.

**Tech Stack:** Next.js 16.5.1 (Cache Components on, Turbopack, Tailwind 4.3), React 19.3, TypeScript 5, `@supabase/ssr` 0.12, `@supabase/supabase-js` 2.120, mammoth 1.13 (DOCX text), unpdf 3.1 (PDF text), Vitest 5.1, PGlite 0.6 (real Postgres in WASM for RLS tests, no Docker), fflate (test DOCX builder).

## Global Constraints

- Spec: `docs/SPEC.md`. Business professionals only: no student, assignment or Turnitin features or copy. The terms bar graded academic work.
- Branch `feat/web-orders-app`, one draft PR to `main`. Claude never merges. Every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Owner decisions (2026-12-14): the price counts **every word** in the file (headings and tables included), no breakdown shown; `price = ceil(words / 1000) × price_per_1000_bdt`; largest order **5,000 words** by default (admin setting `max_words`); **Partial refund** = part of the money back and **no file**; full refund = no file.
- Words are counted like the worker: runs of non-space characters (`\S+`).
- Ordering is closed until an admin sets a price above 0 and a bKash number.
- Google is the only sign-in. Admin = email listed in `public.admins` (lower case).
- The secret (service-role) key is only read in `lib/supabase/admin.ts`, which imports `server-only`. Never `NEXT_PUBLIC_`.
- Files: private buckets `inputs` and `outputs`, no storage policies. Uploads through signed upload URLs, downloads through signed URLs valid 60 s. Customer files deleted 14 days after `created_at` (Plan 3 does the deleting; the app shows the date).
- Next.js 16.5 is newer than most training data: read `web/node_modules/next/dist/docs/` before writing Next code (see `web/AGENTS.md`). With Cache Components, anything that reads `cookies()`, `params` or `searchParams` sits inside `<Suspense>`; `middleware.ts` is now `proxy.ts`.
- JSX text uses ’ (typographic apostrophe): `react/no-unescaped-entities` fails the lint on `'`.
- Tests: Vitest, plain fakes, no mocking libraries. Database tests run the real migration on PGlite with a small Supabase stub.

## Interfaces for Plan 3 (worker queue)

The worker uses the secret key (bypasses RLS) and only these columns:
- Claim: `update orders set status = 'processing' where id = $1 and status = 'paid'`.
- Input: `orders.input_path` in bucket `inputs`, `<user_id>/<uuid>.docx|.pdf|.txt` (`orders.kind` says which).
- Success: upload `result.docx` to bucket `outputs` at `<user_id>/<order_id>.docx`, then set `status = 'review'`, `output_path`, `score` (overall % human), `report` = the worker's `report.json` (`{words, score, chunks: [{chunk, words, best_round, score, below_target}]}`), adding to each chunk `checks`: the "Things to check" text from that chunk's `log.md`.
- Failure: `status = 'failed'`, `fail_reason` (login needed, StealthWriter limit, CAPTCHA, fusion error ...).
- Retention: delete both files 14 days after `created_at`, set `files_deleted_at`.
- `mark_paid` and `reject_payment` take `(order_id, trx)`: the TrxID the operator checked.
- Stuck orders: on start the worker resumes its own `processing` orders (story 17); an order left in `processing` has no admin exit in Plan 2.
- Retention also deletes `inputs/` objects older than 14 days that no order points to (uploads abandoned before pricing).
- The worker compares its own word count with `orders.words` and fails the order (`fail_reason`) when it is materially higher: the web app counts with mammoth/unpdf, the worker with python-docx/pypdf.
- `submit_trx` and `mark_paid` refuse orders whose `files_deleted_at` is set.

## File Structure

| File | Responsibility |
|---|---|
| `web/` (create-next-app 16.5.1) | `package.json`, `tsconfig.json`, `next.config.ts`, `eslint.config.mjs`, `AGENTS.md` kept as generated |
| `web/vitest.config.mts` | Test runner, `@/` alias |
| `web/.env.example` | Env names; copy to `.env.local` |
| `web/proxy.ts` | Refresh the Supabase session; send signed-out visitors on `/new`, `/orders`, `/admin` to `/login` |
| `web/lib/site.ts` | Site name, tagline, contact email |
| `web/lib/files.ts` | Accepted upload kinds, MIME types, size limit (browser-safe) |
| `web/lib/words.ts` | `countWords`, `extractText` (server: mammoth, unpdf) |
| `web/lib/settings.ts` | Settings type, read, validate, `isOpen` |
| `web/lib/orders.ts` | Order type, price, quote, labels, download rules, dates, error codes |
| `web/lib/paths.ts` | `needsLogin`, `safeNext`, `isOwnInputPath` |
| `web/lib/legal.ts` | Privacy and terms text |
| `web/lib/auth.ts` | `getUser`, `requireUser`, `isAdmin` (server) |
| `web/lib/supabase/server.ts`, `browser.ts`, `admin.ts` | Supabase clients: session (server), session (browser), secret key (server only) |
| `web/supabase/migrations/20261214120000_orders.sql` | Tables, RLS, order functions, buckets |
| `web/app/layout.tsx`, `globals.css`, `page.tsx`, `header.tsx`, `actions.ts`, `ui.tsx` | Shell, styles, home, account nav, sign out, shared bits |
| `web/app/login/`, `web/app/auth/callback/route.ts` | Google sign-in |
| `web/app/new/` | Upload or paste → price → order |
| `web/app/orders/` | My orders, order page with bKash payment and TrxID, download route |
| `web/app/admin/` | Admin gate, queues, order review, settings |
| `web/app/privacy/page.tsx`, `web/app/terms/page.tsx` | Legal pages |
| `web/tests/` | `*.test.ts`; `helpers/files.ts` (DOCX/PDF builders), `helpers/db.ts` + `helpers/supabase-stub.sql` (PGlite) |
| `web/README.md` | Commands and the owner's one-time setup |
| `.github/workflows/ci.yml`, `.github/dependabot.yml`, `CLAUDE.md` | CI `web` job, npm updates, project notes |

---

### Task 1: Scaffold, word counting, CI job

**Files:**
- Create: `web/` (create-next-app), `web/vitest.config.mts`, `web/lib/site.ts`, `web/lib/files.ts`, `web/lib/words.ts`, `web/tests/helpers/files.ts`, `web/tests/words.test.ts`
- Modify: `web/.gitignore`, `web/package.json`, `web/app/layout.tsx`, `web/app/page.tsx`, `web/app/globals.css`, `.github/workflows/ci.yml`, `.github/dependabot.yml`
- Delete: `web/README.md`, `web/public/{file,globe,next,vercel,window}.svg`

**Interfaces:**
- Produces: `countWords(text: string): number`; `extractText(bytes: Uint8Array, kind: Kind): Promise<string>` with `type Kind = "docx" | "pdf" | "text"` (from `lib/words.ts`, server only); `kindOf(name: string): FileKind | null`, `type FileKind = "docx" | "pdf"`, `MIME: Record<FileKind | "text", string>`, `MAX_FILE_MB = 10` (from `lib/files.ts`); `SITE = { name, tagline, contact }`; CSS classes `.btn .btn-quiet .input .card .notice .error`; test helpers `makeDocx(paragraphs: string[]): Uint8Array`, `makePdf(lines: string[]): Uint8Array`.

- [ ] **Step 1: Scaffold the app (from the repo root)**

```bash
npx --yes create-next-app@16.5.1 web --ts --tailwind --eslint --app --no-src-dir --import-alias "@/*" --use-npm --no-react-compiler --disable-git --no-agent-feedback --yes
cd web
npm install @supabase/ssr@^0.12.7 @supabase/supabase-js@^2.120.0 mammoth@^1.13.1 unpdf@^3.1.0 server-only@^0.0.1
npm install -D @types/node@^24 vitest@^5.1.2 @electric-sql/pglite@^0.6.3 fflate@^0.8.4
rm README.md public/file.svg public/globe.svg public/next.svg public/vercel.svg public/window.svg
```

`@types/node@^24` replaces the generated `^20`: Vitest 5 needs 22+. Keep the generated `next.config.ts` (Cache Components, Partial Prefetching, Tailwind loader), `tsconfig.json`, `eslint.config.mjs` and `AGENTS.md` as they are.

- [ ] **Step 2: Test script, env file rule, Vitest config**

In `web/package.json` add to `"scripts"`: `"test": "vitest run"`.

In `web/.gitignore`, under `.env*`, add the line `!.env.example` (this file overrides the root `.gitignore`).

`web/vitest.config.mts`:

```ts
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    alias: [{ find: /^@\//, replacement: fileURLToPath(new URL("./", import.meta.url)) }],
  },
  test: {
    environment: "node",
    include: ["tests/**/*.test.ts"],
    testTimeout: 20_000,
    hookTimeout: 30_000,
  },
});
```

- [ ] **Step 3: Write the test DOCX and PDF builders**

`web/tests/helpers/files.ts`:

```ts
import { strToU8, zipSync } from "fflate";

/** The smallest DOCX Word and mammoth accept: one plain paragraph per string. */
export function makeDocx(paragraphs: string[]): Uint8Array {
  const body = paragraphs
    .map((p) => `<w:p><w:r><w:t xml:space="preserve">${p}</w:t></w:r></w:p>`)
    .join("");
  return zipSync({
    "[Content_Types].xml": strToU8(
      '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
    ),
    "_rels/.rels": strToU8(
      '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
    ),
    "word/document.xml": strToU8(
      `<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>${body}</w:body></w:document>`,
    ),
  });
}

/** A one-page PDF with one line of Helvetica text per string (ASCII only). */
export function makePdf(lines: string[]): Uint8Array {
  const content = lines.map((l, i) => `BT /F1 12 Tf 72 ${720 - i * 20} Td (${l}) Tj ET`).join("\n");
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let pdf = "%PDF-1.4\n";
  const offsets: number[] = [];
  objects.forEach((o, i) => {
    offsets.push(pdf.length);
    pdf += `${i + 1} 0 obj\n${o}\nendobj\n`;
  });
  const xref = pdf.length;
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  pdf += offsets.map((n) => `${String(n).padStart(10, "0")} 00000 n \n`).join("");
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return new TextEncoder().encode(pdf);
}
```

- [ ] **Step 4: Write the failing tests**

`web/tests/words.test.ts`:

```ts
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
```

- [ ] **Step 5: Run the tests to see them fail**

Run (in `web/`): `npm test`
Expected: FAIL, `Failed to resolve import "@/lib/files"`.

- [ ] **Step 6: Write the modules**

`web/lib/files.ts`:

```ts
/** What customers may upload. Safe to import in the browser. */
export type FileKind = "docx" | "pdf";

export const MAX_FILE_MB = 10;

export const MIME: Record<FileKind | "text", string> = {
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  pdf: "application/pdf",
  text: "text/plain",
};

export function kindOf(name: string): FileKind | null {
  const match = /\.(docx|pdf)$/i.exec(name);
  return match ? (match[1].toLowerCase() as FileKind) : null;
}
```

`web/lib/words.ts`:

```ts
import mammoth from "mammoth";
import { extractText as extractPdfText } from "unpdf";

export type Kind = "docx" | "pdf" | "text";

/** Words as the worker counts them: runs of non-space characters. */
export function countWords(text: string): number {
  return text.match(/\S+/g)?.length ?? 0;
}

/** All the text in a file: body, headings and tables. Throws on a broken file. */
export async function extractText(bytes: Uint8Array, kind: Kind): Promise<string> {
  if (kind === "docx") return (await mammoth.extractRawText({ buffer: Buffer.from(bytes) })).value;
  if (kind === "pdf") return (await extractPdfText(bytes, { mergePages: true })).text;
  return new TextDecoder().decode(bytes);
}
```

`web/lib/site.ts`:

```ts
export const SITE = {
  // Working name until the brand is chosen (docs/SPEC.md). Rename here.
  name: "Humanizer",
  tagline: "Business documents humanized, with every number, name and term intact.",
  contact: process.env.NEXT_PUBLIC_CONTACT_EMAIL ?? "",
};
```

- [ ] **Step 7: Run the tests to see them pass**

Run: `npm test`
Expected: PASS, 6 tests.

- [ ] **Step 8: Replace the template shell, styles and home page**

`web/app/globals.css`:

```css
@import "tailwindcss";

@layer components {
  .btn {
    @apply inline-flex items-center justify-center rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-zinc-900 disabled:opacity-50;
  }
  .btn-quiet {
    @apply inline-flex items-center justify-center rounded-md border border-zinc-300 bg-white px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-zinc-900 disabled:opacity-50;
  }
  .input {
    @apply w-full rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm focus:border-zinc-900 focus:ring-1 focus:ring-zinc-900 focus:outline-none;
  }
  .card {
    @apply rounded-lg border border-zinc-200 bg-white p-6;
  }
  .notice {
    @apply rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-950;
  }
  .error {
    @apply rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-900;
  }
}
```

`web/app/layout.tsx`:

```tsx
import type { Metadata } from "next";
import Link from "next/link";
import { SITE } from "@/lib/site";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: SITE.name, template: `%s · ${SITE.name}` },
  description: SITE.tagline,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col bg-zinc-50 text-zinc-900 antialiased">
        <header className="border-b border-zinc-200 bg-white">
          <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-4 py-3">
            <Link href="/" className="font-semibold">
              {SITE.name}
            </Link>
          </div>
        </header>
        <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-10">{children}</main>
        <footer className="border-t border-zinc-200 bg-white">
          <div className="mx-auto flex max-w-4xl flex-wrap gap-4 px-4 py-4 text-sm text-zinc-600">
            <Link href="/privacy">Privacy</Link>
            <Link href="/terms">Terms</Link>
            {SITE.contact && <a href={`mailto:${SITE.contact}`}>{SITE.contact}</a>}
          </div>
        </footer>
      </body>
    </html>
  );
}
```

`web/app/page.tsx`:

```tsx
import Link from "next/link";

const STEPS = [
  ["Upload", "A DOCX, a PDF, or pasted text. You see the word count and the price before you pay."],
  ["Pay by bKash", "Send the amount and enter your TrxID. We confirm it by hand."],
  ["Download", "Within 24 hours, as a DOCX, with its human score. Your files are deleted after 14 days."],
] as const;

export default function Home() {
  return (
    <div className="space-y-10">
      <section className="space-y-4">
        <h1 className="max-w-2xl text-3xl font-semibold tracking-tight">
          Your document, humanized. Every number and name intact.
        </h1>
        <p className="max-w-2xl text-lg text-zinc-700">
          Send us a report, proposal or email written with AI help. We rewrite it to read naturally, check every
          figure, name and term against your original, and send back the same document with its headings, tables
          and styles.
        </p>
        <Link href="/new" className="btn">
          Start an order
        </Link>
      </section>
      <section className="grid gap-4 sm:grid-cols-3">
        {STEPS.map(([title, text]) => (
          <div key={title} className="card">
            <h2 className="font-medium">{title}</h2>
            <p className="mt-2 text-sm text-zinc-600">{text}</p>
          </div>
        ))}
      </section>
      <p className="text-sm text-zinc-600">
        For business writing only: reports, proposals, letters and emails. Not for coursework or other graded
        academic work. See the{" "}
        <Link href="/terms" className="underline">
          terms
        </Link>
        .
      </p>
    </div>
  );
}
```

- [ ] **Step 9: Add the `web` CI job and npm updates**

Append to `.github/workflows/ci.yml` under `jobs:` (same indent as `test:`):

```yaml
  web:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    defaults:
      run:
        working-directory: web
    env:
      # Placeholders: the build never calls Supabase.
      NEXT_PUBLIC_SUPABASE_URL: http://localhost:54321
      NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: ci-placeholder
      SUPABASE_SECRET_KEY: ci-placeholder
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-node@v7
        with:
          node-version: 24
          cache: npm
          cache-dependency-path: web/package-lock.json
      - run: npm ci
      - run: npm run lint
      - run: npm test
      - run: npm run build
```

Append to `.github/dependabot.yml` under `updates:`:

```yaml
  - package-ecosystem: npm
    directory: /web
    schedule:
      interval: monthly
```

- [ ] **Step 10: Check lint and build**

Run (in `web/`): `npm run lint && npm run build`
Expected: no lint errors; build lists `/` as static.

- [ ] **Step 11: Commit and push**

```bash
git add web .github
git commit -m "feat(web): Next.js app scaffold, word counting, CI web job

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

### Task 2: Settings, price and order logic

**Files:**
- Create: `web/lib/settings.ts`, `web/lib/orders.ts`, `web/tests/settings.test.ts`, `web/tests/orders.test.ts`

**Interfaces:**
- Consumes: nothing.
- Produces (`lib/settings.ts`): `type Settings = { price_per_1000_bdt: number; max_words: number; bkash_number: string }`; `SETTING_KEYS`; `toSettings(rows: { key: string; value: unknown }[]): Settings`; `getSettings(db: SupabaseClient): Promise<Settings>`; `isOpen(s: Settings): boolean`.
- Produces (`lib/orders.ts`): `type Status`, `type ChunkReport`, `type Report`, `type Order` (one `orders` row); `RETENTION_DAYS = 14`; `priceBdt(words, per1000): number`; `type Quote = { words: number; price: number } | { error: string }`; `quote(words: number, s: Settings): Quote`; `orderCode(id): string`; `statusLabel(o): string`; `filesDeletedOn(createdAt: string): Date`; `num(n): string`; `taka(n): string`; `formatDate(d: string | Date): string`; `ERRORS`, `type ErrorCode`, `errorCode(e: { message: string; code?: string }): ErrorCode`, `errorMessage(code: unknown): string | null`.

- [ ] **Step 1: Write the failing tests**

`web/tests/settings.test.ts`:

```ts
import { expect, test } from "vitest";
import { isOpen, toSettings } from "@/lib/settings";

test("settings rows become typed settings; missing ones are closed defaults", () => {
  expect(
    toSettings([
      { key: "price_per_1000_bdt", value: 500 },
      { key: "max_words", value: 5000 },
      { key: "bkash_number", value: "01712345678" },
    ]),
  ).toEqual({ price_per_1000_bdt: 500, max_words: 5000, bkash_number: "01712345678" });
  expect(toSettings([])).toEqual({ price_per_1000_bdt: 0, max_words: 0, bkash_number: "" });
});

test("ordering is open only with a price and a bKash number", () => {
  expect(isOpen({ price_per_1000_bdt: 500, max_words: 5000, bkash_number: "01712345678" })).toBe(true);
  expect(isOpen({ price_per_1000_bdt: 0, max_words: 5000, bkash_number: "01712345678" })).toBe(false);
  expect(isOpen({ price_per_1000_bdt: 500, max_words: 5000, bkash_number: "" })).toBe(false);
});
```

`web/tests/orders.test.ts`:

```ts
import { describe, expect, test } from "vitest";
import {
  errorCode,
  errorMessage,
  filesDeletedOn,
  formatDate,
  orderCode,
  priceBdt,
  quote,
  statusLabel,
  taka,
  type Order,
  type Status,
} from "@/lib/orders";
import type { Settings } from "@/lib/settings";

const OPEN: Settings = { price_per_1000_bdt: 500, max_words: 5000, bkash_number: "01712345678" };

describe("price", () => {
  test("is charged per started 1,000 words", () => {
    expect(priceBdt(1, 500)).toBe(500);
    expect(priceBdt(1000, 500)).toBe(500);
    expect(priceBdt(1001, 500)).toBe(1000);
    expect(priceBdt(5000, 500)).toBe(2500);
  });

  test("a quote prices a document within the limit", () => {
    expect(quote(1200, OPEN)).toEqual({ words: 1200, price: 1000 });
    expect(quote(5000, OPEN)).toEqual({ words: 5000, price: 2500 });
  });

  test("a quote refuses an empty document, one over the limit, and a closed shop", () => {
    expect(quote(0, OPEN)).toEqual({ error: expect.stringMatching(/no text/) });
    expect(quote(5001, OPEN)).toEqual({ error: expect.stringMatching(/5,001 words.*5,000 words/) });
    expect(quote(1200, { ...OPEN, price_per_1000_bdt: 0 })).toEqual({ error: expect.stringMatching(/not open/) });
  });
});

describe("display", () => {
  test("the order code is the id's first 8 characters in capitals", () => {
    expect(orderCode("a1b2c3d4-0000-4000-8000-000000000001")).toBe("A1B2C3D4");
  });

  test("customers see plain statuses; a failed order still reads as processing", () => {
    const label = (status: Status, extra: Partial<Pick<Order, "trx_id" | "refund_bdt">> = {}) =>
      statusLabel({ status, trx_id: null, refund_bdt: null, ...extra });
    expect(label("awaiting_payment")).toBe("Awaiting payment");
    expect(label("awaiting_payment", { trx_id: "8N7A6D5E4C" })).toBe("Checking payment");
    expect(label("paid")).toBe("Paid, in queue");
    expect(label("processing")).toBe("Processing");
    expect(label("failed")).toBe("Processing");
    expect(label("review")).toBe("In review");
    expect(label("delivered")).toBe("Delivered");
    expect(label("refunded")).toBe("Refunded");
    expect(label("partially_refunded", { refund_bdt: 400 })).toBe("Partly refunded (৳400)");
  });

  test("files are deleted 14 days after the order", () => {
    expect(filesDeletedOn("2026-12-14T10:00:00Z").toISOString()).toBe("2026-12-28T10:00:00.000Z");
  });

  test("dates are shown in Dhaka time, amounts in taka", () => {
    expect(formatDate("2026-12-14T20:00:00Z")).toBe("15 Dec 2026");
    expect(taka(12500)).toBe("৳12,500");
  });
});

describe("errors", () => {
  test("database errors become fixed codes", () => {
    expect(errorCode({ message: "invalid_trx" })).toBe("invalid_trx");
    expect(errorCode({ message: "duplicate key value violates unique constraint", code: "23505" })).toBe("trx_used");
    expect(errorCode({ message: "something else" })).toBe("not_allowed");
  });

  test("only known codes have a message", () => {
    expect(errorMessage("bad_amount")).toMatch(/refund/);
    expect(errorMessage("toString")).toBeNull();
    expect(errorMessage(undefined)).toBeNull();
    expect(errorMessage(["invalid_trx"])).toBeNull();
  });
});
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `npm test`
Expected: FAIL, `Failed to resolve import "@/lib/settings"`.

- [ ] **Step 3: Write the modules**

`web/lib/settings.ts`:

```ts
import type { SupabaseClient } from "@supabase/supabase-js";

export type Settings = { price_per_1000_bdt: number; max_words: number; bkash_number: string };

export const SETTING_KEYS = ["price_per_1000_bdt", "max_words", "bkash_number"] as const;

export function toSettings(rows: { key: string; value: unknown }[]): Settings {
  const v = Object.fromEntries(rows.map((r) => [r.key, r.value]));
  return {
    price_per_1000_bdt: Number(v.price_per_1000_bdt ?? 0),
    max_words: Number(v.max_words ?? 0),
    bkash_number: String(v.bkash_number ?? ""),
  };
}

export async function getSettings(db: SupabaseClient): Promise<Settings> {
  const { data, error } = await db.from("settings").select("key, value");
  if (error) throw error;
  return toSettings(data);
}

/** Orders open once an admin has set a price and a bKash number. */
export function isOpen(s: Settings): boolean {
  return s.price_per_1000_bdt > 0 && s.bkash_number !== "";
}
```

`web/lib/orders.ts`:

```ts
import { isOpen, type Settings } from "@/lib/settings";

export type Status =
  | "awaiting_payment"
  | "paid"
  | "processing"
  | "review"
  | "delivered"
  | "failed"
  | "refunded"
  | "partially_refunded";

/** One chunk of the worker's report.json. `checks` is the fusion log's "Things to check" (added by Plan 3). */
export type ChunkReport = {
  chunk: string;
  words: number;
  best_round: number;
  score: number;
  below_target: boolean;
  checks?: string;
};
export type Report = { words: number; score: number; chunks: ChunkReport[] };

/** One row of public.orders. */
export type Order = {
  id: string;
  user_id: string;
  email: string;
  status: Status;
  kind: "docx" | "pdf" | "text";
  filename: string;
  words: number;
  price_bdt: number;
  input_path: string;
  output_path: string | null;
  trx_id: string | null;
  trx_rejected_at: string | null;
  score: number | null;
  report: Report | null;
  fail_reason: string | null;
  refund_bdt: number | null;
  created_at: string;
  paid_at: string | null;
  delivered_at: string | null;
  files_deleted_at: string | null;
};

export const RETENTION_DAYS = 14;

export function priceBdt(words: number, per1000: number): number {
  return Math.ceil(words / 1000) * per1000;
}

export type Quote = { words: number; price: number } | { error: string };

export function quote(words: number, s: Settings): Quote {
  if (!isOpen(s)) return { error: "Ordering is not open yet. Please try again later." };
  if (words === 0) return { error: "We found no text in this document." };
  if (words > s.max_words) {
    return {
      error: `This document has ${num(words)} words. The limit is ${num(s.max_words)} words per order, so please split it into parts.`,
    };
  }
  return { words, price: priceBdt(words, s.price_per_1000_bdt) };
}

/** Short code the customer writes as the bKash reference. */
export function orderCode(id: string): string {
  return id.slice(0, 8).toUpperCase();
}

/** The status a customer sees. A failed order stays "Processing": the operator retries or refunds it. */
export function statusLabel(o: Pick<Order, "status" | "trx_id" | "refund_bdt">): string {
  switch (o.status) {
    case "awaiting_payment":
      return o.trx_id ? "Checking payment" : "Awaiting payment";
    case "paid":
      return "Paid, in queue";
    case "processing":
    case "failed":
      return "Processing";
    case "review":
      return "In review";
    case "delivered":
      return "Delivered";
    case "refunded":
      return "Refunded";
    case "partially_refunded":
      return `Partly refunded (${taka(o.refund_bdt ?? 0)})`;
  }
}

export function filesDeletedOn(createdAt: string): Date {
  return new Date(Date.parse(createdAt) + RETENTION_DAYS * 86_400_000);
}

export function num(n: number): string {
  return n.toLocaleString("en-US");
}

export function taka(n: number): string {
  return `৳${num(n)}`;
}

export function formatDate(d: string | Date): string {
  return new Date(d).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Dhaka",
  });
}

/** Errors travel in the URL as fixed codes, so a crafted link can't put its own text on our pages. */
export const ERRORS = {
  invalid_trx: "Enter the TrxID from your bKash message: 8 to 12 letters and digits.",
  trx_used: "This TrxID is already used on another order.",
  not_allowed: "This order can’t be changed now. Refresh the page and try again.",
  bad_amount: "Enter a refund between ৳1 and the order price.",
  bad_setting: "Check the values: whole numbers above 0, and an 11-digit bKash number starting with 01.",
} as const;

export type ErrorCode = keyof typeof ERRORS;

export function errorCode(e: { message: string; code?: string }): ErrorCode {
  if (e.code === "23505") return "trx_used";
  return Object.hasOwn(ERRORS, e.message) ? (e.message as ErrorCode) : "not_allowed";
}

export function errorMessage(code: unknown): string | null {
  return typeof code === "string" && Object.hasOwn(ERRORS, code) ? ERRORS[code as ErrorCode] : null;
}
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `npm test`
Expected: PASS, 17 tests in 3 files.

- [ ] **Step 5: Commit and push**

```bash
git add web/lib web/tests
git commit -m "feat(web): settings, per-1,000-word price, order status rules

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

### Task 3: Schema, row-level security and order functions

**Files:**
- Create: `web/supabase/migrations/20261214120000_orders.sql`, `web/tests/helpers/supabase-stub.sql`, `web/tests/helpers/db.ts`, `web/tests/db.test.ts`

**Interfaces:**
- Consumes: nothing.
- Produces (SQL, callable through `supabase.rpc`): `is_admin() → boolean`; `submit_trx(order_id uuid, trx text)` (owner, `awaiting_payment`); admin only: `mark_paid(order_id)`, `reject_payment(order_id)`, `deliver(order_id)`, `refund(order_id, amount int)`, `retry(order_id)`. Failures raise `not_allowed`, `invalid_trx`, `bad_amount`, or unique violation `23505` for a reused TrxID. Tables `orders`, `settings` (keys `price_per_1000_bdt`, `max_words`, `bkash_number`; jsonb values), `admins(email)`. Buckets `inputs` (10 MB; DOCX, PDF, text), `outputs`.
- Produces (tests): `freshDb()`, `asUser(db, who | null, sql, params)`, `addOrder(db, who, extra)`, `orderRow(db, id)`, users `A`, `B`, `OWNER`.

- [ ] **Step 1: Write the Supabase stub for PGlite**

`web/tests/helpers/supabase-stub.sql`:

```sql
-- The parts of a Supabase database the migrations rely on, for PGlite tests.
-- ponytail: a stub, not Supabase. Roles, auth.uid(), auth.jwt() and the default grants
-- match Supabase's; the owner runs the real migration on the project before launch.
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;
grant usage on schema public to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on functions to anon, authenticated, service_role;
alter default privileges in schema public grant all on sequences to anon, authenticated, service_role;

create schema auth;
grant usage on schema auth to anon, authenticated, service_role;
create table auth.users (id uuid primary key, email text);
create function auth.jwt() returns jsonb language sql stable as $$
  select coalesce(nullif(current_setting('request.jwt.claims', true), ''), '{}')::jsonb
$$;
create function auth.uid() returns uuid language sql stable as $$
  select nullif(auth.jwt() ->> 'sub', '')::uuid
$$;

create schema storage;
create table storage.buckets (
  id text primary key,
  name text not null,
  public boolean default false,
  file_size_limit bigint,
  allowed_mime_types text[]
);
```

- [ ] **Step 2: Write the database helpers**

`web/tests/helpers/db.ts`:

```ts
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { PGlite } from "@electric-sql/pglite";

const HERE = fileURLToPath(new URL("./", import.meta.url));
const MIGRATIONS = fileURLToPath(new URL("../../supabase/migrations/", import.meta.url));

export type Who = { sub: string; email: string };
export const A: Who = { sub: "a0000000-0000-4000-8000-000000000001", email: "a@example.com" };
export const B: Who = { sub: "b0000000-0000-4000-8000-000000000002", email: "b@example.com" };
// Upper case on purpose: admin emails match whatever case Google returns.
export const OWNER: Who = { sub: "c0000000-0000-4000-8000-000000000003", email: "Owner@Example.com" };

/** A new database: the Supabase stub, every migration, three users, OWNER as admin. */
export async function freshDb(): Promise<PGlite> {
  const db = new PGlite();
  await db.exec(readFileSync(`${HERE}supabase-stub.sql`, "utf8"));
  for (const file of readdirSync(MIGRATIONS).filter((f) => f.endsWith(".sql")).sort()) {
    await db.exec(readFileSync(`${MIGRATIONS}${file}`, "utf8"));
  }
  for (const u of [A, B, OWNER]) {
    await db.query("insert into auth.users (id, email) values ($1, $2)", [u.sub, u.email]);
  }
  await db.query("insert into public.admins (email) values ('owner@example.com')");
  return db;
}

/** Run one statement as PostgREST would for this user (null: signed out). Commits unless it throws. */
export async function asUser<T>(db: PGlite, who: Who | null, sql: string, params: unknown[] = []): Promise<T[]> {
  return db.transaction(async (tx) => {
    const claims = who ? JSON.stringify({ sub: who.sub, email: who.email, role: "authenticated" }) : "";
    await tx.query("select set_config('request.jwt.claims', $1, true)", [claims]);
    await tx.exec(`set local role ${who ? "authenticated" : "anon"}`);
    return (await tx.query<T>(sql, params)).rows;
  });
}

/** Insert an order as the server does (secret key, no RLS). Returns its id. */
export async function addOrder(db: PGlite, who: Who, extra: Record<string, unknown> = {}): Promise<string> {
  const row: Record<string, unknown> = {
    user_id: who.sub,
    email: who.email,
    kind: "docx",
    filename: "report.docx",
    words: 1200,
    price_bdt: 1000,
    input_path: `${who.sub}/x.docx`,
    ...extra,
  };
  const cols = Object.keys(row);
  const { rows } = await db.query<{ id: string }>(
    `insert into public.orders (${cols.join(", ")}) values (${cols.map((_, i) => `$${i + 1}`).join(", ")}) returning id`,
    Object.values(row),
  );
  return rows[0].id;
}

export async function orderRow(db: PGlite, id: string): Promise<Record<string, unknown>> {
  return (await db.query<Record<string, unknown>>("select * from public.orders where id = $1", [id])).rows[0];
}
```

- [ ] **Step 3: Write the failing tests**

One database per file (PGlite takes about a second to start); every test makes its own orders and TrxIDs.

`web/tests/db.test.ts`:

```ts
import type { PGlite } from "@electric-sql/pglite";
import { beforeAll, describe, expect, test } from "vitest";
import { A, B, OWNER, addOrder, asUser, freshDb, orderRow } from "./helpers/db";

let db: PGlite;
beforeAll(async () => {
  db = await freshDb();
});

const call = (who: typeof A | null, fn: string, ...args: unknown[]) =>
  asUser(db, who, `select public.${fn}(${args.map((_, i) => `$${i + 1}`).join(", ")})`, args);

describe("orders are private", () => {
  test("a customer sees only their own orders", async () => {
    const a = await addOrder(db, A);
    const b = await addOrder(db, B);
    const seen = await asUser<{ id: string; user_id: string }>(db, A, "select id, user_id from public.orders");
    expect(seen.map((r) => r.id)).toContain(a);
    expect(seen.map((r) => r.id)).not.toContain(b);
    expect(seen.every((r) => r.user_id === A.sub)).toBe(true);
  });

  test("an admin sees every order", async () => {
    const a = await addOrder(db, A);
    const b = await addOrder(db, B);
    const seen = (await asUser<{ id: string }>(db, OWNER, "select id from public.orders")).map((r) => r.id);
    expect(seen).toEqual(expect.arrayContaining([a, b]));
  });

  test("signed-out visitors see no orders", async () => {
    await addOrder(db, A);
    expect(await asUser(db, null, "select id from public.orders")).toEqual([]);
  });

  test("nobody writes orders directly, not even their own or as admin", async () => {
    const a = await addOrder(db, A);
    await expect(
      asUser(db, A, "insert into public.orders (user_id, email, kind, filename, words, price_bdt, input_path) values ($1, 'a@example.com', 'docx', 'x.docx', 9000, 1, 'p')", [A.sub]),
    ).rejects.toThrow(/permission denied/);
    await expect(asUser(db, A, "update public.orders set price_bdt = 1 where id = $1", [a])).rejects.toThrow(/permission denied/);
    await expect(asUser(db, A, "delete from public.orders where id = $1", [a])).rejects.toThrow(/permission denied/);
    await expect(asUser(db, OWNER, "update public.orders set status = 'delivered' where id = $1", [a])).rejects.toThrow(/permission denied/);
  });
});

describe("customer enters a TrxID", () => {
  test("the owner records it while the order awaits payment, in capitals", async () => {
    const a = await addOrder(db, A, { trx_rejected_at: new Date().toISOString() });
    await call(A, "submit_trx", a, " 8n7a6d5e4c ");
    expect(await orderRow(db, a)).toMatchObject({ trx_id: "8N7A6D5E4C", trx_rejected_at: null, status: "awaiting_payment" });
  });

  test("another customer cannot", async () => {
    const a = await addOrder(db, A);
    await expect(call(B, "submit_trx", a, "1B2C3D4E5F")).rejects.toThrow("not_allowed");
  });

  test("not once the order is paid", async () => {
    const a = await addOrder(db, A, { status: "paid", trx_id: "2B2C3D4E5F" });
    await expect(call(A, "submit_trx", a, "3B2C3D4E5F")).rejects.toThrow("not_allowed");
  });

  test("it must look like a TrxID", async () => {
    const a = await addOrder(db, A);
    await expect(call(A, "submit_trx", a, "12-34")).rejects.toThrow("invalid_trx");
    await expect(call(A, "submit_trx", a, "ABC")).rejects.toThrow("invalid_trx");
    await expect(call(A, "submit_trx", a, null)).rejects.toThrow("invalid_trx");
  });

  test("one TrxID pays for one order", async () => {
    const first = await addOrder(db, A);
    const second = await addOrder(db, B);
    await call(A, "submit_trx", first, "4B2C3D4E5F");
    await expect(call(B, "submit_trx", second, "4B2C3D4E5F")).rejects.toThrow(/duplicate key/);
  });

  test("signed-out visitors cannot call order functions", async () => {
    const a = await addOrder(db, A);
    await expect(call(null, "submit_trx", a, "5B2C3D4E5F")).rejects.toThrow(/permission denied/);
    await expect(call(null, "mark_paid", a)).rejects.toThrow(/permission denied/);
  });
});

describe("admin checks the payment", () => {
  test("marks it paid", async () => {
    const a = await addOrder(db, A, { trx_id: "6B2C3D4E5F" });
    await call(OWNER, "mark_paid", a);
    const row = await orderRow(db, a);
    expect(row.status).toBe("paid");
    expect(row.paid_at).not.toBeNull();
  });

  test("customers cannot mark their own order paid", async () => {
    const a = await addOrder(db, A, { trx_id: "7B2C3D4E5F" });
    await expect(call(A, "mark_paid", a)).rejects.toThrow("not_allowed");
  });

  test("an order without a TrxID cannot be marked paid", async () => {
    const a = await addOrder(db, A);
    await expect(call(OWNER, "mark_paid", a)).rejects.toThrow("not_allowed");
  });

  test("rejecting clears the TrxID so the customer can enter it again", async () => {
    const a = await addOrder(db, A, { trx_id: "8B2C3D4E5F" });
    await call(OWNER, "reject_payment", a);
    expect(await orderRow(db, a)).toMatchObject({ trx_id: null, status: "awaiting_payment" });
    expect((await orderRow(db, a)).trx_rejected_at).not.toBeNull();
    await call(A, "submit_trx", a, "8B2C3D4E5F");
    expect((await orderRow(db, a)).trx_id).toBe("8B2C3D4E5F");
  });
});

describe("admin delivers or refunds", () => {
  test("delivers a reviewed order that has a result", async () => {
    const a = await addOrder(db, A, { status: "review", output_path: `${A.sub}/r.docx` });
    await call(OWNER, "deliver", a);
    const row = await orderRow(db, a);
    expect(row.status).toBe("delivered");
    expect(row.delivered_at).not.toBeNull();
  });

  test("cannot deliver without a result or before review", async () => {
    const noFile = await addOrder(db, A, { status: "review" });
    const paid = await addOrder(db, A, { status: "paid", output_path: "x" });
    await expect(call(OWNER, "deliver", noFile)).rejects.toThrow("not_allowed");
    await expect(call(OWNER, "deliver", paid)).rejects.toThrow("not_allowed");
  });

  test("the full price is a refund, less is a partial refund", async () => {
    const full = await addOrder(db, A, { status: "review" });
    const part = await addOrder(db, A, { status: "failed" });
    await call(OWNER, "refund", full, 1000);
    await call(OWNER, "refund", part, 400);
    expect(await orderRow(db, full)).toMatchObject({ status: "refunded", refund_bdt: 1000 });
    expect(await orderRow(db, part)).toMatchObject({ status: "partially_refunded", refund_bdt: 400 });
  });

  test("a refund is between 1 and the price", async () => {
    const a = await addOrder(db, A, { status: "review" });
    await expect(call(OWNER, "refund", a, 0)).rejects.toThrow("bad_amount");
    await expect(call(OWNER, "refund", a, 1001)).rejects.toThrow("bad_amount");
  });

  test("unpaid or closed orders cannot be refunded", async () => {
    const unpaid = await addOrder(db, A);
    const delivered = await addOrder(db, A, { status: "delivered", output_path: "x" });
    await expect(call(OWNER, "refund", unpaid, 1000)).rejects.toThrow("not_allowed");
    await expect(call(OWNER, "refund", delivered, 1000)).rejects.toThrow("not_allowed");
  });

  test("retry sends a failed order back to the queue", async () => {
    const a = await addOrder(db, A, { status: "failed", fail_reason: "StealthWriter limit" });
    await call(OWNER, "retry", a);
    expect(await orderRow(db, a)).toMatchObject({ status: "paid", fail_reason: null });
  });

  test("customers cannot deliver, refund or retry", async () => {
    const a = await addOrder(db, A, { status: "review", output_path: "x" });
    const f = await addOrder(db, A, { status: "failed" });
    await expect(call(A, "deliver", a)).rejects.toThrow("not_allowed");
    await expect(call(A, "refund", a, 1000)).rejects.toThrow("not_allowed");
    await expect(call(A, "retry", f)).rejects.toThrow("not_allowed");
  });
});

describe("settings and admins", () => {
  test("anyone reads settings; ordering starts closed", async () => {
    const rows = await asUser<{ key: string; value: unknown }>(db, null, "select key, value from public.settings order by key");
    expect(rows).toEqual([
      { key: "bkash_number", value: "" },
      { key: "max_words", value: 5000 },
      { key: "price_per_1000_bdt", value: 0 },
    ]);
  });

  test("only admins change settings", async () => {
    await asUser(db, A, "update public.settings set value = '1' where key = 'max_words'");
    expect((await db.query("select value from public.settings where key = 'max_words'")).rows).toEqual([{ value: 5000 }]);
    await asUser(db, OWNER, "update public.settings set value = '4000' where key = 'max_words'");
    expect((await db.query("select value from public.settings where key = 'max_words'")).rows).toEqual([{ value: 4000 }]);
    await db.query("update public.settings set value = '5000' where key = 'max_words'");
  });

  test("the admin list is hidden; is_admin answers for the caller", async () => {
    expect(await asUser(db, A, "select * from public.admins")).toEqual([]);
    expect(await asUser(db, A, "select public.is_admin() as ok")).toEqual([{ ok: false }]);
    expect(await asUser(db, OWNER, "select public.is_admin() as ok")).toEqual([{ ok: true }]);
  });

  test("private buckets exist", async () => {
    const rows = await db.query<{ id: string; public: boolean }>("select id, public from storage.buckets order by id");
    expect(rows.rows).toEqual([
      { id: "inputs", public: false },
      { id: "outputs", public: false },
    ]);
  });
});
```

- [ ] **Step 4: Run the tests to see them fail**

Run: `npm test -- tests/db.test.ts`
Expected: FAIL, `ENOENT: no such file or directory, scandir '.../web/supabase/migrations/'`.

- [ ] **Step 5: Write the migration**

`web/supabase/migrations/20261214120000_orders.sql`:

```sql
-- Plan 2: orders, settings and admins for the web app.
--
-- Who writes what:
--   browsers   read only, through RLS (own orders; admins every order)
--   functions  submit_trx (customer); mark_paid, reject_payment, deliver, refund, retry (admin)
--   server     inserts orders with the secret key, after computing the price
--   worker     (Plan 3, secret key) paid -> processing -> review (score, report, output_path)
--              or failed (fail_reason); sets files_deleted_at 14 days after created_at
--
-- Order states:
--   awaiting_payment -> paid -> processing -> review -> delivered
--   processing -> failed -> paid (retry)
--   paid | review | failed -> refunded (full price) | partially_refunded (less)

create table public.admins (
  email text primary key check (email = lower(email))
);
alter table public.admins enable row level security;
-- No policies: only the secret key and the security-definer functions below read it.

create function public.is_admin() returns boolean
language sql stable security definer set search_path = ''
as $$
  select exists (select 1 from public.admins where email = lower(auth.jwt() ->> 'email'))
$$;

create function public.require_admin() returns void
language plpgsql stable security definer set search_path = ''
as $$
begin
  if not public.is_admin() then
    raise exception 'not_allowed';
  end if;
end
$$;

create table public.settings (
  key text primary key check (key in ('price_per_1000_bdt', 'max_words', 'bkash_number')),
  value jsonb not null
);
alter table public.settings enable row level security;
create policy "everyone reads settings" on public.settings
  for select using (true);
create policy "admins change settings" on public.settings
  for update to authenticated using (public.is_admin()) with check (public.is_admin());
revoke insert, delete on public.settings from anon, authenticated;
revoke update on public.settings from anon;

-- Ordering stays closed until an admin sets a price and a bKash number.
insert into public.settings (key, value) values
  ('price_per_1000_bdt', '0'),
  ('max_words', '5000'),
  ('bkash_number', '""');

create table public.orders (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  email text not null,
  status text not null default 'awaiting_payment' check (status in (
    'awaiting_payment', 'paid', 'processing', 'review', 'delivered', 'failed', 'refunded', 'partially_refunded')),
  kind text not null check (kind in ('docx', 'pdf', 'text')),
  filename text not null,
  words int not null check (words > 0),
  price_bdt int not null check (price_bdt > 0),
  input_path text not null,
  output_path text,
  trx_id text unique,
  trx_rejected_at timestamptz,
  score numeric,
  report jsonb,
  fail_reason text,
  refund_bdt int check (refund_bdt > 0),
  created_at timestamptz not null default now(),
  paid_at timestamptz,
  delivered_at timestamptz,
  files_deleted_at timestamptz
);
create index orders_user_created on public.orders (user_id, created_at desc);
alter table public.orders enable row level security;
create policy "customers read their orders, admins read all" on public.orders
  for select to authenticated using (user_id = auth.uid() or public.is_admin());
revoke insert, update, delete on public.orders, public.admins from anon, authenticated;

create function public.submit_trx(order_id uuid, trx text) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  t text := upper(btrim(trx));
begin
  if t is null or t !~ '^[A-Z0-9]{8,12}$' then
    raise exception 'invalid_trx';
  end if;
  update public.orders set trx_id = t, trx_rejected_at = null
   where id = order_id and user_id = auth.uid() and status = 'awaiting_payment';
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create function public.mark_paid(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set status = 'paid', paid_at = now()
   where id = order_id and status = 'awaiting_payment' and trx_id is not null;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create function public.reject_payment(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set trx_id = null, trx_rejected_at = now()
   where id = order_id and status = 'awaiting_payment' and trx_id is not null;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create function public.deliver(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set status = 'delivered', delivered_at = now()
   where id = order_id and status = 'review' and output_path is not null;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create function public.refund(order_id uuid, amount int) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  price int;
begin
  perform public.require_admin();
  select price_bdt into price from public.orders
   where id = order_id and status in ('paid', 'review', 'failed') for update;
  if not found then
    raise exception 'not_allowed';
  end if;
  if amount is null or amount < 1 or amount > price then
    raise exception 'bad_amount';
  end if;
  update public.orders
     set status = case when amount = price then 'refunded' else 'partially_refunded' end,
         refund_bdt = amount
   where id = order_id;
end
$$;

create function public.retry(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set status = 'paid', fail_reason = null
   where id = order_id and status = 'failed';
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

revoke execute on function
  public.require_admin(), public.submit_trx(uuid, text), public.mark_paid(uuid), public.reject_payment(uuid),
  public.deliver(uuid), public.refund(uuid, int), public.retry(uuid)
  from public, anon;
grant execute on function
  public.submit_trx(uuid, text), public.mark_paid(uuid), public.reject_payment(uuid),
  public.deliver(uuid), public.refund(uuid, int), public.retry(uuid)
  to authenticated;

-- No storage policies: browsers upload only through signed upload URLs the server makes
-- and download only through 60-second signed URLs, so nobody needs direct file access.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types) values
  ('inputs', 'inputs', false, 10485760, array[
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/pdf', 'text/plain']),
  ('outputs', 'outputs', false, null, null);
```

- [ ] **Step 6: Run the tests to see them pass**

Run: `npm test`
Expected: PASS, all files (db.test.ts: 25 tests).

- [ ] **Step 7: Commit and push**

```bash
git add web/supabase web/tests
git commit -m "feat(web): orders schema with RLS, payment and review functions, private buckets

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

### Task 4: Google sign-in, session proxy, account header

**Files:**
- Create: `web/lib/paths.ts`, `web/tests/paths.test.ts`, `web/lib/supabase/server.ts`, `web/lib/supabase/browser.ts`, `web/lib/supabase/admin.ts`, `web/lib/auth.ts`, `web/proxy.ts`, `web/app/login/page.tsx`, `web/app/login/google-button.tsx`, `web/app/auth/callback/route.ts`, `web/app/header.tsx`, `web/app/actions.ts`, `web/.env.example`
- Modify: `web/app/layout.tsx`

**Interfaces:**
- Consumes: `SITE` (Task 1).
- Produces: `needsLogin(pathname): boolean`, `safeNext(next: string | null): string` (`lib/paths.ts`); `createClient()` (async, session, `lib/supabase/server.ts`); `createClient()` (browser, `lib/supabase/browser.ts`); `adminClient()` (secret key, `lib/supabase/admin.ts`); `getUser(): Promise<User | null>`, `requireUser(): Promise<User>`, `isAdmin(): Promise<boolean>` (`lib/auth.ts`).

- [ ] **Step 1: Write the failing tests**

`web/tests/paths.test.ts`:

```ts
import { expect, test } from "vitest";
import { needsLogin, safeNext } from "@/lib/paths";

test("ordering, order and admin pages need a login; the rest are public", () => {
  for (const p of ["/new", "/orders", "/orders/abc", "/orders/abc/download", "/admin", "/admin/settings"]) {
    expect(needsLogin(p)).toBe(true);
  }
  for (const p of ["/", "/login", "/auth/callback", "/privacy", "/terms", "/newsletter", "/orderspage"]) {
    expect(needsLogin(p)).toBe(false);
  }
});

test("after login we only go to a path on this site", () => {
  expect(safeNext("/orders/abc")).toBe("/orders/abc");
  expect(safeNext("/new?x=1")).toBe("/new?x=1");
  expect(safeNext(null)).toBe("/orders");
  expect(safeNext("https://evil.example")).toBe("/orders");
  expect(safeNext("//evil.example")).toBe("/orders");
  expect(safeNext("/\\evil.example")).toBe("/orders");
});
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `npm test -- tests/paths.test.ts`
Expected: FAIL, `Failed to resolve import "@/lib/paths"`.

- [ ] **Step 3: Write `lib/paths.ts`**

```ts
const PROTECTED = ["/new", "/orders", "/admin"];

export function needsLogin(pathname: string): boolean {
  return PROTECTED.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/** Where to go after login or an admin action: only a path on this site. */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : "/orders";
}
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `npm test -- tests/paths.test.ts`
Expected: PASS, 2 tests.

- [ ] **Step 5: Supabase clients and the auth helpers**

`web/lib/supabase/server.ts`:

```ts
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

/** Supabase as the signed-in user (RLS applies). For Server Components, Server Actions, Route Handlers. */
export async function createClient() {
  const store = await cookies();
  return createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!, {
    cookies: {
      getAll: () => store.getAll(),
      setAll: (list) => {
        try {
          list.forEach(({ name, value, options }) => store.set(name, value, options));
        } catch {
          // A Server Component can't set cookies; proxy.ts refreshes the session instead.
        }
      },
    },
  });
}
```

`web/lib/supabase/browser.ts`:

```ts
import { createBrowserClient } from "@supabase/ssr";

export function createClient() {
  return createBrowserClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!);
}
```

`web/lib/supabase/admin.ts`:

```ts
import "server-only";
import { createClient } from "@supabase/supabase-js";

/** The secret (service-role) key bypasses RLS. Server code only: never return it or this client to the browser. */
export function adminClient() {
  return createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SECRET_KEY!, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
}
```

`web/lib/auth.ts`:

```ts
import "server-only";
import { redirect } from "next/navigation";
import { cache } from "react";
import { createClient } from "@/lib/supabase/server";

/** The signed-in user, verified by Supabase Auth (not just read from the cookie). Once per request. */
export const getUser = cache(async () => {
  const supabase = await createClient();
  const { data } = await supabase.auth.getUser();
  return data.user;
});

export async function requireUser() {
  const user = await getUser();
  if (!user) redirect("/login");
  return user;
}

/** For showing admin pages. The database checks admin rights again on every read and change. */
export const isAdmin = cache(async () => {
  const supabase = await createClient();
  const { data } = await supabase.rpc("is_admin");
  return data === true;
});
```

- [ ] **Step 6: Session proxy**

`web/proxy.ts`:

```ts
import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { needsLogin } from "@/lib/paths";

/** Refreshes the Supabase session cookie on every page request; sends signed-out visitors to /login. */
export async function proxy(request: NextRequest) {
  let response = NextResponse.next({ request });
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
    {
      cookies: {
        getAll: () => request.cookies.getAll(),
        setAll: (list, headers) => {
          list.forEach(({ name, value }) => request.cookies.set(name, value));
          response = NextResponse.next({ request });
          list.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
          Object.entries(headers).forEach(([key, value]) => response.headers.set(key, value));
        },
      },
    },
  );
  const { data } = await supabase.auth.getClaims();
  if (!data?.claims && needsLogin(request.nextUrl.pathname)) {
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = `?next=${encodeURIComponent(request.nextUrl.pathname)}`;
    return NextResponse.redirect(url);
  }
  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)"],
};
```

- [ ] **Step 7: Login page, Google button, OAuth callback**

`web/app/login/page.tsx`:

```tsx
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { GoogleButton } from "./google-button";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <div className="card mx-auto max-w-sm space-y-4">
      <h1 className="text-xl font-semibold">Sign in</h1>
      <p className="text-sm text-zinc-600">Use your Google account. We only receive your name and email address.</p>
      <Suspense fallback={<button className="btn w-full" disabled>Continue with Google</button>}>
        <GoogleButton />
      </Suspense>
      <p className="text-xs text-zinc-500">
        By continuing you agree to the{" "}
        <Link href="/terms" className="underline">
          terms
        </Link>{" "}
        and the{" "}
        <Link href="/privacy" className="underline">
          privacy policy
        </Link>
        .
      </p>
    </div>
  );
}
```

`web/app/login/google-button.tsx`:

```tsx
"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { safeNext } from "@/lib/paths";
import { createClient } from "@/lib/supabase/browser";

export function GoogleButton() {
  const params = useSearchParams();
  const [busy, setBusy] = useState(false);

  async function signIn() {
    setBusy(true);
    const next = safeNext(params.get("next"));
    const { error } = await createClient().auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${location.origin}/auth/callback?next=${encodeURIComponent(next)}` },
    });
    if (error) setBusy(false);
  }

  return (
    <>
      {params.get("error") && (
        <p role="alert" className="error">
          Sign-in didn’t finish. Please try again.
        </p>
      )}
      <button type="button" className="btn w-full" onClick={signIn} disabled={busy}>
        Continue with Google
      </button>
    </>
  );
}
```

`web/app/auth/callback/route.ts`:

```ts
import { NextResponse, type NextRequest } from "next/server";
import { safeNext } from "@/lib/paths";
import { createClient } from "@/lib/supabase/server";

/** Google sends the user back here with a one-time code; trade it for a session cookie. */
export async function GET(request: NextRequest) {
  const { searchParams, origin } = request.nextUrl;
  const code = searchParams.get("code");
  if (code) {
    const supabase = await createClient();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) return NextResponse.redirect(new URL(safeNext(searchParams.get("next")), origin));
  }
  return NextResponse.redirect(new URL("/login?error=1", origin));
}
```

- [ ] **Step 8: Account header and sign out**

`web/app/actions.ts`:

```ts
"use server";

import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";

export async function signOut() {
  const supabase = await createClient();
  await supabase.auth.signOut();
  redirect("/");
}
```

`web/app/header.tsx`:

```tsx
import Link from "next/link";
import { getUser, isAdmin } from "@/lib/auth";
import { signOut } from "./actions";

export async function Header() {
  const user = await getUser();
  if (!user) {
    return (
      <Link href="/login" className="text-sm font-medium">
        Sign in
      </Link>
    );
  }
  const admin = await isAdmin();
  return (
    <nav aria-label="Account" className="flex flex-wrap items-center gap-4 text-sm">
      <Link href="/new">New order</Link>
      <Link href="/orders">My orders</Link>
      {admin && <Link href="/admin">Admin</Link>}
      <form action={signOut}>
        <button type="submit" className="text-zinc-600 hover:text-zinc-900">
          Sign out
        </button>
      </form>
    </nav>
  );
}
```

In `web/app/layout.tsx` add the imports `import { Suspense } from "react";` and `import { Header } from "./header";`, then put the header right after the site-name `</Link>`:

```tsx
            <Suspense fallback={null}>
              <Header />
            </Suspense>
```

- [ ] **Step 9: Env file**

`web/.env.example`:

```bash
# Copy to .env.local for local development, and set the same names in Vercel.
# Supabase: Project Settings -> API Keys. The legacy anon / service_role keys also work here.
NEXT_PUBLIC_SUPABASE_URL=https://your-project-ref.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_xxx
# Server only. Never prefix with NEXT_PUBLIC_.
SUPABASE_SECRET_KEY=sb_secret_xxx
# Shown in the footer and on the privacy and terms pages.
NEXT_PUBLIC_CONTACT_EMAIL=
```

- [ ] **Step 10: Check tests, lint and build**

Run (in `web/`): `npm test && npm run lint && NEXT_PUBLIC_SUPABASE_URL=http://localhost:54321 NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=x SUPABASE_SECRET_KEY=x npm run build`
Expected: tests pass; no lint errors; the build succeeds and lists `/login` and `/auth/callback`.

- [ ] **Step 11: Commit and push**

```bash
git add web
git commit -m "feat(web): Google sign-in through Supabase, session proxy, account header

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

### Task 5: New order and the payment page

**Files:**
- Create: `web/app/new/page.tsx`, `web/app/new/new-order-form.tsx`, `web/app/new/actions.ts`, `web/app/orders/[id]/page.tsx`, `web/app/orders/actions.ts`, `web/app/ui.tsx`
- Modify: `web/lib/paths.ts`, `web/tests/paths.test.ts`

**Interfaces:**
- Consumes: `kindOf`, `MIME`, `MAX_FILE_MB` (Task 1); `countWords`, `extractText`, `Kind` (Task 1); `getSettings`, `isOpen` (Task 2); `quote`, `Order`, `orderCode`, `statusLabel`, `num`, `taka`, `formatDate`, `filesDeletedOn`, `errorCode`, `errorMessage` (Task 2); `submit_trx` (Task 3); `requireUser`, both `createClient`s, `adminClient` (Task 4).
- Produces: `isOwnInputPath(path, userId): boolean` (`lib/paths.ts`); server actions `startUpload(filename)`, `orderUpload(path, filename)`, `orderText(text)` (`app/new/actions.ts`), `submitTrx(form)` (`app/orders/actions.ts`); `Item` (label/value pair) in `app/ui.tsx`. Task 6 adds the delivered state's download link target `/orders/[id]/download`.

- [ ] **Step 1: Write the failing test** (append to `web/tests/paths.test.ts`; add `isOwnInputPath` to its import)

```ts
test("an order may only use an upload path the server gave this user", () => {
  const me = "a0000000-0000-4000-8000-000000000001";
  const file = "f0000000-0000-4000-8000-00000000000f";
  expect(isOwnInputPath(`${me}/${file}.docx`, me)).toBe(true);
  expect(isOwnInputPath(`${me}/${file}.pdf`, me)).toBe(true);
  expect(isOwnInputPath(`b0000000-0000-4000-8000-000000000002/${file}.docx`, me)).toBe(false);
  expect(isOwnInputPath(`${me}/${file}.txt`, me)).toBe(false);
  expect(isOwnInputPath(`${me}/../x/${file}.docx`, me)).toBe(false);
});
```

- [ ] **Step 2: Run it to see it fail**

Run: `npm test -- tests/paths.test.ts`
Expected: FAIL, `isOwnInputPath is not a function` (or an import error).

- [ ] **Step 3: Add `isOwnInputPath` to `web/lib/paths.ts`**

```ts
const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const INPUT_PATH = new RegExp(`^(${UUID})/${UUID}\\.(docx|pdf)$`);

/** Upload paths the server hands out: <user id>/<random uuid>.docx|.pdf */
export function isOwnInputPath(path: string, userId: string): boolean {
  return INPUT_PATH.exec(path)?.[1] === userId;
}
```

- [ ] **Step 4: Run it to see it pass**

Run: `npm test -- tests/paths.test.ts`
Expected: PASS, 3 tests.

- [ ] **Step 5: Server actions for new orders**

`web/app/new/actions.ts`:

```ts
"use server";

import { randomUUID } from "node:crypto";
import type { User } from "@supabase/supabase-js";
import { redirect } from "next/navigation";
import { requireUser } from "@/lib/auth";
import { kindOf, MIME } from "@/lib/files";
import { quote } from "@/lib/orders";
import { isOwnInputPath } from "@/lib/paths";
import { getSettings } from "@/lib/settings";
import { adminClient } from "@/lib/supabase/admin";
import { countWords, extractText, type Kind } from "@/lib/words";

type Failed = { error: string };

/** Step 1 of a file order: a one-time URL to upload the file straight into the private bucket. */
export async function startUpload(filename: string): Promise<{ path: string; token: string } | Failed> {
  const user = await requireUser();
  const kind = kindOf(filename);
  if (!kind) return { error: "Upload a .docx or .pdf file." };
  const path = `${user.id}/${randomUUID()}.${kind}`;
  const { data, error } = await adminClient().storage.from("inputs").createSignedUploadUrl(path);
  if (error) return { error: "Uploads aren’t available right now. Try again in a minute." };
  return { path, token: data.token };
}

/** Step 2: count, price and record the uploaded file, then open its order page. */
export async function orderUpload(path: string, filename: string): Promise<Failed> {
  const user = await requireUser();
  const kind = kindOf(path);
  if (!kind || !isOwnInputPath(path, user.id)) return { error: "Please upload the file again." };
  const { data, error } = await adminClient().storage.from("inputs").download(path);
  if (error) return { error: "Please upload the file again." };
  return createOrder(user, kind, filename.slice(0, 200), path, new Uint8Array(await data.arrayBuffer()), false);
}

export async function orderText(text: string): Promise<Failed> {
  const user = await requireUser();
  const path = `${user.id}/${randomUUID()}.txt`;
  return createOrder(user, "text", "Pasted text", path, new TextEncoder().encode(text), true);
}

/** The price is computed here, on the server, from the stored file: never sent by the browser. */
async function createOrder(user: User, kind: Kind, filename: string, path: string, bytes: Uint8Array, save: boolean): Promise<Failed> {
  const db = adminClient();
  const fail = async (error: string) => {
    await db.storage.from("inputs").remove([path]);
    return { error };
  };
  let words: number;
  try {
    words = countWords(await extractText(bytes, kind));
  } catch {
    return fail("We couldn’t read this file. Save it again as .docx or .pdf and retry.");
  }
  const q = quote(words, await getSettings(db));
  if ("error" in q) return fail(q.error);
  if (save) {
    const { error } = await db.storage.from("inputs").upload(path, bytes, { contentType: MIME.text });
    if (error) return { error: "We couldn’t save your text. Please try again." };
  }
  const { data, error } = await db
    .from("orders")
    .insert({ user_id: user.id, email: user.email ?? "", kind, filename, words: q.words, price_bdt: q.price, input_path: path })
    .select("id")
    .single();
  if (error) return fail("We couldn’t create the order. Please try again.");
  redirect(`/orders/${data.id}`);
}
```

- [ ] **Step 6: The new-order page and form**

`web/app/new/page.tsx`:

```tsx
import type { Metadata } from "next";
import { Suspense } from "react";
import { requireUser } from "@/lib/auth";
import { num, taka } from "@/lib/orders";
import { getSettings, isOpen } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { NewOrderForm } from "./new-order-form";

export const metadata: Metadata = { title: "New order" };

export default function NewOrderPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">New order</h1>
      <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
        <OrderForm />
      </Suspense>
    </div>
  );
}

async function OrderForm() {
  await requireUser();
  const s = await getSettings(await createClient());
  if (!isOpen(s)) return <p className="notice">Ordering opens soon. Please check back later.</p>;
  return (
    <>
      <p className="max-w-2xl text-zinc-700">
        {taka(s.price_per_1000_bdt)} per 1,000 words, counting every word in the document and rounding up to the
        next 1,000. Up to {num(s.max_words)} words per order. You see the exact price before you pay.
      </p>
      <NewOrderForm />
    </>
  );
}
```

`web/app/new/new-order-form.tsx`:

```tsx
"use client";

import { useState, useTransition, type FormEvent } from "react";
import { kindOf, MAX_FILE_MB, MIME } from "@/lib/files";
import { createClient } from "@/lib/supabase/browser";
import { orderText, orderUpload, startUpload } from "./actions";

type Result = { error: string } | undefined;

async function uploadAndOrder(file: File | null): Promise<Result> {
  if (!file || file.size === 0) return { error: "Choose a file." };
  const kind = kindOf(file.name);
  if (!kind) return { error: "Upload a .docx or .pdf file." };
  if (file.size > MAX_FILE_MB * 1024 * 1024) return { error: `Files can be up to ${MAX_FILE_MB} MB.` };
  const slot = await startUpload(file.name);
  if ("error" in slot) return slot;
  const { error } = await createClient()
    .storage.from("inputs")
    .uploadToSignedUrl(slot.path, slot.token, file, { contentType: MIME[kind] });
  if (error) return { error: "The upload failed. Please try again." };
  return orderUpload(slot.path, file.name);
}

export function NewOrderForm() {
  const [mode, setMode] = useState<"file" | "text">("file");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    setError(null);
    startTransition(async () => {
      const result =
        mode === "file"
          ? await uploadAndOrder(data.get("file") as File | null)
          : await orderText(String(data.get("text") ?? ""));
      if (result?.error) setError(result.error);
    });
  }

  return (
    <form onSubmit={onSubmit} className="card max-w-2xl space-y-5">
      <fieldset className="flex gap-2">
        <legend className="sr-only">What are you sending?</legend>
        {(["file", "text"] as const).map((m) => (
          <label
            key={m}
            className={`cursor-pointer rounded-md border px-3 py-1.5 text-sm has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-zinc-900 ${
              mode === m ? "border-zinc-900 bg-zinc-900 text-white" : "border-zinc-300 bg-white"
            }`}
          >
            <input type="radio" name="mode" value={m} checked={mode === m} onChange={() => setMode(m)} className="sr-only" />
            {m === "file" ? "Upload a file" : "Paste text"}
          </label>
        ))}
      </fieldset>
      {mode === "file" ? (
        <div className="space-y-2">
          <label htmlFor="file" className="block text-sm font-medium">
            Document (.docx or .pdf, up to {MAX_FILE_MB} MB)
          </label>
          <input id="file" name="file" type="file" accept=".docx,.pdf" required className="block w-full text-sm" />
          <p className="text-sm text-zinc-600">
            A DOCX comes back with its headings, tables and styles. A PDF comes back as a plain DOCX.
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          <label htmlFor="text" className="block text-sm font-medium">
            Your text
          </label>
          <textarea
            id="text"
            name="text"
            rows={12}
            required
            className="input"
            placeholder="Paste a report, proposal or email. Leave a blank line between paragraphs."
          />
        </div>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <button type="submit" className="btn" disabled={pending}>
        {pending ? "Counting words…" : "Continue to price"}
      </button>
    </form>
  );
}
```

- [ ] **Step 7: Shared `Item`, the TrxID action, the order page**

`web/app/ui.tsx`:

```tsx
import type { ReactNode } from "react";

/** One label and value inside a <dl>. */
export function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="mt-1 font-medium">{children}</dd>
    </div>
  );
}
```

`web/app/orders/actions.ts`:

```ts
"use server";

import { redirect } from "next/navigation";
import { errorCode } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";

export async function submitTrx(form: FormData) {
  const id = String(form.get("id") ?? "");
  const supabase = await createClient();
  const { error } = await supabase.rpc("submit_trx", { order_id: id, trx: String(form.get("trx") ?? "") });
  const page = `/orders/${encodeURIComponent(id)}`;
  redirect(error ? `${page}?error=${errorCode(error)}` : page);
}
```

`web/app/orders/[id]/page.tsx`:

```tsx
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { requireUser } from "@/lib/auth";
import {
  errorMessage,
  filesDeletedOn,
  formatDate,
  num,
  orderCode,
  statusLabel,
  taka,
  type Order,
} from "@/lib/orders";
import { getSettings } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { Item } from "@/app/ui";
import { submitTrx } from "../actions";

export const metadata: Metadata = { title: "Order" };

export default function OrderPage(props: PageProps<"/orders/[id]">) {
  return (
    <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
      <OrderView {...props} />
    </Suspense>
  );
}

async function OrderView({ params, searchParams }: PageProps<"/orders/[id]">) {
  const { id } = await params;
  const { error } = await searchParams;
  const user = await requireUser();
  const supabase = await createClient();
  const { data } = await supabase.from("orders").select("*").eq("id", id).maybeSingle();
  if (!data) notFound();
  const order = data as Order;
  const message = errorMessage(error);
  const working = ["paid", "processing", "failed", "review"].includes(order.status);

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm text-zinc-600">
          <Link href="/orders">My orders</Link> / <span className="font-mono">{orderCode(order.id)}</span>
        </p>
        <h1 className="mt-1 text-2xl font-semibold break-words">{order.filename}</h1>
      </div>
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      <dl className="card grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Item label="Status">{statusLabel(order)}</Item>
        <Item label="Words">{num(order.words)}</Item>
        <Item label="Price">{taka(order.price_bdt)}</Item>
        <Item label="Placed">{formatDate(order.created_at)}</Item>
      </dl>
      {order.status === "awaiting_payment" && order.user_id === user.id && <Payment order={order} />}
      {working && (
        <p className="card text-zinc-700">
          Payment received. We’re humanizing your document and checking every figure and name. Delivery is within 24
          hours of payment.
        </p>
      )}
      {order.status === "delivered" && <Delivered order={order} />}
      {(order.status === "refunded" || order.status === "partially_refunded") && (
        <p className="card text-zinc-700">
          We refunded {taka(order.refund_bdt ?? 0)} to the bKash number you paid from.
        </p>
      )}
      <p className="text-sm text-zinc-600">
        {order.files_deleted_at
          ? "The files for this order have been deleted."
          : `Your files are deleted on ${formatDate(filesDeletedOn(order.created_at))}.`}
      </p>
    </div>
  );
}

async function Payment({ order }: { order: Order }) {
  const s = await getSettings(await createClient());
  return (
    <section className="card space-y-4" aria-labelledby="pay">
      <h2 id="pay" className="text-lg font-semibold">
        Pay with bKash
      </h2>
      <ol className="list-decimal space-y-1 pl-5 text-zinc-700">
        <li>
          In the bKash app, choose Send Money to <strong className="font-mono">{s.bkash_number}</strong>.
        </li>
        <li>
          Send <strong>{taka(order.price_bdt)}</strong> and write{" "}
          <strong className="font-mono">{orderCode(order.id)}</strong> as the reference.
        </li>
        <li>Enter the TrxID from your bKash confirmation below.</li>
      </ol>
      {order.trx_id && (
        <p className="notice">
          We’re checking TrxID <span className="font-mono">{order.trx_id}</span>. Work starts once it’s confirmed.
          Wrong ID? Enter the right one below.
        </p>
      )}
      {!order.trx_id && order.trx_rejected_at && (
        <p className="error">We couldn’t find that payment. Check the TrxID in your bKash message and enter it again.</p>
      )}
      <form action={submitTrx} className="flex flex-wrap gap-2">
        <input type="hidden" name="id" value={order.id} />
        <label htmlFor="trx" className="sr-only">
          bKash TrxID
        </label>
        <input
          id="trx"
          name="trx"
          required
          minLength={8}
          maxLength={12}
          pattern="[A-Za-z0-9]{8,12}"
          autoComplete="off"
          placeholder="TrxID, e.g. 9AB3CD45EF"
          defaultValue={order.trx_id ?? ""}
          className="input max-w-xs font-mono uppercase"
        />
        <button type="submit" className="btn">
          {order.trx_id ? "Update TrxID" : "Submit TrxID"}
        </button>
      </form>
    </section>
  );
}

function Delivered({ order }: { order: Order }) {
  return (
    <section className="card space-y-3" aria-labelledby="ready">
      <h2 id="ready" className="text-lg font-semibold">
        Your document is ready
      </h2>
      {order.score !== null && (
        <p>
          Human score: <strong>{Number(order.score)}%</strong>
        </p>
      )}
      <p className="text-sm text-zinc-600">Read it through before you use it.</p>
    </section>
  );
}
```

- [ ] **Step 8: Check tests, lint and build**

Run (in `web/`): `npm test && npm run lint && NEXT_PUBLIC_SUPABASE_URL=http://localhost:54321 NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=x SUPABASE_SECRET_KEY=x npm run build`
Expected: tests pass; no lint errors; build lists `/new` and `/orders/[id]`.

- [ ] **Step 9: Commit and push**

```bash
git add web
git commit -m "feat(web): upload or paste, server-side price, bKash payment with TrxID

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

### Task 6: My orders and the download route

**Files:**
- Create: `web/app/orders/page.tsx`, `web/app/orders/[id]/download/route.ts`
- Modify: `web/lib/orders.ts`, `web/tests/orders.test.ts`, `web/app/orders/[id]/page.tsx`

**Interfaces:**
- Consumes: Task 2 order helpers; `getUser`, `isAdmin`, `requireUser`, `createClient`, `adminClient` (Task 4); `Item` (Task 5).
- Produces: `canDownload(o: Pick<Order, "status" | "output_path" | "files_deleted_at">, isAdmin: boolean): boolean`, `downloadName(filename: string): string` (`lib/orders.ts`); `GET /orders/[id]/download` → 303 to a 60-second signed URL, else 404.

- [ ] **Step 1: Write the failing tests** (append to `web/tests/orders.test.ts`; add `canDownload` and `downloadName` to its import)

```ts
describe("download", () => {
  const ready = { status: "delivered" as const, output_path: "u/o.docx", files_deleted_at: null };

  test("customers download only delivered results", () => {
    expect(canDownload(ready, false)).toBe(true);
    expect(canDownload({ ...ready, status: "review" }, false)).toBe(false);
    expect(canDownload({ ...ready, status: "partially_refunded" }, false)).toBe(false);
  });

  test("admins also download results waiting for review", () => {
    expect(canDownload({ ...ready, status: "review" }, true)).toBe(true);
    expect(canDownload({ ...ready, status: "failed" }, true)).toBe(false);
  });

  test("nobody downloads a missing or deleted result", () => {
    expect(canDownload({ ...ready, output_path: null }, true)).toBe(false);
    expect(canDownload({ ...ready, files_deleted_at: "2026-12-28T10:00:00Z" }, true)).toBe(false);
  });

  test("the file keeps the customer's name", () => {
    expect(downloadName("Q3 report.docx")).toBe("Q3 report (humanized).docx");
    expect(downloadName("Proposal.PDF")).toBe("Proposal (humanized).docx");
    expect(downloadName("Pasted text")).toBe("Pasted text (humanized).docx");
  });
});
```

- [ ] **Step 2: Run them to see them fail**

Run: `npm test -- tests/orders.test.ts`
Expected: FAIL, `canDownload is not a function`.

- [ ] **Step 3: Add to `web/lib/orders.ts`** (after `statusLabel`)

```ts
/** Customers get delivered results; admins also results waiting for review. Never after deletion. */
export function canDownload(o: Pick<Order, "status" | "output_path" | "files_deleted_at">, isAdmin: boolean): boolean {
  if (!o.output_path || o.files_deleted_at) return false;
  return o.status === "delivered" || (isAdmin && o.status === "review");
}

export function downloadName(filename: string): string {
  return `${filename.replace(/\.(docx|pdf)$/i, "")} (humanized).docx`;
}
```

- [ ] **Step 4: Run them to see them pass**

Run: `npm test -- tests/orders.test.ts`
Expected: PASS.

- [ ] **Step 5: Download route**

`web/app/orders/[id]/download/route.ts`:

```ts
import type { NextRequest } from "next/server";
import { getUser, isAdmin } from "@/lib/auth";
import { canDownload, downloadName, type Order } from "@/lib/orders";
import { adminClient } from "@/lib/supabase/admin";
import { createClient } from "@/lib/supabase/server";

const SIGNED_URL_SECONDS = 60;

export async function GET(_request: NextRequest, ctx: RouteContext<"/orders/[id]/download">) {
  const { id } = await ctx.params;
  if (!(await getUser())) return new Response("Not found", { status: 404 });
  // RLS: customers read only their own orders, admins every order.
  const { data } = await (await createClient()).from("orders").select("*").eq("id", id).maybeSingle();
  const order = data as Order | null;
  if (!order || !canDownload(order, await isAdmin())) return new Response("Not found", { status: 404 });
  const { data: signed, error } = await adminClient()
    .storage.from("outputs")
    .createSignedUrl(order.output_path as string, SIGNED_URL_SECONDS, { download: downloadName(order.filename) });
  if (error) return new Response("Download isn’t available right now. Try again in a minute.", { status: 503 });
  return Response.redirect(signed.signedUrl, 303);
}
```

- [ ] **Step 6: Download link on the order page**

In `web/app/orders/[id]/page.tsx` add `canDownload` to the `@/lib/orders` import, and in `Delivered` replace the paragraph `Read it through before you use it.` with:

```tsx
      {canDownload(order, false) ? (
        <a href={`/orders/${order.id}/download`} className="btn">
          Download DOCX
        </a>
      ) : (
        <p className="text-zinc-600">The files were deleted on schedule.</p>
      )}
      <p className="text-sm text-zinc-600">Read it through before you use it.</p>
```

- [ ] **Step 7: My orders page**

`web/app/orders/page.tsx`:

```tsx
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { requireUser } from "@/lib/auth";
import { canDownload, formatDate, num, orderCode, statusLabel, taka, type Order } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "My orders" };

export default function OrdersPage() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">My orders</h1>
        <Link href="/new" className="btn">
          New order
        </Link>
      </div>
      <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
        <OrderList />
      </Suspense>
    </div>
  );
}

const TH = "px-4 py-3 font-medium";
const TD = "px-4 py-3";

async function OrderList() {
  const user = await requireUser();
  // Filter by user too: RLS lets an admin read every order, but this page is the admin's own list.
  const { data } = await (await createClient())
    .from("orders")
    .select("*")
    .eq("user_id", user.id)
    .order("created_at", { ascending: false });
  const orders = (data ?? []) as Order[];
  if (orders.length === 0) {
    return (
      <p className="card text-zinc-700">
        No orders yet.{" "}
        <Link href="/new" className="underline">
          Start one
        </Link>
        .
      </p>
    );
  }
  return (
    <div className="card overflow-x-auto p-0">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-zinc-200 text-zinc-600">
          <tr>
            <th scope="col" className={TH}>Order</th>
            <th scope="col" className={TH}>Placed</th>
            <th scope="col" className={TH}>Words</th>
            <th scope="col" className={TH}>Price</th>
            <th scope="col" className={TH}>Status</th>
            <th scope="col" className={TH}>Score</th>
            <th scope="col" className={TH}>
              <span className="sr-only">Download</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100">
          {orders.map((o) => (
            <tr key={o.id}>
              <td className={TD}>
                <Link href={`/orders/${o.id}`} className="font-medium hover:underline">
                  {o.filename}
                </Link>
                <div className="font-mono text-xs text-zinc-500">{orderCode(o.id)}</div>
              </td>
              <td className={`${TD} whitespace-nowrap`}>{formatDate(o.created_at)}</td>
              <td className={TD}>{num(o.words)}</td>
              <td className={`${TD} whitespace-nowrap`}>{taka(o.price_bdt)}</td>
              <td className={TD}>{statusLabel(o)}</td>
              <td className={TD}>{o.status === "delivered" && o.score !== null ? `${Number(o.score)}%` : "–"}</td>
              <td className={TD}>
                {canDownload(o, false) && (
                  <a href={`/orders/${o.id}/download`} className="underline">
                    Download
                  </a>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
```

- [ ] **Step 8: Check tests, lint and build**

Run (in `web/`): `npm test && npm run lint && NEXT_PUBLIC_SUPABASE_URL=http://localhost:54321 NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=x SUPABASE_SECRET_KEY=x npm run build`
Expected: tests pass; no lint errors; build lists `/orders` and `ƒ /orders/[id]/download`.

- [ ] **Step 9: Commit and push**

```bash
git add web
git commit -m "feat(web): order history and signed-URL downloads

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

### Task 7: Admin queues, review and settings

**Files:**
- Create: `web/app/admin/layout.tsx`, `web/app/admin/page.tsx`, `web/app/admin/orders/[id]/page.tsx`, `web/app/admin/settings/page.tsx`, `web/app/admin/actions.ts`
- Modify: `web/lib/settings.ts`, `web/tests/settings.test.ts`, `web/app/ui.tsx`

**Interfaces:**
- Consumes: Task 2 helpers; `canDownload` (Task 6); `safeNext` (Task 4); `isAdmin`, `createClient` (Task 4); admin SQL functions (Task 3); `Item` (Task 5).
- Produces: `parseSetting(key: string, raw: string): number | string | null` (`lib/settings.ts`); server actions `markPaid`, `rejectPayment`, `deliver`, `retry`, `refund`, `saveSettings` (`app/admin/actions.ts`); `ActionButton` (`app/ui.tsx`).

- [ ] **Step 1: Write the failing test** (append to `web/tests/settings.test.ts`; add `parseSetting` to its import)

```ts
test("admin input is checked before it is saved", () => {
  expect(parseSetting("price_per_1000_bdt", " 600 ")).toBe(600);
  expect(parseSetting("max_words", "5000")).toBe(5000);
  expect(parseSetting("price_per_1000_bdt", "0")).toBeNull();
  expect(parseSetting("price_per_1000_bdt", "12.5")).toBeNull();
  expect(parseSetting("max_words", "lots")).toBeNull();
  expect(parseSetting("max_words", "")).toBeNull();
  expect(parseSetting("bkash_number", "01712345678")).toBe("01712345678");
  expect(parseSetting("bkash_number", "1712345678")).toBeNull();
  expect(parseSetting("bkash_number", "01212345678")).toBeNull();
  expect(parseSetting("unknown", "1")).toBeNull();
});
```

- [ ] **Step 2: Run it to see it fail**

Run: `npm test -- tests/settings.test.ts`
Expected: FAIL, `parseSetting is not a function`.

- [ ] **Step 3: Add `parseSetting` to `web/lib/settings.ts`**

```ts
/** A value from the admin form, as it is stored, or null when it isn't valid. */
export function parseSetting(key: string, raw: string): number | string | null {
  const v = raw.trim();
  if (key === "bkash_number") return /^01[3-9]\d{8}$/.test(v) ? v : null;
  if (key === "price_per_1000_bdt" || key === "max_words") {
    const n = Number(v);
    return v !== "" && Number.isInteger(n) && n > 0 && n <= 1_000_000 ? n : null;
  }
  return null;
}
```

- [ ] **Step 4: Run it to see it pass**

Run: `npm test -- tests/settings.test.ts`
Expected: PASS, 3 tests.

- [ ] **Step 5: Admin actions**

`web/app/admin/actions.ts`:

```ts
"use server";

import { redirect } from "next/navigation";
import { errorCode } from "@/lib/orders";
import { safeNext } from "@/lib/paths";
import { parseSetting, SETTING_KEYS } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";

/** Every admin change is a database function that checks admin rights itself. */
async function run(form: FormData, fn: string, args: Record<string, unknown> = {}) {
  const back = safeNext(String(form.get("back") ?? "/admin"));
  const supabase = await createClient();
  const { error } = await supabase.rpc(fn, { order_id: String(form.get("id") ?? ""), ...args });
  redirect(error ? `${back}?error=${errorCode(error)}` : back);
}

export async function markPaid(form: FormData) {
  await run(form, "mark_paid");
}

export async function rejectPayment(form: FormData) {
  await run(form, "reject_payment");
}

export async function deliver(form: FormData) {
  await run(form, "deliver");
}

export async function retry(form: FormData) {
  await run(form, "retry");
}

export async function refund(form: FormData) {
  await run(form, "refund", { amount: Number.parseInt(String(form.get("amount") ?? ""), 10) || 0 });
}

export async function saveSettings(form: FormData) {
  const values = SETTING_KEYS.map((key) => [key, parseSetting(key, String(form.get(key) ?? ""))] as const);
  if (values.some(([, value]) => value === null)) redirect("/admin/settings?error=bad_setting");
  const supabase = await createClient();
  for (const [key, value] of values) {
    // RLS lets only admins update; for anyone else no row changes.
    const { data, error } = await supabase.from("settings").update({ value }).eq("key", key).select("key");
    if (error || !data?.length) redirect("/admin/settings?error=not_allowed");
  }
  redirect("/admin/settings?saved=1");
}
```

- [ ] **Step 6: `ActionButton` in `web/app/ui.tsx`** (append)

```tsx
/** A one-button form that posts an order id to an admin action and comes back to `back`. */
export function ActionButton({
  action,
  id,
  back,
  quiet,
  children,
}: {
  action: (form: FormData) => Promise<void>;
  id: string;
  back: string;
  quiet?: boolean;
  children: ReactNode;
}) {
  return (
    <form action={action}>
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="back" value={back} />
      <button type="submit" className={quiet ? "btn-quiet" : "btn"}>
        {children}
      </button>
    </form>
  );
}
```

- [ ] **Step 7: Admin gate**

`web/app/admin/layout.tsx`:

```tsx
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import { isAdmin } from "@/lib/auth";

export const metadata: Metadata = { title: "Admin" };

export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
      <AdminOnly>{children}</AdminOnly>
    </Suspense>
  );
}

/** Hides admin pages from everyone else. The database checks admin rights again on every read and change. */
async function AdminOnly({ children }: { children: ReactNode }) {
  if (!(await isAdmin())) notFound();
  return (
    <div className="space-y-6">
      <nav aria-label="Admin" className="flex gap-4 text-sm font-medium">
        <Link href="/admin">Queues</Link>
        <Link href="/admin/settings">Settings</Link>
      </nav>
      {children}
    </div>
  );
}
```

- [ ] **Step 8: Queues page**

`web/app/admin/page.tsx`:

```tsx
import Link from "next/link";
import { Suspense, type ReactNode } from "react";
import { errorMessage, num, orderCode, taka, type Order } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";
import { ActionButton } from "@/app/ui";
import { markPaid, rejectPayment } from "./actions";

export default function AdminPage({ searchParams }: PageProps<"/admin">) {
  return (
    <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
      <Queues searchParams={searchParams} />
    </Suspense>
  );
}

async function Queues({ searchParams }: Pick<PageProps<"/admin">, "searchParams">) {
  const { error } = await searchParams;
  const { data } = await (await createClient())
    .from("orders")
    .select("*")
    .in("status", ["awaiting_payment", "paid", "processing", "review", "failed"])
    .order("created_at", { ascending: true });
  const orders = (data ?? []) as Order[];
  const message = errorMessage(error);

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-semibold">Queues</h1>
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      <Queue
        title="Payments to check"
        empty="No TrxIDs waiting."
        orders={orders.filter((o) => o.status === "awaiting_payment" && o.trx_id)}
      >
        {(o) => (
          <>
            <span>
              <OrderLink order={o} /> · {o.email} · {taka(o.price_bdt)} · TrxID{" "}
              <span className="font-mono">{o.trx_id}</span>
            </span>
            <span className="flex gap-2">
              <ActionButton action={markPaid} id={o.id} back="/admin">
                Mark paid
              </ActionButton>
              <ActionButton action={rejectPayment} id={o.id} back="/admin" quiet>
                Reject
              </ActionButton>
            </span>
          </>
        )}
      </Queue>
      <Queue title="Ready for review" empty="Nothing to review." orders={orders.filter((o) => o.status === "review")}>
        {(o) => (
          <>
            <span>
              <OrderLink order={o} /> · {o.email} · {num(o.words)} words · {o.score !== null ? `${Number(o.score)}%` : "no score"}
              {belowTarget(o) > 0 && <strong className="text-amber-800"> · {belowTarget(o)} below target</strong>}
            </span>
            <Link href={`/admin/orders/${o.id}`} className="btn-quiet">
              Review
            </Link>
          </>
        )}
      </Queue>
      <Queue title="Failed" empty="No failures." orders={orders.filter((o) => o.status === "failed")}>
        {(o) => (
          <>
            <span>
              <OrderLink order={o} /> · {o.email} · <span className="text-red-800">{o.fail_reason ?? "no reason given"}</span>
            </span>
            <Link href={`/admin/orders/${o.id}`} className="btn-quiet">
              Open
            </Link>
          </>
        )}
      </Queue>
      <Queue
        title="In progress"
        empty="Nothing queued."
        orders={orders.filter((o) => o.status === "paid" || o.status === "processing")}
      >
        {(o) => (
          <span>
            <OrderLink order={o} /> · {o.email} · {o.status === "paid" ? "waiting for the worker" : "processing"}
          </span>
        )}
      </Queue>
    </div>
  );
}

function belowTarget(o: Order): number {
  return o.report?.chunks.filter((c) => c.below_target).length ?? 0;
}

function OrderLink({ order }: { order: Order }) {
  return (
    <Link href={`/admin/orders/${order.id}`} className="font-mono font-medium hover:underline">
      {orderCode(order.id)}
    </Link>
  );
}

function Queue({
  title,
  empty,
  orders,
  children,
}: {
  title: string;
  empty: string;
  orders: Order[];
  children: (o: Order) => ReactNode;
}) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">
        {title} <span className="font-normal text-zinc-500">({orders.length})</span>
      </h2>
      {orders.length === 0 ? (
        <p className="text-sm text-zinc-600">{empty}</p>
      ) : (
        <ul className="card divide-y divide-zinc-100 p-0">
          {orders.map((o) => (
            <li key={o.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm">
              {children(o)}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
```

- [ ] **Step 9: Order review page**

`web/app/admin/orders/[id]/page.tsx`:

```tsx
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { canDownload, errorMessage, formatDate, num, orderCode, taka, type Order, type Report } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";
import { deliver, markPaid, refund, rejectPayment, retry } from "@/app/admin/actions";
import { ActionButton, Item } from "@/app/ui";

export default function AdminOrderPage(props: PageProps<"/admin/orders/[id]">) {
  return (
    <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
      <AdminOrder {...props} />
    </Suspense>
  );
}

async function AdminOrder({ params, searchParams }: PageProps<"/admin/orders/[id]">) {
  const { id } = await params;
  const { error } = await searchParams;
  const { data } = await (await createClient()).from("orders").select("*").eq("id", id).maybeSingle();
  if (!data) notFound();
  const order = data as Order;
  const message = errorMessage(error);
  const dash = "–";

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm text-zinc-600">
          <Link href="/admin">Queues</Link> / <span className="font-mono">{orderCode(order.id)}</span>
        </p>
        <h1 className="mt-1 text-2xl font-semibold break-words">{order.filename}</h1>
        <p className="text-sm text-zinc-600">{order.email}</p>
      </div>
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      <dl className="card grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Item label="Status">{order.status}</Item>
        <Item label="Words">{num(order.words)}</Item>
        <Item label="Price">{taka(order.price_bdt)}</Item>
        <Item label="TrxID">
          <span className="font-mono">{order.trx_id ?? dash}</span>
        </Item>
        <Item label="Placed">{formatDate(order.created_at)}</Item>
        <Item label="Paid">{order.paid_at ? formatDate(order.paid_at) : dash}</Item>
        <Item label="Score">{order.score !== null ? `${Number(order.score)}%` : dash}</Item>
        <Item label="Refunded">{order.refund_bdt ? taka(order.refund_bdt) : dash}</Item>
      </dl>
      {order.fail_reason && <p className="error">Failed: {order.fail_reason}</p>}
      <Actions order={order} />
      {order.report && <ReportView report={order.report} />}
    </div>
  );
}

function Actions({ order }: { order: Order }) {
  const back = `/admin/orders/${order.id}`;
  const s = order.status;
  const refundable = s === "paid" || s === "review" || s === "failed";
  return (
    <section className="card space-y-4" aria-labelledby="actions">
      <h2 id="actions" className="text-lg font-semibold">
        Actions
      </h2>
      <div className="flex flex-wrap items-end gap-3">
        {s === "awaiting_payment" && order.trx_id && (
          <>
            <ActionButton action={markPaid} id={order.id} back={back}>
              Mark paid
            </ActionButton>
            <ActionButton action={rejectPayment} id={order.id} back={back} quiet>
              Reject TrxID
            </ActionButton>
          </>
        )}
        {canDownload(order, true) && (
          <a href={`/orders/${order.id}/download`} className="btn-quiet">
            Download result
          </a>
        )}
        {s === "review" && (
          <ActionButton action={deliver} id={order.id} back={back}>
            Deliver
          </ActionButton>
        )}
        {s === "failed" && (
          <ActionButton action={retry} id={order.id} back={back}>
            Retry
          </ActionButton>
        )}
        {refundable && (
          <form action={refund} className="flex items-end gap-2">
            <input type="hidden" name="id" value={order.id} />
            <input type="hidden" name="back" value={back} />
            <div>
              <label htmlFor="amount" className="block text-xs text-zinc-600">
                Refund, ৳ (full: {order.price_bdt})
              </label>
              <input
                id="amount"
                name="amount"
                type="number"
                min={1}
                max={order.price_bdt}
                step={1}
                defaultValue={order.price_bdt}
                required
                className="input w-32"
              />
            </div>
            <button type="submit" className="btn-quiet">
              Record refund
            </button>
          </form>
        )}
      </div>
      {s === "awaiting_payment" && !order.trx_id && (
        <p className="text-sm text-zinc-600">Waiting for the customer’s TrxID.</p>
      )}
      {refundable && (
        <p className="text-sm text-zinc-600">
          Send the money back by bKash first, then record it here. The full price closes the order as refunded, a
          smaller amount as partly refunded. Neither gives the customer a download.
        </p>
      )}
    </section>
  );
}

function ReportView({ report }: { report: Report }) {
  const th = "px-4 py-3 font-medium";
  const td = "px-4 py-3";
  return (
    <section className="space-y-3" aria-labelledby="report">
      <h2 id="report" className="text-lg font-semibold">
        Report: {Number(report.score)}% human overall
      </h2>
      <div className="card overflow-x-auto p-0">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-zinc-200 text-zinc-600">
            <tr>
              <th scope="col" className={th}>Chunk</th>
              <th scope="col" className={th}>Words</th>
              <th scope="col" className={th}>Best round</th>
              <th scope="col" className={th}>Score</th>
              <th scope="col" className={th}>Target</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100">
            {report.chunks.map((c) => (
              <tr key={c.chunk} className={c.below_target ? "bg-amber-50" : undefined}>
                <td className={`${td} font-mono`}>{c.chunk}</td>
                <td className={td}>{num(c.words)}</td>
                <td className={td}>{c.best_round}</td>
                <td className={td}>{c.score}%</td>
                <td className={td}>{c.below_target ? <strong className="text-amber-800">Below target</strong> : "Met"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {report.chunks
        .filter((c) => c.checks)
        .map((c) => (
          <details key={c.chunk} className="card" open={c.below_target}>
            <summary className="cursor-pointer font-medium">Things to check: {c.chunk}</summary>
            <pre className="mt-3 font-sans text-sm whitespace-pre-wrap text-zinc-700">{c.checks}</pre>
          </details>
        ))}
    </section>
  );
}
```

- [ ] **Step 10: Settings page**

`web/app/admin/settings/page.tsx`:

```tsx
import { Suspense } from "react";
import { errorMessage } from "@/lib/orders";
import { getSettings } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { saveSettings } from "../actions";

export default function SettingsPage({ searchParams }: PageProps<"/admin/settings">) {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
        <SettingsForm searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function SettingsForm({ searchParams }: Pick<PageProps<"/admin/settings">, "searchParams">) {
  const { error, saved } = await searchParams;
  const s = await getSettings(await createClient());
  const message = errorMessage(error);
  return (
    <form action={saveSettings} className="card max-w-md space-y-4">
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      {saved && (
        <p role="status" className="notice">
          Saved.
        </p>
      )}
      <Field name="price_per_1000_bdt" label="Price per 1,000 words (৳)" type="number" defaultValue={s.price_per_1000_bdt || ""} />
      <Field name="max_words" label="Largest order (words)" type="number" defaultValue={s.max_words} />
      <Field name="bkash_number" label="bKash number customers send money to" type="tel" defaultValue={s.bkash_number} placeholder="01XXXXXXXXX" />
      <p className="text-sm text-zinc-600">
        A new price applies to new orders only. Ordering stays closed while the price is empty or the bKash number is
        missing.
      </p>
      <button type="submit" className="btn">
        Save
      </button>
    </form>
  );
}

function Field({
  name,
  label,
  type,
  defaultValue,
  placeholder,
}: {
  name: string;
  label: string;
  type: "number" | "tel";
  defaultValue: string | number;
  placeholder?: string;
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={name} className="block text-sm font-medium">
        {label}
      </label>
      <input
        id={name}
        name={name}
        type={type}
        min={type === "number" ? 1 : undefined}
        step={type === "number" ? 1 : undefined}
        defaultValue={defaultValue}
        placeholder={placeholder}
        required
        className="input"
      />
    </div>
  );
}
```

- [ ] **Step 11: Check tests, lint and build**

Run (in `web/`): `npm test && npm run lint && NEXT_PUBLIC_SUPABASE_URL=http://localhost:54321 NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=x SUPABASE_SECRET_KEY=x npm run build`
Expected: tests pass; no lint errors; build lists `/admin`, `/admin/orders/[id]`, `/admin/settings`.

- [ ] **Step 12: Commit and push**

```bash
git add web
git commit -m "feat(web): admin payment check, review queue with chunk report, deliver, refund, settings

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

### Task 8: Privacy and terms, owner setup notes

**Files:**
- Create: `web/lib/legal.ts`, `web/tests/legal.test.ts`, `web/app/privacy/page.tsx`, `web/app/terms/page.tsx`, `web/README.md`
- Modify: `CLAUDE.md`

**Interfaces:**
- Consumes: `SITE` (Task 1), `RETENTION_DAYS` (Task 2).
- Produces: `type Section = { title: string; body: string[] }`, `PRIVACY: Section[]`, `TERMS: Section[]`, `UPDATED: string` (`lib/legal.ts`).

- [ ] **Step 1: Write the failing test**

`web/tests/legal.test.ts`:

```ts
import { expect, test } from "vitest";
import { PRIVACY, TERMS, type Section } from "@/lib/legal";

const text = (sections: Section[]) => sections.flatMap((s) => [s.title, ...s.body]).join("\n");

test("the privacy policy says where documents go and when they are deleted", () => {
  const t = text(PRIVACY);
  expect(t).toMatch(/StealthWriter/);
  expect(t).toMatch(/Anthropic/);
  expect(t).toMatch(/deleted 14 days after/);
});

test("the terms limit the service to non-academic use", () => {
  const t = text(TERMS);
  expect(t).toMatch(/graded academic work/);
  expect(t).not.toMatch(/Turnitin/i);
});
```

- [ ] **Step 2: Run it to see it fail**

Run: `npm test -- tests/legal.test.ts`
Expected: FAIL, `Failed to resolve import "@/lib/legal"`.

- [ ] **Step 3: Write `web/lib/legal.ts`**

```ts
import { RETENTION_DAYS } from "@/lib/orders";
import { SITE } from "@/lib/site";

export type Section = { title: string; body: string[] };

export const UPDATED = "14 December 2026";

export const PRIVACY: Section[] = [
  {
    title: "Who we are",
    body: [
      `${SITE.name} is a done-for-you service that rewrites business documents so they read naturally. This policy explains what we collect, where your documents go, and when we delete them.`,
    ],
  },
  {
    title: "What we collect",
    body: [
      "Your Google account name and email address, when you sign in. We never see your Google password.",
      "The documents you upload or paste, and the humanized result.",
      "Order details: word count, price, status, human score, and the bKash transaction ID (TrxID) you give us. We never see your bKash PIN or balance.",
    ],
  },
  {
    title: "Where your documents go",
    body: [
      "To do the work, the text of your document passes through two outside services. StealthWriter writes several rewritten versions of each part of your text and scores how human it reads. Anthropic’s Claude, an AI model, combines the best of those versions and checks every number, name and term against your original.",
      "Your files are kept in private cloud storage (Supabase) and on the computer that runs the work. A person on our side reads the result before it is delivered.",
      "Each of these services handles the text under its own terms. Please don’t send us documents you aren’t allowed to share with them.",
    ],
  },
  {
    title: "When we delete it",
    body: [
      `Your uploaded file, the result and every working copy are deleted ${RETENTION_DAYS} days after you place the order. Download your result before then.`,
      "We keep the order record (date, word count, price, status, score and TrxID) for our accounts, but not the document.",
    ],
  },
  {
    title: "What we don’t do",
    body: [
      "We don’t sell your data, use your documents for marketing, or show them to anyone beyond the services and the review described above.",
    ],
  },
];

export const TERMS: Section[] = [
  {
    title: "The service",
    body: [
      `${SITE.name} rewrites business writing, such as reports, proposals, letters and emails, so it reads naturally, and checks that every number, name and term survives. We aim for a human score of 90% or more on StealthWriter’s AI check, but no one can promise how a detector will judge a text, and we don’t guarantee any score.`,
    ],
  },
  {
    title: "Business use only",
    body: [
      "The service is for business and professional writing. You may not use it for coursework, assignments, theses, exam answers or any other graded academic work. We may cancel orders that break this rule.",
    ],
  },
  {
    title: "Your documents",
    body: [
      "You must own the document or have the right to have it rewritten, and it must not contain anything illegal. Read the result before you use it: you are responsible for the final document.",
    ],
  },
  {
    title: "Price and payment",
    body: [
      "The price is set per 1,000 words, counting every word in the document and rounding up to the next 1,000. You see it before you pay. Payment is by bKash, and work starts once we have confirmed your TrxID.",
    ],
  },
  {
    title: "Delivery and refunds",
    body: [
      "We deliver within 24 hours of confirming your payment, after a person on our side has checked the result. If we can’t produce a result we are willing to deliver, we refund all or part of the price to the bKash number you paid from.",
    ],
  },
  {
    title: "Deletion",
    body: [
      `Files are deleted ${RETENTION_DAYS} days after the order is placed. Download your result before then.`,
    ],
  },
  {
    title: "Changes",
    body: ["We may update these terms. The date below shows the current version."],
  },
];
```

- [ ] **Step 4: Run it to see it pass**

Run: `npm test -- tests/legal.test.ts`
Expected: PASS, 2 tests.

- [ ] **Step 5: The two pages**

`web/app/privacy/page.tsx`:

```tsx
import type { Metadata } from "next";
import { PRIVACY, UPDATED } from "@/lib/legal";
import { SITE } from "@/lib/site";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <article className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold">Privacy policy</h1>
      {PRIVACY.map((s) => (
        <section key={s.title} className="space-y-2">
          <h2 className="text-lg font-semibold">{s.title}</h2>
          {s.body.map((p) => (
            <p key={p} className="text-zinc-700">
              {p}
            </p>
          ))}
        </section>
      ))}
      {SITE.contact && (
        <p className="text-zinc-700">
          Questions or a request to delete your data sooner: <a href={`mailto:${SITE.contact}`} className="underline">{SITE.contact}</a>.
        </p>
      )}
      <p className="text-sm text-zinc-500">Last updated {UPDATED}.</p>
    </article>
  );
}
```

`web/app/terms/page.tsx`:

```tsx
import type { Metadata } from "next";
import { TERMS, UPDATED } from "@/lib/legal";
import { SITE } from "@/lib/site";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  return (
    <article className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold">Terms of service</h1>
      {TERMS.map((s) => (
        <section key={s.title} className="space-y-2">
          <h2 className="text-lg font-semibold">{s.title}</h2>
          {s.body.map((p) => (
            <p key={p} className="text-zinc-700">
              {p}
            </p>
          ))}
        </section>
      ))}
      {SITE.contact && (
        <p className="text-zinc-700">
          Contact: <a href={`mailto:${SITE.contact}`} className="underline">{SITE.contact}</a>.
        </p>
      )}
      <p className="text-sm text-zinc-500">Last updated {UPDATED}.</p>
    </article>
  );
}
```

- [ ] **Step 6: `web/README.md`**

````markdown
# Web app

Next.js 16.5 (App Router) + Supabase. Customers sign in with Google, upload or paste a document, pay by bKash and download the result; the operator checks payments and reviews results at `/admin`. Plan: `docs/superpowers/plans/2026-12-14-web-orders-app.md`.

Next.js 16.5 differs from older versions: read `AGENTS.md` and `node_modules/next/dist/docs/` before changing Next code.

## Commands (in `web/`)

```bash
npm install
npm run dev     # http://localhost:3000, needs .env.local (copy .env.example)
npm test        # unit tests + database tests (PGlite: the real migration, no Docker)
npm run lint
npm run build
```

## One-time setup (owner)

1. **Supabase project.** Create one at supabase.com (region close to Bangladesh, e.g. Singapore). From Project Settings → API Keys copy the project URL, the publishable key and a secret key into `.env.local` (and later into Vercel).
2. **Database.** In the SQL editor, run `supabase/migrations/20261214120000_orders.sql` once. Then make yourself admin with your Google address in lower case:
   `insert into public.admins (email) values ('you@gmail.com');`
3. **Google OAuth client.** Google Cloud Console → APIs & Services → OAuth consent screen: External, app name, support email, publish. Credentials → Create OAuth client ID → Web application. Authorized redirect URI: `https://<project-ref>.supabase.co/auth/v1/callback`.
4. **Supabase Auth.** Authentication → Sign In / Providers: enable Google with that client ID and secret. Turn off Email and every other provider, so Google is the only way in. Authentication → URL Configuration: Site URL `https://<your-app>.vercel.app`; Redirect URLs `https://<your-app>.vercel.app/auth/callback` and `http://localhost:3000/auth/callback`.
5. **Vercel.** Import the GitHub repo, set Root Directory to `web`. Environment variables: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY` (mark it sensitive), `NEXT_PUBLIC_CONTACT_EMAIL`. Deploy.
6. **Open for orders.** Sign in on the site, open `/admin/settings`, set the price per 1,000 words and your bKash number. Ordering stays closed until both are set.
7. **GitHub.** Add the `web` check to `main`'s required status checks, next to `test`.
8. **Check privacy.** Sign in with two Google accounts, place an order with each, and confirm each sees only its own.
````

- [ ] **Step 7: Root `CLAUDE.md`**

In the Layout table replace the `web/` row with:

```markdown
| `web/` | Next.js 16.5 + Supabase app: Google login, upload → price → bKash TrxID, order history, admin payment check and review (plan 2). Read `web/AGENTS.md` before writing Next code. |
```

In the Commands block add:

```bash
cd web && npm test                                                      # web tests (Vitest; PGlite runs the migration)
cd web && npm run dev                                                   # web app on localhost:3000 (needs web/.env.local)
```

- [ ] **Step 8: Check tests, lint and build**

Run (in `web/`): `npm test && npm run lint && NEXT_PUBLIC_SUPABASE_URL=http://localhost:54321 NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=x SUPABASE_SECRET_KEY=x npm run build`
Expected: all pass; `/privacy` and `/terms` static.

- [ ] **Step 9: Commit and push**

```bash
git add web CLAUDE.md
git commit -m "feat(web): privacy and terms pages, owner setup notes

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
```

---

### Task 9: Verify and finish

- [ ] **Step 1: Run everything**

```bash
cd web && npm test && npm run lint && npm run build && cd ..
python -m unittest discover -s .claude/skills/stealth-humanizer/tests
```

Expected: all web tests pass; lint clean; build succeeds; skill tests OK.

- [ ] **Step 2: Smoke run without a Supabase project**

With `web/.env.local` holding the placeholder values from the CI job, run `npm run dev` and open in the browser pane: `/` (home), `/login` (Google button), `/privacy`, `/terms` render; `/new` and `/admin` redirect to `/login?next=...`. Stop the dev server.

- [ ] **Step 3: Finish** with `superpowers:verification-before-completion`, then mark the PR ready for review (the owner runs `/ship`; Claude never merges).
