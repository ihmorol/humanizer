"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { requireAdmin } from "@/lib/auth";
import { canReplaceResult, errorCode, ERRORS, type Order } from "@/lib/orders";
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

/** A one-time link to put a corrected file in place of the result, only while the order waits for review. */
export async function startCorrection(id: string): Promise<{ path: string; token: string } | { error: string }> {
  await requireAdmin();
  const { data } = await (await createClient()).rpc("admin_orders").select("*").eq("id", id).maybeSingle();
  const order = data as Order | null;
  if (!order || !canReplaceResult(order)) return { error: ERRORS.not_allowed };
  const path = order.output_path as string;
  const { data: link, error } = await adminClient().storage.from("outputs").createSignedUploadUrl(path, { upsert: true });
  return error ? { error: "The upload isn’t available right now. Try again in a minute." } : { path, token: link.token };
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
