import type { SupabaseClient } from "@supabase/supabase-js";

export type Settings = { price_per_1000_bdt: number; max_words: number; bkash_number: string };

export const SETTING_KEYS = ["price_per_1000_bdt", "max_words", "bkash_number"] as const;

export function toSettings(rows: { key: string; value: unknown }[]): Settings {
  const v = Object.fromEntries(rows.map((r) => [r.key, r.value]));
  return {
    price_per_1000_bdt: Number(v.price_per_1000_bdt ?? 0),
    max_words: Number(v.max_words ?? 0),
    bkash_number: String(v.bkash_number ?? ""),
  };
}

export async function getSettings(db: SupabaseClient): Promise<Settings> {
  const { data, error } = await db.from("settings").select("key, value");
  if (error) throw error;
  return toSettings(data);
}

/** Orders open once an admin has set a price and a bKash number. */
export function isOpen(s: Settings): boolean {
  return s.price_per_1000_bdt > 0 && s.bkash_number !== "";
}

/** A value from the admin form, as it is stored, or null when it isn't valid. */
export function parseSetting(key: string, raw: string): number | string | null {
  const v = raw.trim();
  if (key === "bkash_number") return /^01[3-9]\d{8}$/.test(v) ? v : null;
  if (key === "price_per_1000_bdt" || key === "max_words") {
    const n = Number(v);
    return v !== "" && Number.isInteger(n) && n > 0 && n <= 1_000_000 ? n : null;
  }
  return null;
}
