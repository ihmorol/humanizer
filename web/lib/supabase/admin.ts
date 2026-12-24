import "server-only";
import { createClient } from "@supabase/supabase-js";

/** The secret (service-role) key bypasses RLS. Server code only: never return it or this client to the browser. */
export function adminClient() {
  return createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SECRET_KEY!, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
}

/** The words that wait for the worker. Customers can't read this from the database; pages show only what it means for them. */
export async function queuedWords(): Promise<number> {
  const { data, error } = await adminClient().rpc("queue_words");
  if (error) throw new Error(`Reading the queue failed: ${error.message}`);
  return Number(data);
}
