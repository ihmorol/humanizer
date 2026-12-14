import { expect, test } from "vitest";
import { isOpen, parseSetting, toSettings } from "@/lib/settings";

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

test("admin input is checked before it is saved", () => {
  expect(parseSetting("price_per_1000_bdt", " 600 ")).toBe(600);
  expect(parseSetting("max_words", "5000")).toBe(5000);
  expect(parseSetting("price_per_1000_bdt", "0")).toBeNull();
  expect(parseSetting("price_per_1000_bdt", "12.5")).toBeNull();
  expect(parseSetting("max_words", "lots")).toBeNull();
  expect(parseSetting("max_words", "")).toBeNull();
  expect(parseSetting("bkash_number", "01712345678")).toBe("01712345678");
  expect(parseSetting("bkash_number", "1712345678")).toBeNull();
  expect(parseSetting("bkash_number", "01212345678")).toBeNull();
  expect(parseSetting("unknown", "1")).toBeNull();
});

test("malformed stored numbers close ordering instead of lifting the word limit", () => {
  const s = toSettings([
    { key: "price_per_1000_bdt", value: "abc" },
    { key: "max_words", value: { bad: true } },
    { key: "bkash_number", value: "01712345678" },
  ]);
  expect(s).toEqual({ price_per_1000_bdt: 0, max_words: 0, bkash_number: "01712345678" });
  expect(isOpen(s)).toBe(false);
  expect(isOpen({ price_per_1000_bdt: 500, max_words: 0, bkash_number: "01712345678" })).toBe(false);
});
