import { createClient } from "@supabase/supabase-js";
import { connection } from "next/server";
import { taka } from "@/lib/orders";
import { getSettings, isOpen, type Settings } from "@/lib/settings";
import { publicKeys } from "@/lib/supabase/keys";

/** Today's price and limits from the admin settings, readable without signing in. Null while ordering is closed. */
export async function livePrice(): Promise<Settings | null> {
  const keys = publicKeys();
  if (!keys) return null;
  await connection();
  try {
    const s = await getSettings(createClient(keys.url, keys.key, { auth: { persistSession: false } }));
    return isOpen(s) ? s : null;
  } catch {
    return null;
  }
}

/** A large price. Tight tracking would push the first digit into the ৳, so the sign keeps normal spacing. */
export function Price({ amount }: { amount: number }) {
  const [sign, ...digits] = taka(amount);
  return (
    <>
      <span className="tracking-normal">{sign}</span>
      {digits.join("")}
    </>
  );
}
