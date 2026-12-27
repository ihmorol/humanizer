import Link from "next/link";
import { Suspense, type CSSProperties, type ReactNode } from "react";
import { ArrowRight, Check, FileText, Trash } from "@/app/icons";
import { Approved } from "@/app/ui";
import { FAQ } from "@/lib/faq";
import { MAX_FILE_MB } from "@/lib/files";
import { RETENTION_DAYS, taka } from "@/lib/orders";
import { AppPicture } from "./app-picture";
import { CheckMachine } from "./check-machine";
import { BeforeAfter } from "./example";
import { Closing, Questions, SectionHead } from "./parts";
import { livePrice, Price } from "./price";

const rise = (i: number) => ({ "--i": i }) as CSSProperties;
const ASKED = [
  "What stays exactly the same?",
  "Do you promise a score on AI detectors?",
  "What kind of writing do you take?",
  "How long does it take?",
  "Who sees my document?",
];

export default function Home() {
  const asked = FAQ.flatMap((g) => g.items).filter((i) => ASKED.includes(i.q));
  return (
    <>
      <section className="wrap pt-14 sm:pt-24">
        <div className="relative z-10 flex flex-col items-center text-center">
          <p
            className="rise flex h-9 items-center gap-2.5 rounded-full border border-line-lit bg-muted pr-4 pl-1 text-[13px] font-medium text-fg-2 max-[23rem]:pr-1 shadow-[inset_0_1px_0_rgb(255_255_255/0.12)]"
            style={rise(0)}
          >
            <span className="flex h-7 items-center rounded-full bg-ink px-2.5 font-semibold whitespace-nowrap text-ink-fg">
              <Suspense fallback="Price first">
                <PriceTag />
              </Suspense>
            </span>
            <span className="whitespace-nowrap max-[23rem]:hidden">DOCX, PDF or pasted text</span>
          </p>
          <h1
            className="rise mt-7 text-[clamp(2.9rem,12.6vw,6.5rem)] leading-[1.06] font-medium tracking-[-0.06em]"
            style={rise(1)}
          >
            Reads human.
            <br />
            14% stays{" "}
            <span className="stamp inline-block rounded-[0.18em] bg-lilac px-[0.14em] leading-[1.02] text-night">14%</span>
          </h1>
          <p className="rise mt-7 max-w-[45rem] text-lg leading-[1.55] text-fg-2 sm:text-xl" style={rise(2)}>
            Send a report, proposal or email you drafted with AI help. We rewrite it, check every{" "}
            <b className="font-medium text-fg">number</b>, <b className="font-medium text-fg">name</b> and{" "}
            <b className="font-medium text-fg">term</b> against your draft, and a person approves it before you download.
          </p>
          <div className="rise mt-9 flex flex-wrap justify-center gap-2.5" style={rise(3)}>
            <Link href="/new" className="btn btn-lg">
              Start an order
              <ArrowRight width={18} height={18} strokeWidth={2} />
            </Link>
            <a href="#check" className="btn-quiet btn-lg">
              Try the check
            </a>
          </div>
        </div>
        <div className="mt-20 sm:mt-28">
          <AppPicture />
        </div>
      </section>

      <section id="check" aria-labelledby="check-title" className="wrap scroll-mt-16 space-y-12 pt-28 sm:pt-44">
        <SectionHead id="check-title" title="Try to change a fact">
          We make five versions of each part. Press a key and see which ones would reach your document.
        </SectionHead>
        <CheckMachine />
      </section>

      <section aria-labelledby="same" className="wrap space-y-12 pt-28 sm:pt-44">
        <SectionHead id="same" title="The same document back">
          Only easier to read. Your facts are marked here so you can compare.
        </SectionHead>
        <div className="space-y-3">
          <BeforeAfter />
          <div className="grid gap-3 lg:grid-cols-3">
            <Block title="Nothing to format again" text="Headings and tables are never rewritten. A DOCX keeps its styles.">
              <dl className="divide-y divide-line rounded-xl border border-line bg-surface px-5 text-[15px]">
                {[
                  ["Heading 1", "Q3 operations report"],
                  ["Heading 2", "3. Dispatch performance"],
                  ["Table 2", "Late deliveries"],
                ].map(([style, name]) => (
                  <div key={style} className="flex h-11 items-center justify-between gap-4">
                    <dt className="shrink-0 text-fg-3">{style}</dt>
                    <dd className="truncate font-medium">{name}</dd>
                  </div>
                ))}
              </dl>
            </Block>
            <Block title={`Deleted after ${RETENTION_DAYS} days`} text="Your file, the result and every copy we hold." lilac>
              <ul className="divide-y divide-night/10 rounded-xl bg-white/45 px-5 text-[15px] font-medium">
                {["Your file", "The versions", "The result"].map((t) => (
                  <li key={t} className="flex h-11 items-center gap-3">
                    <FileText />
                    {t}
                    <Trash className="ml-auto" />
                  </li>
                ))}
              </ul>
            </Block>
            <Block title="Your words when in doubt" text="If no version of a paragraph is true to yours, your own paragraph stays.">
              <div className="space-y-3 rounded-xl border border-line bg-surface p-5 text-[15px]">
                <p className="text-fg-2">Payment is due within 30 days of the invoice date, as set out in clause 7.</p>
                <p className="flex items-center gap-2 text-sm font-medium text-ok">
                  <Check strokeWidth={2.5} />
                  Kept as you wrote it
                </p>
              </div>
            </Block>
          </div>
        </div>
      </section>

      <section aria-labelledby="price" className="wrap pt-28 text-center sm:pt-44">
        <h2 id="price" className="text-xl font-medium tracking-[-0.02em] text-fg-2">
          One price, everything included
        </h2>
        <Suspense fallback={<div className="h-[clamp(8rem,27vw,19rem)]" />}>
          <BigPrice />
        </Suspense>
        <ul className="mt-6 flex flex-wrap justify-center gap-x-8 gap-y-3 text-fg-2">
          {["You see the total before you pay", "Pay with bKash", "Within 24 hours of confirming payment"].map((t) => (
            <li key={t} className="flex items-center gap-2">
              <Check strokeWidth={2.5} className="text-ok" />
              {t}
            </li>
          ))}
        </ul>
        <Link href="/pricing" className="btn btn-lg mt-9">
          Count your price
        </Link>
      </section>

      <section aria-labelledby="checks" className="wrap grid gap-x-16 gap-y-12 pt-28 sm:pt-44 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        <div className="space-y-6 self-start lg:sticky lg:top-32">
          <h2 id="checks" className="section-title">
            Three checks before you see it
          </h2>
          <p className="lead max-w-[28rem]">A smooth sentence that changes a fact is worse than your draft. So nothing goes out unchecked.</p>
          <Link href="/how-it-works" className="btn-quiet btn-lg">
            See every step
          </Link>
        </div>
        <ol className="space-y-4">
          <Stacked i={0} color="bg-lilac" title="The facts are compared" text="Every number, unit, name and term in the result is held against your draft." label="Example">
            <Row k="14%" v="Same" />
            <Row k="Chattogram" v="Same" />
            <Row k="BDT 4.2 crore" v="Same" />
          </Stacked>
          <Stacked i={1} color="bg-honey" title="It is scored and revised" text="Each part is scored for how human it reads. Below 90%, we revise it, up to three rounds." label="Example">
            <Row k="Round 1" v="78%" />
            <Row k="Round 2" v="86%" />
            <Row k="Round 3" v="93%" />
          </Stacked>
          <Stacked i={2} color="bg-leaf" title="A person approves it" text="They read the result with a list of things to check. Only then can you download it." label="Example">
            <Row k="Paragraph 3" v="Kept as written" />
            <Row k="“net savings”" v="Meaning checked" />
            <Row k="Table 2" v="Unchanged" />
          </Stacked>
        </ol>
      </section>

      <section aria-labelledby="asked" className="wrap grid gap-x-16 gap-y-10 py-28 sm:py-44 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)]">
        <div className="space-y-6">
          <h2 id="asked" className="section-title">
            Questions
          </h2>
          <p className="lead max-w-[24rem]">Short answers about the result, the price and your document.</p>
          <Link href="/faq" className="more">
            All questions
            <ArrowRight />
          </Link>
        </div>
        <Questions items={asked} />
      </section>

      <Closing />
    </>
  );
}

async function PriceTag() {
  const s = await livePrice();
  return s ? <>{taka(s.price_per_1000_bdt)} per 1,000 words</> : <>Opens soon</>;
}

async function BigPrice() {
  const s = await livePrice();
  if (!s) return <p className="section-title py-12">Ordering opens soon</p>;
  return (
    <p>
      <span className="figure block text-[clamp(8rem,27vw,19rem)] leading-none font-semibold tracking-[-0.07em]">
        <Price amount={s.price_per_1000_bdt} />
      </span>
      <span className="text-xl text-fg-2">per 1,000 words, files up to {MAX_FILE_MB} MB</span>
    </p>
  );
}

function Block({ title, text, lilac, children }: { title: string; text: string; lilac?: boolean; children: ReactNode }) {
  return (
    <div className={`flex min-w-0 flex-col justify-between gap-10 rounded-[20px] p-6 sm:p-7 ${lilac ? "bg-lilac text-night" : "border border-line bg-tint"}`}>
      {children}
      <div>
        <h3 className="text-2xl leading-[1.15] tracking-[-0.035em]">{title}</h3>
        <p className={`mt-2 text-[15px] leading-6 ${lilac ? "" : "text-fg-2"}`}>{text}</p>
      </div>
    </div>
  );
}

/** One of the coloured cards that slide over each other while you scroll. */
function Stacked({
  i,
  color,
  title,
  text,
  label,
  children,
}: {
  i: number;
  color: string;
  title: string;
  text: string;
  label: string;
  children: ReactNode;
}) {
  return (
    <li
      style={{ "--top": `${6.5 + i * 1.25}rem` } as CSSProperties}
      className={`flex flex-col justify-between gap-10 rounded-[24px] p-6 text-night shadow-[0_-10px_30px_rgb(0_0_0/0.25)] sm:p-9 lg:sticky lg:top-(--top) lg:min-h-[27rem] ${color}`}
    >
      <div className="flex items-start justify-between gap-6">
        <h3 className="max-w-[24rem] text-[34px] leading-[1] tracking-[-0.05em] sm:text-[52px]">{title}</h3>
        {i === 2 && <Approved size={44} className="!bg-night !text-leaf" />}
      </div>
      <div className="grid items-end gap-x-10 gap-y-6 sm:grid-cols-2">
        <p className="text-[17px] leading-7 font-medium">{text}</p>
        <div>
          <p className="pb-1 text-sm">{label}</p>
          <dl className="divide-y divide-night/15 border-y border-night/15 text-[15px] font-medium">{children}</dl>
        </div>
      </div>
    </li>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex h-10 items-center justify-between gap-4">
      <dt>{k}</dt>
      <dd className="figure">{v}</dd>
    </div>
  );
}
