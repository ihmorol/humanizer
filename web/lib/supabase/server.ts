import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

/** Supabase as the signed-in user (RLS applies). For Server Components, Server Actions, Route Handlers. */
export async function createClient() {
  const store = await cookies();
  return createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!, {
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
