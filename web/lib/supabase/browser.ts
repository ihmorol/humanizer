import { createBrowserClient } from "@supabase/ssr";
import { requireKeys } from "./keys";

export function createClient() {
  const { url, key } = requireKeys();
  return createBrowserClient(url, key);
}
