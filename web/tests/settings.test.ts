import { expect, test } from "vitest";
import { isOpen, toSettings } from "@/lib/settings";

test("settings rows become typed settings; missing ones are closed defaults", () => {
  expect(
    toSettings([
      { key: "price_per_1000_bdt", value: 500 },
      { key: "max_words", value: 5000 },
      { key: "bkash_number", value: "01712345678" },
    ]),
  ).toEqual({ price_per_1000_bdt: 500, max_words: 5000, bkash_number: "01712345678" });
  expect(toSettings([])).toEqual({ price_per_1000_bdt: 0, max_words: 0, bkash_number: "" });
});

test("ordering is open only with a price and a bKash number", () => {
  expect(isOpen({ price_per_1000_bdt: 500, max_words: 5000, bkash_number: "01712345678" })).toBe(true);
  expect(isOpen({ price_per_1000_bdt: 0, max_words: 5000, bkash_number: "01712345678" })).toBe(false);
  expect(isOpen({ price_per_1000_bdt: 500, max_words: 5000, bkash_number: "" })).toBe(false);
});
