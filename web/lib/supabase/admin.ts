import "server-only";
import { createClient } from "@supabase/supabase-js";
import { publicKeys, requireKeys } from "./keys";

const secretKey = () => (process.env.SUPABASE_SECRET_KEY ?? "").trim();

/** Are all keys set that ordering needs? */
export const isConfigured = () => publicKeys() !== null && secretKey() !== "";

/** The secret (service-role) key bypasses RLS. Server code only: never return it or this client to the browser. */
export function adminClient() {
  const secret = secretKey();
  if (!secret) throw new Error("SUPABASE_SECRET_KEY is not set. See docs/go-live.md.");
  return createClient(requireKeys().url, secret, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
}

/** The words that wait for the worker. Customers can't read this from the database; pages show only what it means for them. */
export async function queuedWords(): Promise<number> {
  const { data, error } = await adminClient().rpc("queue_words");
  if (error) throw new Error(`Reading the queue failed: ${error.message}`);
  return Number(data);
}
