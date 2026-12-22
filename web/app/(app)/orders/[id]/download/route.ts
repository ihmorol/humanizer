import type { NextRequest } from "next/server";
import { getUser, isAdmin } from "@/lib/auth";
import { canDownload, CUSTOMER_COLUMNS, downloadName, type CustomerOrder } from "@/lib/orders";
import { adminClient } from "@/lib/supabase/admin";
import { createClient } from "@/lib/supabase/server";

const SIGNED_URL_SECONDS = 60;

export async function GET(_request: NextRequest, ctx: RouteContext<"/orders/[id]/download">) {
  const { id } = await ctx.params;
  if (!(await getUser())) return new Response("Not found", { status: 404 });
  // RLS: customers read only their own orders, admins every order.
  const { data } = await (await createClient()).from("orders").select(CUSTOMER_COLUMNS).eq("id", id).maybeSingle();
  const order = data as unknown as CustomerOrder | null;
  if (!order || !canDownload(order, await isAdmin())) return new Response("Not found", { status: 404 });
  const { data: signed, error } = await adminClient()
    .storage.from("outputs")
    .createSignedUrl(order.output_path as string, SIGNED_URL_SECONDS, { download: downloadName(order.filename) });
  if (error) return new Response("Download isn’t available right now. Try again in a minute.", { status: 503 });
  return Response.redirect(signed.signedUrl, 303);
}
