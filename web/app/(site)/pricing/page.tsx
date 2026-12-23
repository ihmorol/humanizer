import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { ArrowRight, Check } from "@/app/icons";
import { FAQ } from "@/lib/faq";
import { num, PAUSED, priceBdt, RETENTION_DAYS, taka } from "@/lib/orders";
import { Closing, PageTop, Questions } from "../parts";
import { livePrice, Price } from "../price";
import { Calculator } from "./calculator";

export const metadata: Metadata = {
  title: "Pricing",
  description: "One price per 1,000 words. You see the exact price before you pay by bKash.",
};

const INCLUDED = [
  "Five versions of each part, and the best faithful sentences from them",
  "Every number, unit, name and term compared with your draft",
  "Up to three rounds when a part scores below 90%",
  "A person reads and approves the result",
  "A DOCX back, with its headings, tables and styles if you sent a DOCX",
  `Your files kept for ${RETENTION_DAYS} days, then deleted`,
];

export default function Pricing() {
  return (
    <>
      <PageTop title="One price per 1,000 words">
        <p>Everything is included. There is no subscription, and nothing is charged until you pay by bKash.</p>
      </PageTop>
      <section aria-label="Price" className="wrap grid gap-3 pb-20 sm:pb-28 lg:grid-cols-2">
        <div className="card p-6 sm:p-10">
          <Suspense fallback={<div className="min-h-[23rem]" />}>
            <Live />
          </Suspense>
        </div>
        <div className="rounded-(--radius-card) bg-lilac p-6 text-night sm:p-10">
          <h2 className="text-[22px] tracking-[-0.02em]">In every order</h2>
          <ul className="mt-6 space-y-4 text-[17px] leading-7">
            {INCLUDED.map((t) => (
              <li key={t} className="flex gap-3.5">
                <Check width={18} height={18} strokeWidth={2.25} className="mt-[5px] shrink-0" />
                {t}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <Suspense fallback={null}>
        <Sizes />
      </Suspense>

      <section aria-labelledby="pay" className="wrap grid gap-x-16 gap-y-10 pb-20 sm:pb-28 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.7fr)]">
        <div className="space-y-5">
          <h2 id="pay" className="section-title">
            Paying and refunds
          </h2>
          <Link href="/refunds" className="more">
            How refunds work
            <ArrowRight />
          </Link>
        </div>
        <Questions items={FAQ[1].items} />
      </section>
      <Closing second={{ href: "/how-it-works", label: "How it works" }} />
    </>
  );
}

async function Live() {
  const s = await livePrice();
  if (!s) {
    return (
      <div className="min-h-[23rem] space-y-3">
        <p className="text-[34px] leading-tight font-semibold tracking-[-0.03em]">Ordering opens soon</p>
        <p className="lead">The price per 1,000 words will show here.</p>
      </div>
    );
  }
  return (
    <div className="flex min-h-[23rem] flex-col">
      <p className="flex flex-wrap items-baseline gap-x-3">
        <span className="figure text-[72px] leading-none font-semibold tracking-[-0.06em]"><Price amount={s.price_per_1000_bdt} /></span>
        <span className="text-lg text-fg-2">per 1,000 words</span>
      </p>
      {s.orders_paused && <p className="notice mt-5">{PAUSED} Please check back later.</p>}
      <Calculator per1000={s.price_per_1000_bdt} maxWords={s.max_words} />
    </div>
  );
}

/** The price of common sizes, from the live price. */
async function Sizes() {
  const s = await livePrice();
  if (!s) return null;
  const sizes: [string, number][] = [
    ["An email or a letter", 400],
    ["A short proposal", 1500],
    ["A quarterly report", 2800],
    ["A business case", 4600],
  ];
  return (
    <section aria-labelledby="sizes" className="wrap pb-20 sm:pb-28">
      <h2 id="sizes" className="text-[30px] font-medium tracking-[-0.045em] sm:text-[42px]">
        What common sizes cost
      </h2>
      <div className="mt-8">
        <table className="figure w-full text-left">
          <thead className="border-b border-line-strong text-sm text-fg-3">
            <tr>
              <th scope="col" className="py-3 pr-4 font-normal">
                For example
              </th>
              <th scope="col" className="py-3 pr-4 text-right font-normal">
                Words
              </th>
              <th scope="col" className="hidden py-3 pr-4 text-right font-normal sm:table-cell">
                Charged as
              </th>
              <th scope="col" className="py-3 text-right font-normal">
                Price
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line text-[17px]">
            {sizes
              .filter(([, words]) => words <= s.max_words)
              .map(([name, words]) => (
                <tr key={name}>
                  <td className="py-4 pr-4">{name}</td>
                  <td className="py-4 pr-4 text-right text-fg-2">{num(words)}</td>
                  <td className="hidden py-4 pr-4 text-right text-fg-2 sm:table-cell">{num(Math.ceil(words / 1000) * 1000)}</td>
                  <td className="py-4 text-right font-semibold">{taka(priceBdt(words, s.price_per_1000_bdt))}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
