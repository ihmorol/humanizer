import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { requireUser } from "@/lib/auth";
import {
  canDownload,
  errorMessage,
  filesDeletedOn,
  formatDate,
  num,
  orderCode,
  statusLabel,
  taka,
  type Order,
} from "@/lib/orders";
import { getSettings } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { Item } from "@/app/ui";
import { submitTrx } from "../actions";

export const metadata: Metadata = { title: "Order" };

export default function OrderPage(props: PageProps<"/orders/[id]">) {
  return (
    <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
      <OrderView {...props} />
    </Suspense>
  );
}

async function OrderView({ params, searchParams }: PageProps<"/orders/[id]">) {
  const { id } = await params;
  const { error } = await searchParams;
  const user = await requireUser();
  const supabase = await createClient();
  const { data } = await supabase.from("orders").select("*").eq("id", id).maybeSingle();
  if (!data) notFound();
  const order = data as Order;
  const message = errorMessage(error);
  const working = ["paid", "processing", "failed", "review"].includes(order.status);

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm text-zinc-600">
          <Link href="/orders">My orders</Link> / <span className="font-mono">{orderCode(order.id)}</span>
        </p>
        <h1 className="mt-1 text-2xl font-semibold break-words">{order.filename}</h1>
      </div>
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      <dl className="card grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Item label="Status">{statusLabel(order)}</Item>
        <Item label="Words">{num(order.words)}</Item>
        <Item label="Price">{taka(order.price_bdt)}</Item>
        <Item label="Placed">{formatDate(order.created_at)}</Item>
      </dl>
      {order.status === "awaiting_payment" && order.user_id === user.id && !order.files_deleted_at && <Payment order={order} />}
      {working && (
        <p className="card text-zinc-700">
          Payment received. We’re humanizing your document and checking every figure and name. Delivery is within 24
          hours of payment.
        </p>
      )}
      {order.status === "delivered" && <Delivered order={order} />}
      {(order.status === "refunded" || order.status === "partially_refunded") && (
        <p className="card text-zinc-700">
          We refunded {taka(order.refund_bdt ?? 0)} to the bKash number you paid from.
        </p>
      )}
      <p className="text-sm text-zinc-600">
        {order.files_deleted_at
          ? "The files for this order have been deleted."
          : `Your files are deleted on ${formatDate(filesDeletedOn(order.created_at))}.`}
      </p>
    </div>
  );
}

async function Payment({ order }: { order: Order }) {
  const s = await getSettings(await createClient());
  return (
    <section className="card space-y-4" aria-labelledby="pay">
      <h2 id="pay" className="text-lg font-semibold">
        Pay with bKash
      </h2>
      <ol className="list-decimal space-y-1 pl-5 text-zinc-700">
        <li>
          In the bKash app, choose Send Money to <strong className="font-mono">{s.bkash_number}</strong>.
        </li>
        <li>
          Send <strong>{taka(order.price_bdt)}</strong> and write{" "}
          <strong className="font-mono">{orderCode(order.id)}</strong> as the reference.
        </li>
        <li>Enter the TrxID from your bKash confirmation below.</li>
      </ol>
      {order.trx_id && (
        <p className="notice">
          We’re checking TrxID <span className="font-mono">{order.trx_id}</span>. Work starts once it’s confirmed.
          Wrong ID? Enter the right one below.
        </p>
      )}
      {!order.trx_id && order.trx_rejected_at && (
        <p className="error">We couldn’t find that payment. Check the TrxID in your bKash message and enter it again.</p>
      )}
      <form action={submitTrx} className="flex flex-wrap gap-2">
        <input type="hidden" name="id" value={order.id} />
        <label htmlFor="trx" className="sr-only">
          bKash TrxID
        </label>
        <input
          id="trx"
          name="trx"
          required
          minLength={8}
          maxLength={12}
          pattern="[A-Za-z0-9]{8,12}"
          autoComplete="off"
          placeholder="TrxID, e.g. 9AB3CD45EF"
          defaultValue={order.trx_id ?? ""}
          className="input max-w-xs font-mono uppercase"
        />
        <button type="submit" className="btn">
          {order.trx_id ? "Update TrxID" : "Submit TrxID"}
        </button>
      </form>
    </section>
  );
}

function Delivered({ order }: { order: Order }) {
  return (
    <section className="card space-y-3" aria-labelledby="ready">
      <h2 id="ready" className="text-lg font-semibold">
        Your document is ready
      </h2>
      {order.score !== null && (
        <p>
          Human score: <strong>{Number(order.score)}%</strong>
        </p>
      )}
      {canDownload(order, false) ? (
        <a href={`/orders/${order.id}/download`} className="btn">
          Download DOCX
        </a>
      ) : (
        <p className="text-zinc-600">The files were deleted on schedule.</p>
      )}
      <p className="text-sm text-zinc-600">Read it through before you use it.</p>
    </section>
  );
}
