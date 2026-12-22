import { createClient } from "@supabase/supabase-js";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense, type CSSProperties, type ReactNode } from "react";
import { MAX_FILE_MB } from "@/lib/files";
import { num, priceBdt, RETENTION_DAYS, taka } from "@/lib/orders";
import { getSettings, isOpen, type Settings } from "@/lib/settings";
import { ArrowRight, Check, X } from "./icons";
import { Kept, Seal, StatusTrack } from "./ui";

export default function Home() {
  return (
    <div className="space-y-20 sm:space-y-28">
      <section className="space-y-10 sm:space-y-12">
        <div className="space-y-6">
          <h1 className="text-[40px] leading-[1.04] tracking-[-0.025em] sm:text-[52px] lg:text-[62px]">
            Your report, rewritten to read human.{" "}
            <span className="lg:block">Every figure stays the same.</span>
          </h1>
          <div className="flex flex-wrap items-center justify-between gap-x-12 gap-y-6">
            <p className="max-w-[37rem] text-lg leading-7 text-fg-2">
              Send a report, proposal or email you drafted with AI help. We rewrite it, check every number, name and
              term against your original, and a person approves it before you download.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Link href="/new" className="btn btn-lg">
                Start an order
                <ArrowRight width={18} height={18} strokeWidth={2} />
              </Link>
              <a href="#pricing" className="btn-quiet btn-lg">
                See the price
              </a>
            </div>
          </div>
        </div>
        <Comparison />
      </section>

      <section id="process" aria-labelledby="process-title" className="scroll-mt-8 space-y-10">
        <div className="grid gap-x-12 gap-y-4 lg:grid-cols-2 lg:items-end">
          <h2 id="process-title" className="section-title">
            Five rewrites of each part. Only sentences that stay true are used.
          </h2>
          <p className="max-w-[34rem] text-fg-2 lg:pb-1">
            A single rewrite can change a number or drop a name. So we make five, compare each sentence with yours, and
            build the result from the ones that kept your facts.
          </p>
        </div>
        <SentenceBench />
        <dl className="grid gap-x-12 gap-y-6 sm:grid-cols-3">
          <Fact term="Scored, then revised">
            We score each part for how human it reads. Below 90%, we revise it, up to three rounds.
          </Fact>
          <Fact term="Original kept when in doubt">
            If no rewrite of a paragraph is faithful, your own paragraph stays.
          </Fact>
          <Fact term="Approved by a person">
            A person reads the result and the list of things to check. Only then can you download it.
          </Fact>
        </dl>
      </section>

      <section aria-labelledby="order-title" className="space-y-10">
        <h2 id="order-title" className="section-title">
          From upload to download within 24 hours of payment
        </h2>
        <ol className="grid gap-5 lg:grid-cols-12">
          <Step
            className="lg:col-span-6"
            title="Upload or paste"
            text={`A DOCX, a PDF up to ${MAX_FILE_MB} MB, or plain text. You see the word count and the price first.`}
          >
            <dl className="tray grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 px-4 py-3.5 text-[15px]">
              <dt className="text-fg-3">File</dt>
              <dd className="truncate text-right text-fg">q3-operations-report.docx</dd>
              <dt className="text-fg-3">Words</dt>
              <dd className="figure text-right text-fg">2,140</dd>
              <dt className="text-fg-3">Charged as</dt>
              <dd className="figure text-right text-fg">3 × 1,000 words</dd>
            </dl>
          </Step>
          <Step
            className="lg:col-span-6"
            title="Pay with bKash"
            text="Send the amount with your order code as the reference, then enter the TrxID from your bKash message. We confirm it by hand."
          >
            <dl className="tray grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 px-4 py-3.5 text-[15px]">
              <dt className="text-fg-3">In the bKash app</dt>
              <dd className="text-right text-fg">Send Money</dd>
              <dt className="text-fg-3">Reference</dt>
              <dd className="code text-right text-fg">A1B2C3D4</dd>
              <dt className="text-fg-3">TrxID</dt>
              <dd className="code text-right text-fg">9AB3CD45EF</dd>
            </dl>
          </Step>
          <Step
            className="lg:col-span-12 lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)] lg:items-center lg:gap-12"
            title="Follow it, then download"
            text="Your order page shows each stage. A DOCX comes back with its headings, tables and styles in place."
          >
            <StatusTrack status="delivered" />
          </Step>
        </ol>
      </section>

      <section
        id="pricing"
        aria-labelledby="pricing-title"
        className="slab grid scroll-mt-8 items-center gap-10 p-6 sm:p-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-16 lg:p-12"
      >
        <div className="flex flex-col items-start gap-5">
          <h2 id="pricing-title" className="section-title">
            One price per 1,000 words
          </h2>
          <p className="max-w-[34rem] text-fg-2">
            Every word in the document counts, headings and tables included, and the total rounds up to the next
            1,000. You see the exact price before you pay.
          </p>
          <Link href="/new" className="btn mt-2">
            Get your price
          </Link>
        </div>
        <Suspense fallback={<PriceCard>{null}</PriceCard>}>
          <LivePrice />
        </Suspense>
      </section>

      <section aria-labelledby="limits" className="grid gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <h2 id="limits" className="text-[26px] leading-tight tracking-[-0.01em]">
          Before you send it
        </h2>
        <dl className="divide-y divide-line border-y border-line">
          <Limit term="Business writing only">
            Reports, proposals, letters and emails. Not for coursework, assignments or any other graded academic work.
            See the{" "}
            <Link href="/terms" className="link">
              terms
            </Link>
            .
          </Limit>
          <Limit term={`Deleted after ${RETENTION_DAYS} days`}>
            Your document passes through StealthWriter and Anthropic’s Claude. Every copy we hold is deleted{" "}
            {RETENTION_DAYS} days after you order. See the{" "}
            <Link href="/privacy" className="link">
              privacy policy
            </Link>
            .
          </Limit>
          <Limit term="No promised score">
            We aim for 90% or more on StealthWriter’s AI check, and we show you the score. No one can promise how
            another detector will judge a text.
          </Limit>
        </dl>
      </section>
    </div>
  );
}

/** A kept figure in the hero result; `i` sets its turn in the press-in moment. */
function Pressed({ i, children }: { i: number; children: ReactNode }) {
  return (
    <mark className="kept" style={{ "--i": i } as CSSProperties}>
      {children}
    </mark>
  );
}

/** The hero: one illustrative page before and after, with the check that joins them. */
function Comparison() {
  return (
    <figure className="slab p-2 sm:p-3">
      <figcaption className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 px-3 pt-2 pb-3 text-sm text-fg-3 sm:px-4">
        <span className="font-medium text-fg-2">q3-operations-report.docx</span>
        <span>Example document</span>
      </figcaption>
      <div className="grid gap-2 sm:gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.12fr)_15rem]">
        <div className="tray space-y-3 p-5 sm:p-6">
          <p className="label">Your draft</p>
          <p className="font-display text-xl font-semibold text-fg-2">3. Dispatch performance</p>
          <p className="leading-7 text-fg-2">
            In <Kept muted>Q3 2026</Kept>, the <Kept muted>Chattogram</Kept> warehouse delivered a significant{" "}
            <Kept muted>14%</Kept> reduction in dispatch delays, underscoring our commitment to operational excellence
            and driving <Kept muted>BDT 4.2 crore</Kept> in savings.
          </p>
          <ExampleTable />
        </div>
        <div className="press-in space-y-3 rounded-(--radius-control) bg-raised-hover p-5 shadow-(--shadow-chip) sm:p-6">
          <p className="label">What you get back</p>
          <p className="font-display text-xl font-semibold">3. Dispatch performance</p>
          <p className="text-[17px] leading-8">
            Dispatch delays at the <Pressed i={0}>Chattogram</Pressed> warehouse fell <Pressed i={1}>14%</Pressed> in{" "}
            <Pressed i={2}>Q3 2026</Pressed>. Simpler loading schedules did most of the work, and the savings came to{" "}
            <Pressed i={3}>BDT 4.2 crore</Pressed>.
          </p>
          <ExampleTable />
        </div>
        <div className="flex flex-col justify-between gap-5 p-4 sm:p-5">
          <div className="space-y-3">
            <p className="label">Checked against your draft</p>
            <ul className="space-y-2 text-[15px]">
              {["Chattogram", "14%", "Q3 2026", "BDT 4.2 crore", "Heading and table"].map((t) => (
                <li key={t} className="flex items-center justify-between gap-3">
                  {t}
                  <span className="inline-flex items-center gap-1.5 text-sm text-accent">
                    <Check strokeWidth={2} />
                    Same
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <div className="flex items-center gap-3 border-t border-line pt-4">
            <Seal size={44} className="seal-land" />
            <div className="text-[15px] leading-5">
              <p className="font-medium">Checked by a person</p>
              <p className="figure text-fg-3">Human score 93%</p>
            </div>
          </div>
        </div>
      </div>
    </figure>
  );
}

/** The same table on both sides: tables and headings are never rewritten. */
function ExampleTable() {
  return (
    <table className="figure mt-1 w-full text-left text-[15px]">
      <thead className="text-fg-3">
        <tr className="border-b border-line-strong">
          <th scope="col" className="py-1.5 font-normal">
            Warehouse
          </th>
          <th scope="col" className="py-1.5 text-right font-normal">
            Late, Q2
          </th>
          <th scope="col" className="py-1.5 text-right font-normal">
            Late, Q3
          </th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td className="py-1.5">Chattogram</td>
          <td className="py-1.5 text-right">350</td>
          <td className="py-1.5 text-right">301</td>
        </tr>
      </tbody>
    </table>
  );
}

const VERSIONS: { text: ReactNode; verdict: string; state: "out" | "pass" | "used" }[] = [
  {
    text: "Dispatch delays at Chattogram dropped by nearly 15% in Q3 2026.",
    verdict: "14% became nearly 15%",
    state: "out",
  },
  { text: "The warehouse cut its dispatch delays by 14% in Q3 2026.", verdict: "Chattogram is missing", state: "out" },
  {
    text: (
      <>
        Dispatch delays at the <Kept>Chattogram</Kept> warehouse fell <Kept>14%</Kept> in <Kept>Q3 2026</Kept>.
      </>
    ),
    verdict: "Used in your document",
    state: "used",
  },
  {
    text: "A 14% reduction in dispatch delays was achieved by the Chattogram warehouse in Q3 2026.",
    verdict: "True, but reads stiff",
    state: "pass",
  },
  { text: "In Q3, Chattogram dispatch delays were 14% lower.", verdict: "The year is missing", state: "out" },
];

/** How one sentence is chosen: five candidates, the reason each one is refused, and the one that is used. */
function SentenceBench() {
  return (
    <div className="slab p-2 sm:p-3">
      <p className="flex flex-wrap justify-between gap-x-6 px-3 pt-2 pb-3 text-sm text-fg-3 sm:px-4">
        <span className="font-medium text-fg-2">One sentence, five versions</span>
        <span>Example</span>
      </p>
      <ol className="tray space-y-1 p-2">
        {VERSIONS.map((v) => (
          <li
            key={v.verdict}
            className={`grid gap-x-8 gap-y-1.5 px-4 py-3.5 md:grid-cols-[minmax(0,1fr)_14rem] md:items-center ${
              v.state === "used" ? "rounded-lg bg-surface py-5 shadow-(--shadow-chip)" : ""
            }`}
          >
            <p className={v.state === "used" ? "text-lg leading-8 text-fg" : "text-fg-2"}>{v.text}</p>
            <p
              className={`flex items-center gap-2 text-[15px] ${
                v.state === "used" ? "font-semibold text-accent" : v.state === "out" ? "text-bad-text" : "text-fg-3"
              }`}
            >
              {v.state === "used" ? (
                <Check strokeWidth={2.25} className="shrink-0" />
              ) : v.state === "out" ? (
                <X strokeWidth={2} className="shrink-0" />
              ) : (
                <span aria-hidden="true" className="mx-1 h-0.5 w-2 shrink-0 rounded-full bg-fg-3" />
              )}
              {v.verdict}
            </p>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Fact({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <dt className="font-semibold">{term}</dt>
      <dd className="text-[15px] leading-6 text-fg-2">{children}</dd>
    </div>
  );
}

function Limit({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="grid gap-x-8 gap-y-1 py-5 sm:grid-cols-[13rem_minmax(0,1fr)]">
      <dt className="font-semibold">{term}</dt>
      <dd className="text-fg-2">{children}</dd>
    </div>
  );
}

function Step({
  title,
  text,
  className = "",
  children,
}: {
  title: string;
  text: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <li className={`slab flex flex-col justify-between gap-6 p-6 sm:p-7 ${className}`}>
      <div className="space-y-1.5">
        <h3 className="text-[22px] leading-tight">{title}</h3>
        <p className="max-w-[34rem] text-fg-2">{text}</p>
      </div>
      {children}
    </li>
  );
}

function PriceCard({ children }: { children: ReactNode }) {
  return <div className="tray min-h-56 p-6 sm:p-8">{children}</div>;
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
        <p className="font-display text-[26px] leading-tight font-semibold">Ordering opens soon</p>
        <p className="mt-2 text-fg-2">The price per 1,000 words will show here.</p>
      </PriceCard>
    );
  }
  const example = Math.min(2140, s.max_words);
  return (
    <PriceCard>
      <p className="flex flex-wrap items-baseline gap-x-3">
        <span className="figure font-display text-[64px] leading-none font-semibold tracking-[-0.02em]">
          {taka(s.price_per_1000_bdt)}
        </span>
        <span className="text-fg-2">per 1,000 words</span>
      </p>
      <dl className="mt-7 grid grid-cols-[1fr_auto] gap-x-6 gap-y-2.5 border-t border-line pt-5">
        <dt className="text-fg-2">
          {num(example)} words, charged as {num(Math.ceil(example / 1000) * 1000)}
        </dt>
        <dd className="figure text-right font-semibold">{taka(priceBdt(example, s.price_per_1000_bdt))}</dd>
        <dt className="text-fg-2">Largest order</dt>
        <dd className="figure text-right font-semibold">{num(s.max_words)} words</dd>
        <dt className="text-fg-2">Payment</dt>
        <dd className="text-right font-semibold">bKash</dd>
      </dl>
    </PriceCard>
  );
}
