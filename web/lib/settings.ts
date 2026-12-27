import type { SupabaseClient } from "@supabase/supabase-js";

export type Settings = {
  price_per_1000_bdt: number;
  max_words: number;
  bkash_number: string;
  /** The operator's switch: no new orders, but open ones go on. */
  orders_paused: boolean;
  /** The most words that may wait for the worker at once. */
  max_queue_words: number;
  /** false: version 1, the operator humanizes each document by hand and uploads it. true: version 2, the
   * worker does it with StealthWriter and an AI engine. Go-live sets it, not the admin form. */
  automatic: boolean;
};

export const SETTING_KEYS = ["price_per_1000_bdt", "max_words", "bkash_number", "orders_paused", "max_queue_words"] as const;

/** A stored number, or 0 (closed) when it is missing or malformed. */
function count(value: unknown): number {
  const n = Number(value ?? 0);
  return Number.isFinite(n) ? n : 0;
}

export function toSettings(rows: { key: string; value: unknown }[]): Settings {
  const v = Object.fromEntries(rows.map((r) => [r.key, r.value]));
  return {
    price_per_1000_bdt: count(v.price_per_1000_bdt),
    max_words: count(v.max_words),
    bkash_number: String(v.bkash_number ?? ""),
    orders_paused: (v.orders_paused ?? false) !== false,
    max_queue_words: count(v.max_queue_words),
    automatic: v.automatic === true,
  };
}

export async function getSettings(db: SupabaseClient): Promise<Settings> {
  const { data, error } = await db.from("settings").select("key, value");
  if (error) throw error;
  return toSettings(data);
}

/** The service is open once an admin has set a price, both limits and a bKash number. It may still be paused. */
export function isOpen(s: Settings): boolean {
  return s.price_per_1000_bdt > 0 && s.max_words > 0 && s.max_queue_words > 0 && s.bkash_number !== "";
}

/** Less room than this is no room: hardly any document is shorter. */
const MIN_ROOM = 100;

/** The largest order we can take right now, in words. `queued`: the words that wait for the worker. */
export function roomFor(s: Settings, queued: number): number {
  const free = s.max_queue_words - queued;
  if (s.orders_paused || free < Math.min(MIN_ROOM, s.max_words)) return 0;
  return Math.min(s.max_words, free);
}

/** A value from the admin form, as it is stored, or null when it isn't valid. */
export function parseSetting(key: string, raw: string): number | string | boolean | null {
  const v = raw.trim();
  if (key === "bkash_number") return /^01[3-9]\d{8}$/.test(v) ? v : null;
  if (key === "orders_paused") return v === "on"; // a checkbox: an unticked one sends nothing
  if (key === "price_per_1000_bdt" || key === "max_words" || key === "max_queue_words") {
    const n = Number(v);
    return v !== "" && Number.isInteger(n) && n > 0 && n <= 1_000_000 ? n : null;
  }
  return null;
}
