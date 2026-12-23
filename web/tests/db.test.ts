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

describe("the work limit", () => {
  const queued = async () => Number((await asService<{ n: number }>(db, "select public.queue_words() as n"))[0].n);

  test("counts paid and running orders, and unpaid ones that gave a TrxID", async () => {
    const before = await queued();
    await addOrder(db, A, { words: 100, status: "paid" });
    await addOrder(db, A, { words: 20, status: "processing" });
    await addOrder(db, A, { words: 3, trx_id: "QW2C3D4E5F" });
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
