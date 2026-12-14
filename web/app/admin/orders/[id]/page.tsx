import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { canDownload, errorMessage, formatDate, num, orderCode, taka, type Order, type Report } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";
import { deliver, markPaid, refund, rejectPayment, retry } from "@/app/admin/actions";
import { ActionButton, Item } from "@/app/ui";

export default function AdminOrderPage(props: PageProps<"/admin/orders/[id]">) {
  return (
    <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
      <AdminOrder {...props} />
    </Suspense>
  );
}

async function AdminOrder({ params, searchParams }: PageProps<"/admin/orders/[id]">) {
  const { id } = await params;
  const { error } = await searchParams;
  const { data } = await (await createClient()).from("orders").select("*").eq("id", id).maybeSingle();
  if (!data) notFound();
  const order = data as Order;
  const message = errorMessage(error);
  const dash = "–";

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm text-zinc-600">
          <Link href="/admin">Queues</Link> / <span className="font-mono">{orderCode(order.id)}</span>
        </p>
        <h1 className="mt-1 text-2xl font-semibold break-words">{order.filename}</h1>
        <p className="text-sm text-zinc-600">{order.email}</p>
      </div>
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      <dl className="card grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Item label="Status">{order.status}</Item>
        <Item label="Words">{num(order.words)}</Item>
        <Item label="Price">{taka(order.price_bdt)}</Item>
        <Item label="TrxID">
          <span className="font-mono">{order.trx_id ?? dash}</span>
        </Item>
        <Item label="Placed">{formatDate(order.created_at)}</Item>
        <Item label="Paid">{order.paid_at ? formatDate(order.paid_at) : dash}</Item>
        <Item label="Score">{order.score !== null ? `${Number(order.score)}%` : dash}</Item>
        <Item label="Refunded">{order.refund_bdt ? taka(order.refund_bdt) : dash}</Item>
      </dl>
      {order.fail_reason && <p className="error">Failed: {order.fail_reason}</p>}
      <Actions order={order} />
      {order.report && <ReportView report={order.report} />}
    </div>
  );
}

function Actions({ order }: { order: Order }) {
  const back = `/admin/orders/${order.id}`;
  const s = order.status;
  const refundable = s === "paid" || s === "review" || s === "failed";
  return (
    <section className="card space-y-4" aria-labelledby="actions">
      <h2 id="actions" className="text-lg font-semibold">
        Actions
      </h2>
      <div className="flex flex-wrap items-end gap-3">
        {s === "awaiting_payment" && order.trx_id && (
          <>
            <ActionButton action={markPaid} id={order.id} back={back} trx={order.trx_id ?? ""}>
              Mark paid
            </ActionButton>
            <ActionButton action={rejectPayment} id={order.id} back={back} trx={order.trx_id ?? ""} quiet>
              Reject TrxID
            </ActionButton>
          </>
        )}
        {canDownload(order, true) && (
          <a href={`/orders/${order.id}/download`} className="btn-quiet">
            Download result
          </a>
        )}
        {s === "review" && (
          <ActionButton action={deliver} id={order.id} back={back}>
            Deliver
          </ActionButton>
        )}
        {s === "failed" && (
          <ActionButton action={retry} id={order.id} back={back}>
            Retry
          </ActionButton>
        )}
        {refundable && (
          <form action={refund} className="flex items-end gap-2">
            <input type="hidden" name="id" value={order.id} />
            <input type="hidden" name="back" value={back} />
            <div>
              <label htmlFor="amount" className="block text-xs text-zinc-600">
                Refund, ৳ (full: {order.price_bdt})
              </label>
              <input
                id="amount"
                name="amount"
                type="number"
                min={1}
                max={order.price_bdt}
                step={1}
                defaultValue={order.price_bdt}
                required
                className="input w-32"
              />
            </div>
            <button type="submit" className="btn-quiet">
              Record refund
            </button>
          </form>
        )}
      </div>
      {s === "awaiting_payment" && !order.trx_id && (
        <p className="text-sm text-zinc-600">Waiting for the customer’s TrxID.</p>
      )}
      {refundable && (
        <p className="text-sm text-zinc-600">
          Send the money back by bKash first, then record it here. The full price closes the order as refunded, a
          smaller amount as partly refunded. Neither gives the customer a download.
        </p>
      )}
    </section>
  );
}

function ReportView({ report }: { report: Report }) {
  const th = "px-4 py-3 font-medium";
  const td = "px-4 py-3";
  return (
    <section className="space-y-3" aria-labelledby="report">
      <h2 id="report" className="text-lg font-semibold">
        Report: {Number(report.score)}% human overall
      </h2>
      <div className="card overflow-x-auto p-0">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-zinc-200 text-zinc-600">
            <tr>
              <th scope="col" className={th}>Chunk</th>
              <th scope="col" className={th}>Words</th>
              <th scope="col" className={th}>Best round</th>
              <th scope="col" className={th}>Score</th>
              <th scope="col" className={th}>Target</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100">
            {report.chunks.map((c) => (
              <tr key={c.chunk} className={c.below_target ? "bg-amber-50" : undefined}>
                <td className={`${td} font-mono`}>{c.chunk}</td>
                <td className={td}>{num(c.words)}</td>
                <td className={td}>{c.best_round}</td>
                <td className={td}>{c.score}%</td>
                <td className={td}>{c.below_target ? <strong className="text-amber-800">Below target</strong> : "Met"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {report.chunks
        .filter((c) => c.checks)
        .map((c) => (
          <details key={c.chunk} className="card" open={c.below_target}>
            <summary className="cursor-pointer font-medium">Things to check: {c.chunk}</summary>
            <pre className="mt-3 font-sans text-sm whitespace-pre-wrap text-zinc-700">{c.checks}</pre>
          </details>
        ))}
    </section>
  );
}
