import "server-only";
import { createClient } from "@supabase/supabase-js";

/** The secret (service-role) key bypasses RLS. Server code only: never return it or this client to the browser. */
export function adminClient() {
  return createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SECRET_KEY!, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
}
