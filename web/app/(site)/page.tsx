import Link from "next/link";
import { Suspense, type ComponentType, type CSSProperties, type ReactNode, type SVGProps } from "react";
import { ArrowRight, Check, FileText, Gauge, Hash, PersonCheck, Table, Trash, Undo } from "@/app/icons";
import { FAQ } from "@/lib/faq";
import { RETENTION_DAYS, taka } from "@/lib/orders";
import { AppPicture } from "./app-picture";
import { BeforeAfter, FiveIntoOne } from "./example";
import { Closing, Questions, SectionHead } from "./parts";
import { livePrice } from "./price";

const rise = (i: number) => ({ "--i": i }) as CSSProperties;

export default function Home() {
  const asked = FAQ.flatMap((g) => g.items).filter((i) =>
    ["What stays exactly the same?", "Do you promise a score on AI detectors?", "How long does it take?", "Who sees my document?"].includes(i.q),
  );
  return (
    <>
      <section className="bg-tint">
        <div className="wrap grid items-center gap-x-14 gap-y-12 pt-12 pb-16 sm:pt-16 sm:pb-24 xl:grid-cols-[minmax(0,1fr)_41rem]">
          <div>
            <h1 className="display rise" style={rise(0)}>
              Reads human. Every figure stays the same.
            </h1>
            <p className="lead rise mt-6 max-w-[33rem]" style={rise(1)}>
              Send a report, proposal or email you drafted with AI help. We rewrite it, check every number, name and
              term against your draft, and a person approves it before you download.
            </p>
            <div className="rise mt-9 flex flex-wrap gap-3" style={rise(2)}>
              <Link href="/new" className="btn btn-lg">
                Start an order
                <ArrowRight width={18} height={18} strokeWidth={2} />
              </Link>
              <Link href="/how-it-works" className="btn-quiet btn-lg">
                How it works
              </Link>
            </div>
            <p className="rise mt-6 text-[15px] text-fg-3" style={rise(3)}>
              <Suspense fallback={<>You see the price before you pay.</>}>
                <PriceLine />
              </Suspense>
            </p>
          </div>
          <FiveIntoOne />
        </div>
      </section>

      <section aria-labelledby="same" className="wrap space-y-10 py-20 sm:py-28">
        <SectionHead id="same" title="The same document back, only easier to read.">
          Headings and tables are never rewritten. A DOCX keeps its styles, so there is nothing to format again.
        </SectionHead>
        <BeforeAfter />
      </section>

      <section aria-labelledby="follow" className="wrap space-y-10 pb-20 sm:pb-28">
        <SectionHead id="follow" title="Follow it from upload to download.">
          <p>Your order page shows each stage. We deliver within 24 hours of confirming your payment.</p>
        </SectionHead>
        <AppPicture />
      </section>

      <section aria-labelledby="checks" className="bg-tint py-20 sm:py-28">
        <div className="wrap space-y-10">
          <SectionHead id="checks" title="Three checks before you see it.">
            <p>A smooth sentence that changes a fact is worse than the draft. So nothing goes out unchecked.</p>
            <Link href="/how-it-works" className="more mt-3">
              See every step
              <ArrowRight />
            </Link>
          </SectionHead>
          <div className="grid gap-px border border-line bg-line lg:grid-cols-3">
            <BigCell
              Icon={Hash}
              title="Facts compared"
              text="Every number, unit, name and term in the result is compared with your draft."
              label="Example: facts found"
              rows={[
                ["14%", <Same key="a" />],
                ["Chattogram", <Same key="b" />],
                ["BDT 4.2 crore", <Same key="c" />],
              ]}
            />
            <BigCell
              Icon={Gauge}
              title="Scored and revised"
              text="Each part is scored for how human it reads. Below 90%, we revise it, up to three rounds."
              label="Example: human score"
              rows={[
                ["Round 1", <Bar key="a" n={78} />],
                ["Round 2", <Bar key="b" n={86} />],
                ["Round 3", <Bar key="c" n={93} />],
              ]}
            />
            <BigCell
              Icon={PersonCheck}
              title="Approved by a person"
              text="A person reads the result with a list of things to check. Only then can you download it."
              label="Example: things to check"
              rows={[
                ["Paragraph 3", "Kept as written"],
                ["“net savings”", "Meaning checked"],
                ["Table 2", "Unchanged"],
              ]}
            />
          </div>
          <dl className="grid gap-px border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
            <SmallCell Icon={Undo} title="Your words when in doubt">
              If no rewrite of a paragraph is faithful, your own paragraph stays.
            </SmallCell>
            <SmallCell Icon={Table} title="Tables untouched">
              Headings and tables come back exactly as you sent them.
            </SmallCell>
            <SmallCell Icon={Trash} title={`Deleted in ${RETENTION_DAYS} days`}>
              Your file, the result and every copy we hold are deleted.
            </SmallCell>
            <SmallCell Icon={FileText} title="Business writing only">
              Reports, proposals, letters and emails. No graded academic work.
            </SmallCell>
          </dl>
        </div>
      </section>

      <section aria-labelledby="asked" className="wrap grid gap-x-16 gap-y-10 py-20 sm:py-28 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.7fr)]">
        <div className="space-y-5">
          <h2 id="asked" className="section-title">
            What people ask first
          </h2>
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

async function PriceLine() {
  const s = await livePrice();
  if (!s) return <>Ordering opens soon. You will see the price before you pay.</>;
  return (
    <>
      <span className="figure font-semibold text-fg">{taka(s.price_per_1000_bdt)}</span> per 1,000 words. You see the exact
      price before you pay.
    </>
  );
}

type IconType = ComponentType<SVGProps<SVGSVGElement>>;

function BigCell({
  Icon,
  title,
  text,
  label,
  rows,
}: {
  Icon: IconType;
  title: string;
  text: string;
  label: string;
  rows: [string, ReactNode][];
}) {
  return (
    <div className="flex flex-col bg-page p-6 sm:p-8">
      <Icon width={24} height={24} />
      <h3 className="mt-6 text-[22px] leading-tight tracking-[-0.02em]">{title}</h3>
      <p className="mt-2.5 mb-8 text-fg-2">{text}</p>
      <div className="mt-auto bg-tint px-5 py-4 text-sm">
        <p className="border-b border-line pb-3 font-semibold">{label}</p>
        <dl>
        {rows.map(([k, v]) => (
          <div key={k} className="flex h-9 items-center justify-between gap-4 last:-mb-1.5">
            <dt>{k}</dt>
            <dd className="text-fg-3">{v}</dd>
          </div>
        ))}
        </dl>
      </div>
    </div>
  );
}

const Same = () => (
  <span className="inline-flex items-center gap-1.5 text-ok">
    <Check width={14} height={14} strokeWidth={2.5} />
    Same
  </span>
);

const Bar = ({ n }: { n: number }) => (
  <span className="flex items-center gap-3">
    <span aria-hidden="true" className="h-1 w-24 bg-line">
      <span className={`block h-1 ${n >= 90 ? "bg-ok" : "bg-ink"}`} style={{ width: `${n}%` }} />
    </span>
    <span className="figure w-8 text-right">{n}%</span>
  </span>
);

function SmallCell({ Icon, title, children }: { Icon: IconType; title: string; children: ReactNode }) {
  return (
    <div className="bg-page p-6 sm:px-8">
      <Icon width={20} height={20} />
      <dt className="mt-5 text-[17px] font-semibold tracking-[-0.01em]">{title}</dt>
      <dd className="mt-1.5 text-[15px] text-fg-2">{children}</dd>
    </div>
  );
}
