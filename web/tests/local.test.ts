import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { afterAll, beforeAll, describe, expect, test } from "vitest";
import { startLocal, USERS, type Local } from "@/local/supabase";
import { downloadName, downloadUrl } from "@/lib/orders";

// The local stand-in, driven by the real supabase-js client: what the app does to Supabase.
const PUBLISHABLE = "sb_publishable_local";
const SECRET = "sb_secret_test";
let local: Local;
let admin: SupabaseClient;

beforeAll(async () => {
  local = await startLocal({ port: 0, publishable: PUBLISHABLE, secret: SECRET });
  admin = createClient(local.url, SECRET, { auth: { persistSession: false } });
});
afterAll(() => local.close());

/** Sign in the way the app does: Google button, sign-in page, code, session. */
async function signIn(name: keyof typeof USERS): Promise<SupabaseClient> {
  const store = new Map<string, string>();
  const client = createClient(local.url, PUBLISHABLE, {
    auth: {
      flowType: "pkce",
      autoRefreshToken: false,
      storage: {
        getItem: (k) => store.get(k) ?? null,
        setItem: (k, v) => void store.set(k, v),
        removeItem: (k) => void store.delete(k),
      },
    },
  });
  const { data } = await client.auth.signInWithOAuth({
    provider: "google",
    options: { redirectTo: "http://localhost:3000/auth/callback?next=%2Fnew", skipBrowserRedirect: true },
  });
  const page = await (await fetch(data.url!)).text();
  const link = [...page.matchAll(/href="([^"]+)"/g)].map((m) => m[1].replaceAll("&amp;", "&")).find((h) => h.includes(`user=${name}`));
  const back = await fetch(new URL(link!, local.url), { redirect: "manual" });
  const target = new URL(back.headers.get("location")!);
  expect(target.searchParams.get("next")).toBe("/new");
  const { error } = await client.auth.exchangeCodeForSession(target.searchParams.get("code")!);
  expect(error).toBeNull();
  return client;
}

const row = (path: string, extra = {}) => ({
  user_id: USERS.customer.id, email: USERS.customer.email, kind: "docx", filename: "r.docx", words: 1200, price_bdt: 1000, input_path: path, ...extra,
});

describe("sign-in", () => {
  test("gives a session the server can check, and claims for the proxy", async () => {
    const c = await signIn("customer");
    expect((await c.auth.getUser()).data.user).toMatchObject({ id: USERS.customer.id, email: USERS.customer.email });
    expect((await c.auth.getClaims()).data?.claims).toMatchObject({ sub: USERS.customer.id, role: "authenticated", app_metadata: { provider: "google" } });
    expect((await c.auth.refreshSession()).error).toBeNull();
    expect((await c.auth.signOut()).error).toBeNull();
  });

  test("a code works once, only with its verifier, and only goes back to this computer", async () => {
    const c = createClient(local.url, PUBLISHABLE, { auth: { flowType: "pkce", persistSession: false } });
    expect((await c.auth.exchangeCodeForSession("made-up")).error).not.toBeNull();
    const away = await fetch(`${local.url}/auth/v1/authorize?provider=google&redirect_to=https%3A%2F%2Fexample.com&code_challenge=x`);
    expect(away.status).toBe(400);
  });

  test("a changed token is refused", async () => {
    const c = await signIn("customer");
    const token = (await c.auth.getSession()).data.session!.access_token;
    const res = await fetch(`${local.url}/auth/v1/user`, { headers: { apikey: PUBLISHABLE, authorization: `Bearer ${token.slice(0, -3)}abc` } });
    expect(res.status).toBe(401);
  });
});

describe("tables and functions", () => {
  test("the server inserts, a customer reads only their own, the operator reads all", async () => {
    const { data, error } = await admin.from("orders").insert(row("p/1.docx")).select("id").single();
    expect(error).toBeNull();
    const mine = await signIn("customer");
    const other = await signIn("second");
    const operator = await signIn("operator");
    const read = (c: SupabaseClient) => c.from("orders").select("id, status").eq("id", data!.id).maybeSingle();
    expect((await read(mine)).data).toEqual({ id: data!.id, status: "awaiting_payment" });
    expect((await read(other)).data).toBeNull();
    expect((await operator.rpc("is_admin")).data).toBe(true);
    expect((await mine.rpc("is_admin")).data).toBe(false);
    const all = await operator.rpc("admin_orders").select("*").in("status", ["awaiting_payment", "paid"]).order("created_at", { ascending: true });
    expect(all.data).toEqual([expect.objectContaining({ id: data!.id, report: null, pause_reason: null })]);
    expect((await operator.rpc("admin_orders").select("*").eq("id", data!.id).maybeSingle()).data).toMatchObject({ words: 1200 });
    expect((await mine.from("orders").select("report")).error?.code).toBe("42501");
  });

  test("errors carry the codes the app looks at", async () => {
    const path = "p/2.docx";
    const { data } = await admin.from("orders").insert(row(path)).select("id").single();
    expect((await admin.from("orders").insert(row(path)).select("id").single()).error?.code).toBe("23505");
    const mine = await signIn("customer");
    expect((await mine.rpc("submit_trx", { order_id: data!.id, trx: "bad" })).error?.message).toBe("invalid_trx");
    expect((await mine.rpc("submit_trx", { order_id: data!.id, trx: "9ab3cd45ef" })).error).toBeNull();
    expect((await mine.rpc("mark_paid", { order_id: data!.id, trx: "9AB3CD45EF" })).error?.message).toBe("not_allowed");
    expect((await admin.from("orders").select("id").eq("user_id", USERS.customer.id).single()).error?.code).toBe("PGRST116");
    expect((await admin.from("nothing").select("id")).error).not.toBeNull();
  });

  test("order, limit, and an update that returns rows", async () => {
    const newest = await admin.from("orders").select("id").eq("user_id", USERS.customer.id).order("created_at", { ascending: false }).limit(1);
    expect(newest.data).toHaveLength(1);
    const operator = await signIn("operator");
    expect((await operator.from("settings").update({ value: "01700000000" }).eq("key", "bkash_number").select("key")).data).toEqual([{ key: "bkash_number" }]);
    const mine = await signIn("customer");
    expect((await mine.from("settings").update({ value: 1 }).eq("key", "max_words").select("key")).data).toEqual([]);
    const settings = await createClient(local.url, PUBLISHABLE).from("settings").select("key, value");
    expect(settings.data).toContainEqual({ key: "bkash_number", value: "01700000000" });
  });

  test("the worker's requests", async () => {
    const call = async (method: string, path: string, body?: unknown, extra = {}) => {
      const res = await fetch(`${local.url}/rest/v1/${path}`, {
        method, body: body === undefined ? undefined : JSON.stringify(body),
        headers: { apikey: SECRET, authorization: `Bearer ${SECRET}`, "content-type": "application/json", ...extra },
      });
      const text = await res.text();
      return { status: res.status, data: text ? JSON.parse(text) : null };
    };
    const { data } = await admin.from("orders").insert(row("p/3.docx", { status: "paid" })).select("id").single();
    const claim = `orders?id=eq.${data!.id}&status=eq.paid`;
    const returning = { Prefer: "return=representation" };
    expect((await call("PATCH", claim, { status: "processing" }, returning)).data[0]).toMatchObject({ status: "processing", filename: "r.docx" });
    expect((await call("PATCH", claim, { status: "processing" }, returning)).data).toEqual([]);
    const report = { words: 1, chunks: [{ checks: "it's 50%" }] };
    await call("PATCH", `orders?id=eq.${data!.id}`, { status: "review", score: 91.5, report });
    expect((await call("GET", `orders?id=eq.${data!.id}&order=created_at.asc`)).data[0]).toMatchObject({ score: 91.5, report });
    const soon = encodeURIComponent(new Date(Date.now() + 60_000).toISOString().replace("Z", "+00:00"));
    expect((await call("GET", `orders?created_at=lt.${soon}&files_deleted_at=is.null&select=input_path&order=id.asc&limit=1000&offset=0`)).data).toContainEqual({ input_path: "p/3.docx" });
    expect((await call("GET", "notices?closed_at=is.null&order=id.asc")).data.map((n: { kind: string }) => n.kind)).toContain("ready_for_review");
    expect((await call("POST", "notices", { kind: "no_engine", detail: "none" })).status).toBe(201);
    expect((await call("PATCH", "worker_seen?id=is.true", { seen_at: new Date().toISOString() })).status).toBe(204);
    expect((await call("GET", "orders?paid_at=not.is.null&files_deleted_at=is.null")).data).toEqual([]);
    expect((await call("GET", "orders?words=like.1")).status).toBe(400); // not supported here: say so, never guess
  });

  test("the operator's new functions: find an order, enter a payment, correct a result", async () => {
    const { data } = await admin.from("orders").insert(row("p/9.docx")).select("id").single();
    const operator = await signIn("operator");
    const mine = await signIn("customer");
    const found = await operator.rpc("find_orders", { q: data!.id.slice(0, 8).toUpperCase() }).select("id, status, corrected_at");
    expect(found.data).toEqual([{ id: data!.id, status: "awaiting_payment", corrected_at: null }]);
    expect((await mine.rpc("find_orders", { q: "" })).data).toEqual([]);
    expect((await operator.rpc("enter_payment", { order_id: data!.id, trx: "ZZ2C3D4E51" })).error).toBeNull();
    expect((await operator.rpc("mark_corrected", { order_id: data!.id })).error?.message).toBe("not_allowed");
  });

  test("no key, no data", async () => {
    expect((await fetch(`${local.url}/rest/v1/settings`)).status).toBe(401);
    expect((await fetch(`${local.url}/rest/v1/settings`, { headers: { apikey: "wrong" } })).status).toBe(401);
  });
});

describe("files", () => {
  const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  const inputs = () => admin.storage.from("inputs");

  test("a browser uploads once with a signed link; the server reads it back", async () => {
    const { data } = await inputs().createSignedUploadUrl("u1/a b.docx");
    const browser = createClient(local.url, PUBLISHABLE).storage.from("inputs");
    const file = new File([new Uint8Array([80, 75, 3, 4])], "a b.docx");
    const put = () => browser.uploadToSignedUrl(data!.path, data!.token, file, { contentType: DOCX });
    // storage-js sends the Blob's own type, so give it one, as a browser's file picker does.
    const typed = new File([file], "a b.docx", { type: DOCX });
    expect((await put()).error).not.toBeNull(); // application/octet-stream is not an allowed type
    expect((await browser.uploadToSignedUrl(data!.path, data!.token, typed, { contentType: DOCX })).error).toBeNull();
    expect((await browser.uploadToSignedUrl(data!.path, data!.token, typed, { contentType: DOCX })).error).not.toBeNull();
    const got = await inputs().download("u1/a b.docx");
    expect([...new Uint8Array(await got.data!.arrayBuffer())]).toEqual([80, 75, 3, 4]);
    expect((await browser.download("u1/a b.docx")).error).not.toBeNull(); // no policy: nobody reads files directly
    expect((await browser.uploadToSignedUrl("u1/other.docx", data!.token, typed, {})).error).not.toBeNull();
  });

  test("a link made for replacing overwrites the file; the server decides that, not the browser", async () => {
    const out = admin.storage.from("outputs");
    await out.upload("u2/r.docx", new Uint8Array([1]), { contentType: DOCX });
    const browser = createClient(local.url, PUBLISHABLE).storage.from("outputs");
    const send = async (upsert: boolean, bytes: number[]) => {
      const { data } = await out.createSignedUploadUrl("u2/r.docx", { upsert });
      return browser.uploadToSignedUrl("u2/r.docx", data!.token, new File([new Uint8Array(bytes)], "r.docx", { type: DOCX }), { upsert: true });
    };
    expect((await send(false, [2])).error).not.toBeNull();
    expect((await send(true, [3])).error).toBeNull();
    expect([...new Uint8Array(await (await out.download("u2/r.docx")).data!.arrayBuffer())]).toEqual([3]);
    await out.remove(["u2/r.docx"]);
  });

  test("the bucket's size limit holds", async () => {
    const big = await inputs().upload("u1/big.txt", new Uint8Array(10_485_761), { contentType: "text/plain" });
    expect(big.error).not.toBeNull();
    expect((await inputs().upload("u1/t.txt", new Uint8Array([97]), { contentType: "text/plain" })).error).toBeNull();
  });

  test("list, signed download with a file name, remove", async () => {
    expect((await inputs().list("")).data).toEqual([expect.objectContaining({ name: "u1", id: null })]);
    const files = (await inputs().list("u1", { limit: 100, sortBy: { column: "created_at", order: "desc" } })).data!;
    expect(files.map((f) => f.name).sort()).toEqual(["a b.docx", "t.txt"]);
    expect(Date.parse(files[0].created_at!)).toBeGreaterThan(Date.now() - 60_000);
    const out = admin.storage.from("outputs");
    await out.upload("u1/o.docx", new Uint8Array([1]), { contentType: DOCX });
    await out.upload("u1/o.docx", new Uint8Array([1, 2]), { contentType: DOCX, upsert: true });
    const { data } = await out.createSignedUrl("u1/o.docx", 60);
    const res = await fetch(downloadUrl(data!.signedUrl, downloadName("Q3 & প্রতিবেদন.docx")));
    const name = res.headers.get("content-disposition")!.split("UTF-8''")[1];
    expect(decodeURIComponent(name)).toBe("Q3 & প্রতিবেদন (humanized).docx");
    expect((await res.arrayBuffer()).byteLength).toBe(2);
    expect((await fetch(data!.signedUrl.replace("o.docx", "p.docx"))).status).toBe(400);
    expect((await inputs().remove(["u1/a b.docx", "u1/t.txt"])).error).toBeNull();
    expect((await inputs().list("u1")).data).toEqual([]);
  });
});
