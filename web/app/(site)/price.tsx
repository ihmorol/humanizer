import { createClient } from "@supabase/supabase-js";
import { connection } from "next/server";
import { getSettings, isOpen, type Settings } from "@/lib/settings";

/** Today's price and limits from the admin settings, readable without signing in. Null while ordering is closed. */
export async function livePrice(): Promise<Settings | null> {
  await connection();
  try {
    const s = await getSettings(
      createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!, {
        auth: { persistSession: false },
      }),
    );
    return isOpen(s) ? s : null;
  } catch {
    return null;
  }
}
