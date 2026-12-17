"use server";

import { randomUUID } from "node:crypto";
import type { User } from "@supabase/supabase-js";
import { redirect } from "next/navigation";
import { requireUser } from "@/lib/auth";
import { kindOf, MIME } from "@/lib/files";
import { quote } from "@/lib/orders";
import { isOwnInputPath } from "@/lib/paths";
import { getSettings } from "@/lib/settings";
import { adminClient } from "@/lib/supabase/admin";
import { countWords, extractText, type Kind } from "@/lib/words";

type Failed = { error: string };

/** Step 1 of a file order: a one-time URL to upload the file straight into the private bucket. */
export async function startUpload(filename: string): Promise<{ path: string; token: string } | Failed> {
  const user = await requireUser();
  const kind = kindOf(filename);
  if (!kind) return { error: "Upload a .docx or .pdf file." };
  const path = `${user.id}/${randomUUID()}.${kind}`;
  // No upsert: the signed URL can't replace a file after it has been priced.
  const { data, error } = await adminClient().storage.from("inputs").createSignedUploadUrl(path);
  if (error) return { error: "Uploads aren’t available right now. Try again in a minute." };
  return { path, token: data.token };
}

/** Step 2: count, price and record the uploaded file, then open its order page. */
export async function orderUpload(path: string, filename: string): Promise<Failed> {
  const user = await requireUser();
  const kind = kindOf(path);
  if (!kind || !isOwnInputPath(path, user.id)) return { error: "Please upload the file again." };
  const db = adminClient();
  const { data: existing } = await db.from("orders").select("id").eq("input_path", path).maybeSingle();
  if (existing) redirect(`/orders/${existing.id}`);
  const { data, error } = await db.storage.from("inputs").download(path);
  if (error) return { error: "Please upload the file again." };
  return createOrder(user, kind, filename.slice(0, 200), path, new Uint8Array(await data.arrayBuffer()), false);
}

export async function orderText(text: string): Promise<Failed> {
  const user = await requireUser();
  const path = `${user.id}/${randomUUID()}.txt`;
  return createOrder(user, "text", "Pasted text", path, new TextEncoder().encode(text), true);
}

/** The price is computed here, on the server, from the stored file: never sent by the browser. */
async function createOrder(user: User, kind: Kind, filename: string, path: string, bytes: Uint8Array, save: boolean): Promise<Failed> {
  const db = adminClient();
  const fail = async (error: string) => {
    await db.storage.from("inputs").remove([path]);
    return { error };
  };
  let words: number;
  try {
    words = countWords(await extractText(bytes, kind));
  } catch {
    return fail("We couldn’t read this file. Save it again as .docx or .pdf and retry.");
  }
  const q = quote(words, await getSettings(db));
  if ("error" in q) return fail(q.error);
  if (save) {
    const { error } = await db.storage.from("inputs").upload(path, bytes, { contentType: MIME.text });
    if (error) return { error: "We couldn’t save your text. Please try again." };
  }
  const { data, error } = await db
    .from("orders")
    .insert({ user_id: user.id, email: user.email ?? "", kind, filename, words: q.words, price_bdt: q.price, input_path: path })
    .select("id")
    .single();
  if (error) return fail("We couldn’t create the order. Please try again.");
  redirect(`/orders/${data.id}`);
}
