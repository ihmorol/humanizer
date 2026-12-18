import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { CopyButton, SubmitButton } from "@/app/client-ui";
import { Download } from "@/app/icons";
import { ApprovalMark, Item, PageHead, StatusBadge, StatusTrack } from "@/app/ui";
import { requireUser } from "@/lib/auth";
import {
  canDownload,
  CUSTOMER_COLUMNS,
  errorMessage,
  filesDeletedOn,
  formatDate,
  num,
  orderCode,
  taka,
  type CustomerOrder,
} from "@/lib/orders";
import { getSettings } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { submitTrx } from "../actions";

export const metadata: Metadata = { title: "Order" };

export default function OrderPage(props: PageProps<"/orders/[id]">) {
  return (
    <Suspense fallback={<p className="text-fg-3">Loading…</p>}>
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

  return (
    <div className="max-w-3xl space-y-8">
      <PageHead
        trail={
          <>
            <Link href="/orders" className="transition-colors duration-150 hover:text-fg">
              My orders
            </Link>{" "}
            / <span className="figure">{orderCode(order.id)}</span>
          </>
        }
        title={order.filename}
      />
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}

      <section aria-label="Order summary" className="card space-y-6">
        {refunded ? <StatusBadge order={order} /> : <StatusTrack status={order.status} />}
        <dl className="grid grid-cols-2 gap-x-6 gap-y-5 border-t border-line pt-5 sm:grid-cols-4">
          <Item label="Words">
            <span className="figure">{num(order.words)}</span>
          </Item>
          <Item label="Price">
            <span className="figure">{taka(order.price_bdt)}</span>
          </Item>
          <Item label="Placed">{formatDate(order.created_at)}</Item>
          <Item label="Order code">
            <span className="figure">{orderCode(order.id)}</span>
          </Item>
        </dl>
      </section>

      {order.status === "awaiting_payment" && order.user_id === user.id && !order.files_deleted_at && (
        <Payment order={order} />
      )}
      {working && (
        <p className="card leading-7 text-fg-2">
          Payment received. We’re humanizing your document and checking every figure and name against your original.
          Delivery is within 24 hours of payment.
        </p>
      )}
      {order.status === "delivered" && <Delivered order={order} />}
      {refunded && (
        <p className="card text-fg-2">
          We refunded <span className="figure text-fg">{taka(order.refund_bdt ?? 0)}</span> to the bKash number you
          paid from.
        </p>
      )}
      <p className="text-sm text-fg-3">
        {order.files_deleted_at
          ? "The files for this order have been deleted."
          : `Your files are deleted on ${formatDate(filesDeletedOn(order.created_at))}.`}
      </p>
    </div>
  );
}

function PayField({ label, value, copy, copyLabel }: { label: string; value: string; copy: string; copyLabel: string }) {
  return (
    <div className="rounded-(--radius-control) border border-line bg-sunken py-2 pr-2 pl-4">
      <dt className="label">{label}</dt>
      <dd className="flex items-center justify-between gap-3">
        <span className="figure min-w-0 truncate text-[17px] text-fg">{value}</span>
        <CopyButton value={copy} label={copyLabel} />
      </dd>
    </div>
  );
}

async function Payment({ order }: { order: CustomerOrder }) {
  const s = await getSettings(await createClient());
  const code = orderCode(order.id);
  return (
    <section className="card space-y-6" aria-labelledby="pay">
      <div className="space-y-2">
        <h2 id="pay" className="text-lg">
          Pay with bKash
        </h2>
        <p className="text-sm leading-6 text-fg-2">
          In the bKash app, choose Send Money. Send the amount to this number and write the order code as the
          reference.
        </p>
      </div>
      <dl className="grid gap-3 sm:grid-cols-3">
        <PayField label="Send Money to" value={s.bkash_number} copy={s.bkash_number} copyLabel="bKash number" />
        <PayField label="Amount" value={taka(order.price_bdt)} copy={String(order.price_bdt)} copyLabel="amount" />
        <PayField label="Reference" value={code} copy={code} copyLabel="order code" />
      </dl>
      {order.trx_id && (
        <p role="status" className="notice">
          We’re checking TrxID <span className="figure text-fg">{order.trx_id}</span>. Work starts once it’s
          confirmed. Wrong ID? Enter the right one below.
        </p>
      )}
      {!order.trx_id && order.trx_rejected_at && (
        <p role="alert" className="error">
          We couldn’t find that payment. Check the TrxID in your bKash message and enter it again.
        </p>
      )}
      <form action={submitTrx} className="space-y-2 border-t border-line pt-5">
        <input type="hidden" name="id" value={order.id} />
        <label htmlFor="trx" className="block text-sm text-fg">
          TrxID from your bKash confirmation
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
            className="input figure max-w-xs uppercase"
          />
          <SubmitButton pending="Sending…">{order.trx_id ? "Update TrxID" : "Submit TrxID"}</SubmitButton>
        </div>
      </form>
    </section>
  );
}

function Delivered({ order }: { order: CustomerOrder }) {
  return (
    <section className="card space-y-6" aria-labelledby="ready">
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div className="space-y-2">
          <h2 id="ready" className="text-lg">
            Your document is ready
          </h2>
          <ApprovalMark />
        </div>
        {order.score !== null && (
          <div className="text-right">
            <p className="figure text-[32px] leading-none text-fg">{Number(order.score)}%</p>
            <p className="mt-1 text-xs text-fg-3">human score</p>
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
              ? "The files were deleted on schedule."
              : "Your file isn’t available right now. Please contact us."}
          </p>
        )}
        <p className="text-sm text-fg-3">Read it through before you use it.</p>
      </div>
    </section>
  );
}
