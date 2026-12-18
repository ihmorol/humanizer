import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Download } from "@/app/icons";
import { PageHead, StatusBadge } from "@/app/ui";
import { requireUser } from "@/lib/auth";
import { canDownload, CUSTOMER_COLUMNS, formatDate, num, orderCode, taka, type CustomerOrder } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "My orders" };

export default function OrdersPage() {
  return (
    <div className="space-y-8">
      <PageHead
        title="My orders"
        action={
          <Link href="/new" className="btn">
            New order
          </Link>
        }
      />
      <Suspense fallback={<p className="text-fg-3">Loading…</p>}>
        <OrderList />
      </Suspense>
    </div>
  );
}

const ROW =
  "grid gap-x-6 gap-y-2 px-5 py-4 md:grid-cols-[minmax(0,1fr)_7rem_5.5rem_6rem_11rem_7rem] md:items-center";

async function OrderList() {
  const user = await requireUser();
  // Filter by user too: RLS lets an admin read every order, but this page is the admin's own list.
  const { data } = await (await createClient())
    .from("orders")
    .select(CUSTOMER_COLUMNS)
    .eq("user_id", user.id)
    .order("created_at", { ascending: false });
  const orders = (data ?? []) as unknown as CustomerOrder[];
  if (orders.length === 0) {
    return (
      <div className="card flex flex-wrap items-center justify-between gap-4">
        <p className="text-fg-2">No orders yet. Your first one takes a minute to place.</p>
        <Link href="/new" className="btn-quiet">
          Start an order
        </Link>
      </div>
    );
  }
  return (
    <div className="overflow-hidden rounded-(--radius-card) border border-line bg-surface">
      <div aria-hidden="true" className={`${ROW} hidden border-b border-line py-3 text-xs text-fg-3 md:grid`}>
        <span>Order</span>
        <span>Placed</span>
        <span className="text-right">Words</span>
        <span className="text-right">Price</span>
        <span>Status</span>
        <span />
      </div>
      <ul className="divide-y divide-line">
        {orders.map((o) => (
          <li key={o.id} className={`${ROW} transition-colors duration-150 hover:bg-raised/40`}>
            <div className="min-w-0">
              <Link href={`/orders/${o.id}`} className="block truncate text-fg hover:underline">
                {o.filename}
              </Link>
              <span className="figure text-xs text-fg-3">{orderCode(o.id)}</span>
            </div>
            <p className="text-sm text-fg-2">
              <span className="sr-only">Placed </span>
              {formatDate(o.created_at)}
              <span className="text-fg-3 md:hidden">
                {" "}
                · {num(o.words)} words · {taka(o.price_bdt)}
              </span>
            </p>
            <p className="figure hidden text-right text-sm text-fg-2 md:block">
              <span className="sr-only">Words </span>
              {num(o.words)}
            </p>
            <p className="figure hidden text-right text-sm text-fg md:block">
              <span className="sr-only">Price </span>
              {taka(o.price_bdt)}
            </p>
            <div className="flex items-center gap-3">
              <StatusBadge order={o} />
              {o.status === "delivered" && o.score !== null && (
                <span className="figure text-sm text-fg-3">{Number(o.score)}%</span>
              )}
            </div>
            <div className="md:text-right">
              {canDownload(o, false) && (
                <a
                  href={`/orders/${o.id}/download`}
                  className="inline-flex items-center gap-2 text-sm text-accent hover:underline"
                  aria-label={`Download ${o.filename}`}
                >
                  <Download />
                  Download
                </a>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
