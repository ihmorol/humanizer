import { describe, expect, test } from "vitest";
import {
  canDecide,
  canDelete,
  canDeliver,
  canDownload,
  canDownloadOriginal,
  canHandIn,
  canRefund,
  canReplaceResult,
  canRetry,
  changesByItself,
  downloadName,
  dueNote,
  engineLabel,
  errorCode,
  errorMessage,
  filesDeletedOn,
  formatDate,
  holdReason,
  keptNote,
  orderCode,
  originalName,
  parseScore,
  payBy,
  priceBdt,
  queueCounts,
  queueOf,
  queuesFor,
  quote,
  resultPath,
  rows,
  sidebarGroups,
  statusLabel,
  statusTone,
  TRACK,
  tooLateToPay,
  trackDone,
  taka,
  workerNote,
  type Order,
  type Status,
} from "@/lib/orders";
import type { Settings } from "@/lib/settings";

const OPEN: Settings = { price_per_1000_bdt: 500, max_words: 5000, bkash_number: "01712345678", orders_paused: false, max_queue_words: 8000, automatic: false };

describe("price", () => {
  test("is charged per started 1,000 words", () => {
    expect(priceBdt(1, 500)).toBe(500);
    expect(priceBdt(1000, 500)).toBe(500);
    expect(priceBdt(1001, 500)).toBe(1000);
    expect(priceBdt(5000, 500)).toBe(2500);
  });

  test("a quote prices a document within the limit", () => {
    expect(quote(1200, OPEN, 0)).toEqual({ words: 1200, price: 1000 });
    expect(quote(5000, OPEN, 0)).toEqual({ words: 5000, price: 2500 });
  });

  test("before the payment we say when a good part of the words comes back unchanged", () => {
    const note = keptNote({ words: 5000, words_kept: 3987 });
    expect(note).toMatch(/^About 3,990 of these 5,000 words would come back exactly as you wrote them, and they count in the price/);
    expect(note).toMatch(/tables, headings.*link.*footnote.*comment.*tracked change.*accept the changes/);
    expect(keptNote({ words: 5000, words_kept: 1250 })).toMatch(/1,250/);
    expect(keptNote({ words: 5000, words_kept: 1249 })).toBeNull();
    expect(keptNote({ words: 40, words_kept: 0 })).toBeNull();
  });

  test("a quote refuses an empty document, one over the limit, and a closed shop", () => {
    expect(quote(0, OPEN, 0)).toEqual({ error: expect.stringMatching(/no text/) });
    expect(quote(5001, OPEN, 0)).toEqual({ error: expect.stringMatching(/5,001 words.*5,000 words/) });
    expect(quote(1200, { ...OPEN, price_per_1000_bdt: 0 }, 0)).toEqual({ error: expect.stringMatching(/not open/) });
  });
});

describe("taking work", () => {
  test("a quote refuses new work while paused, and work the queue has no room for", () => {
    expect(quote(1200, { ...OPEN, orders_paused: true }, 0)).toEqual({ error: expect.stringMatching(/paused/) });
    expect(quote(1500, OPEN, 6500)).toEqual({ words: 1500, price: 1000 });
    expect(quote(1501, OPEN, 6500)).toEqual({ error: expect.stringMatching(/up to 1,500 words right now.*1,501/) });
    expect(quote(100, OPEN, 8000)).toEqual({ error: expect.stringMatching(/all the work/) });
  });

  test("an unpaid order that no longer fits is told not to pay yet", () => {
    expect(holdReason(1500, OPEN, 6500)).toBeNull();
    expect(holdReason(1501, OPEN, 6500)).toMatch(/all the work/);
    expect(holdReason(100, { ...OPEN, orders_paused: true }, 0)).toMatch(/paused/);
    expect(holdReason(100, { ...OPEN, bkash_number: "" }, 0)).toMatch(/paused/);
    // The order was priced under an older limit: only the queue counts now.
    expect(holdReason(6000, OPEN, 0)).toBeNull();
  });

  test("the operator sees a worker that stopped", () => {
    const now = new Date("2026-12-24T12:00:00Z");
    const ago = (minutes: number) => new Date(now.getTime() - minutes * 60_000).toISOString();
    expect(workerNote(null, now, false)).toEqual({ late: true, text: "The worker has never run." });
    expect(workerNote(ago(0.2), now, false)).toEqual({ late: false, text: "The worker ran just now." });
    expect(workerNote(ago(3), now, false)).toEqual({ late: false, text: "The worker last ran 3 minutes ago." });
    expect(workerNote(ago(1), now, false).text).toBe("The worker last ran 1 minute ago.");
    expect(workerNote(ago(50), now, false).late).toBe(true);
    expect(workerNote(ago(50), now, true).late).toBe(false); // busy with a long order
    expect(workerNote(ago(300), now, true)).toEqual({ late: true, text: "The worker last ran 5 hours ago." });
  });
});

test("the operator sees by when an order must be delivered, 24 hours after the payment", () => {
  const now = new Date("2026-12-27T12:00:00Z");
  const paid = (hours: number) => new Date(now.getTime() - hours * 3_600_000).toISOString();
  expect(dueNote(null, now)).toBeNull();
  expect(dueNote(paid(1), now)).toEqual({ late: false, text: "Due in 23 hours" });
  expect(dueNote(paid(22.9), now)).toEqual({ late: false, text: "Due in 1 hour" });
  expect(dueNote(paid(23.5), now)).toEqual({ late: false, text: "Due in 30 minutes" });
  expect(dueNote(paid(24.5), now)).toEqual({ late: true, text: "30 minutes late" });
  expect(dueNote(paid(27.2), now)).toEqual({ late: true, text: "3 hours late" });
  expect(dueNote(paid(24 * 4), now)).toEqual({ late: true, text: "3 days late" });
});

test("a page looks again by itself only while the order can change without the customer", () => {
  const changes = (status: Status, trx_id: string | null = null) => changesByItself({ status, trx_id });
  expect(changes("awaiting_payment")).toBe(false); // it waits for the customer
  expect(changes("awaiting_payment", "9AB3CD45EF")).toBe(true);
  expect((["paid", "processing", "failed", "review"] as const).map((s) => changes(s))).toEqual([true, true, true, true]);
  expect((["delivered", "refunded", "partially_refunded"] as const).map((s) => changes(s))).toEqual([false, false, false]);
});

describe("display", () => {
  test("the order code is the id's first 8 characters in capitals", () => {
    expect(orderCode("a1b2c3d4-0000-4000-8000-000000000001")).toBe("A1B2C3D4");
  });

  test("customers see plain statuses; a failed order still reads as processing", () => {
    const label = (status: Status, extra: Partial<Pick<Order, "trx_id" | "refund_bdt">> = {}) =>
      statusLabel({ status, trx_id: null, refund_bdt: null, ...extra });
    expect(label("awaiting_payment")).toBe("Awaiting payment");
    expect(label("awaiting_payment", { trx_id: "8N7A6D5E4C" })).toBe("Checking payment");
    expect(label("paid")).toBe("Paid, in queue");
    expect(label("processing")).toBe("Processing");
    expect(label("failed")).toBe("Processing");
    expect(label("review")).toBe("In review");
    expect(label("delivered")).toBe("Delivered");
    expect(label("refunded")).toBe("Refunded");
    expect(label("partially_refunded", { refund_bdt: 400 })).toBe("Partly refunded (৳400)");
  });

  test("files are deleted 14 days after the order", () => {
    expect(filesDeletedOn("2026-12-14T10:00:00Z").toISOString()).toBe("2026-12-28T10:00:00.000Z");
  });

  test("dates are shown in Dhaka time, amounts in taka", () => {
    expect(formatDate("2026-12-14T20:00:00Z")).toBe("15 Dec 2026");
    expect(formatDate("2026-09-05T06:00:00Z")).toBe("5 Sep 2026");
    expect(taka(12500)).toBe("৳12,500");
  });
});

describe("errors", () => {
  test("database errors become fixed codes", () => {
    expect(errorCode({ message: "invalid_trx" })).toBe("invalid_trx");
    expect(errorCode({ message: "duplicate key value violates unique constraint", code: "23505" })).toBe("trx_used");
    expect(errorCode({ message: "something else" })).toBe("not_allowed");
    expect(errorMessage(errorCode({ message: "too_late" }))).toMatch(/10 days/);
    expect(errorMessage(errorCode({ message: "too_many_trx" }))).toMatch(/write to us/i);
  });

  test("only known codes have a message", () => {
    expect(errorMessage("bad_amount")).toMatch(/refund/);
    expect(errorMessage("toString")).toBeNull();
    expect(errorMessage(undefined)).toBeNull();
    expect(errorMessage(["invalid_trx"])).toBeNull();
  });
});

describe("download", () => {
  const ready = {
    status: "delivered" as const, output_path: "u/o.docx", delivered_at: "2026-12-20T10:00:00Z", files_deleted_at: null, delete_requested_at: null,
  };

  test("customers download only delivered results", () => {
    expect(canDownload(ready, false)).toBe(true);
    expect(canDownload({ ...ready, status: "review", delivered_at: null }, false)).toBe(false);
  });

  test("after a part refund of a delivered order the customer keeps the file, after a full one not", () => {
    expect(canDownload({ ...ready, status: "partially_refunded" }, false)).toBe(true);
    expect(canDownload({ ...ready, status: "refunded" }, false)).toBe(false);
    // Refunded in part before anything was delivered: nobody approved that file.
    expect(canDownload({ ...ready, status: "partially_refunded", delivered_at: null }, false)).toBe(false);
  });

  test("admins also download results waiting for review", () => {
    expect(canDownload({ ...ready, status: "review" }, true)).toBe(true);
    expect(canDownload({ ...ready, status: "failed" }, true)).toBe(false);
  });

  test("nobody downloads a missing or deleted result", () => {
    expect(canDownload({ ...ready, output_path: null }, true)).toBe(false);
    expect(canDownload({ ...ready, files_deleted_at: "2026-12-28T10:00:00Z" }, true)).toBe(false);
    expect(canDownload({ ...ready, delete_requested_at: "2026-12-20T10:00:00Z" }, true)).toBe(false);
  });

  test("the operator also gets the original, to compare; customers and deleted orders don't", () => {
    const o = { files_deleted_at: null, delete_requested_at: null };
    expect(canDownloadOriginal(o, true)).toBe(true);
    expect(canDownloadOriginal(o, false)).toBe(false);
    expect(canDownloadOriginal({ ...o, files_deleted_at: "2026-12-28T10:00:00Z" }, true)).toBe(false);
    expect(canDownloadOriginal({ ...o, delete_requested_at: "2026-12-28T10:00:00Z" }, true)).toBe(false);
    expect(originalName({ kind: "docx", filename: "Q3 report.docx" })).toBe("Q3 report.docx");
    expect(originalName({ kind: "text", filename: "Pasted text" })).toBe("Pasted text.txt");
  });

  test("the file keeps the customer's name", () => {
    expect(downloadName("Q3 report.docx")).toBe("Q3 report (humanized).docx");
    expect(downloadName("Proposal.PDF")).toBe("Proposal (humanized).docx");
    expect(downloadName("Pasted text")).toBe("Pasted text (humanized).docx");
  });
});

describe("status display", () => {
  test("each status has one tone", () => {
    expect(statusTone({ status: "awaiting_payment", trx_id: null })).toBe("wait");
    expect(statusTone({ status: "awaiting_payment", trx_id: "8N7A6D5E4C" })).toBe("check");
    for (const s of ["paid", "processing", "failed", "review"] as const) {
      expect(statusTone({ status: s, trx_id: "8N7A6D5E4C" })).toBe("work");
    }
    expect(statusTone({ status: "delivered", trx_id: "8N7A6D5E4C" })).toBe("done");
    expect(statusTone({ status: "refunded", trx_id: "8N7A6D5E4C" })).toBe("closed");
    expect(statusTone({ status: "partially_refunded", trx_id: "8N7A6D5E4C" })).toBe("closed");
  });

  test("the track counts finished steps of Placed, Paid, Processing, In review, Delivered", () => {
    expect(TRACK).toEqual(["Placed", "Paid", "Processing", "In review", "Delivered"]);
    expect(trackDone("awaiting_payment")).toBe(1);
    expect(trackDone("paid")).toBe(2);
    expect(trackDone("processing")).toBe(2);
    expect(trackDone("failed")).toBe(2);
    expect(trackDone("review")).toBe(3);
    expect(trackDone("delivered")).toBe(5);
    expect(trackDone("refunded")).toBeNull();
    expect(trackDone("partially_refunded")).toBeNull();
  });
});

test("the sidebar groups orders by who has to act next, and keeps their order", () => {
  const o = (id: string, status: Status, trx_id: string | null = null) => ({ id, status, trx_id });
  const groups = sidebarGroups([
    o("a", "awaiting_payment"),
    o("b", "awaiting_payment", "9AB3CD45EF"),
    o("c", "failed"),
    o("d", "delivered"),
    o("e", "review"),
    o("f", "refunded"),
  ]);
  expect(groups.map((g) => [g.title, g.orders.map((x) => x.id)])).toEqual([
    ["Waiting for you", ["a"]],
    ["In progress", ["b", "c", "e"]],
    ["Finished", ["d", "f"]],
  ]);
  expect(sidebarGroups([o("d", "delivered")]).map((g) => g.title)).toEqual(["Finished"]);
});

test("each open order waits in one operator queue; unpaid and closed orders in none", () => {
  const q = (status: Status, trx_id: string | null = null, pause_reason: string | null = null) => queueOf({ status, trx_id, pause_reason }, true);
  expect(q("awaiting_payment")).toBeNull();
  expect(q("awaiting_payment", "9AB3CD45EF")).toBe("payments");
  expect([q("paid"), q("processing"), q("review"), q("failed")]).toEqual(["progress", "progress", "review", "failed"]);
  expect([q("delivered"), q("refunded"), q("partially_refunded")]).toEqual([null, null, null]);
  expect(q("processing", null, "StealthWriter needs a login")).toBe("failed"); // it may need the operator
});

test("the review names the engine and model of each chunk", () => {
  const chunk = { chunk: "chunk_01", words: 900, best_round: 2, score: 94, below_target: false };
  expect(engineLabel({ ...chunk, engine: "claude", model: "claude-opus-5-5" })).toBe("claude, claude-opus-5-5");
  expect(engineLabel({ ...chunk, engine: "claude", model: null })).toBe("claude");
  expect(engineLabel(chunk)).toBe("not recorded"); // an order from before the engine was kept
});

test("by hand a paid order is work for the operator, and nothing waits out of sight", () => {
  const q = (status: Status, pause_reason: string | null = null) => queueOf({ status, trx_id: "9AB3CD45EF", pause_reason }, false);
  expect([q("awaiting_payment"), q("paid"), q("review"), q("failed")]).toEqual(["payments", "work", "review", "failed"]);
  expect([q("processing"), q("processing", "a login")]).toEqual(["failed", "failed"]); // left over from version 2: the worker stopped
  expect([q("delivered"), q("refunded")]).toEqual([null, null]);
  for (const automatic of [true, false]) {
    const shown = queuesFor(automatic).map((x) => x.id);
    for (const status of ["awaiting_payment", "paid", "processing", "review", "failed"] as const) {
      expect(shown).toContain(queueOf({ status, trx_id: "9AB3CD45EF", pause_reason: null }, automatic));
    }
  }
  expect(queuesFor(false).map((x) => x.id)).toEqual(["payments", "work", "review", "failed"]); // in the order they are worked
  expect(queuesFor(true).map((x) => x.id)).toEqual(["payments", "review", "failed", "progress"]);
});

test("a failed count is unknown, never zero", () => {
  const order = { status: "review" as const, trx_id: null, pause_reason: null };
  expect(queueCounts({ data: [order, order], error: null }, true)).toMatchObject({ review: 2, payments: 0 });
  expect(queueCounts({ data: null, error: { message: "no function" } }, true)).toBeNull();
});

test("the operator decides about failed and paused orders, not about running ones", () => {
  expect(canDecide({ status: "failed", pause_reason: null })).toBe(true);
  expect(canDecide({ status: "processing", pause_reason: "budget" })).toBe(true);
  expect(canDecide({ status: "processing", pause_reason: null })).toBe(false);
  expect(canDecide({ status: "paid", pause_reason: null })).toBe(false);
});

test("the operator replaces a result while it waits for review, and after the delivery", () => {
  const o = { output_path: "u/o.docx", delivered_at: null, files_deleted_at: null, delete_requested_at: null };
  const delivered_at = "2026-12-20T10:00:00Z";
  expect(canReplaceResult({ ...o, status: "review" })).toBe(true);
  expect(canReplaceResult({ ...o, status: "delivered", delivered_at })).toBe(true);
  expect(canReplaceResult({ ...o, status: "partially_refunded", delivered_at })).toBe(true);
  expect(canReplaceResult({ ...o, status: "refunded", delivered_at })).toBe(false);
  for (const status of ["awaiting_payment", "paid", "processing", "failed", "refunded", "partially_refunded"] as const) {
    expect(canReplaceResult({ ...o, status })).toBe(false);
  }
  expect(canReplaceResult({ ...o, status: "review", output_path: null })).toBe(false);
  expect(canReplaceResult({ ...o, status: "review", files_deleted_at: "2026-12-20T10:00:00Z" })).toBe(false);
});

test("a refund is possible once the order is paid, also after the delivery, but only once", () => {
  const can = (status: Status, pause_reason: string | null = null) => canRefund({ status, pause_reason });
  expect((["paid", "review", "failed", "delivered"] as const).map((s) => can(s))).toEqual([true, true, true, true]);
  expect(can("processing", "budget")).toBe(true);
  expect((["awaiting_payment", "processing", "refunded", "partially_refunded"] as const).map((s) => can(s))).toEqual([false, false, false, false]);
});

test("once the files are gone, a refund is all that is left", () => {
  const files_deleted_at = "2026-12-20T10:00:00Z";
  const review = { status: "review" as const, output_path: "u/o.docx", files_deleted_at: null };
  expect(canDeliver(review)).toBe(true);
  expect(canDeliver({ ...review, status: "paid" })).toBe(false);
  expect(canDeliver({ ...review, output_path: null })).toBe(false);
  expect(canDeliver({ ...review, files_deleted_at })).toBe(false);
  const failed = { status: "failed" as const, pause_reason: null, files_deleted_at: null };
  expect(canRetry(failed)).toBe(true);
  expect(canRetry({ ...failed, status: "processing", pause_reason: "budget" })).toBe(true);
  expect(canRetry({ ...failed, status: "processing" })).toBe(false);
  expect(canRetry({ ...failed, files_deleted_at })).toBe(false);
  // The customer paid, and nobody checked the TrxID before the files were deleted.
  const late = { status: "awaiting_payment" as const, pause_reason: null, trx_id: "9AB3CD45EF", files_deleted_at };
  expect(canRefund(late)).toBe(true);
  expect(canRefund({ ...late, files_deleted_at: null })).toBe(false);
  expect(canRefund({ ...late, trx_id: null })).toBe(false);
});

test("a first payment comes within 10 days of the order", () => {
  const now = new Date("2026-12-27T10:00:00Z");
  const o = { created_at: "2026-12-17T09:00:00Z", trx_id: null, trx_rejected_at: null };
  expect(payBy(o.created_at).toISOString()).toBe("2026-12-27T09:00:00.000Z");
  expect(tooLateToPay(o, now)).toBe(true);
  expect(tooLateToPay({ ...o, created_at: "2026-12-17T11:00:00Z" }, now)).toBe(false);
  // Who has paid, or says so, can still give the right TrxID.
  expect(tooLateToPay({ ...o, trx_id: "9AB3CD45EF" }, now)).toBe(false);
  expect(tooLateToPay({ ...o, trx_rejected_at: "2026-12-26T09:00:00Z" }, now)).toBe(false);
});

test("files can be deleted early once nobody works on the order", () => {
  const o = { trx_id: null, files_deleted_at: null, delete_requested_at: null };
  for (const status of ["awaiting_payment", "delivered", "refunded", "partially_refunded"] as const) expect(canDelete({ ...o, status })).toBe(true);
  for (const status of ["paid", "processing", "review", "failed"] as const) expect(canDelete({ ...o, status })).toBe(false);
  expect(canDelete({ ...o, status: "awaiting_payment", trx_id: "9AB3CD45EF" })).toBe(false);
  expect(canDelete({ ...o, status: "delivered", files_deleted_at: "2026-12-20T10:00:00Z" })).toBe(false);
  expect(canDelete({ ...o, status: "delivered", delete_requested_at: "2026-12-20T10:00:00Z" })).toBe(false);
});

test("a failed read is an error, never an empty list", () => {
  // An empty queue tells the operator that nobody waits. A database error must not look like that.
  expect(() => rows({ data: null, error: { message: "function admin_orders does not exist" } })).toThrow(/admin_orders/);
  expect(rows({ data: [1, 2], error: null })).toEqual([1, 2]);
  expect(rows({ data: null, error: null })).toEqual([]);
});

test("the operator hands in a finished document for a paid order, or for one that the worker gave up", () => {
  const o = { status: "paid", pause_reason: null, files_deleted_at: null, delete_requested_at: null } as const;
  expect(canHandIn(o)).toBe(true);
  expect(canHandIn({ ...o, status: "failed" })).toBe(true);
  expect(canHandIn({ ...o, status: "processing", pause_reason: "a login" })).toBe(true);
  expect(canHandIn({ ...o, status: "processing" })).toBe(false); // the worker has it now
  for (const status of ["awaiting_payment", "review", "delivered", "refunded", "partially_refunded"] as const) {
    expect(canHandIn({ ...o, status }), status).toBe(false);
  }
  expect(canHandIn({ ...o, files_deleted_at: "2026-12-27T00:00:00Z" })).toBe(false);
  expect(canHandIn({ ...o, delete_requested_at: "2026-12-27T00:00:00Z" })).toBe(false);
});

test("a finished document gets the place that the database gives it", () => {
  expect(resultPath({ user_id: "u1", id: "o1" })).toBe("u1/o1.docx"); // hand_in() and worker/queue.py say the same
});

test("a measured score is a number from 0 to 100, and it may be missing", () => {
  expect(parseScore(" 93 ")).toBe(93);
  expect(parseScore("93.5%")).toBe(93.5);
  expect(parseScore("0")).toBe(0);
  expect(parseScore("")).toBeNull();
  for (const wrong of ["101", "-1", "good", "9 3", "NaN", "1e1"]) expect(parseScore(wrong), wrong).toBeUndefined();
  expect(errorCode({ message: "bad_score" })).toBe("bad_score");
});
