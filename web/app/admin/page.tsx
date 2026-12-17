import Link from "next/link";
import { Suspense, type ReactNode } from "react";
import { errorMessage, num, orderCode, taka, type Order } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";
import { ActionButton } from "@/app/ui";
import { markPaid, rejectPayment } from "./actions";

export default function AdminPage({ searchParams }: PageProps<"/admin">) {
  return (
    <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
      <Queues searchParams={searchParams} />
    </Suspense>
  );
}

async function Queues({ searchParams }: Pick<PageProps<"/admin">, "searchParams">) {
  const { error } = await searchParams;
  const { data } = await (await createClient())
    .from("orders")
    .select("*")
    .in("status", ["awaiting_payment", "paid", "processing", "review", "failed"])
    .order("created_at", { ascending: true });
  const orders = (data ?? []) as Order[];
  const message = errorMessage(error);

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-semibold">Queues</h1>
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      <Queue
        title="Payments to check"
        empty="No TrxIDs waiting."
        orders={orders.filter((o) => o.status === "awaiting_payment" && o.trx_id)}
      >
        {(o) => (
          <>
            <span>
              <OrderLink order={o} /> · {o.email} · {taka(o.price_bdt)} · TrxID{" "}
              <span className="font-mono">{o.trx_id}</span>
            </span>
            <span className="flex gap-2">
              <ActionButton action={markPaid} id={o.id} back="/admin" trx={o.trx_id ?? ""}>
                Mark paid
              </ActionButton>
              <ActionButton action={rejectPayment} id={o.id} back="/admin" trx={o.trx_id ?? ""} quiet>
                Reject
              </ActionButton>
            </span>
          </>
        )}
      </Queue>
      <Queue title="Ready for review" empty="Nothing to review." orders={orders.filter((o) => o.status === "review")}>
        {(o) => (
          <>
            <span>
              <OrderLink order={o} /> · {o.email} · {num(o.words)} words · {o.score !== null ? `${Number(o.score)}%` : "no score"}
              {belowTarget(o) > 0 && <strong className="text-amber-800"> · {belowTarget(o)} below target</strong>}
            </span>
            <Link href={`/admin/orders/${o.id}`} className="btn-quiet">
              Review
            </Link>
          </>
        )}
      </Queue>
      <Queue title="Failed" empty="No failures." orders={orders.filter((o) => o.status === "failed")}>
        {(o) => (
          <>
            <span>
              <OrderLink order={o} /> · {o.email} · <span className="text-red-800">{o.fail_reason ?? "no reason given"}</span>
            </span>
            <Link href={`/admin/orders/${o.id}`} className="btn-quiet">
              Open
            </Link>
          </>
        )}
      </Queue>
      <Queue
        title="In progress"
        empty="Nothing queued."
        orders={orders.filter((o) => o.status === "paid" || o.status === "processing")}
      >
        {(o) => (
          <span>
            <OrderLink order={o} /> · {o.email} · {o.status === "paid" ? "waiting for the worker" : "processing"}
          </span>
        )}
      </Queue>
    </div>
  );
}

function belowTarget(o: Order): number {
  return o.report?.chunks.filter((c) => c.below_target).length ?? 0;
}

function OrderLink({ order }: { order: Order }) {
  return (
    <Link href={`/admin/orders/${order.id}`} className="font-mono font-medium hover:underline">
      {orderCode(order.id)}
    </Link>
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
      <h2 className="text-lg font-semibold">
        {title} <span className="font-normal text-zinc-500">({orders.length})</span>
      </h2>
      {orders.length === 0 ? (
        <p className="text-sm text-zinc-600">{empty}</p>
      ) : (
        <ul className="card divide-y divide-zinc-100 p-0">
          {orders.map((o) => (
            <li key={o.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm">
              {children(o)}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
