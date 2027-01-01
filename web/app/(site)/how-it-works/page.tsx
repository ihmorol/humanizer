import type { Metadata } from "next";
import type { ReactNode } from "react";
import { StatusTrack } from "@/app/ui";
import { MAX_FILE_MB } from "@/lib/files";
import { VERSIONS } from "@/lib/versions";
import { Sentence, VerdictLine } from "../example";
import { Closing, PageTop } from "../parts";

export const metadata: Metadata = {
  title: "How it works",
  description: "Five versions of each part, every fact compared, scored, revised, and approved by a person.",
};

export default function HowItWorks() {
  return (
    <>
      <PageTop title="From your draft to a checked document">
        <p>You upload one document and pay by bKash. We do the rest, and you can follow each stage.</p>
      </PageTop>
      <ol className="wrap divide-y divide-line py-6 sm:py-10">
        <Step
          title="You send the document"
          text={`A DOCX, a PDF up to ${MAX_FILE_MB} MB, or pasted text. We count every word and show the exact price before you pay.`}
        >
          <Facts
            rows={[
              ["File", "q3-operations-report.docx"],
              ["Words", "2,140"],
              ["Charged as", "3 × 1,000 words"],
            ]}
          />
        </Step>
        <Step
          title="You pay with bKash"
          text="Send the amount with your order code as the reference. Then enter the TrxID from your bKash message. We confirm it by hand and start."
        >
          <Facts
            rows={[
              ["In the bKash app", "Send Money"],
              ["Reference", <span key="r" className="code">A1B2C3D4</span>],
              ["TrxID", <span key="t" className="code">9AB3CD45EF</span>],
            ]}
          />
        </Step>
        <Step
          title="Each part is written five ways"
          text="We use a mix of frontier large language models and a special model made to humanize text. The special model writes five versions of each part. The language models compare every sentence with yours and build the result from the ones that kept your facts. If none did, your own paragraph stays."
        >
          <ol className="card divide-y divide-line overflow-hidden">
            {VERSIONS.map((v) => (
              <li key={v.why} className={`space-y-1 px-5 py-4 sm:px-6 ${v.verdict === "used" ? "bg-ok/10" : ""}`}>
                <p className={v.verdict === "used" ? "text-[17px] leading-9" : "leading-8 text-fg-2"}>
                  <Sentence version={v} />
                </p>
                <p className="text-sm">
                  <VerdictLine verdict={v.verdict}>{v.verdict === "used" ? "Used in the document" : v.why}</VerdictLine>
                </p>
              </li>
            ))}
          </ol>
        </Step>
        <Step
          title="It is scored and revised"
          text="An AI check scores how human each part reads. Below 90%, we revise only the sentences that need it, up to three rounds. We show you the final score, whatever it is."
        >
          <Facts
            rows={[
              ["Round 1", "78%"],
              ["Round 2", "86%"],
              ["Round 3", "93%"],
            ]}
          />
        </Step>
        <Step
          title="A person approves it"
          text="They read the result with a list of things to check, such as a sentence whose meaning is close but not the same. Nothing is released before that."
        >
          <div className="card p-6 sm:p-8">
            <StatusTrack status="delivered" />
          </div>
        </Step>
      </ol>
      <Closing />
    </>
  );
}

function Step({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <li className="grid items-start *:min-w-0 gap-x-16 gap-y-7 py-12 sm:py-16 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
      <div className="space-y-4">
        <h2 className="text-[30px] leading-[1.08] font-medium tracking-[-0.045em] sm:text-[42px]">{title}</h2>
        <p className="lead max-w-[31rem]">{text}</p>
      </div>
      <div className="space-y-2.5">
        {children}
        <p className="text-right text-[13px] text-fg-3">Example</p>
      </div>
    </li>
  );
}

function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="card divide-y divide-line px-5 sm:px-6">
      {rows.map(([k, v]) => (
        <div key={k} className="flex items-center justify-between gap-6 py-3.5">
          <dt className="shrink-0 text-fg-3">{k}</dt>
          <dd className="figure min-w-0 truncate font-medium">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
