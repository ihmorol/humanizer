import { expect, test } from "vitest";
import { isOpen, parseSetting, roomFor, toSettings, type Settings } from "@/lib/settings";

const SET: Settings = { price_per_1000_bdt: 500, max_words: 5000, bkash_number: "01712345678", orders_paused: false, max_queue_words: 8000, automatic: true };

test("settings rows become typed settings; missing ones are closed defaults", () => {
  expect(
    toSettings([
      { key: "price_per_1000_bdt", value: 500 },
      { key: "max_words", value: 5000 },
      { key: "bkash_number", value: "01712345678" },
      { key: "orders_paused", value: false },
      { key: "max_queue_words", value: 8000 },
      { key: "automatic", value: true },
    ]),
  ).toEqual(SET);
  expect(toSettings([])).toEqual({ price_per_1000_bdt: 0, max_words: 0, bkash_number: "", orders_paused: false, max_queue_words: 0, automatic: false });
});

test("ordering is open only with a price, a word limit, a queue limit and a bKash number", () => {
  expect(isOpen(SET)).toBe(true);
  expect(isOpen({ ...SET, price_per_1000_bdt: 0 })).toBe(false);
  expect(isOpen({ ...SET, max_words: 0 })).toBe(false);
  expect(isOpen({ ...SET, max_queue_words: 0 })).toBe(false); // the migration has not run yet
  expect(isOpen({ ...SET, bkash_number: "" })).toBe(false);
});

test("the largest order right now is what the queue still takes, up to the order limit", () => {
  expect(roomFor(SET, 0)).toBe(5000);
  expect(roomFor(SET, 3000)).toBe(5000);
  expect(roomFor(SET, 6500)).toBe(1500);
  expect(roomFor(SET, 9000)).toBe(0);
  expect(roomFor(SET, 7900)).toBe(100);
  expect(roomFor(SET, 7901)).toBe(0); // no document has 99 words: say that we are full
  expect(roomFor({ ...SET, max_words: 50 }, 0)).toBe(50); // unless the operator wants it that way
  expect(roomFor({ ...SET, orders_paused: true }, 0)).toBe(0);
});

test("a pause value nobody understands counts as paused", () => {
  expect(toSettings([{ key: "orders_paused", value: "yes" }]).orders_paused).toBe(true);
  expect(toSettings([{ key: "orders_paused", value: true }]).orders_paused).toBe(true);
});

test("only a plain true hands the work to the worker: anything else is version 1, by hand", () => {
  for (const value of [false, null, "true", 1, "yes"]) expect(toSettings([{ key: "automatic", value }]).automatic).toBe(false);
  expect(parseSetting("automatic", "on")).toBeNull(); // not in the admin form: go-live sets it after its checks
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
  expect(parseSetting("max_queue_words", "8000")).toBe(8000);
  expect(parseSetting("max_queue_words", "0")).toBeNull();
  expect(parseSetting("orders_paused", "on")).toBe(true);
  expect(parseSetting("orders_paused", "")).toBe(false); // an unticked box sends nothing
  expect(parseSetting("unknown", "1")).toBeNull();
});

test("malformed stored numbers close ordering instead of lifting the word limit", () => {
  const s = toSettings([
    { key: "price_per_1000_bdt", value: "abc" },
    { key: "max_words", value: { bad: true } },
    { key: "bkash_number", value: "01712345678" },
  ]);
  expect(s).toMatchObject({ price_per_1000_bdt: 0, max_words: 0, bkash_number: "01712345678" });
  expect(isOpen(s)).toBe(false);
});
