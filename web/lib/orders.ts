import { isOpen, type Settings } from "@/lib/settings";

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
  price_bdt: number;
  input_path: string;
  output_path: string | null;
  trx_id: string | null;
  trx_rejected_at: string | null;
  score: number | null;
  report: Report | null;
  fail_reason: string | null;
  refund_bdt: number | null;
  created_at: string;
  paid_at: string | null;
  delivered_at: string | null;
  files_deleted_at: string | null;
};

/** What a customer may read of their own order. The database refuses report and fail_reason
 * to customers (they are the operator's); admins read every column through admin_orders(). */
export type CustomerOrder = Omit<Order, "report" | "fail_reason">;

export const CUSTOMER_COLUMNS =
  "id, user_id, email, status, kind, filename, words, price_bdt, input_path, output_path, trx_id, " +
  "trx_rejected_at, score, refund_bdt, created_at, paid_at, delivered_at, files_deleted_at";

export const RETENTION_DAYS = 14;

export function priceBdt(words: number, per1000: number): number {
  return Math.ceil(words / 1000) * per1000;
}

export type Quote = { words: number; price: number } | { error: string };

export function quote(words: number, s: Settings): Quote {
  if (!isOpen(s)) return { error: "Ordering is not open yet. Please try again later." };
  if (words === 0) return { error: "We found no text in this document." };
  if (words > s.max_words) {
    return {
      error: `This document has ${num(words)} words. The limit is ${num(s.max_words)} words per order, so please split it into parts.`,
    };
  }
  return { words, price: priceBdt(words, s.price_per_1000_bdt) };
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
  { id: "review", title: "Ready for review" },
  { id: "failed", title: "Failed" },
  { id: "progress", title: "In progress" },
] as const;

export type QueueId = (typeof QUEUES)[number]["id"];

/** The queue an order waits in, or null: not paid yet, or closed. */
export function queueOf(o: Pick<Order, "status" | "trx_id">): QueueId | null {
  switch (o.status) {
    case "awaiting_payment":
      return o.trx_id ? "payments" : null;
    case "review":
      return "review";
    case "failed":
      return "failed";
    case "paid":
    case "processing":
      return "progress";
    default:
      return null;
  }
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

/** Customers get delivered results; admins also results waiting for review. Never after deletion. */
export function canDownload(o: Pick<Order, "status" | "output_path" | "files_deleted_at">, isAdmin: boolean): boolean {
  if (!o.output_path || o.files_deleted_at) return false;
  return o.status === "delivered" || (isAdmin && o.status === "review");
}

export function downloadName(filename: string): string {
  return `${filename.replace(/\.(docx|pdf)$/i, "")} (humanized).docx`;
}

/** A signed link that saves the result under our name. supabase-js can add the name itself, but
 * 2.120 encodes it twice: "Report (humanized)" was saved as "Report %28humanized%29". */
export function downloadUrl(signedUrl: string, filename: string): string {
  return `${signedUrl}&download=${encodeURIComponent(downloadName(filename))}`;
}

export function filesDeletedOn(createdAt: string): Date {
  return new Date(Date.parse(createdAt) + RETENTION_DAYS * 86_400_000);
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
  not_allowed: "This order can’t be changed now. Refresh the page and try again.",
  bad_amount: "Enter a refund between ৳1 and the order price.",
  bad_setting: "Check the values: whole numbers above 0, and an 11-digit bKash number starting with 01.",
} as const;

export type ErrorCode = keyof typeof ERRORS;

export function errorCode(e: { message: string; code?: string }): ErrorCode {
  if (e.code === "23505") return "trx_used";
  return Object.hasOwn(ERRORS, e.message) ? (e.message as ErrorCode) : "not_allowed";
}

export function errorMessage(code: unknown): string | null {
  return typeof code === "string" && Object.hasOwn(ERRORS, code) ? ERRORS[code as ErrorCode] : null;
}
