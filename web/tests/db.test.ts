import { readdirSync, readFileSync } from "node:fs";
import { PGlite } from "@electric-sql/pglite";
import { beforeAll, describe, expect, test } from "vitest";
import { CUSTOMER_COLUMNS } from "@/lib/orders";
import { A, B, OWNER, addOrder, asService, asUser, freshDb, orderRow } from "./helpers/db";

let db: PGlite;
beforeAll(async () => {
  db = await freshDb();
});

const call = (who: typeof A | null, fn: string, ...args: unknown[]) =>
  asUser(db, who, `select public.${fn}(${args.map((_, i) => `$${i + 1}`).join(", ")})`, args);

describe("orders are private", () => {
  test("a customer sees only their own orders", async () => {
    const a = await addOrder(db, A);
    const b = await addOrder(db, B);
    const seen = await asUser<{ id: string; user_id: string }>(db, A, "select id, user_id from public.orders");
    expect(seen.map((r) => r.id)).toContain(a);
    expect(seen.map((r) => r.id)).not.toContain(b);
    expect(seen.every((r) => r.user_id === A.sub)).toBe(true);
  });

  test("an admin sees every order", async () => {
    const a = await addOrder(db, A);
    const b = await addOrder(db, B);
    const seen = (await asUser<{ id: string }>(db, OWNER, "select id from public.orders")).map((r) => r.id);
    expect(seen).toEqual(expect.arrayContaining([a, b]));
  });

  test("signed-out visitors see no orders", async () => {
    await addOrder(db, A);
    await expect(asUser(db, null, "select id from public.orders")).rejects.toThrow(/permission denied/);
  });

  test("nobody writes orders directly, not even their own or as admin", async () => {
    const a = await addOrder(db, A);
    await expect(
      asUser(db, A, "insert into public.orders (user_id, email, kind, filename, words, price_bdt, input_path) values ($1, 'a@example.com', 'docx', 'x.docx', 9000, 1, 'p')", [A.sub]),
    ).rejects.toThrow(/permission denied/);
    await expect(asUser(db, A, "update public.orders set price_bdt = 1 where id = $1", [a])).rejects.toThrow(/permission denied/);
    await expect(asUser(db, A, "delete from public.orders where id = $1", [a])).rejects.toThrow(/permission denied/);
    await expect(asUser(db, OWNER, "update public.orders set status = 'delivered' where id = $1", [a])).rejects.toThrow(/permission denied/);
    await expect(asUser(db, A, "truncate public.orders")).rejects.toThrow(/permission denied/);
  });
});

describe("customer enters a TrxID", () => {
  test("the owner records it while the order awaits payment, in capitals", async () => {
    const a = await addOrder(db, A, { trx_rejected_at: new Date().toISOString() });
    await call(A, "submit_trx", a, " 8n7a6d5e4c ");
    expect(await orderRow(db, a)).toMatchObject({ trx_id: "8N7A6D5E4C", trx_rejected_at: null, status: "awaiting_payment" });
  });

  test("another customer cannot", async () => {
    const a = await addOrder(db, A);
    await expect(call(B, "submit_trx", a, "1B2C3D4E5F")).rejects.toThrow("not_allowed");
  });

  test("not once the order is paid", async () => {
    const a = await addOrder(db, A, { status: "paid", trx_id: "2B2C3D4E5F" });
    await expect(call(A, "submit_trx", a, "3B2C3D4E5F")).rejects.toThrow("not_allowed");
  });

  test("it must look like a TrxID", async () => {
    const a = await addOrder(db, A);
    await expect(call(A, "submit_trx", a, "12-34")).rejects.toThrow("invalid_trx");
    await expect(call(A, "submit_trx", a, "ABC")).rejects.toThrow("invalid_trx");
    await expect(call(A, "submit_trx", a, null)).rejects.toThrow("invalid_trx");
  });

  test("one TrxID pays for one order", async () => {
    const first = await addOrder(db, A);
    const second = await addOrder(db, B);
    await call(A, "submit_trx", first, "4B2C3D4E5F");
    await expect(call(B, "submit_trx", second, "4B2C3D4E5F")).rejects.toThrow(/duplicate key/);
  });

  test("signed-out visitors cannot call order functions", async () => {
    const a = await addOrder(db, A);
    await expect(call(null, "submit_trx", a, "5B2C3D4E5F")).rejects.toThrow(/permission denied/);
    await expect(call(null, "mark_paid", a, "5B2C3D4E5F")).rejects.toThrow(/permission denied/);
  });
});

describe("admin checks the payment", () => {
  test("marks it paid", async () => {
    const a = await addOrder(db, A, { trx_id: "6B2C3D4E5F" });
    await call(OWNER, "mark_paid", a, "6B2C3D4E5F");
    const row = await orderRow(db, a);
    expect(row.status).toBe("paid");
    expect(row.paid_at).not.toBeNull();
  });

  test("customers cannot mark their own order paid", async () => {
    const a = await addOrder(db, A, { trx_id: "7B2C3D4E5F" });
    await expect(call(A, "mark_paid", a, "7B2C3D4E5F")).rejects.toThrow("not_allowed");
  });

  test("an order without a TrxID cannot be marked paid", async () => {
    const a = await addOrder(db, A);
    await expect(call(OWNER, "mark_paid", a, "9B2C3D4E5F")).rejects.toThrow("not_allowed");
  });

  test("rejecting clears the TrxID so the customer can enter it again", async () => {
    const a = await addOrder(db, A, { trx_id: "8B2C3D4E5F" });
    await call(OWNER, "reject_payment", a, "8B2C3D4E5F");
    expect(await orderRow(db, a)).toMatchObject({ trx_id: null, status: "awaiting_payment" });
    expect((await orderRow(db, a)).trx_rejected_at).not.toBeNull();
    await call(A, "submit_trx", a, "8B2C3D4E5F");
    expect((await orderRow(db, a)).trx_id).toBe("8B2C3D4E5F");
  });

  test("mark paid refuses when the TrxID changed after the admin looked", async () => {
    const a = await addOrder(db, A, { trx_id: "AB2C3D4E5F" });
    await call(A, "submit_trx", a, "CD2C3D4E5F");
    await expect(call(OWNER, "mark_paid", a, "AB2C3D4E5F")).rejects.toThrow("not_allowed");
    await expect(call(OWNER, "reject_payment", a, "AB2C3D4E5F")).rejects.toThrow("not_allowed");
  });

  test("an order whose files were deleted can't be paid any more", async () => {
    const a = await addOrder(db, A, { files_deleted_at: new Date().toISOString() });
    await expect(call(A, "submit_trx", a, "EF2C3D4E5F")).rejects.toThrow("not_allowed");
    const b = await addOrder(db, A, { trx_id: "FA2C3D4E5F", files_deleted_at: new Date().toISOString() });
    await expect(call(OWNER, "mark_paid", b, "FA2C3D4E5F")).rejects.toThrow("not_allowed");
  });
});

describe("admin delivers or refunds", () => {
  test("delivers a reviewed order that has a result", async () => {
    const a = await addOrder(db, A, { status: "review", output_path: `${A.sub}/r.docx` });
    await call(OWNER, "deliver", a);
    const row = await orderRow(db, a);
    expect(row.status).toBe("delivered");
    expect(row.delivered_at).not.toBeNull();
  });

  test("cannot deliver without a result or before review", async () => {
    const noFile = await addOrder(db, A, { status: "review" });
    const paid = await addOrder(db, A, { status: "paid", output_path: "x" });
    await expect(call(OWNER, "deliver", noFile)).rejects.toThrow("not_allowed");
    await expect(call(OWNER, "deliver", paid)).rejects.toThrow("not_allowed");
  });

  test("the full price is a refund, less is a partial refund", async () => {
    const full = await addOrder(db, A, { status: "review" });
    const part = await addOrder(db, A, { status: "failed" });
    await call(OWNER, "refund", full, 1000);
    await call(OWNER, "refund", part, 400);
    expect(await orderRow(db, full)).toMatchObject({ status: "refunded", refund_bdt: 1000 });
    expect(await orderRow(db, part)).toMatchObject({ status: "partially_refunded", refund_bdt: 400 });
  });

  test("a refund is between 1 and the price", async () => {
    const a = await addOrder(db, A, { status: "review" });
    await expect(call(OWNER, "refund", a, 0)).rejects.toThrow("bad_amount");
    await expect(call(OWNER, "refund", a, 1001)).rejects.toThrow("bad_amount");
  });

  test("unpaid, running and refunded orders cannot be refunded", async () => {
    for (const status of ["awaiting_payment", "processing", "refunded", "partially_refunded"]) {
      const a = await addOrder(db, A, { status, output_path: "x" });
      await expect(call(OWNER, "refund", a, 1000)).rejects.toThrow("not_allowed");
    }
  });

  test("a delivered order can be refunded too: the refund page asks customers to report wrong sentences", async () => {
    const delivered_at = new Date().toISOString();
    const part = await addOrder(db, A, { status: "delivered", output_path: "x", delivered_at });
    const full = await addOrder(db, A, { status: "delivered", output_path: "x", delivered_at });
    await call(OWNER, "refund", part, 300);
    await call(OWNER, "refund", full, 1000);
    // delivered_at stays: it says that the customer has had the file.
    expect(await orderRow(db, part)).toMatchObject({ status: "partially_refunded", refund_bdt: 300, delivered_at: expect.any(Date) });
    expect(await orderRow(db, full)).toMatchObject({ status: "refunded", refund_bdt: 1000 });
  });

  test("retry sends a failed order back to the queue", async () => {
    const a = await addOrder(db, A, { status: "failed", fail_reason: "StealthWriter limit" });
    await call(OWNER, "retry", a);
    expect(await orderRow(db, a)).toMatchObject({ status: "paid", fail_reason: null });
  });

  test("an order whose files are gone can't be delivered or worked on again, only refunded", async () => {
    const files_deleted_at = new Date().toISOString();
    const review = await addOrder(db, A, { status: "review", output_path: "x", files_deleted_at });
    const failed = await addOrder(db, A, { status: "failed", files_deleted_at });
    await expect(call(OWNER, "deliver", review)).rejects.toThrow("not_allowed");
    await expect(call(OWNER, "retry", failed)).rejects.toThrow("not_allowed");
    await call(OWNER, "refund", review, 1000);
    await call(OWNER, "refund", failed, 1000);
    expect(await orderRow(db, review)).toMatchObject({ status: "refunded", delivered_at: null });
    expect((await orderRow(db, failed)).status).toBe("refunded");
  });

  test("a payment that was checked after the files were gone can be refunded", async () => {
    const files_deleted_at = new Date().toISOString();
    const late = await addOrder(db, A, { trx_id: "GN2C3D4E5F", files_deleted_at });
    await expect(call(A, "refund", late, 1000)).rejects.toThrow("not_allowed");
    await call(OWNER, "refund", late, 1000);
    expect(await orderRow(db, late)).toMatchObject({ status: "refunded", refund_bdt: 1000, trx_id: "GN2C3D4E5F" });
    // With the files still there the payment is checked first, and without a TrxID nobody said they paid.
    const open = await addOrder(db, A, { trx_id: "GP2C3D4E5F" });
    const unpaid = await addOrder(db, A, { files_deleted_at });
    await expect(call(OWNER, "refund", open, 1000)).rejects.toThrow("not_allowed");
    await expect(call(OWNER, "refund", unpaid, 1000)).rejects.toThrow("not_allowed");
  });

  test("customers cannot deliver, refund or retry", async () => {
    const a = await addOrder(db, A, { status: "review", output_path: "x" });
    const f = await addOrder(db, A, { status: "failed" });
    await expect(call(A, "deliver", a)).rejects.toThrow("not_allowed");
    await expect(call(A, "refund", a, 1000)).rejects.toThrow("not_allowed");
    await expect(call(A, "retry", f)).rejects.toThrow("not_allowed");
  });
});

describe("a made-up or late payment", () => {
  const queued = async () => Number((await asService<{ n: number }>(db, "select public.queue_words() as n"))[0].n);
  const user = (n: number): typeof A => ({ sub: `d0000000-0000-4000-8000-00000000000${n}`, email: `d${n}@example.com` });
  beforeAll(async () => {
    for (const n of [1, 2, 3]) await db.query("insert into auth.users (id, email) values ($1, $2)", [user(n).sub, user(n).email]);
  });
  const daysAgo = (n: number) => new Date(Date.now() - n * 86_400_000).toISOString();

  test("after one rejection a customer's unpaid orders hold no place in the queue", async () => {
    const before = await queued();
    const a = await addOrder(db, user(1), { words: 5000 });
    await call(user(1), "submit_trx", a, "PA2C3D4E51");
    expect(await queued()).toBe(before + 5000);
    await call(OWNER, "reject_payment", a, "PA2C3D4E51");
    await call(user(1), "submit_trx", a, "PA2C3D4E52");
    const next = await addOrder(db, user(1), { words: 5000 });
    await call(user(1), "submit_trx", next, "PA2C3D4E53");
    expect(await queued()).toBe(before);
    await call(OWNER, "mark_paid", a, "PA2C3D4E52"); // a typo costs nothing
    expect(await queued()).toBe(before + 5000);
    await db.query("update public.orders set status = 'delivered' where id = $1", [a]);
  });

  test("after five rejections the customer has to write to us, on any order", async () => {
    const a = await addOrder(db, user(2));
    for (let n = 1; n <= 5; n++) {
      await call(user(2), "submit_trx", a, `PB2C3D4E5${n}`);
      await call(OWNER, "reject_payment", a, `PB2C3D4E5${n}`);
    }
    await expect(call(user(2), "submit_trx", a, "PB2C3D4E56")).rejects.toThrow("too_many_trx");
    await expect(call(user(2), "submit_trx", await addOrder(db, user(2)), "PB2C3D4E57")).rejects.toThrow("too_many_trx");
    await expect(call(A, "submit_trx", await addOrder(db, A), "PB2C3D4E58")).resolves.toBeDefined();
  });

  test("the operator can enter a payment that a customer sent in a message", async () => {
    const a = await addOrder(db, user(2));
    await expect(call(user(2), "enter_payment", a, "PC2C3D4E51")).rejects.toThrow("not_allowed");
    await expect(call(OWNER, "enter_payment", a, "nope")).rejects.toThrow("invalid_trx");
    await call(OWNER, "enter_payment", a, " pc2c3d4e51 ");
    expect(await orderRow(db, a)).toMatchObject({ status: "paid", trx_id: "PC2C3D4E51", paid_at: expect.any(Date) });
    const notices = await asService<{ kind: string }>(db, "select kind from public.notices where order_id = $1", [a]);
    expect(notices).toEqual([{ kind: "payment_confirmed" }]);
    await expect(call(OWNER, "enter_payment", a, "PC2C3D4E52")).rejects.toThrow("not_allowed"); // paid already
    const gone = await addOrder(db, user(2), { files_deleted_at: new Date().toISOString() });
    await expect(call(OWNER, "enter_payment", gone, "PC2C3D4E53")).rejects.toThrow("not_allowed");
  });

  test("a first payment comes within 10 days, so the work and the download fit in the 14", async () => {
    const early = await addOrder(db, user(3), { created_at: daysAgo(9.9) });
    await call(user(3), "submit_trx", early, "PD2C3D4E51");
    const late = await addOrder(db, user(3), { created_at: daysAgo(10.1) });
    await expect(call(user(3), "submit_trx", late, "PD2C3D4E52")).rejects.toThrow("too_late");
  });

  test("who paid in time can still correct the TrxID, and the operator can still confirm it", async () => {
    const typo = await addOrder(db, user(3), { created_at: daysAgo(11), trx_id: "PE2C3D4E51" });
    await call(user(3), "submit_trx", typo, "PE2C3D4E52");
    await call(OWNER, "mark_paid", typo, "PE2C3D4E52");
    const rejected = await addOrder(db, user(3), { created_at: daysAgo(11), trx_rejected_at: daysAgo(1) });
    await call(user(3), "submit_trx", rejected, "PE2C3D4E53");
    expect(await orderRow(db, rejected)).toMatchObject({ trx_id: "PE2C3D4E53" });
  });
});

describe("a corrected result", () => {
  const kinds = async (id: string) =>
    (await asService<{ kind: string }>(db, "select kind from public.notices where order_id = $1 order by id", [id])).map((r) => r.kind);

  test("before delivery only the operator knows; after it the customer hears about it once", async () => {
    const a = await addOrder(db, A, { status: "review", output_path: "x" });
    await call(OWNER, "mark_corrected", a);
    expect((await orderRow(db, a)).corrected_at).not.toBeNull();
    expect(await kinds(a)).toEqual([]);
    await call(OWNER, "deliver", a);
    await call(OWNER, "mark_corrected", a);
    await call(OWNER, "mark_corrected", a); // uploaded twice in a row: one email
    expect(await kinds(a)).toEqual(["delivered", "corrected"]);
    await asService(db, "update public.notices set closed_at = now() where order_id = $1", [a]);
    await call(OWNER, "refund", a, 100); // after a part refund the customer keeps the file
    await call(OWNER, "mark_corrected", a);
    expect(await kinds(a)).toEqual(["delivered", "corrected", "refunded", "corrected"]);
    const [seen] = await asUser<{ at: unknown }>(db, A, "select corrected_at as at from public.orders where id = $1", [a]);
    expect(seen.at).not.toBeNull();
  });

  test("not on other orders, and not by customers", async () => {
    const refused = [
      { status: "processing", output_path: "x" }, { status: "review" }, { status: "refunded", output_path: "x" },
      { status: "partially_refunded", output_path: "x" }, // refunded before it was delivered
      { status: "delivered", output_path: "x", delivered_at: new Date().toISOString(), files_deleted_at: new Date().toISOString() },
      { status: "delivered", output_path: "x", delivered_at: new Date().toISOString(), delete_requested_at: new Date().toISOString() },
    ];
    for (const extra of refused) {
      await expect(call(OWNER, "mark_corrected", await addOrder(db, A, extra))).rejects.toThrow("not_allowed");
    }
    const mine = await addOrder(db, A, { status: "review", output_path: "x" });
    await expect(call(A, "mark_corrected", mine)).rejects.toThrow("not_allowed");
  });
});

describe("finding an order", () => {
  const find = async (who: typeof A, q: string | null) =>
    (await asUser<{ id: string }>(db, who, "select id from public.find_orders($1)", [q])).map((r) => r.id);

  test("by its code, the email or the TrxID, closed orders too", async () => {
    const a = await addOrder(db, B, { status: "delivered", trx_id: "FN2C3D4E51" });
    const code = a.slice(0, 8).toUpperCase();
    expect(await find(OWNER, ` ${code} `)).toEqual([a]);
    expect(await find(OWNER, "fn2c3d4e51")).toEqual([a]);
    expect(await find(OWNER, "B@example")).toContain(a);
    expect(await find(OWNER, "nobody@example.com")).toEqual([]);
    expect(await find(OWNER, "%")).toEqual([]); // not a pattern
    expect((await find(OWNER, ""))[0]).toBe(a); // no words: the newest orders
    expect(await find(OWNER, null)).toContain(a);
  });

  test("at most 50, and only for admins", async () => {
    await db.query(`insert into public.orders (user_id, email, kind, filename, words, price_bdt, input_path)
      select $1, 'many@example.com', 'docx', 'm.docx', 1, 1, 'many/' || n from generate_series(1, 60) n`, [B.sub]);
    expect(await find(OWNER, "many@example.com")).toHaveLength(50);
    expect(await find(B, "many@example.com")).toEqual([]);
    await expect(asUser(db, null, "select id from public.find_orders('x')")).rejects.toThrow(/permission denied/);
    await db.query("delete from public.orders where email = 'many@example.com'");
  });
});

describe("after the files are deleted", () => {
  const report = { words: 900, score: 91, chunks: [{ chunk: "chunk_01", checks: "- Compare: the Northwind merger" }] };

  test("nothing that names or quotes the document stays", async () => {
    const a = await addOrder(db, A, { status: "failed", filename: "Northwind merger.docx", report, score: 91, fail_reason: "S3: Northwind" });
    await asService(db, "update public.orders set files_deleted_at = now() where id = $1", [a]);
    expect(await orderRow(db, a)).toMatchObject({ filename: "Deleted document", report: null, fail_reason: null, score: "91", words: 1200 });
    // A pass that was still writing brings nothing back, but may say why the order failed.
    await asService(db, "update public.orders set report = $2, filename = 'x', fail_reason = 'the files were deleted' where id = $1", [a, report]);
    expect(await orderRow(db, a)).toMatchObject({ filename: "Deleted document", report: null, fail_reason: "the files were deleted" });
  });
});

describe("the later migrations on a database with old orders", () => {
  test("keep them, clean the ones whose files are gone, and send no email", async () => {
    const folder = new URL("../supabase/migrations/", import.meta.url);
    const files = readdirSync(folder).filter((f) => f.endsWith(".sql")).sort();
    const later = files.splice(files.indexOf("20261227010000_review_fixes.sql"));
    expect(files).toHaveLength(4);
    expect(later.length).toBeGreaterThan(1);
    const old = new PGlite();
    await old.exec(readFileSync(new URL("../local/supabase-stub.sql", import.meta.url), "utf8"));
    for (const f of files) await old.exec(readFileSync(new URL(f, folder), "utf8"));
    await old.query("insert into auth.users (id, email) values ($1, $2)", [A.sub, A.email]);
    const open = await addOrder(old, A, { status: "review", filename: "Open.docx", report: { chunks: [] } });
    const gone = await addOrder(old, A, { status: "delivered", filename: "Gone.docx", report: { chunks: [] }, files_deleted_at: new Date().toISOString() });
    const rejected = await addOrder(old, A, { trx_rejected_at: new Date().toISOString() });
    for (const f of later) await old.exec(readFileSync(new URL(f, folder), "utf8"));
    expect(await orderRow(old, open)).toMatchObject({ filename: "Open.docx", report: { chunks: [] }, trx_rejections: 0 });
    expect(await orderRow(old, gone)).toMatchObject({ filename: "Deleted document", report: null, status: "delivered" });
    expect(await orderRow(old, rejected)).toMatchObject({ trx_rejections: 1 });
    expect((await old.query("select kind from public.notices")).rows).toEqual([]); // no emails about old orders
    await old.close();
  });
});

describe("a document that the operator humanized by hand", () => {
  const kinds = async (id: string) =>
    (await asService<{ kind: string }>(db, "select kind from public.notices where order_id = $1 order by id", [id])).map((r) => r.kind);
  const file = (id: string) => `${A.sub}/${id}.docx`;

  test("goes from paid to review, and the customer hears about it only after the approval", async () => {
    const a = await addOrder(db, A, { status: "paid", trx_id: "BH2C3D4E51" });
    await call(OWNER, "hand_in", a, 93.5);
    expect(await orderRow(db, a)).toMatchObject({ status: "review", output_path: file(a), score: "93.5", report: null, delivered_at: null });
    expect(await kinds(a)).toEqual([]); // the operator uploaded it, so no "ready for review"
    await call(OWNER, "deliver", a);
    expect(await kinds(a)).toEqual(["delivered"]);
  });

  test("needs no score, but a score is between 0 and 100", async () => {
    const a = await addOrder(db, A, { status: "paid" });
    for (const wrong of [-1, 100.1, "NaN"]) await expect(call(OWNER, "hand_in", a, wrong)).rejects.toThrow("bad_score");
    expect((await orderRow(db, a)).status).toBe("paid");
    await call(OWNER, "hand_in", a, null);
    expect(await orderRow(db, a)).toMatchObject({ status: "review", score: null });
  });

  test("also helps when the automatic work failed or waits, and leaves nothing of that try", async () => {
    const report = { words: 900, score: 71, chunks: [] };
    const failed = await addOrder(db, A, { status: "failed", fail_reason: "bad file", score: 71, report });
    const paused = await addOrder(db, A, { status: "processing", pause_reason: "StealthWriter needs a login" });
    for (const id of [failed, paused]) {
      await call(OWNER, "hand_in", id, null);
      expect(await orderRow(db, id)).toMatchObject({ status: "review", output_path: file(id), fail_reason: null, pause_reason: null, score: null, report: null });
      expect(await kinds(id)).toEqual([]);
    }
  });

  test("not on other orders, and not by customers", async () => {
    const now = new Date().toISOString();
    const refused = [
      {}, { status: "processing" }, { status: "review", output_path: "x" }, { status: "delivered", output_path: "x", delivered_at: now },
      { status: "refunded" }, { status: "partially_refunded" }, { status: "paid", files_deleted_at: now }, { status: "failed", delete_requested_at: now },
    ];
    for (const extra of refused) await expect(call(OWNER, "hand_in", await addOrder(db, A, extra), 90)).rejects.toThrow("not_allowed");
    const mine = await addOrder(db, A, { status: "paid" });
    await expect(call(A, "hand_in", mine, 90)).rejects.toThrow("not_allowed");
    await expect(call(null, "hand_in", mine, 90)).rejects.toThrow(/permission denied/);
  });
});

describe("settings and admins", () => {
  test("anyone reads settings; ordering starts closed", async () => {
    const rows = await asUser<{ key: string; value: unknown }>(db, null, "select key, value from public.settings order by key");
    expect(rows).toEqual([
      { key: "automatic", value: false }, // version 1: the operator does the work by hand
      { key: "bkash_number", value: "" },
      { key: "max_queue_words", value: 5000 },
      { key: "max_words", value: 5000 },
      { key: "orders_paused", value: false },
      { key: "price_per_1000_bdt", value: 0 },
    ]);
  });

  test("only admins change settings", async () => {
    await asUser(db, A, "update public.settings set value = '1' where key = 'max_words'");
    expect((await db.query("select value from public.settings where key = 'max_words'")).rows).toEqual([{ value: 5000 }]);
    await asUser(db, OWNER, "update public.settings set value = '4000' where key = 'max_words'");
    expect((await db.query("select value from public.settings where key = 'max_words'")).rows).toEqual([{ value: 4000 }]);
    await db.query("update public.settings set value = '5000' where key = 'max_words'");
  });

  test("the admin list is hidden; is_admin answers for the caller", async () => {
    await expect(asUser(db, A, "select * from public.admins")).rejects.toThrow(/permission denied/);
    expect(await asUser(db, A, "select public.is_admin() as ok")).toEqual([{ ok: false }]);
    expect(await asUser(db, OWNER, "select public.is_admin() as ok")).toEqual([{ ok: true }]);
  });

  test("only an account made with Google is an admin", async () => {
    // With another provider switched on, somebody else could make an account with the owner's address.
    for (const provider of ["email", "phone", null]) {
      expect(await asUser(db, { ...OWNER, provider }, "select public.is_admin() as ok")).toEqual([{ ok: false }]);
      expect(await asUser(db, { ...OWNER, provider }, "select id from public.admin_orders()")).toEqual([]);
    }
  });

  test("the worker's key can claim a paid order", async () => {
    const id = await addOrder(db, A, { status: "paid", trx_id: "WK2C3D4E5F" });
    const rows = await asService(db, "update public.orders set status = 'processing' where id = $1 and status = 'paid' returning id", [id]);
    expect(rows).toHaveLength(1);
  });

  test("private buckets exist", async () => {
    const rows = await db.query<{ id: string; public: boolean }>("select id, public from storage.buckets order by id");
    expect(rows.rows).toEqual([
      { id: "inputs", public: false },
      { id: "outputs", public: false },
    ]);
  });
});

describe("operator-only columns", () => {
  // The fusion engine writes "Things to check" from untrusted text, and the worker copies it
  // into report. Text injected into one document must never reach a customer's own row.
  const report = { words: 900, score: 91, chunks: [{ chunk: "chunk_01", checks: "operator notes" }] };

  test("a customer cannot read the report or the fail reason of their own order", async () => {
    const a = await addOrder(db, A, { status: "review", report, fail_reason: "earlier failure" });
    for (const col of ["report", "fail_reason", "trx_rejections", "*"]) {
      await expect(asUser(db, A, `select ${col} from public.orders where id = $1`, [a])).rejects.toThrow(/permission denied/);
    }
  });

  test("a customer reads every column the order pages use", async () => {
    const a = await addOrder(db, A, { status: "review", score: 91, report });
    const rows = await asUser<Record<string, unknown>>(db, A, `select ${CUSTOMER_COLUMNS} from public.orders where id = $1`, [a]);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ id: a, status: "review" });
    expect(rows[0]).not.toHaveProperty("report");
  });

  test("an admin reads every column through admin_orders", async () => {
    const a = await addOrder(db, A, { status: "failed", report, fail_reason: "bad file" });
    const rows = await asUser<{ report: unknown; fail_reason: string }>(
      db, OWNER, "select report, fail_reason from public.admin_orders() where id = $1", [a]);
    expect(rows).toEqual([{ report, fail_reason: "bad file" }]);
  });

  test("admin_orders gives customers nothing and signed-out visitors an error", async () => {
    const a = await addOrder(db, A, { report });
    expect(await asUser(db, A, "select id from public.admin_orders() where id = $1", [a])).toEqual([]);
    await expect(asUser(db, null, "select id from public.admin_orders()")).rejects.toThrow(/permission denied/);
  });
});

describe("one input file, one order", () => {
  test("a second order for the same upload is refused", async () => {
    const path = `${A.sub}/same.docx`;
    await addOrder(db, A, { input_path: path });
    await expect(addOrder(db, A, { input_path: path })).rejects.toThrow(/duplicate key/);
  });
});

describe("function grants", () => {
  test("signed-out visitors cannot call is_admin", async () => {
    await expect(asUser(db, null, "select public.is_admin()")).rejects.toThrow(/permission denied/);
  });

  test("customers cannot call require_admin directly", async () => {
    await expect(asUser(db, A, "select public.require_admin()")).rejects.toThrow(/permission denied/);
  });

  test("admins still see every order through is_admin", async () => {
    const a = await addOrder(db, A);
    const seen = (await asUser<{ id: string }>(db, OWNER, "select id from public.orders")).map((r) => r.id);
    expect(seen).toContain(a);
  });
});

describe("the work limit", () => {
  const queued = async () => Number((await asService<{ n: number }>(db, "select public.queue_words() as n"))[0].n);

  test("counts paid and running orders, and unpaid ones that gave a TrxID", async () => {
    const before = await queued();
    await addOrder(db, A, { words: 100, status: "paid" });
    await addOrder(db, A, { words: 20, status: "processing" });
    await addOrder(db, B, { words: 3, trx_id: "QW2C3D4E5F" }); // B never had a TrxID rejected
    expect(await queued()).toBe(before + 123);
  });

  test("leaves out orders nobody works on", async () => {
    const before = await queued();
    await addOrder(db, A); // only looked at the price
    for (const status of ["review", "failed", "delivered", "refunded", "partially_refunded"]) await addOrder(db, A, { status });
    await addOrder(db, A, { trx_id: "QX2C3D4E5F", files_deleted_at: new Date().toISOString() });
    expect(await queued()).toBe(before);
  });

  test("only the server reads it", async () => {
    await expect(asUser(db, A, "select public.queue_words()")).rejects.toThrow(/permission denied/);
    await expect(asUser(db, null, "select public.queue_words()")).rejects.toThrow(/permission denied/);
  });
});

describe("the daily upload cap", () => {
  const claim = async (who: typeof A, cap: number) =>
    (await asService<{ ok: boolean }>(db, "select public.claim_upload($1, $2) as ok", [who.sub, cap]))[0].ok;

  test("gives out links up to the cap, for each customer", async () => {
    expect([await claim(A, 2), await claim(A, 2), await claim(A, 2)]).toEqual([true, true, false]);
    expect(await claim(B, 2)).toBe(true);
  });

  test("a link counts for one day", async () => {
    await db.query("update public.upload_claims set at = now() - interval '25 hours' where user_id = $1", [A.sub]);
    expect(await claim(A, 2)).toBe(true);
  });

  test("customers can't claim, read or clear links", async () => {
    await expect(asUser(db, A, "select public.claim_upload($1, 99)", [A.sub])).rejects.toThrow(/permission denied/);
    await expect(asUser(db, A, "select * from public.upload_claims")).rejects.toThrow(/permission denied/);
    await expect(asUser(db, A, "delete from public.upload_claims")).rejects.toThrow(/permission denied/);
  });
});

describe("notices", () => {
  const kinds = async (id: string) =>
    (await asService<{ kind: string }>(db, "select kind from public.notices where order_id = $1 order by id", [id])).map((r) => r.kind);
  const work = (id: string, set: string) => asService(db, `update public.orders set ${set} where id = $1`, [id]);

  test("follow an order from payment to delivery", async () => {
    const a = await addOrder(db, A);
    expect(await kinds(a)).toEqual([]);
    await call(A, "submit_trx", a, "NT2C3D4E5F");
    await call(OWNER, "reject_payment", a, "NT2C3D4E5F");
    await call(A, "submit_trx", a, "NU2C3D4E5F");
    await call(OWNER, "mark_paid", a, "NU2C3D4E5F");
    await work(a, "status = 'processing'");
    await work(a, "status = 'review', output_path = 'x'");
    await call(OWNER, "deliver", a);
    expect(await kinds(a)).toEqual([
      "payment_to_check", "payment_rejected", "payment_to_check", "payment_confirmed", "ready_for_review", "delivered",
    ]);
  });

  test("a failure and a refund are told; a retry is not a new payment", async () => {
    const a = await addOrder(db, A, { status: "processing" });
    await work(a, "status = 'failed', fail_reason = 'bad file'");
    await call(OWNER, "retry", a);
    await work(a, "status = 'processing'");
    await work(a, "status = 'failed'");
    await call(OWNER, "refund", a, 400);
    expect(await kinds(a)).toEqual(["order_failed", "order_failed", "refunded"]);
  });

  test("the same TrxID sent twice is one notice", async () => {
    const a = await addOrder(db, A);
    await call(A, "submit_trx", a, "NV2C3D4E5F");
    await call(A, "submit_trx", a, "NV2C3D4E5F");
    expect(await kinds(a)).toEqual(["payment_to_check"]);
  });

  test("changing the TrxID again and again tells the operator once an hour", async () => {
    const a = await addOrder(db, A);
    for (const trx of ["NW2C3D4E51", "NW2C3D4E52", "NW2C3D4E53"]) await call(A, "submit_trx", a, trx);
    expect(await kinds(a)).toEqual(["payment_to_check"]);
    await db.query("update public.notices set created_at = now() - interval '61 minutes' where order_id = $1", [a]);
    await call(A, "submit_trx", a, "NW2C3D4E54");
    expect(await kinds(a)).toEqual(["payment_to_check", "payment_to_check"]);
  });

  test("the worker adds its own; nobody else reads or writes them", async () => {
    await asService(db, "insert into public.notices (kind, detail) values ('stealthwriter_stopped', 'needs a login')");
    await asService(db, "update public.notices set closed_at = now(), result = 'sent', tries = 1");
    await expect(asUser(db, OWNER, "select * from public.notices")).rejects.toThrow(/permission denied/);
    await expect(asUser(db, A, "insert into public.notices (kind) values ('delivered')")).rejects.toThrow(/permission denied/);
  });
});

describe("a paused order", () => {
  test("shows its reason to the operator only", async () => {
    const a = await addOrder(db, A, { status: "processing", pause_reason: "StealthWriter needs a login" });
    await expect(asUser(db, A, "select pause_reason from public.orders where id = $1", [a])).rejects.toThrow(/permission denied/);
    expect(await asUser(db, OWNER, "select pause_reason from public.admin_orders() where id = $1", [a])).toEqual([
      { pause_reason: "StealthWriter needs a login" },
    ]);
  });

  test("can be sent back to the queue or refunded; a running one can't", async () => {
    const back = await addOrder(db, A, { status: "processing", pause_reason: "budget" });
    await call(OWNER, "retry", back);
    expect(await orderRow(db, back)).toMatchObject({ status: "paid", pause_reason: null });
    const money = await addOrder(db, A, { status: "processing", pause_reason: "budget" });
    await call(OWNER, "refund", money, 1000);
    expect(await orderRow(db, money)).toMatchObject({ status: "refunded", pause_reason: null });
    const running = await addOrder(db, A, { status: "processing" });
    await expect(call(OWNER, "retry", running)).rejects.toThrow("not_allowed");
    await expect(call(OWNER, "refund", running, 1000)).rejects.toThrow("not_allowed");
  });
});

describe("deleting files early", () => {
  test("the operator can ask for it on unpaid and closed orders", async () => {
    for (const status of ["awaiting_payment", "delivered", "refunded", "partially_refunded"]) {
      const a = await addOrder(db, A, { status });
      await call(OWNER, "request_deletion", a);
      expect((await orderRow(db, a)).delete_requested_at).not.toBeNull();
    }
  });

  test("not while the order is paid for and open", async () => {
    for (const status of ["paid", "processing", "review", "failed"]) {
      const a = await addOrder(db, A, { status });
      await expect(call(OWNER, "request_deletion", a)).rejects.toThrow("not_allowed");
    }
    const waiting = await addOrder(db, A, { trx_id: "DL2C3D4E5F" }); // may be paid already: check it first
    await expect(call(OWNER, "request_deletion", waiting)).rejects.toThrow("not_allowed");
  });

  test("customers can't, but they see that it was asked", async () => {
    const a = await addOrder(db, A);
    await expect(call(A, "request_deletion", a)).rejects.toThrow("not_allowed");
    await call(OWNER, "request_deletion", a);
    const [row] = await asUser<{ at: unknown }>(db, A, "select delete_requested_at as at from public.orders where id = $1", [a]);
    expect(row.at).not.toBeNull();
  });

  test("the order can't be paid after that", async () => {
    const a = await addOrder(db, A);
    await call(OWNER, "request_deletion", a);
    await expect(call(A, "submit_trx", a, "DM2C3D4E5F")).rejects.toThrow("not_allowed");
  });
});

describe("the worker's last run", () => {
  test("the worker writes it and only admins read it", async () => {
    const at = async (who: typeof A) => (await asUser<{ at: unknown }>(db, who, "select public.admin_worker_seen() as at"))[0].at;
    expect(await at(OWNER)).toBeNull();
    await asService(db, "update public.worker_seen set seen_at = now() where id");
    expect(await at(OWNER)).not.toBeNull();
    expect(await at(A)).toBeNull();
    await expect(asUser(db, A, "select * from public.worker_seen")).rejects.toThrow(/permission denied/);
    await expect(asUser(db, null, "select public.admin_worker_seen()")).rejects.toThrow(/permission denied/);
  });
});
