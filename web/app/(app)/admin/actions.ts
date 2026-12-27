"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { requireAdmin } from "@/lib/auth";
import { canHandIn, canReplaceResult, errorCode, ERRORS, parseScore, resultPath, type Order } from "@/lib/orders";
import { safeNext } from "@/lib/paths";
import { parseSetting, SETTING_KEYS } from "@/lib/settings";
import { adminClient } from "@/lib/supabase/admin";
import { createClient } from "@/lib/supabase/server";

/** Every admin change is a database function that checks admin rights itself. */
async function run(form: FormData, fn: string, args: Record<string, unknown> = {}) {
  const back = safeNext(String(form.get("back") ?? "/admin"));
  const supabase = await createClient();
  const { error } = await supabase.rpc(fn, { order_id: String(form.get("id") ?? ""), ...args });
  revalidatePath("/", "layout"); // the sidebar counts the queues
  redirect(error ? `${back}?error=${errorCode(error)}` : back);
}

export async function markPaid(form: FormData) {
  await run(form, "mark_paid", { trx: String(form.get("trx") ?? "") });
}

export async function rejectPayment(form: FormData) {
  await run(form, "reject_payment", { trx: String(form.get("trx") ?? "") });
}

/** The customer sent the TrxID in a message, and the operator found the payment. */
export async function enterPayment(form: FormData) {
  await run(form, "enter_payment", { trx: String(form.get("trx") ?? "") });
}

export async function deliver(form: FormData) {
  await run(form, "deliver");
}

export async function retry(form: FormData) {
  await run(form, "retry");
}

/** The customer asked for it. The worker deletes the files on its next pass, and they can't come back. */
export async function requestDeletion(form: FormData) {
  await run(form, "request_deletion");
}

export async function refund(form: FormData) {
  const n = Number(String(form.get("amount") ?? ""));
  await run(form, "refund", { amount: Number.isInteger(n) ? n : 0 });
}

export type Found = Pick<Order, "id" | "email" | "created_at" | "status" | "words" | "price_bdt">;

/** find_orders() checks admin rights itself: anybody else finds nothing. `orders: null`: the search failed. */
export async function findOrders(_: unknown, form: FormData): Promise<{ q: string; orders: Found[] | null }> {
  const q = String(form.get("q") ?? "").trim().slice(0, 200);
  const { data, error } = await (await createClient())
    .rpc("find_orders", { q })
    .select("id, email, created_at, status, words, price_bdt");
  return { q, orders: error ? null : (data as Found[]) };
}

/** A one-time link to put a file in the result's place: the finished document, or a corrected one. */
export async function startUpload(id: string): Promise<{ path: string; token: string } | { error: string }> {
  await requireAdmin();
  const { data } = await (await createClient()).rpc("admin_orders").select("*").eq("id", id).maybeSingle();
  const order = data as Order | null;
  const path = !order ? null : canHandIn(order) ? resultPath(order) : canReplaceResult(order) ? order.output_path : null;
  if (!path) return { error: ERRORS.not_allowed };
  const { data: link, error } = await adminClient().storage.from("outputs").createSignedUploadUrl(path, { upsert: true });
  return error ? { error: "The upload isn’t available right now. Try again in a minute." } : { path, token: link.token };
}

/** The finished document is in its place: the order waits for the approval. */
export async function finishHandIn(id: string, rawScore: string): Promise<{ error: string } | null> {
  const score = parseScore(rawScore);
  if (score === undefined) return { error: ERRORS.bad_score };
  const { error } = await (await createClient()).rpc("hand_in", { order_id: id, score });
  revalidatePath("/", "layout");
  return error ? { error: ERRORS[errorCode(error)] } : null;
}

/** The corrected file is in its place: note it on the order. After the delivery the customer gets an email. */
export async function finishCorrection(id: string): Promise<{ error: string } | null> {
  const { error } = await (await createClient()).rpc("mark_corrected", { order_id: id });
  revalidatePath("/", "layout");
  return error ? { error: "The new file is in place, but it was not noted on the order. Please upload it once more." } : null;
}

export async function saveSettings(form: FormData) {
  const values = SETTING_KEYS.map((key) => [key, parseSetting(key, String(form.get(key) ?? ""))] as const);
  if (values.some(([, value]) => value === null)) redirect("/admin/settings?error=bad_setting");
  const { max_words, max_queue_words } = Object.fromEntries(values) as { max_words: number; max_queue_words: number };
  if (max_queue_words < max_words) redirect("/admin/settings?error=bad_queue");
  const supabase = await createClient();
  for (const [key, value] of values) {
    // RLS lets only admins update; for anyone else no row changes.
    const { data, error } = await supabase.from("settings").update({ value }).eq("key", key).select("key");
    if (error || !data?.length) redirect("/admin/settings?error=not_allowed");
  }
  redirect("/admin/settings?saved=1");
}
