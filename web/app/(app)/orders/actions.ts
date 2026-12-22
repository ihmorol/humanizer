"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { errorCode } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";

export async function submitTrx(form: FormData) {
  const id = String(form.get("id") ?? "");
  const supabase = await createClient();
  const { error } = await supabase.rpc("submit_trx", { order_id: id, trx: String(form.get("trx") ?? "") });
  revalidatePath("/", "layout"); // the sidebar lists this order too
  const page = `/orders/${encodeURIComponent(id)}`;
  redirect(error ? `${page}?error=${errorCode(error)}` : page);
}
