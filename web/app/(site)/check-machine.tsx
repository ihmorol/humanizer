"use client";

import { useState } from "react";
import { Check, X } from "@/app/icons";
import { FACTS, factState, VERSIONS, type Verdict } from "@/lib/versions";
import { Sentence } from "./example";

const RESULT: Record<Verdict, { title: string; color: string }> = {
  out: { title: "Refused", color: "bg-ember" },
  stiff: { title: "Passed over", color: "bg-honey" },
  used: { title: "Used", color: "bg-leaf" },
};

/** Five versions of one sentence. Press a key and see which facts it kept, and what happens to it. */
export function CheckMachine() {
  const [at, setAt] = useState(0);
  const version = VERSIONS[at];
  const result = RESULT[version.verdict];
  return (
    <div className="grid gap-3 rounded-[28px] border border-line border-t-line-lit bg-frame p-3 lg:grid-cols-[minmax(0,1.9fr)_minmax(0,1fr)]">
      <div className="flex min-h-72 flex-col justify-between gap-8 rounded-[18px] bg-[#0e0e0e] p-6 shadow-[inset_0_2px_10px_rgb(0_0_0/0.7)] sm:p-9">
        <p className="flex justify-between gap-4 text-sm text-fg-3">
          <span>
            Version {at + 1} of {VERSIONS.length}
          </span>
          <span>Example</span>
        </p>
        {/* All five sit in one cell, so the longest sets the height and the keys below never move. */}
        <div className="grid items-center text-[24px] leading-[1.6] font-medium tracking-[-0.03em] sm:text-[34px] sm:leading-[1.5]">
          {VERSIONS.map((v, i) => (
            <p key={v.why} className={`col-start-1 row-start-1 ${i === at ? "" : "invisible"}`}>
              <Sentence version={v} />
            </p>
          ))}
        </div>
        <p className="text-[15px] text-fg-3">
          Your draft said: Chattogram, 14%, Q3 2026.
        </p>
      </div>

      <div className="flex flex-col justify-between gap-6 rounded-[18px] bg-cream p-6 text-night sm:p-7">
        <p className="text-xl font-semibold tracking-[-0.03em]">Facts</p>
        <ul className="space-y-4">
          {FACTS.map((f) => {
            const same = factState(version, f) === "same";
            return (
              <li key={f} className="flex items-center justify-between gap-4 border-b border-night/15 pb-4 text-lg font-medium last:border-0 last:pb-0">
                {f}
                <span className="flex items-center gap-2.5 text-[15px]">
                  {same ? "Same" : "Changed"}
                  <span
                    className={`flex size-8 items-center justify-center rounded-full shadow-[inset_0_2px_3px_rgb(20_20_20/0.25)] transition-colors duration-200 ${same ? "bg-leaf" : "bg-ember"}`}
                  >
                    {same ? <Check strokeWidth={3} /> : <X strokeWidth={3} />}
                  </span>
                </span>
              </li>
            );
          })}
        </ul>
      </div>

      <div role="group" aria-label="Choose a version" className="grid grid-cols-5 gap-2 rounded-[18px] bg-muted p-2.5 sm:gap-3 sm:p-3">
        {VERSIONS.map((v, i) => (
          <button
            key={v.why}
            type="button"
            aria-pressed={i === at}
            aria-label={`Version ${i + 1}`}
            onClick={() => setAt(i)}
            className={`figure flex h-20 items-center justify-center rounded-xl text-[28px] font-semibold tracking-[-0.04em] text-night transition-[background-color,box-shadow,translate] duration-150 ease-(--ease-out) active:translate-y-0.5 sm:h-24 sm:text-[34px] ${
              i === at ? "translate-y-0.5 bg-lilac shadow-(--shadow-key-down)" : "bg-cream shadow-(--shadow-key) hover:bg-white"
            }`}
          >
            {i + 1}
          </button>
        ))}
      </div>

      <div aria-live="polite" className={`flex flex-col justify-center rounded-[18px] p-6 text-night transition-colors duration-200 sm:px-7 ${result.color}`}>
        <p className="text-[28px] leading-tight font-semibold tracking-[-0.04em]">{result.title}</p>
        <p className="mt-1 font-medium">{version.why}</p>
      </div>
    </div>
  );
}
