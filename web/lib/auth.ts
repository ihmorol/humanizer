import "server-only";
import { notFound, redirect } from "next/navigation";
import { cache } from "react";
import { publicKeys } from "@/lib/supabase/keys";
import { createClient } from "@/lib/supabase/server";

/** The signed-in user, verified by Supabase Auth (not just read from the cookie). Once per request. */
export const getUser = cache(async () => {
  if (!publicKeys()) return null;
  const supabase = await createClient();
  const { data } = await supabase.auth.getUser();
  return data.user;
});

export async function requireUser() {
  const user = await getUser();
  if (!user) redirect("/login");
  return user;
}

/** For showing admin pages. The database checks admin rights again on every read and change it does for the user. */
export const isAdmin = cache(async () => {
  if (!publicKeys()) return false;
  const supabase = await createClient();
  const { data } = await supabase.rpc("is_admin");
  return data === true;
});

/** First line of every admin page. A check in the layout is not enough: Next renders the page
 * beside it, so its content would still reach the browser. */
export async function requireAdmin() {
  if (!(await isAdmin())) notFound();
}
