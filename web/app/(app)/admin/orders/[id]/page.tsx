import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { deliver, markPaid, refund, rejectPayment, requestDeletion, retry } from "@/app/(app)/admin/actions";
import { SubmitButton } from "@/app/client-ui";
import { Download } from "@/app/icons";
import { ActionButton, Item, LoadingRows, PageHead } from "@/app/ui";
import {
  canDecide,
  canDelete,
  canDownload,
  canDownloadOriginal,
  canReplaceResult,
  engineLabel,
  errorMessage,
  formatDate,
  num,
  orderCode,
  taka,
  type Order,
  type Report,
} from "@/lib/orders";
import { requireAdmin } from "@/lib/auth";
import { createClient } from "@/lib/supabase/server";
import { CorrectResult } from "./correct-result";

export default function AdminOrderPage(props: PageProps<"/admin/orders/[id]">) {
  return (
    <Suspense fallback={<LoadingRows />}>
      <AdminOrder {...props} />
    </Suspense>
  );
}

async function AdminOrder({ params, searchParams }: PageProps<"/admin/orders/[id]">) {
  await requireAdmin();
  const { id } = await params;
  const { error } = await searchParams;
  const { data } = await (await createClient()).rpc("admin_orders").select("*").eq("id", id).maybeSingle();
  if (!data) notFound();
  const order = data as Order;
  const message = errorMessage(error);
  const dash = "–";

  return (
    <div className="space-y-8">
      <PageHead
        trail={
          <>
            <Link href="/admin" className="transition-colors duration-150 hover:text-fg">
              Review
            </Link>{" "}
            / <span className="code">{orderCode(order.id)}</span> · {order.email}
          </>
        }
        title={order.filename}
      />
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      {order.fail_reason && (
        <p role="status" className="error">
          Failed: {order.fail_reason}
        </p>
      )}
      {order.pause_reason && (
        <p role="status" className="notice">
          Paused: {order.pause_reason}. The worker tries again by itself, except when the order’s budget is spent. Retry
          sends it back to the queue with a new budget.
        </p>
      )}
      {(order.files_deleted_at || order.delete_requested_at) && (
        <p role="status" className="notice">
          {order.files_deleted_at
            ? `The files were deleted on ${formatDate(order.files_deleted_at)}.`
            : "The worker deletes the files of this order on its next pass."}
        </p>
      )}
      <dl className="card grid grid-cols-2 p-5 gap-x-6 gap-y-5 sm:grid-cols-4">
        <Item label="Status">
          <span className="inline-block first-letter:uppercase">{order.status.replaceAll("_", " ")}</span>
        </Item>
        <Item label="Words">
          <span className="figure">{num(order.words)}</span>
        </Item>
        <Item label="Price">
          <span className="figure">{taka(order.price_bdt)}</span>
        </Item>
        <Item label="TrxID">
          <span className="code">{order.trx_id ?? dash}</span>
        </Item>
        <Item label="Placed">{formatDate(order.created_at)}</Item>
        <Item label="Paid">{order.paid_at ? formatDate(order.paid_at) : dash}</Item>
        <Item label="Score">
          <span className="figure">{order.score !== null ? `${Number(order.score)}%` : dash}</span>
        </Item>
        <Item label="Refunded">
          <span className="figure">{order.refund_bdt ? taka(order.refund_bdt) : dash}</span>
        </Item>
      </dl>
      <Actions order={order} />
      {order.report && <ReportView report={order.report} />}
    </div>
  );
}

function Actions({ order }: { order: Order }) {
  const back = `/admin/orders/${order.id}`;
  const s = order.status;
  const refundable = s === "paid" || s === "review" || canDecide(order);
  const original = canDownloadOriginal(order, true);
  const anything = (s === "awaiting_payment" && order.trx_id) || canDownload(order, true) || original || refundable;
  return (
    <section className="card space-y-4 p-5" aria-labelledby="actions">
      <h2 id="actions" className="text-[15px]">
        Actions
      </h2>
      {anything && (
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
              <Download />
              Download result
            </a>
          )}
          {original && (
            <a href={`/orders/${order.id}/download?original`} className="btn-quiet">
              <Download />
              Download original
            </a>
          )}
          {s === "review" && (
            <ActionButton action={deliver} id={order.id} back={back}>
              Approve and deliver
            </ActionButton>
          )}
          {canDecide(order) && (
            <ActionButton action={retry} id={order.id} back={back}>
              Retry
            </ActionButton>
          )}
        </div>
      )}
      {canReplaceResult(order) && <CorrectResult id={order.id} />}
      {refundable && (
        <form action={refund} className="space-y-2 border-t border-line pt-4">
          <input type="hidden" name="id" value={order.id} />
          <input type="hidden" name="back" value={back} />
          <label htmlFor="amount" className="block text-sm font-medium text-fg">
            Refund amount, ৳ <span className="text-fg-3">(full price {num(order.price_bdt)})</span>
          </label>
          <div className="flex flex-wrap gap-3">
            <input
              id="amount"
              name="amount"
              type="number"
              inputMode="numeric"
              min={1}
              max={order.price_bdt}
              step={1}
              defaultValue={order.price_bdt}
              required
              className="input figure w-36"
              aria-describedby="refund-note"
            />
            <SubmitButton quiet pending="Saving…">
              Record refund
            </SubmitButton>
          </div>
          <p id="refund-note" className="text-sm text-fg-3">
            Send the money back by bKash first, then record it here. The full price closes the order as refunded, a
            smaller amount as partly refunded. Neither gives the customer a download.
          </p>
        </form>
      )}
      {s === "awaiting_payment" && !order.trx_id && (
        <p className="text-sm text-fg-3">Waiting for the customer’s TrxID.</p>
      )}
      {!anything && s !== "awaiting_payment" && !canDelete(order) && (
        <p className="text-sm text-fg-3">No actions for this order.</p>
      )}
      {canDelete(order) && (
        <details className="border-t border-line pt-4">
          <summary className="cursor-pointer text-sm font-medium text-fg marker:text-fg-3">Delete the files early</summary>
          <div className="mt-3 space-y-3">
            <p className="max-w-[38rem] text-sm text-fg-2">
              Use this when the customer asks. It deletes the document, the result and every copy on the worker PC, and it
              can’t be undone. The order record stays.
              {s === "awaiting_payment" && " Nobody can pay for this order after that."}
            </p>
            <ActionButton action={requestDeletion} id={order.id} back={back} quiet>
              Delete the files for good
            </ActionButton>
          </div>
        </details>
      )}
    </section>
  );
}

function ReportView({ report }: { report: Report }) {
  const th = "px-4 py-2.5 font-normal";
  const td = "px-4 py-3";
  return (
    <section className="space-y-3" aria-labelledby="report">
      <h2 id="report" className="flex flex-wrap items-baseline gap-2 text-[15px]">
        Report
        <span className="text-sm font-normal text-fg-3">
          <span className="figure text-fg">{Number(report.score)}%</span> human overall
        </span>
      </h2>
      <div role="region" aria-label="Scores by chunk" tabIndex={0} className="card overflow-x-auto">
        <table className="w-full min-w-[44rem] text-left text-sm">
          <thead className="bg-muted text-[13px] text-fg-3">
            <tr>
              <th scope="col" className={th}>
                Chunk
              </th>
              <th scope="col" className={`${th} text-right`}>
                Words
              </th>
              <th scope="col" className={`${th} text-right`}>
                Best round
              </th>
              <th scope="col" className={th}>
                Score
              </th>
              <th scope="col" className={th}>
                Target
              </th>
              <th scope="col" className={th}>
                Engine
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {report.chunks.map((c) => (
              <tr key={c.chunk}>
                <td className={`${td} figure text-fg-2`}>{c.chunk}</td>
                <td className={`${td} figure text-right text-fg-2`}>{num(c.words)}</td>
                <td className={`${td} figure text-right text-fg-2`}>{c.best_round}</td>
                <td className={td}>
                  <span className="flex items-center gap-3">
                    <span className="figure w-12 text-fg">{c.score}%</span>
                    <span aria-hidden="true" className="h-1 w-28 rounded-full bg-muted">
                      <span
                        className={`block h-1 rounded-full ${c.below_target ? "bg-warn" : "bg-ok"}`}
                        style={{ width: `${Math.max(0, Math.min(100, c.score))}%` }}
                      />
                    </span>
                  </span>
                </td>
                <td className={td}>{c.below_target ? <span className="text-warn">Below target</span> : <span className="text-fg-3">Met</span>}</td>
                <td className={`${td} text-fg-2`}>{engineLabel(c)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {report.chunks
        .filter((c) => c.checks)
        .map((c) => (
          <details key={c.chunk} className="card px-5 py-3.5" open={c.below_target}>
            <summary className="cursor-pointer font-medium text-fg marker:text-fg-3">
              Things to check: <span className="figure">{c.chunk}</span>
            </summary>
            <pre className="mt-3 font-sans text-sm leading-6 whitespace-pre-wrap text-fg-2">{c.checks}</pre>
          </details>
        ))}
    </section>
  );
}
