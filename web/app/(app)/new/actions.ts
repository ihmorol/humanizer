"use server";

import { randomUUID } from "node:crypto";
import type { User } from "@supabase/supabase-js";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { requireUser } from "@/lib/auth";
import { kindOf, MAX_UPLOADS_PER_DAY, MIME } from "@/lib/files";
import { quote } from "@/lib/orders";
import { isOwnInputPath } from "@/lib/paths";
import { getSettings } from "@/lib/settings";
import { adminClient, queuedWords } from "@/lib/supabase/admin";
import { readDocument, UnreadableFile, type Kind } from "@/lib/words";

type Failed = { error: string };

const UNAVAILABLE = "Uploads aren’t available right now. Try again in a minute.";

/** Take one of the user's uploads for today. Returns the error to show, or null when they may store a file. */
async function claimUpload(userId: string): Promise<Failed | null> {
  const { data, error } = await adminClient().rpc("claim_upload", { uid: userId, cap: MAX_UPLOADS_PER_DAY });
  if (error) return { error: UNAVAILABLE };
  if (data) return null;
  return { error: `You can send up to ${MAX_UPLOADS_PER_DAY} documents a day. Please try again tomorrow.` };
}

/** Step 1 of a file order: a one-time URL to upload the file straight into the private bucket. */
export async function startUpload(filename: string): Promise<{ path: string; token: string } | Failed> {
  const user = await requireUser();
  const kind = kindOf(filename);
  if (!kind) return { error: "Upload a .docx or .pdf file." };
  const limited = await claimUpload(user.id);
  if (limited) return limited;
  const path = `${user.id}/${randomUUID()}.${kind}`;
  // No upsert: the signed URL can't replace a file after it has been priced.
  const { data, error } = await adminClient().storage.from("inputs").createSignedUploadUrl(path);
  if (error) return { error: UNAVAILABLE };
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
  let read: Awaited<ReturnType<typeof readDocument>>;
  try {
    read = await readDocument(bytes, kind);
  } catch (err) {
    if (err instanceof UnreadableFile) return fail(err.message);
    throw err;
  }
  // ponytail: two customers who order in the same second can both get the last room. The queue
  // is then one order over the limit. Lock the settings row in a database function if that hurts.
  const q = quote(read.words, await getSettings(db), await queuedWords());
  if ("error" in q) return fail(q.error);
  if (save) {
    const limited = await claimUpload(user.id); // an uploaded file took its claim with its link
    if (limited) return limited;
    const { error } = await db.storage.from("inputs").upload(path, bytes, { contentType: MIME.text });
    if (error) return { error: "We couldn’t save your text. Please try again." };
  }
  const { data, error } = await db
    .from("orders")
    .insert({
      user_id: user.id, email: user.email ?? "", kind, filename, words: q.words, words_kept: read.kept, price_bdt: q.price, input_path: path,
    })
    .select("id")
    .single();
  if (error?.code === "23505") {
    // The same upload, ordered twice at once (a double click): the first order keeps the file.
    const { data: first } = await db.from("orders").select("id").eq("input_path", path).maybeSingle();
    if (first) redirect(`/orders/${first.id}`);
  }
  if (error) return fail("We couldn’t create the order. Please try again.");
  revalidatePath("/", "layout"); // the sidebar lists the new order
  redirect(`/orders/${data.id}`);
}
