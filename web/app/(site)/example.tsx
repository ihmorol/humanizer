import type { CSSProperties, ReactNode } from "react";
import { Check, X } from "@/app/icons";
import { Approved, Kept } from "@/app/ui";

/* One made-up business document, used everywhere on the public pages. It is always labelled as an example. */

export const EXAMPLE_FILE = "q3-operations-report.docx";

type Verdict = "out" | "stiff" | "used";
export const VERSIONS: { text: string; short: string; why: string; verdict: Verdict }[] = [
  {
    text: "Dispatch delays at Chattogram dropped by nearly 15% in Q3 2026.",
    short: "…dropped by nearly 15%…",
    why: "14% became nearly 15%",
    verdict: "out",
  },
  {
    text: "The warehouse cut its dispatch delays by 14% in Q3 2026.",
    short: "The warehouse cut its…",
    why: "Chattogram is missing",
    verdict: "out",
  },
  {
    text: "Dispatch delays at the Chattogram warehouse fell 14% in Q3 2026.",
    short: "…warehouse fell 14%…",
    why: "Every fact kept",
    verdict: "used",
  },
  {
    text: "A 14% reduction in dispatch delays was achieved by the Chattogram warehouse in Q3 2026.",
    short: "…reduction was achieved by…",
    why: "True, but reads stiff",
    verdict: "stiff",
  },
  {
    text: "In Q3, Chattogram dispatch delays were 14% lower.",
    short: "In Q3, Chattogram…",
    why: "The year is missing",
    verdict: "out",
  },
];

export function VerdictLine({ verdict, children }: { verdict: Verdict; children: ReactNode }) {
  return (
    <span
      className={`flex items-center gap-1.5 ${
        verdict === "used" ? "font-semibold text-ok" : verdict === "out" ? "text-bad" : "text-fg-3"
      }`}
    >
      {verdict === "used" ? (
        <Check width={14} height={14} strokeWidth={2.75} className="shrink-0" />
      ) : verdict === "out" ? (
        <X width={14} height={14} strokeWidth={2.25} className="shrink-0" />
      ) : (
        <span aria-hidden="true" className="mx-0.5 h-px w-2.5 shrink-0 bg-fg-3" />
      )}
      {children}
    </span>
  );
}

/** The sentence that is used, with its facts marked. */
export function UsedSentence() {
  return (
    <>
      Dispatch delays at the <Kept>Chattogram</Kept> warehouse fell <Kept>14%</Kept> in <Kept>Q3 2026</Kept>.
    </>
  );
}

// Chips are 68px tall with 10px between them, so the lines below meet their middles.
const MIDDLES = [34, 112, 190, 268, 346];

/** The first picture on the home page: five versions of one sentence, four stopped, one in the document. */
export function FiveIntoOne() {
  return (
    <figure className="aura w-full p-4 sm:p-7">
      <div className="grid items-center gap-5 md:grid-cols-[13.5rem_4rem_minmax(0,1fr)] md:gap-0">
        <ol aria-label="Five versions of one sentence" className="grid gap-2.5">
          {VERSIONS.map((v, i) => (
            <li
              key={v.why}
              style={{ "--i": i } as CSSProperties}
              className={`rise flex h-[68px] flex-col justify-center gap-0.5 px-3.5 text-[13px] leading-5 ${
                v.verdict === "used" ? "bg-surface shadow-(--shadow-sheet)" : "bg-surface/65"
              }`}
            >
              <span className={`truncate ${v.verdict === "used" ? "font-medium text-fg" : "text-fg-2"}`}>{v.short}</span>
              <VerdictLine verdict={v.verdict}>{v.why}</VerdictLine>
            </li>
          ))}
        </ol>
        <svg viewBox="0 0 64 380" width="64" height="380" fill="none" aria-hidden="true" className="draw hidden md:block">
          {MIDDLES.map((y, i) => {
            const used = VERSIONS[i].verdict === "used";
            const end = y + (190 - y) * 0.3;
            return (
              <g key={y}>
                <path
                  d={used ? "M0 190H64" : `M0 ${y}C16 ${y} 20 ${end} 34 ${end}`}
                  className={used ? "stroke-ring" : "stroke-fg-3/60"}
                  strokeWidth={used ? 2 : 1.25}
                />
                {!used && <circle cx="35" cy={end} r="2.5" className="fill-fg-3" />}
              </g>
            );
          })}
        </svg>
        <div className="rise bg-surface p-6 shadow-(--shadow-sheet) sm:p-7" style={{ "--i": 5 } as CSSProperties}>
          <p className="truncate text-[13px] text-fg-3">{EXAMPLE_FILE}</p>
          <p className="mt-5 text-lg font-semibold tracking-[-0.02em]">3. Dispatch performance</p>
          <p className="tint mt-2 text-[17px] leading-8">
            <UsedSentence />
          </p>
          <p className="mt-6 flex items-center gap-2.5 border-t border-line pt-4 text-sm font-medium">
            <Approved size={20} />
            Approved by a person
          </p>
        </div>
      </div>
      <figcaption className="mt-4 text-right text-[13px] text-fg-2">Example document</figcaption>
    </figure>
  );
}

function ExampleTable() {
  return (
    <table className="figure mt-5 w-full text-left text-[15px]">
      <thead className="text-fg-3">
        <tr className="border-b border-line-strong">
          <th scope="col" className="py-2 font-normal">
            Warehouse
          </th>
          <th scope="col" className="py-2 text-right font-normal">
            Late, Q2
          </th>
          <th scope="col" className="py-2 text-right font-normal">
            Late, Q3
          </th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td className="py-2">Chattogram</td>
          <td className="py-2 text-right">350</td>
          <td className="py-2 text-right">301</td>
        </tr>
      </tbody>
    </table>
  );
}

/** The same page before and after, and the check that joins them. */
export function BeforeAfter() {
  return (
    <figure className="border border-line bg-surface shadow-(--shadow-sheet)">
      <figcaption className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 border-b border-line bg-tint px-5 py-3 text-sm text-fg-3 sm:px-7">
        <span className="font-medium text-fg">{EXAMPLE_FILE}</span>
        <span>Example document</span>
      </figcaption>
      <div className="grid divide-y divide-line lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)_16rem] lg:divide-x lg:divide-y-0">
        <div className="p-6 text-fg-2 sm:p-8">
          <p className="text-sm text-fg-3">Your draft</p>
          <p className="mt-5 text-xl font-semibold tracking-[-0.02em]">3. Dispatch performance</p>
          <p className="mt-3 leading-8">
            In <Kept muted>Q3 2026</Kept>, the <Kept muted>Chattogram</Kept> warehouse delivered a significant{" "}
            <Kept muted>14%</Kept> reduction in dispatch delays, underscoring our commitment to operational excellence
            and driving <Kept muted>BDT 4.2 crore</Kept> in savings.
          </p>
          <ExampleTable />
        </div>
        <div className="p-6 sm:p-8">
          <p className="text-sm text-fg-3">What you get back</p>
          <p className="mt-5 text-xl font-semibold tracking-[-0.02em]">3. Dispatch performance</p>
          <p className="mt-3 text-[17px] leading-8">
            <UsedSentence /> Simpler loading schedules did most of the work, and the savings came to{" "}
            <Kept>BDT 4.2 crore</Kept>.
          </p>
          <ExampleTable />
        </div>
        <div className="flex flex-col justify-between gap-8 bg-tint p-6 sm:p-7">
          <div>
            <p className="text-sm text-fg-3">Checked against your draft</p>
            <ul className="mt-5 space-y-3 text-[15px]">
              {["Chattogram", "14%", "Q3 2026", "BDT 4.2 crore", "Heading and table"].map((t) => (
                <li key={t} className="flex items-center justify-between gap-3">
                  {t}
                  <span className="inline-flex items-center gap-1.5 text-sm text-ok">
                    <Check width={14} height={14} strokeWidth={2.5} />
                    Same
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <div className="flex items-center gap-3 border-t border-line pt-5">
            <Approved size={32} />
            <div className="text-[15px] leading-5">
              <p className="font-semibold">Approved by a person</p>
              <p className="figure text-fg-3">Human score 93%</p>
            </div>
          </div>
        </div>
      </div>
    </figure>
  );
}
