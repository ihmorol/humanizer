import { isOpen, roomFor, type Settings } from "@/lib/settings";

export type Status =
  | "awaiting_payment"
  | "paid"
  | "processing"
  | "review"
  | "delivered"
  | "failed"
  | "refunded"
  | "partially_refunded";

/** One chunk of the worker's report.json. `checks` is the fusion log's "Things to check" (added by Plan 3). */
export type ChunkReport = {
  chunk: string;
  words: number;
  best_round: number;
  score: number;
  below_target: boolean;
  checks?: string;
  /** Who fused the round we kept, and what all rounds of the chunk used (Plan 4, Task 9). */
  engine?: string | null;
  model?: string | null;
  tokens?: number;
  cost_usd?: number;
};
export type Report = { words: number; score: number; chunks: ChunkReport[] };

/** One row of public.orders. */
export type Order = {
  id: string;
  user_id: string;
  email: string;
  status: Status;
  kind: "docx" | "pdf" | "text";
  filename: string;
  words: number;
  /** Of these, the words that come back unchanged: tables, headings, short lines. 0 when it is not known. */
  words_kept: number;
  price_bdt: number;
  input_path: string;
  output_path: string | null;
  trx_id: string | null;
  trx_rejected_at: string | null;
  /** How many TrxIDs of this order the operator rejected. */
  trx_rejections: number;
  score: number | null;
  report: Report | null;
  fail_reason: string | null;
  /** Why a processing order waits (a login, a limit, a spent budget). The worker writes it. */
  pause_reason: string | null;
  refund_bdt: number | null;
  created_at: string;
  paid_at: string | null;
  delivered_at: string | null;
  /** The operator put a corrected file in place of the result. */
  corrected_at: string | null;
  files_deleted_at: string | null;
  /** The customer asked for an early deletion: the worker deletes the files on its next pass. */
  delete_requested_at: string | null;
};

/** What a customer may read of their own order. The database refuses the operator's columns
 * to customers; admins read every column through admin_orders(). */
export type CustomerOrder = Omit<Order, "report" | "fail_reason" | "pause_reason" | "trx_rejections">;

export const CUSTOMER_COLUMNS =
  "id, user_id, email, status, kind, filename, words, words_kept, price_bdt, input_path, output_path, trx_id, " +
  "trx_rejected_at, score, refund_bdt, created_at, paid_at, delivered_at, corrected_at, files_deleted_at, delete_requested_at";

export const RETENTION_DAYS = 14;
/** A first payment comes within this many days: the work and the download must fit in RETENTION_DAYS.
 * submit_trx() in the database holds the same number. */
export const PAY_DAYS = 10;

/** Shown before the payment when a quarter or more of the words comes back unchanged. */
export function keptNote({ words, words_kept }: Pick<Order, "words" | "words_kept">): string | null {
  if (words_kept === 0 || words_kept < words / 4) return null;
  const about = num(Math.round(words_kept / 10) * 10);
  return (
    `About ${about} of these ${num(words)} words would come back exactly as you wrote them, and they count in the price. ` +
    "They stand in tables, headings and short lines, or in paragraphs with a link, a footnote, a comment, a tracked change or a line break. " +
    "To have more of the text rewritten, accept the changes and remove the comments in Word, and place a new order instead of paying for this one."
  );
}

export function priceBdt(words: number, per1000: number): number {
  return Math.ceil(words / 1000) * per1000;
}

export type Quote = { words: number; price: number } | { error: string };

const FULL = "We have all the work we can finish within 24 hours right now.";
export const PAUSED = "New orders are paused right now.";

/** The price of a document, or why we can't take it. `queued`: the words that wait for the worker. */
export function quote(words: number, s: Settings, queued: number): Quote {
  if (!isOpen(s)) return { error: "Ordering is not open yet. Please try again later." };
  if (s.orders_paused) return { error: `${PAUSED} Please try again later.` };
  if (words === 0) return { error: "We found no text in this document." };
  if (words > s.max_words) {
    return {
      error: `This document has ${num(words)} words. The limit is ${num(s.max_words)} words per order, so please split it into parts.`,
    };
  }
  const room = roomFor(s, queued);
  if (room === 0) return { error: `${FULL} Please try again later.` };
  if (words > room) {
    return {
      error: `We can take up to ${num(room)} words right now, and this document has ${num(words)}. Please try again later, or send a shorter part.`,
    };
  }
  return { words, price: priceBdt(words, s.price_per_1000_bdt) };
}

/** Why the customer should not pay for this unpaid order yet, or null when they can. */
export function holdReason(words: number, s: Settings, queued: number): string | null {
  if (s.orders_paused || !isOpen(s)) return "New work is paused right now.";
  return words > s.max_queue_words - queued ? FULL : null;
}

/** Short code the customer writes as the bKash reference. */
export function orderCode(id: string): string {
  return id.slice(0, 8).toUpperCase();
}

/** The status a customer sees. A failed order stays "Processing": the operator retries or refunds it. */
export function statusLabel(o: Pick<Order, "status" | "trx_id" | "refund_bdt">): string {
  switch (o.status) {
    case "awaiting_payment":
      return o.trx_id ? "Checking payment" : "Awaiting payment";
    case "paid":
      return "Paid, in queue";
    case "processing":
    case "failed":
      return "Processing";
    case "review":
      return "In review";
    case "delivered":
      return "Delivered";
    case "refunded":
      return "Refunded";
    case "partially_refunded":
      return `Partly refunded (${taka(o.refund_bdt ?? 0)})`;
  }
}

export type Tone = "wait" | "check" | "work" | "done" | "closed";

/** Colour family of a status: waiting on the customer, on us, finished, or closed by a refund. */
export function statusTone(o: Pick<Order, "status" | "trx_id">): Tone {
  switch (o.status) {
    case "awaiting_payment":
      return o.trx_id ? "check" : "wait";
    case "delivered":
      return "done";
    case "refunded":
    case "partially_refunded":
      return "closed";
    default:
      return "work";
  }
}

/** The rows of a list read. A failed read throws, so the page says so instead of showing an empty list. */
export function rows<T>({ data, error }: { data: T[] | null; error: { message: string } | null }): T[] {
  if (error) throw new Error(`Reading orders failed: ${error.message}`);
  return data ?? [];
}

/** The sidebar's order list: what waits for the customer first, then our work, then what is closed. Empty groups are left out. */
export function sidebarGroups<T extends Pick<Order, "status" | "trx_id">>(orders: T[]): { title: string; orders: T[] }[] {
  const tone = (...tones: Tone[]) => orders.filter((o) => tones.includes(statusTone(o)));
  return [
    { title: "Waiting for you", orders: tone("wait") },
    { title: "In progress", orders: tone("check", "work") },
    { title: "Finished", orders: tone("done", "closed") },
  ].filter((g) => g.orders.length > 0);
}

/** The operator's queues, in the order they are worked. */
export const QUEUES = [
  { id: "payments", title: "Payments to check" },
  { id: "work", title: "To humanize" },
  { id: "review", title: "Ready for review" },
  { id: "failed", title: "Failed or paused" },
  { id: "progress", title: "In progress" },
] as const;

export type QueueId = (typeof QUEUES)[number]["id"];

/** The queues of the version that runs. By hand a paid order is the operator's work, so nothing is only "in progress". */
export function queuesFor(automatic: boolean) {
  return QUEUES.filter((q) => q.id !== (automatic ? "work" : "progress"));
}

/** The queue an order waits in, or null: not paid yet, or closed. */
export function queueOf(o: Pick<Order, "status" | "trx_id" | "pause_reason">, automatic: boolean): QueueId | null {
  if (o.pause_reason) return "failed"; // a login or a spent budget needs the operator
  switch (o.status) {
    case "awaiting_payment":
      return o.trx_id ? "payments" : null;
    case "review":
      return "review";
    case "failed":
      return "failed";
    case "paid":
      return automatic ? "progress" : "work";
    case "processing":
      return automatic ? "progress" : "failed"; // by hand no worker goes on with it
    default:
      return null;
  }
}

/** How many orders wait in each queue, or null when the read failed: an unknown number must not look like zero. */
export function queueCounts(
  read: { data: Pick<Order, "status" | "trx_id" | "pause_reason">[] | null; error: { message: string } | null },
  automatic: boolean,
): Record<QueueId, number> | null {
  if (read.error || !read.data) return null;
  const counts = { payments: 0, work: 0, review: 0, failed: 0, progress: 0 };
  for (const o of read.data) {
    const id = queueOf(o, automatic);
    if (id) counts[id] += 1;
  }
  return counts;
}

/** Which engine and model fused a chunk, for the operator (G7.4). */
export function engineLabel(c: ChunkReport): string {
  return [c.engine, c.model].filter(Boolean).join(", ") || "not recorded";
}

/** Failed and paused orders wait for the operator: back to the queue, or the money back. */
export function canDecide(o: Pick<Order, "status" | "pause_reason">): boolean {
  return o.status === "failed" || (o.status === "processing" && o.pause_reason !== null);
}

/** Back to the queue: not when the files were deleted meanwhile. The rule is retry() in the database. */
export function canRetry(o: Pick<Order, "status" | "pause_reason" | "files_deleted_at">): boolean {
  return canDecide(o) && !o.files_deleted_at;
}

/** Approve a result and give it to the customer, while there is a file to give. The rule is deliver() in the database. */
export function canDeliver(o: Pick<Order, "status" | "output_path" | "files_deleted_at">): boolean {
  return o.status === "review" && o.output_path !== null && !o.files_deleted_at;
}

/** A refund, all or a part of the price: from the payment on, also after the delivery. One per order. It is
 * also the way out for a payment that nobody checked before the files were deleted. */
export function canRefund(o: Pick<Order, "status" | "pause_reason"> & Partial<Pick<Order, "trx_id" | "files_deleted_at">>): boolean {
  if (o.status === "awaiting_payment") return Boolean(o.trx_id && o.files_deleted_at);
  return ["paid", "review", "delivered"].includes(o.status) || canDecide(o);
}

/** Early deletion on request: never while the order is paid for and open, or its payment is being checked. */
export function canDelete(o: Pick<Order, "status" | "trx_id" | "files_deleted_at" | "delete_requested_at">): boolean {
  if (o.files_deleted_at || o.delete_requested_at) return false;
  if (o.status === "awaiting_payment") return !o.trx_id;
  return ["delivered", "refunded", "partially_refunded"].includes(o.status);
}

/** May the operator put a finished document on this order? A paid one, or one that the worker failed or
 * paused. The rule is hand_in() in the database. */
export function canHandIn(o: Pick<Order, "status" | "pause_reason" | "files_deleted_at" | "delete_requested_at">): boolean {
  return (o.status === "paid" || canDecide(o)) && !o.files_deleted_at && !o.delete_requested_at;
}

/** Where a result is kept. hand_in() in the database and worker/queue.py use the same place. */
export function resultPath(o: Pick<Order, "user_id" | "id">): string {
  return `${o.user_id}/${o.id}.docx`;
}

/** The score that the operator measured: a number, null when the field is empty, undefined when it is wrong. */
export function parseScore(raw: string): number | null | undefined {
  const v = raw.trim().replace(/\s*%$/, "");
  if (v === "") return null;
  return /^\d{1,3}(\.\d+)?$/.test(v) && Number(v) <= 100 ? Number(v) : undefined;
}

/** How long the worker may be silent. It runs every 15 minutes, but one long order can keep it busy for hours. */
export const SILENT_MINUTES = 45;
export const BUSY_MINUTES = 240;

/** When the worker last ran, for the operator. */
export function workerNote(seenAt: string | null, now: Date, busy: boolean): { late: boolean; text: string } {
  if (!seenAt) return { late: true, text: "The worker has never run." };
  const minutes = Math.max(0, Math.round((now.getTime() - Date.parse(seenAt)) / 60_000));
  if (minutes === 0) return { late: false, text: "The worker ran just now." };
  const [n, unit] = minutes < 120 ? [minutes, "minute"] : [Math.floor(minutes / 60), "hour"];
  return { late: minutes > (busy ? BUSY_MINUTES : SILENT_MINUTES), text: `The worker last ran ${num(n)} ${unit}${n === 1 ? "" : "s"} ago.` };
}

/** We deliver within this many hours of confirming the payment. */
const DELIVERY_HOURS = 24;

/** How long the operator still has for a paid order. Null before the payment. */
export function dueNote(paidAt: string | null, now: Date): { late: boolean; text: string } | null {
  if (!paidAt) return null;
  const left = Date.parse(paidAt) + DELIVERY_HOURS * 3_600_000 - now.getTime();
  const minutes = Math.floor(Math.abs(left) / 60_000);
  const [n, unit] = minutes < 60 ? [minutes, "minute"] : minutes < 72 * 60 ? [Math.floor(minutes / 60), "hour"] : [Math.floor(minutes / 1440), "day"];
  const time = `${n} ${unit}${n === 1 ? "" : "s"}`;
  return left >= 0 ? { late: false, text: `Due in ${time}` } : { late: true, text: `${time} late` };
}

/** Can the order change while the customer only waits? Then its page looks again by itself. */
export function changesByItself(o: Pick<Order, "status" | "trx_id">): boolean {
  return ["check", "work"].includes(statusTone(o));
}

export const TRACK = ["Placed", "Paid", "Processing", "In review", "Delivered"] as const;

/** How many TRACK steps are finished; the next one is in progress. Null for refunded orders, which leave the track. */
export function trackDone(status: Status): number | null {
  const done: Record<Status, number | null> = {
    awaiting_payment: 1,
    paid: 2,
    processing: 2,
    failed: 2,
    review: 3,
    delivered: 5,
    refunded: null,
    partially_refunded: null,
  };
  return done[status];
}

type ResultOf = Pick<Order, "status" | "output_path" | "delivered_at" | "files_deleted_at" | "delete_requested_at">;

/** Customers get delivered results, and keep them after a part refund; admins also results waiting for
 * review. Never after deletion. */
export function canDownload(o: ResultOf, isAdmin: boolean): boolean {
  if (!o.output_path || o.files_deleted_at || o.delete_requested_at) return false;
  if (o.status === "partially_refunded") return o.delivered_at !== null;
  return o.status === "delivered" || (isAdmin && o.status === "review");
}

export function downloadName(filename: string): string {
  return `${filename.replace(/\.(docx|pdf)$/i, "")} (humanized).docx`;
}

/** The operator may put a corrected file in place of a result: before the delivery, and after it when
 * the customer found a mistake. The rule is mark_corrected() in the database. */
export function canReplaceResult(o: ResultOf): boolean {
  return canDownload(o, true);
}

/** The customer's own document, so the operator can compare the result with it. */
export function canDownloadOriginal(o: Pick<Order, "files_deleted_at" | "delete_requested_at">, isAdmin: boolean): boolean {
  return isAdmin && !o.files_deleted_at && !o.delete_requested_at;
}

export function originalName(o: Pick<Order, "kind" | "filename">): string {
  return o.kind === "text" ? `${o.filename}.txt` : o.filename;
}

/** A signed link that saves the file under `name`. supabase-js can add the name itself, but
 * 2.120 encodes it twice: "Report (humanized)" was saved as "Report %28humanized%29". */
export function downloadUrl(signedUrl: string, name: string): string {
  return `${signedUrl}&download=${encodeURIComponent(name)}`;
}

export function filesDeletedOn(createdAt: string): Date {
  return new Date(Date.parse(createdAt) + RETENTION_DAYS * 86_400_000);
}

export function payBy(createdAt: string): Date {
  return new Date(Date.parse(createdAt) + PAY_DAYS * 86_400_000);
}

/** An unpaid order that is too old for a first payment. Who has paid, or says so, can still give the TrxID. */
export function tooLateToPay(o: Pick<Order, "created_at" | "trx_id" | "trx_rejected_at">, now: Date): boolean {
  return !o.trx_id && !o.trx_rejected_at && now > payBy(o.created_at);
}

export function num(n: number): string {
  return n.toLocaleString("en-US");
}

export function taka(n: number): string {
  return `৳${num(n)}`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DHAKA = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "numeric", year: "numeric", timeZone: "Asia/Dhaka" });

/** "5 Sep 2026" in Dhaka time. Month names are ours: ICU versions differ ("Sep" vs "Sept"). */
export function formatDate(d: string | Date): string {
  const parts = Object.fromEntries(DHAKA.formatToParts(new Date(d)).map((p) => [p.type, p.value]));
  return `${Number(parts.day)} ${MONTHS[Number(parts.month) - 1]} ${parts.year}`;
}

/** Errors travel in the URL as fixed codes, so a crafted link can't put its own text on our pages. */
export const ERRORS = {
  invalid_trx: "Enter the TrxID from your bKash message: 8 to 12 letters and digits.",
  trx_used: "This TrxID is already used on another order.",
  too_late: `An order can be paid within ${PAY_DAYS} days. Please don’t pay for this one, and place a new order.`,
  too_many_trx: "We couldn’t find five TrxIDs from you. Please write to us with your order code, and a person looks for your payment.",
  not_allowed: "This order can’t be changed now. Refresh the page and try again.",
  bad_amount: "Enter a refund between ৳1 and the order price.",
  bad_score: "Enter the score as a number from 0 to 100, or leave it empty.",
  bad_setting: "Check the values: whole numbers above 0, and an 11-digit bKash number starting with 01.",
  bad_queue: "The queue limit can’t be smaller than the largest order.",
} as const;

export type ErrorCode = keyof typeof ERRORS;

export function errorCode(e: { message: string; code?: string }): ErrorCode {
  if (e.code === "23505") return "trx_used";
  return Object.hasOwn(ERRORS, e.message) ? (e.message as ErrorCode) : "not_allowed";
}

export function errorMessage(code: unknown): string | null {
  return typeof code === "string" && Object.hasOwn(ERRORS, code) ? ERRORS[code as ErrorCode] : null;
}
