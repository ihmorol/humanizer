import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Download } from "@/app/icons";
import { LoadingRows, PageHead, StatusBadge } from "@/app/ui";
import { requireUser } from "@/lib/auth";
import { canDownload, changesByItself, CUSTOMER_COLUMNS, formatDate, num, orderCode, rows, taka, type CustomerOrder } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";
import { AutoRefresh } from "../auto-refresh";

export const metadata: Metadata = { title: "My orders" };

export default function OrdersPage() {
  return (
    <div className="space-y-8">
      <PageHead
        title="My orders"
        description="Open an order to pay, follow it or download the result."
        action={
          <Link href="/new" className="btn">
            New order
          </Link>
        }
      />
      <Suspense fallback={<LoadingRows />}>
        <OrderList />
      </Suspense>
    </div>
  );
}

// One, two or six columns, by the width of the list itself. The sidebar takes a part of the window, so the
// window's width says little.
const ROW =
  "grid gap-x-5 gap-y-2 px-4 py-3.5 @lg:grid-cols-[minmax(0,1fr)_auto] @[52rem]:grid-cols-[minmax(0,1fr)_6rem_4rem_4.5rem_11.5rem_6.5rem] @[52rem]:items-center";

async function OrderList() {
  const user = await requireUser();
  // Filter by user too: RLS lets an admin read every order, but this page is the admin's own list.
  const result = await (await createClient())
    .from("orders")
    .select(CUSTOMER_COLUMNS)
    .eq("user_id", user.id)
    .order("created_at", { ascending: false });
  const orders = rows(result) as unknown as CustomerOrder[];
  if (orders.length === 0) {
    return (
      <div className="card dots flex justify-center px-6 py-16">
        <div className="flex max-w-sm flex-col items-center gap-2 rounded-(--radius-card) bg-surface px-8 py-6 text-center">
        <p className="font-semibold">No orders yet</p>
        <p className="pb-3 text-fg-3">Upload a document to see the word count and the price.</p>
        <Link href="/new" className="btn">
          Start an order
        </Link>
        </div>
      </div>
    );
  }
  return (
    <div className="@container">
      {orders.some(changesByItself) && <AutoRefresh />}
      <div className="card overflow-hidden">
        <div aria-hidden="true" className={`${ROW} hidden bg-muted py-2.5 text-[13px] text-fg-3 @[52rem]:grid`}>
          <span>Order</span>
          <span>Placed</span>
          <span className="text-right">Words</span>
          <span className="text-right">Price</span>
          <span>Status</span>
          <span />
        </div>
        <ul className="divide-y divide-line">
          {orders.map((o) => (
            <li key={o.id} className={`${ROW} transition-colors duration-150 hover:bg-tint`}>
              <div className="min-w-0">
                <Link href={`/orders/${o.id}`} className="block truncate font-semibold text-fg hover:underline">
                  {o.filename}
                </Link>
                <span className="code text-xs text-fg-3">{orderCode(o.id)}</span>
              </div>
              <p className="text-sm text-fg-2 @lg:text-right @[52rem]:text-left">
                <span className="sr-only">Placed </span>
                {formatDate(o.created_at)}
                <span className="text-fg-3 @[52rem]:hidden">
                  {" "}
                  · {num(o.words)} words · {taka(o.price_bdt)}
                </span>
              </p>
              <p className="figure hidden text-right text-sm text-fg-2 @[52rem]:block">
                <span className="sr-only">Words </span>
                {num(o.words)}
              </p>
              <p className="figure hidden text-right text-sm text-fg @[52rem]:block">
                <span className="sr-only">Price </span>
                {taka(o.price_bdt)}
              </p>
              <div className="flex items-center gap-3">
                <StatusBadge order={o} />
                {o.status === "delivered" && o.score !== null && (
                  <span className="figure text-sm text-fg-3">{Number(o.score)}%</span>
                )}
              </div>
              <div className="@lg:text-right">
                {canDownload(o, false) && (
                  <a
                    href={`/orders/${o.id}/download`}
                    className="inline-flex items-center gap-2 text-sm font-semibold text-fg hover:underline"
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
    </div>
  );
}
