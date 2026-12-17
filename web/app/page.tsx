import { createClient } from "@supabase/supabase-js";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense, type ReactNode } from "react";
import { MAX_FILE_MB } from "@/lib/files";
import { num, priceBdt, RETENTION_DAYS, taka } from "@/lib/orders";
import { getSettings, isOpen, type Settings } from "@/lib/settings";
import { ArrowRight } from "./icons";
import { ApprovalMark, Kept, StatusTrack } from "./ui";

export default function Home() {
  return (
    <div className="space-y-24 sm:space-y-32">
      <section className="grid items-center gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.08fr)] lg:gap-16 lg:py-8">
        <div className="space-y-7">
          <h1 className="text-[38px] leading-[1.06] tracking-[-0.025em] sm:text-[52px]">
            Reads like a person wrote it{" "}
            <span className="block text-fg-3">Every figure stays the same</span>
          </h1>
          <p className="max-w-[34rem] text-lg leading-8 text-fg-2">
            Send a report, proposal or email drafted with AI help. We rewrite it, check every number, name and term
            against your original, and a person approves it before you download the DOCX.
          </p>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <Link href="/new" className="btn btn-lg">
              Start an order
              <ArrowRight />
            </Link>
            <a href="#pricing" className="text-sm text-fg-2 transition-colors duration-150 hover:text-fg">
              How pricing works
            </a>
          </div>
        </div>
        <ExampleDocument />
      </section>

      <section aria-labelledby="how" className="space-y-10">
        <h2 id="how" className="text-2xl tracking-[-0.01em]">
          How an order works
        </h2>
        <div className="divide-y divide-line border-y border-line">
          <Step
            title="Upload or paste"
            text={`A DOCX, a PDF up to ${MAX_FILE_MB} MB, or plain text. We count every word and show the price before you pay.`}
          >
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
              <dt className="text-fg-3">File</dt>
              <dd className="figure truncate text-fg-2">q3-operations-report.docx</dd>
              <dt className="text-fg-3">Words</dt>
              <dd className="figure text-fg">2,140</dd>
              <dt className="text-fg-3">Charged as</dt>
              <dd className="figure text-fg">3 × 1,000 words</dd>
            </dl>
          </Step>
          <Step
            title="Pay with bKash"
            text="Send the amount with your order code as the reference, then enter the TrxID from your bKash message. We confirm it by hand."
          >
            <div className="space-y-3 text-sm">
              <div className="flex items-center justify-between gap-4">
                <span className="text-fg-3">Reference</span>
                <span className="figure text-fg">A1B2C3D4</span>
              </div>
              <div className="flex h-10 items-center rounded-(--radius-control) border border-line bg-sunken px-3">
                <span className="figure text-fg">9AB3CD45EF</span>
              </div>
            </div>
          </Step>
          <Step
            title="Download within 24 hours"
            text="We humanize the text, check it against your original and approve it. A DOCX keeps its headings, tables and styles."
          >
            <StatusTrack status="delivered" />
          </Step>
        </div>
      </section>

      <section id="pricing" aria-labelledby="pricing-title" className="grid scroll-mt-8 gap-10 lg:grid-cols-2">
        <div className="space-y-3">
          <h2 id="pricing-title" className="text-2xl tracking-[-0.01em]">
            Pricing
          </h2>
          <p className="max-w-[34rem] text-fg-2">
            One price per 1,000 words. Every word in the document counts, headings and tables included, and the total
            rounds up to the next 1,000. You see the exact price before you pay, and payment is by bKash.
          </p>
        </div>
        <Suspense fallback={<PriceCard>{null}</PriceCard>}>
          <LivePrice />
        </Suspense>
      </section>

      <section className="grid gap-10 border-t border-line pt-12 sm:grid-cols-2">
        <div className="space-y-2">
          <h2 className="text-base">Business writing only</h2>
          <p className="text-sm leading-6 text-fg-2">
            Reports, proposals, letters and emails. Not for coursework, assignments or any other graded academic
            work. See the{" "}
            <Link href="/terms" className="link">
              terms
            </Link>
            .
          </p>
        </div>
        <div className="space-y-2">
          <h2 className="text-base">Deleted after {RETENTION_DAYS} days</h2>
          <p className="text-sm leading-6 text-fg-2">
            Your document passes through StealthWriter and Anthropic’s Claude, and every copy we hold is deleted{" "}
            {RETENTION_DAYS} days after you order. See the{" "}
            <Link href="/privacy" className="link">
              privacy policy
            </Link>
            .
          </p>
        </div>
      </section>
    </div>
  );
}

/** The hero visual: one illustrative paragraph before and after, kept figures underlined. */
function ExampleDocument() {
  return (
    <figure className="overflow-hidden rounded-(--radius-card) border border-line bg-surface">
      <div className="flex h-11 items-center justify-between gap-4 border-b border-line px-5">
        <span className="figure truncate text-xs text-fg-3">q3-operations-report.docx</span>
        <span className="text-xs text-fg-3">Example</span>
      </div>
      <div className="space-y-5 p-5 sm:p-7">
        <div className="space-y-2">
          <p className="label">Your draft</p>
          <p className="text-[15px] leading-7 text-fg-3">
            In <Kept muted>Q3 2026</Kept>, the <Kept muted>Chattogram</Kept> warehouse delivered a significant{" "}
            <Kept muted>14%</Kept> reduction in dispatch delays, underscoring our commitment to operational excellence
            and driving <Kept muted>BDT 4.2 crore</Kept> in savings.
          </p>
        </div>
        <div className="space-y-2 border-t border-line pt-5">
          <p className="label">What you get back</p>
          <p className="text-[15px] leading-7 text-fg">
            Dispatch delays at the <Kept>Chattogram</Kept> warehouse fell <Kept>14%</Kept> in <Kept>Q3 2026</Kept>.
            Simpler loading schedules did most of the work, and the savings came to <Kept>BDT 4.2 crore</Kept>.
          </p>
          <p className="text-xs text-fg-3">Underlined: kept exactly as you wrote it</p>
        </div>
      </div>
      <figcaption className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-sunken px-5 py-3">
        <span className="text-sm text-fg-2">
          Human score <span className="figure text-fg">93%</span>
        </span>
        <ApprovalMark />
      </figcaption>
    </figure>
  );
}

function Step({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <div className="grid gap-6 py-8 md:grid-cols-[minmax(0,1fr)_minmax(0,28rem)] md:items-center md:gap-16">
      <div className="space-y-2">
        <h3 className="text-lg">{title}</h3>
        <p className="max-w-[34rem] text-fg-2">{text}</p>
      </div>
      <div className="rounded-(--radius-card) border border-line bg-surface p-5">{children}</div>
    </div>
  );
}

function PriceCard({ children }: { children: ReactNode }) {
  return <div className="min-h-40 rounded-(--radius-card) border border-line bg-surface p-6">{children}</div>;
}

/** Today's price from the admin settings (readable without signing in). */
async function LivePrice() {
  await connection();
  let s: Settings | null = null;
  try {
    s = await getSettings(
      createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!, {
        auth: { persistSession: false },
      }),
    );
  } catch {
    s = null;
  }
  if (!s || !isOpen(s)) {
    return (
      <PriceCard>
        <p className="text-fg">Ordering opens soon</p>
        <p className="mt-2 text-sm text-fg-2">The price per 1,000 words will show here.</p>
      </PriceCard>
    );
  }
  const example = Math.min(2140, s.max_words);
  return (
    <PriceCard>
      <p className="figure text-[32px] leading-none text-fg">{taka(s.price_per_1000_bdt)}</p>
      <p className="mt-2 text-sm text-fg-2">per 1,000 words</p>
      <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 border-t border-line pt-5 text-sm">
        <dt className="text-fg-3">Largest order</dt>
        <dd className="figure text-fg">{num(s.max_words)} words</dd>
        <dt className="text-fg-3">{num(example)} words</dt>
        <dd className="figure text-fg">{taka(priceBdt(example, s.price_per_1000_bdt))}</dd>
      </dl>
    </PriceCard>
  );
}
