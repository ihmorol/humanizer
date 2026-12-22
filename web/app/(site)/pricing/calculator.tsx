"use client";

import Link from "next/link";
import { useState } from "react";
import { num, priceBdt, taka } from "@/lib/orders";

/** The price of a document from its word count, with the same rule the order uses. */
export function Calculator({ per1000, maxWords }: { per1000: number; maxWords: number }) {
  const [words, setWords] = useState(Math.min(2140, maxWords));
  const valid = words >= 1 && words <= maxWords;
  return (
    <div className="mt-8 flex flex-1 flex-col border-t border-line pt-7">
      <label htmlFor="words" className="flex items-center justify-between gap-4 text-[17px]">
        Words in your document
        <input
          type="number"
          inputMode="numeric"
          aria-label="Words in your document, as a number"
          min={1}
          max={maxWords}
          value={words || ""}
          onChange={(e) => setWords(Math.max(0, Math.floor(Number(e.currentTarget.value)) || 0))}
          className="input figure h-11 w-28 text-right md:h-11 md:text-base"
        />
      </label>
      <input
        id="words"
        type="range"
        min={100}
        max={maxWords}
        step={10}
        value={Math.min(words, maxWords)}
        onChange={(e) => setWords(Number(e.currentTarget.value))}
        className="mt-5 h-6 w-full accent-ink"
      />
      <p aria-live="polite" className="mt-5 mb-7 flex min-h-10 items-baseline justify-between gap-4">
        {valid ? (
          <>
            <span className="text-fg-3">Charged as {num(Math.ceil(words / 1000) * 1000)} words</span>
            <span className="figure text-[34px] leading-none font-semibold tracking-[-0.03em]">{taka(priceBdt(words, per1000))}</span>
          </>
        ) : (
          <span className="text-bad">One order can have 1 to {num(maxWords)} words. Split a longer document into parts.</span>
        )}
      </p>
      <Link href="/new" className="btn btn-lg mt-auto w-full">
        Start an order
      </Link>
    </div>
  );
}
