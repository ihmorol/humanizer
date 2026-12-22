import { expect, test } from "vitest";
import { FACTS, factState, sentence, VERSIONS } from "@/lib/versions";

test("the home page's example judges each version by the facts it really holds", () => {
  for (const v of VERSIONS) {
    const allKept = FACTS.every((f) => factState(v, f) === "same");
    expect(allKept, sentence(v)).toBe(v.verdict !== "out");
    // A fact is only "same" when the sentence has it, letter for letter.
    for (const f of FACTS) expect(factState(v, f) === "same", `${f} in ${sentence(v)}`).toBe(sentence(v).includes(f));
  }
});

test("five versions, one used", () => {
  expect(VERSIONS).toHaveLength(5);
  expect(VERSIONS.filter((v) => v.verdict === "used")).toHaveLength(1);
});
