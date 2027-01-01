import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, Check, X } from "@/app/icons";
import { RETENTION_DAYS } from "@/lib/orders";
import { Closing, PageTop } from "../parts";

export const metadata: Metadata = {
  title: "Your document",
  description: "Who handles your document, where it is kept, and when it is deleted.",
};

const HANDLERS = [
  ["A special humanizing model", "The text, in parts", "Writes five versions of each part and scores how human they read"],
  ["Frontier large language models", "The text, in parts", "Compare the versions with your draft and combine the faithful sentences"],
  ["Our cloud storage", "Your file and the result", "Keeps them private. Only your account and ours can open them"],
  ["Our work computer", "The text and the result", "Runs the work on your order"],
  ["A person on our side", "The result and your draft", "Reads it and approves it before you can download"],
  ["Our website host", "Your file, for a moment", "Runs this website and counts the words when you order. It keeps no copy"],
  ["Google", "Your name and email address", "Signs you in, and carries our emails about your order"],
];

const DAYS = [
  ["You order", "Your file goes into private storage."],
  ["Within 24 hours of confirming payment", "The result is approved and you can download it."],
  [`${RETENTION_DAYS} days after you order`, "Your file, the result and every copy we hold are deleted."],
];

const KEEP = ["Date, word count and price", "Status, score and TrxID", "Your name and email address"];
const DELETE = ["The document you sent, and its name", "All versions made from it", "The finished result"];
const NEVER = [
  "Sell your data",
  "Use your document for marketing",
  "Ask for your bKash PIN",
  "Release a result that no person has read",
];

export default function Trust() {
  return (
    <>
      <PageTop title="What happens to your document">
        <p>Your report may hold figures nobody else should see yet. So here is who handles it, and for how long.</p>
      </PageTop>

      <section aria-labelledby="who" className="wrap py-16 sm:py-24">
        <h2 id="who" className="section-title">
          Who handles it
        </h2>
        <dl className="mt-10 divide-y divide-line border-y border-line">
          {HANDLERS.map(([who, what, why]) => (
            <div key={who} className="grid gap-x-10 gap-y-1 py-5 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.8fr)]">
              <dt className="text-[17px] font-semibold">{who}</dt>
              <dd className="text-fg-3 md:text-[17px]">{what}</dd>
              <dd className="text-fg-2 md:text-[17px]">{why}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-6 max-w-[44rem] text-fg-2">
          Outside companies run the models, the storage and the website, and each one follows its own terms. The companies
          behind the models may keep the text longer than we do, and we can’t delete it there. Our{" "}
          <Link href="/privacy" className="link">
            privacy policy
          </Link>{" "}
          names them. Please don’t send a document you aren’t allowed to share with them.
        </p>
      </section>

      <section aria-labelledby="long" className="border-y border-line bg-tint py-16 sm:py-24">
        <div className="wrap">
          <h2 id="long" className="section-title">
            How long we keep it
          </h2>
          <ol className="mt-12 grid gap-y-8 lg:grid-cols-3">
            {DAYS.map(([when, what], i) => (
              <li key={when} className="relative border-l border-line-strong pl-6 lg:border-t lg:border-l-0 lg:pt-7 lg:pr-10 lg:pl-0">
                <span
                  aria-hidden="true"
                  className={`absolute top-1.5 -left-[5.5px] size-2.5 rounded-full lg:-top-[5.5px] lg:left-0 ${i === 2 ? "bg-lilac" : "bg-ink"}`}
                />
                <h3 className="text-xl tracking-[-0.02em]">{when}</h3>
                <p className="mt-1.5 text-fg-2">{what}</p>
              </li>
            ))}
          </ol>
          <div className="mt-14 card grid overflow-hidden max-md:divide-y md:grid-cols-3 md:divide-x divide-line">
            <List title="Deleted" items={DELETE} />
            <List title="Kept for our accounts" items={KEEP} />
            <List title="We never" items={NEVER} never />
          </div>
          <p className="mt-6 max-w-[44rem] text-fg-2">
            Want it deleted sooner?{" "}
            <Link href="/contact" className="link">
              Write to us
            </Link>{" "}
            with your order code.
          </p>
        </div>
      </section>

      <section aria-labelledby="promise" className="wrap grid gap-x-16 gap-y-8 py-16 sm:py-24 lg:grid-cols-2">
        <h2 id="promise" className="section-title max-w-[30rem]">
          What we don’t promise
        </h2>
        <div className="lead space-y-4">
          <p>
            We aim for a human score of 90% or more on the AI check we use, and we show you the score. But no one can
            promise how another detector will judge a text, so we don’t.
          </p>
          <p>Please read the result before you use it. You know your business best.</p>
          <p>
            <Link href="/privacy" className="more">
              Read the privacy policy
              <ArrowRight />
            </Link>
          </p>
        </div>
      </section>
      <Closing />
    </>
  );
}

function List({ title, items, never }: { title: string; items: string[]; never?: boolean }) {
  const Icon = never ? X : Check;
  return (
    <div className="p-6 sm:p-8">
      <h3 className="text-xl tracking-[-0.02em]">{title}</h3>
      <ul className="mt-5 space-y-3 text-fg-2">
        {items.map((t) => (
          <li key={t} className="flex gap-3">
            <Icon strokeWidth={2} className="mt-1 shrink-0 text-fg-3" />
            {t}
          </li>
        ))}
      </ul>
    </div>
  );
}
