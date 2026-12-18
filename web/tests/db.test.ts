import type { PGlite } from "@electric-sql/pglite";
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

  test("unpaid or closed orders cannot be refunded", async () => {
    const unpaid = await addOrder(db, A);
    const delivered = await addOrder(db, A, { status: "delivered", output_path: "x" });
    await expect(call(OWNER, "refund", unpaid, 1000)).rejects.toThrow("not_allowed");
    await expect(call(OWNER, "refund", delivered, 1000)).rejects.toThrow("not_allowed");
  });

  test("retry sends a failed order back to the queue", async () => {
    const a = await addOrder(db, A, { status: "failed", fail_reason: "StealthWriter limit" });
    await call(OWNER, "retry", a);
    expect(await orderRow(db, a)).toMatchObject({ status: "paid", fail_reason: null });
  });

  test("customers cannot deliver, refund or retry", async () => {
    const a = await addOrder(db, A, { status: "review", output_path: "x" });
    const f = await addOrder(db, A, { status: "failed" });
    await expect(call(A, "deliver", a)).rejects.toThrow("not_allowed");
    await expect(call(A, "refund", a, 1000)).rejects.toThrow("not_allowed");
    await expect(call(A, "retry", f)).rejects.toThrow("not_allowed");
  });
});

describe("settings and admins", () => {
  test("anyone reads settings; ordering starts closed", async () => {
    const rows = await asUser<{ key: string; value: unknown }>(db, null, "select key, value from public.settings order by key");
    expect(rows).toEqual([
      { key: "bkash_number", value: "" },
      { key: "max_words", value: 5000 },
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
    for (const col of ["report", "fail_reason", "*"]) {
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
