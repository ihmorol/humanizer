import Link from "next/link";
import { Suspense, type ReactNode } from "react";
import { ActionButton, PageHead } from "@/app/ui";
import { errorMessage, formatDate, num, orderCode, taka, type Order } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";
import { markPaid, rejectPayment } from "./actions";

export default function AdminPage({ searchParams }: PageProps<"/admin">) {
  return (
    <Suspense fallback={<p className="text-fg-3">Loading…</p>}>
      <Queues searchParams={searchParams} />
    </Suspense>
  );
}

async function Queues({ searchParams }: Pick<PageProps<"/admin">, "searchParams">) {
  const { error } = await searchParams;
  // admin_orders(): every column (report, fail_reason), admins only. The orders table hides those from customers.
  const { data } = await (await createClient())
    .rpc("admin_orders")
    .select("*")
    .in("status", ["awaiting_payment", "paid", "processing", "review", "failed"])
    .order("created_at", { ascending: true });
  const orders = (data ?? []) as Order[];
  const message = errorMessage(error);

  return (
    <div className="space-y-12">
      <PageHead title="Queues" />
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      <Queue
        title="Payments to check"
        empty="No TrxIDs waiting"
        orders={orders.filter((o) => o.status === "awaiting_payment" && o.trx_id)}
      >
        {(o) => (
          <>
            <Who order={o} />
            <p className="text-sm text-fg-2">
              <span className="figure text-fg">{taka(o.price_bdt)}</span> · TrxID{" "}
              <span className="figure text-fg">{o.trx_id}</span>
            </p>
            <div className="flex gap-2 md:justify-end">
              <ActionButton action={markPaid} id={o.id} back="/admin" trx={o.trx_id ?? ""}>
                Mark paid
              </ActionButton>
              <ActionButton action={rejectPayment} id={o.id} back="/admin" trx={o.trx_id ?? ""} quiet>
                Reject
              </ActionButton>
            </div>
          </>
        )}
      </Queue>
      <Queue title="Ready for review" empty="Nothing to review" orders={orders.filter((o) => o.status === "review")}>
        {(o) => (
          <>
            <Who order={o} />
            <p className="text-sm text-fg-2">
              <span className="figure">{num(o.words)}</span> words ·{" "}
              {o.score !== null ? <span className="figure text-fg">{Number(o.score)}%</span> : "no score"}
              {belowTarget(o) > 0 && <span className="text-warn"> · {belowTarget(o)} below target</span>}
            </p>
            <div className="md:text-right">
              <Link href={`/admin/orders/${o.id}`} className="btn-quiet">
                Review
              </Link>
            </div>
          </>
        )}
      </Queue>
      <Queue title="Failed" empty="No failures" orders={orders.filter((o) => o.status === "failed")}>
        {(o) => (
          <>
            <Who order={o} />
            <p className="text-sm text-bad-text">{o.fail_reason ?? "No reason given"}</p>
            <div className="md:text-right">
              <Link href={`/admin/orders/${o.id}`} className="btn-quiet">
                Open
              </Link>
            </div>
          </>
        )}
      </Queue>
      <Queue
        title="In progress"
        empty="Nothing queued"
        orders={orders.filter((o) => o.status === "paid" || o.status === "processing")}
      >
        {(o) => (
          <>
            <Who order={o} />
            <p className="text-sm text-fg-2">{o.status === "paid" ? "Waiting for the worker" : "Processing"}</p>
            <span />
          </>
        )}
      </Queue>
    </div>
  );
}

function belowTarget(o: Order): number {
  return o.report?.chunks.filter((c) => c.below_target).length ?? 0;
}

function Who({ order }: { order: Order }) {
  return (
    <div className="min-w-0">
      <Link href={`/admin/orders/${order.id}`} className="figure text-fg hover:underline">
        {orderCode(order.id)}
      </Link>
      <p className="truncate text-sm text-fg-3">
        {order.email} · {formatDate(order.created_at)}
      </p>
    </div>
  );
}

function Queue({
  title,
  empty,
  orders,
  children,
}: {
  title: string;
  empty: string;
  orders: Order[];
  children: (o: Order) => ReactNode;
}) {
  return (
    <section className="space-y-3">
      <h2 className="flex items-baseline gap-3 text-lg">
        {title}
        <span className="figure text-sm text-fg-3">{orders.length}</span>
      </h2>
      {orders.length === 0 ? (
        <p className="rounded-(--radius-card) border border-line px-5 py-4 text-sm text-fg-3">{empty}</p>
      ) : (
        <ul className="divide-y divide-line overflow-hidden rounded-(--radius-card) border border-line bg-surface">
          {orders.map((o) => (
            <li
              key={o.id}
              className="grid gap-x-6 gap-y-3 px-5 py-4 md:grid-cols-[minmax(0,16rem)_minmax(0,1fr)_auto] md:items-center"
            >
              {children(o)}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
