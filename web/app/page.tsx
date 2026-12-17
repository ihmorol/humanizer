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
