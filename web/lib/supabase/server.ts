import { createServerClient } from "@supabase/ssr";
import { io } from "next/cache";
import { cookies } from "next/headers";
import { requireKeys } from "./keys";

/** Supabase as the signed-in user (RLS applies). For Server Components, Server Actions, Route Handlers. */
export async function createClient() {
  const { url, key } = requireKeys();
  const store = await cookies();
  // Supabase checks session expiry against the clock: keep that read out of prerendered shells.
  await io();
  return createServerClient(url, key, {
    cookies: {
      getAll: () => store.getAll(),
      setAll: (list) => {
        try {
          list.forEach(({ name, value, options }) => store.set(name, value, options));
        } catch {
          // A Server Component can't set cookies; proxy.ts refreshes the session instead.
        }
      },
    },
  });
}
