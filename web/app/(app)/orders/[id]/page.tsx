import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { CopyButton, SubmitButton } from "@/app/client-ui";
import { Download } from "@/app/icons";
import { Approved, LoadingRows, PageHead, StatusBadge, StatusTrack } from "@/app/ui";
import { requireUser } from "@/lib/auth";
import {
  canDownload,
  changesByItself,
  CUSTOMER_COLUMNS,
  errorMessage,
  filesDeletedOn,
  formatDate,
  holdReason,
  keptNote,
  num,
  orderCode,
  PAY_DAYS,
  payBy,
  RETENTION_DAYS,
  taka,
  tooLateToPay,
  type CustomerOrder,
} from "@/lib/orders";
import { getSettings } from "@/lib/settings";
import { mailLink, SITE } from "@/lib/site";
import { queuedWords } from "@/lib/supabase/admin";
import { createClient } from "@/lib/supabase/server";
import { AutoRefresh } from "../../auto-refresh";
import { submitTrx } from "../actions";

export const metadata: Metadata = { title: "Order" };

export default function OrderPage(props: PageProps<"/orders/[id]">) {
  return (
    <Suspense fallback={<LoadingRows />}>
      <OrderView {...props} />
    </Suspense>
  );
}

async function OrderView({ params, searchParams }: PageProps<"/orders/[id]">) {
  const { id } = await params;
  const { error } = await searchParams;
  const user = await requireUser();
  const supabase = await createClient();
  const { data } = await supabase.from("orders").select(CUSTOMER_COLUMNS).eq("id", id).maybeSingle();
  if (!data) notFound();
  const order = data as unknown as CustomerOrder;
  const message = errorMessage(error);
  const working = ["paid", "processing", "failed", "review"].includes(order.status);
  const refunded = order.status === "refunded" || order.status === "partially_refunded";
  const deleting = order.files_deleted_at !== null || order.delete_requested_at !== null;

  return (
    <div className="space-y-8">
      {changesByItself(order) && <AutoRefresh />}
      <PageHead
        trail={
          <>
            <Link href="/orders" className="transition-colors duration-150 hover:text-fg">
              My orders
            </Link>{" "}
            / <span className="code">{orderCode(order.id)}</span>
          </>
        }
        title={order.filename}
      />
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_16rem]">
        <div className="space-y-4">
          {!refunded && (
            <section aria-label="Progress" className="card p-5 sm:p-6">
              <StatusTrack status={order.status} />
            </section>
          )}
          {order.status === "awaiting_payment" && order.user_id === user.id && !deleting && (
            <Payment order={order} />
          )}
          {working && (
            <section className="card space-y-1.5 p-5 sm:p-6" aria-labelledby="working">
              <h2 id="working" className="text-[17px] tracking-[-0.01em]">
                Payment received
              </h2>
              <p className="max-w-[38rem] text-fg-2">
                We’re humanizing your document and checking every figure and name against your original. Delivery is
                within 24 hours of payment.
              </p>
            </section>
          )}
          {(order.status === "delivered" || (refunded && canDownload(order, false))) && <Delivered order={order} />}
          {refunded && (
            <section className="card space-y-3 p-5 sm:p-6">
              <StatusBadge order={order} />
              <p className="text-fg-2">
                We refunded <span className="figure font-semibold text-fg">{taka(order.refund_bdt ?? 0)}</span> to the
                bKash number you paid from.
              </p>
            </section>
          )}
        </div>

        <aside aria-label="Order summary" className="text-sm">
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2.5 card px-5 py-4">
            <dt className="text-fg-3">Order code</dt>
            <dd className="code text-right font-medium">{orderCode(order.id)}</dd>
            <dt className="text-fg-3">Words</dt>
            <dd className="figure text-right font-medium">{num(order.words)}</dd>
            <dt className="text-fg-3">Price</dt>
            <dd className="figure text-right font-medium">{taka(order.price_bdt)}</dd>
            <dt className="text-fg-3">Placed</dt>
            <dd className="text-right font-medium">{formatDate(order.created_at)}</dd>
          </dl>
          <p className="px-1 pt-3 text-fg-3">
            {order.files_deleted_at
              ? "The files for this order have been deleted."
              : deleting
                ? "The files for this order are being deleted, as you asked."
                : `Your files are deleted on ${formatDate(filesDeletedOn(order.created_at))}.`}
          </p>
          <p className="px-1 pt-2 text-fg-3">
            A question about this order? <WriteToUs order={order} />.
          </p>
        </aside>
      </div>
    </div>
  );
}

/** Opens an email to us with the order code in the subject. */
function WriteToUs({ order }: { order: CustomerOrder }) {
  return (
    <a href={mailLink(SITE.contact, `Order ${orderCode(order.id)}`) ?? "/contact"} className="link">
      Write to us
    </a>
  );
}

function PayField({
  label,
  value,
  copy,
  copyLabel,
  code,
}: {
  label: string;
  value: string;
  copy: string;
  copyLabel: string;
  code?: boolean;
}) {
  return (
    <div className="rounded-(--radius-control) bg-tint py-2 pr-2 pl-3.5">
      <dt className="label">{label}</dt>
      <dd className="flex items-center justify-between gap-3">
        <span className={`${code ? "code" : "figure"} text-[17px] font-semibold whitespace-nowrap text-fg`}>{value}</span>
        <CopyButton value={copy} label={copyLabel} />
      </dd>
    </div>
  );
}

async function Payment({ order }: { order: CustomerOrder }) {
  const [s, queued] = await Promise.all([createClient().then(getSettings), queuedWords()]);
  if (tooLateToPay(order, new Date())) {
    return (
      <section className="card space-y-4 p-5 sm:p-6" aria-labelledby="pay">
        <h2 id="pay" className="text-[17px] tracking-[-0.01em]">
          Please don’t pay for this order any more
        </h2>
        <p className="max-w-[38rem] text-fg-2">
          An order can be paid within {PAY_DAYS} days. The files are deleted after {RETENTION_DAYS} days, so there would
          be too little time for the work. Send the document again as a new order. If you have already paid,{" "}
          <WriteToUs order={order} /> with the TrxID.
        </p>
        <Link href="/new" className="btn">
          New order
        </Link>
      </section>
    );
  }
  const code = orderCode(order.id);
  const waiting = Boolean(order.trx_id || order.trx_rejected_at); // they have paid, or say so
  const kept = waiting ? null : keptNote(order);
  const hold = waiting ? null : holdReason(order.words, s, queued);
  if (hold) {
    return (
      <section className="card space-y-5 p-5 sm:p-6" aria-labelledby="pay">
        <div className="space-y-2">
          <h2 id="pay" className="text-[17px] tracking-[-0.01em]">
            Please don’t pay yet
          </h2>
          <p className="max-w-[38rem] text-fg-2">
            {hold} Your order and its price stay as they are. Open this page again later, and the bKash number will
            show here when we can start.
          </p>
        </div>
        <TrxForm order={order} label="Already paid? Enter the TrxID from your bKash confirmation" />
      </section>
    );
  }
  return (
    <section className="card space-y-5 p-5 sm:p-6" aria-labelledby="pay">
      <div className="space-y-2">
        <h2 id="pay" className="text-[17px] tracking-[-0.01em]">
          Pay with bKash
        </h2>
        <p className="text-fg-2">
          In the bKash app, choose Send Money. Send the amount to this number and write the order code as the
          reference.{!waiting && ` Please pay by ${formatDate(payBy(order.created_at))}.`}
        </p>
      </div>
      {kept && <p className="notice">{kept}</p>}
      <div className="@container">
        <dl className="grid gap-3 @lg:grid-cols-[1.35fr_1fr_1.1fr]">
          <PayField label="Send Money to" value={s.bkash_number} copy={s.bkash_number} copyLabel="bKash number" />
          <PayField label="Amount" value={taka(order.price_bdt)} copy={String(order.price_bdt)} copyLabel="amount" />
          <PayField label="Reference" value={code} copy={code} copyLabel="order code" code />
        </dl>
      </div>
      {order.trx_id && (
        <p role="status" className="notice">
          We’re checking TrxID <span className="code text-fg">{order.trx_id}</span>. Work starts once it’s
          confirmed. Wrong ID? Enter the right one below.
        </p>
      )}
      {!order.trx_id && order.trx_rejected_at && (
        <p role="alert" className="error">
          We couldn’t find that payment. Check the TrxID in your bKash message and enter it again.
        </p>
      )}
      <TrxForm order={order} label="TrxID from your bKash confirmation" />
    </section>
  );
}

function TrxForm({ order, label }: { order: CustomerOrder; label: string }) {
  return (
    <form action={submitTrx} className="space-y-2 border-t border-line pt-5">
      <input type="hidden" name="id" value={order.id} />
      <label htmlFor="trx" className="block text-sm font-medium text-fg">
        {label}
      </label>
      <div className="flex flex-wrap gap-3">
        <input
          id="trx"
          name="trx"
          required
          minLength={8}
          maxLength={12}
          pattern="[A-Za-z0-9]{8,12}"
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          placeholder="9AB3CD45EF"
          defaultValue={order.trx_id ?? ""}
          className="input code max-w-xs uppercase"
        />
        <SubmitButton pending="Sending…">{order.trx_id ? "Update TrxID" : "Submit TrxID"}</SubmitButton>
      </div>
    </form>
  );
}

function Delivered({ order }: { order: CustomerOrder }) {
  // A correction before the delivery is ours to know. After it, the customer may still have the earlier file.
  const { corrected_at, delivered_at } = order;
  const corrected = corrected_at && delivered_at && corrected_at > delivered_at ? corrected_at : null;
  return (
    <section className="card space-y-5 p-5 sm:p-6" aria-labelledby="ready">
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div className="flex items-center gap-4">
          <Approved size={40} />
          <div>
            <h2 id="ready" className="text-[17px] tracking-[-0.01em]">
              Your document is ready
            </h2>
            <p className="text-fg-3">
              Approved by a person
              {corrected && `. We corrected it on ${formatDate(corrected)}, so please use the new file.`}
            </p>
          </div>
        </div>
        {order.score !== null && (
          <div className="sm:text-right">
            <p className="figure text-[34px] leading-none font-semibold tracking-[-0.03em] text-fg">{Number(order.score)}%</p>
            <p className="mt-1 text-sm text-fg-3">human score</p>
          </div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3 border-t border-line pt-5">
        {canDownload(order, false) ? (
          <a href={`/orders/${order.id}/download`} className="btn">
            <Download />
            Download DOCX
          </a>
        ) : (
          <p className="text-fg-2">
            {order.files_deleted_at
              ? "The files have been deleted."
              : order.delete_requested_at
                ? "The files are being deleted, as you asked."
                : "Your file isn’t available right now. Please contact us."}
          </p>
        )}
        <p className="text-sm text-fg-3">Read it through before you use it.</p>
      </div>
    </section>
  );
}
