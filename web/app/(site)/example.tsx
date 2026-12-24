import type { ReactNode } from "react";
import { Check, X } from "@/app/icons";
import { Approved, Kept } from "@/app/ui";
import { VERSIONS, type Verdict, type Version } from "@/lib/versions";

/* One made-up business document, used everywhere on the public pages. It is always labelled as an example. */

export const EXAMPLE_FILE = "q3-operations-report.docx";

/** A version with its facts marked: kept ones in lilac, changed ones struck in red. */
export function Sentence({ version }: { version: Version }) {
  return version.pieces.map((p, i) =>
    typeof p === "string" ? (
      p
    ) : "kept" in p ? (
      <Kept key={i}>{p.kept}</Kept>
    ) : (
      <span key={i} className="underline decoration-bad decoration-wavy decoration-2 underline-offset-[6px]">
        {p.wrong}
      </span>
    ),
  );
}

export function UsedSentence() {
  return <Sentence version={VERSIONS.find((v) => v.verdict === "used") ?? VERSIONS[0]} />;
}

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

export function ExampleTable() {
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
    <figure className="card overflow-hidden bg-tint">
      <figcaption className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 border-b border-line px-6 py-3.5 text-sm text-fg-3 sm:px-8">
        <span className="font-medium text-fg">{EXAMPLE_FILE}</span>
        <span>Example document</span>
      </figcaption>
      <div className="grid gap-3 p-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)_16.5rem]">
        <div className="rounded-xl p-4 text-fg-2 sm:p-6">
          <p className="text-sm text-fg-3">Your draft</p>
          <p className="mt-5 text-xl font-semibold tracking-[-0.03em]">3. Dispatch performance</p>
          <p className="mt-3 leading-8">
            In <Kept muted>Q3 2026</Kept>, the <Kept muted>Chattogram</Kept> warehouse delivered a significant{" "}
            <Kept muted>14%</Kept> reduction in dispatch delays, underscoring our commitment to operational excellence
            and driving <Kept muted>BDT 4.2 crore</Kept> in savings.
          </p>
          <ExampleTable />
        </div>
        <div className="rounded-xl border border-line border-t-line-lit bg-surface p-5 sm:p-7">
          <p className="text-sm text-fg-3">What you get back</p>
          <p className="mt-5 text-xl font-semibold tracking-[-0.03em]">3. Dispatch performance</p>
          <p className="mt-3 text-[17px] leading-[2.1]">
            <UsedSentence /> Simpler loading schedules did most of the work, and the savings came to{" "}
            <Kept>BDT 4.2 crore</Kept>.
          </p>
          <ExampleTable />
        </div>
        <div className="flex flex-col justify-between gap-8 p-4 sm:p-5">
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
