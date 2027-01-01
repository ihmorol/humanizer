import Link from "next/link";
import { Suspense, type ReactNode } from "react";
import { ActionButton, LoadingRows, PageHead } from "@/app/ui";
import { dueNote, errorMessage, formatDate, num, orderCode, queueOf, QUEUES, rows, taka, workerNote, type Order, type QueueId } from "@/lib/orders";
import { requireAdmin } from "@/lib/auth";
import { getSettings } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { AutoRefresh } from "../auto-refresh";
import { markPaid, rejectPayment } from "./actions";
import { FindOrder } from "./find-order";

export default function AdminPage({ searchParams }: PageProps<"/admin">) {
  return (
    <Suspense fallback={<LoadingRows />}>
      <Queues searchParams={searchParams} />
    </Suspense>
  );
}

async function Queues({ searchParams }: Pick<PageProps<"/admin">, "searchParams">) {
  await requireAdmin();
  const { error } = await searchParams;
  // admin_orders(): every column (report, fail_reason), admins only. The orders table hides those from customers.
  const supabase = await createClient();
  const [result, seen, { automatic }] = await Promise.all([
    supabase
      .rpc("admin_orders")
      .select("*")
      .in("status", ["awaiting_payment", "paid", "processing", "review", "failed"])
      .order("created_at", { ascending: true }),
    supabase.rpc("admin_worker_seen"),
    getSettings(supabase),
  ]);
  const orders = rows(result) as Order[];
  const message = errorMessage(error);
  const busy = orders.some((o) => o.status === "processing" && !o.pause_reason);
  const worker = seen.error ? null : workerNote(seen.data as string | null, new Date(), busy);

  return (
    <div className="@container space-y-10">
      <AutoRefresh />
      <div className="space-y-3">
        <PageHead
          title="Review"
          description={
            automatic
              ? "Work from the top: payments, then results, then failures."
              : "Work from the top: payments, then the documents to humanize, then the last look before the delivery."
          }
        />
        <p className={`flex items-baseline gap-2 text-sm ${worker && !worker.late ? "text-fg-3" : "text-warn"}`}>
          <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${worker && !worker.late ? "bg-ok" : "bg-warn"}`} />
          <span>
            {worker ? worker.text : "We couldn’t read when the worker last ran."}
            {worker?.late &&
              (automatic
                ? " Check that the worker PC is on and signed in."
                : " It sends the emails and deletes old files, so check that its PC is on.")}
          </span>
        </p>
      </div>
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      <Queue
        id="payments"
        empty="No TrxIDs waiting"
        orders={orders}
        automatic={automatic}
      >
        {(o) => (
          <>
            <Who order={o} />
            <p className="text-sm text-fg-2">
              <span className="figure text-fg">{taka(o.price_bdt)}</span> · TrxID{" "}
              <span className="code text-fg">{o.trx_id}</span>
              {o.trx_rejections > 0 && <span className="text-warn"> · {num(o.trx_rejections)} rejected before</span>}
            </p>
            <div className="flex gap-2 @3xl:justify-end">
              {o.files_deleted_at ? ( // too late to work on it: its page says what is left to do
                <Link href={`/admin/orders/${o.id}`} className="btn-quiet">
                  Open
                </Link>
              ) : (
                <>
                  <ActionButton action={markPaid} id={o.id} back="/admin" trx={o.trx_id ?? ""}>
                    Mark paid
                  </ActionButton>
                  <ActionButton action={rejectPayment} id={o.id} back="/admin" trx={o.trx_id ?? ""} quiet>
                    Reject
                  </ActionButton>
                </>
              )}
            </div>
          </>
        )}
      </Queue>
      {!automatic && (
        <Queue id="work" empty="No paid documents waiting" orders={orders} automatic={automatic}>
          {(o) => (
            <>
              <Who order={o} />
              <p className="text-sm text-fg-2">
                <span className="figure">{num(o.words)}</span> words
              </p>
              <div className="@3xl:text-right">
                <Link href={`/admin/orders/${o.id}`} className="btn">
                  Open
                </Link>
              </div>
            </>
          )}
        </Queue>
      )}
      <Queue id="review" empty="Nothing to review" orders={orders} automatic={automatic}>
        {(o) => (
          <>
            <Who order={o} />
            <p className="text-sm text-fg-2">
              <span className="figure">{num(o.words)}</span> words ·{" "}
              {o.score !== null ? <span className="figure text-fg">{Number(o.score)}%</span> : "no score"}
              {belowTarget(o) > 0 && <span className="text-warn"> · {belowTarget(o)} below target</span>}
            </p>
            <div className="@3xl:text-right">
              <Link href={`/admin/orders/${o.id}`} className="btn-quiet">
                Review
              </Link>
            </div>
          </>
        )}
      </Queue>
      <Queue id="failed" empty="Nothing failed or paused" orders={orders} automatic={automatic}>
        {(o) => (
          <>
            <Who order={o} />
            {o.pause_reason ? (
              <p className="text-sm wrap-anywhere text-warn">Paused: {o.pause_reason}</p>
            ) : o.status === "processing" ? (
              <p className="text-sm text-warn">The worker stops with it. In a few minutes you can finish it by hand.</p>
            ) : (
              <p className="text-sm wrap-anywhere text-bad">Failed: {o.fail_reason ?? "no reason given"}</p>
            )}
            <div className="@3xl:text-right">
              <Link href={`/admin/orders/${o.id}`} className="btn-quiet">
                Open
              </Link>
            </div>
          </>
        )}
      </Queue>
      {automatic && (
        <Queue id="progress" empty="Nothing queued" orders={orders} automatic={automatic}>
          {(o) => (
            <>
              <Who order={o} />
              <p className="text-sm text-fg-2">{o.status === "paid" ? "Waiting for the worker" : "Processing"}</p>
            </>
          )}
        </Queue>
      )}
      <FindOrder />
    </div>
  );
}

function belowTarget(o: Order): number {
  return o.report?.chunks.filter((c) => c.below_target).length ?? 0;
}

function Who({ order }: { order: Order }) {
  const due = dueNote(order.paid_at, new Date());
  return (
    <div className="min-w-0">
      <Link href={`/admin/orders/${order.id}`} className="code font-medium text-fg hover:underline">
        {orderCode(order.id)}
      </Link>
      {due && <span className={`ml-2.5 text-sm ${due.late ? "font-medium text-bad" : "text-fg-3"}`}>{due.text}</span>}
      <p className="truncate text-sm text-fg-3">
        {order.email} · {formatDate(order.created_at)}
      </p>
    </div>
  );
}

function Queue({
  id,
  empty,
  orders: all,
  automatic,
  children,
}: {
  id: QueueId;
  empty: string;
  orders: Order[];
  automatic: boolean;
  children: (o: Order) => ReactNode;
}) {
  const orders = all.filter((o) => queueOf(o, automatic) === id);
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-16 space-y-2.5">
      <h2 id={`${id}-title`} className="flex items-baseline gap-2 text-[15px]">
        {QUEUES.find((q) => q.id === id)?.title}
        <span className="figure text-sm font-normal text-fg-3">{orders.length}</span>
      </h2>
      {orders.length === 0 ? (
        <p className="rounded-(--radius-card) border border-dashed border-line-strong px-4 py-3.5 text-sm text-fg-3">{empty}</p>
      ) : (
        <ul className="card divide-y divide-line overflow-hidden">
          {orders.map((o) => (
            <li
              key={o.id}
              className="grid gap-x-6 gap-y-3 px-4 py-3.5 @3xl:grid-cols-[minmax(0,20rem)_minmax(0,1fr)_auto] @3xl:items-center"
            >
              {children(o)}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
