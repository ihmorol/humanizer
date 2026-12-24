import type { NextRequest } from "next/server";
import { getUser, isAdmin } from "@/lib/auth";
import {
  canDownload,
  canDownloadOriginal,
  CUSTOMER_COLUMNS,
  downloadName,
  downloadUrl,
  originalName,
  type CustomerOrder,
} from "@/lib/orders";
import { adminClient } from "@/lib/supabase/admin";
import { createClient } from "@/lib/supabase/server";

const SIGNED_URL_SECONDS = 60;

/** The result, or with ?original the customer's own document (operator only). */
export async function GET(request: NextRequest, ctx: RouteContext<"/orders/[id]/download">) {
  const { id } = await ctx.params;
  if (!(await getUser())) return new Response("Not found", { status: 404 });
  // RLS: customers read only their own orders, admins every order.
  const { data } = await (await createClient()).from("orders").select(CUSTOMER_COLUMNS).eq("id", id).maybeSingle();
  const order = data as unknown as CustomerOrder | null;
  const original = request.nextUrl.searchParams.has("original");
  if (!order || !(original ? canDownloadOriginal : canDownload)(order, await isAdmin())) {
    return new Response("Not found", { status: 404 });
  }
  const [bucket, path, name] = original
    ? ["inputs", order.input_path, originalName(order)]
    : ["outputs", order.output_path as string, downloadName(order.filename)];
  const { data: signed, error } = await adminClient().storage.from(bucket).createSignedUrl(path, SIGNED_URL_SECONDS);
  if (error) return new Response("Download isn’t available right now. Try again in a minute.", { status: 503 });
  return Response.redirect(downloadUrl(signed.signedUrl, name), 303);
}
