import type { Metadata } from "next";
import Link from "next/link";
import { SITE } from "@/lib/site";
import { PageTop } from "../parts";

export const metadata: Metadata = { title: "Contact", description: "Write to us about an order, a payment or your data." };

const REASONS = [
  ["About an order", "Send your order code. It is on the order page and it is the reference you used in bKash."],
  ["About a payment", "Send your order code and the TrxID. Never send your bKash PIN. We don’t need it."],
  ["About a sentence", "Copy the sentence from the result and tell us what looks wrong."],
  ["About your data", "Send your order code if you want the files deleted sooner."],
];

export default function Contact() {
  return (
    <>
      <PageTop title="Write to us">
        {SITE.contact ? (
          <p>
            <a href={`mailto:${SITE.contact}`} className="link break-words">
              {SITE.contact}
            </a>
          </p>
        ) : (
          <p>Our contact address will be here before ordering opens.</p>
        )}
      </PageTop>
      <section aria-labelledby="include" className="wrap py-16 sm:py-24">
        <h2 id="include" className="text-[30px] font-medium tracking-[-0.045em] sm:text-[42px]">
          What to put in your message
        </h2>
        <dl className="mt-8 divide-y divide-line border-y border-line">
          {REASONS.map(([t, d]) => (
            <div key={t} className="grid gap-x-10 gap-y-1 py-5 text-[17px] md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
              <dt className="font-semibold">{t}</dt>
              <dd className="text-fg-2">{d}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-8 text-fg-2">
          The answer may be on the{" "}
          <Link href="/faq" className="link">
            questions page
          </Link>{" "}
          already.
        </p>
      </section>
    </>
  );
}
