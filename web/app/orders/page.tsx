import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { requireUser } from "@/lib/auth";
import { canDownload, formatDate, num, orderCode, statusLabel, taka, type Order } from "@/lib/orders";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "My orders" };

export default function OrdersPage() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">My orders</h1>
        <Link href="/new" className="btn">
          New order
        </Link>
      </div>
      <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
        <OrderList />
      </Suspense>
    </div>
  );
}

const TH = "px-4 py-3 font-medium";
const TD = "px-4 py-3";

async function OrderList() {
  const user = await requireUser();
  // Filter by user too: RLS lets an admin read every order, but this page is the admin's own list.
  const { data } = await (await createClient())
    .from("orders")
    .select("*")
    .eq("user_id", user.id)
    .order("created_at", { ascending: false });
  const orders = (data ?? []) as Order[];
  if (orders.length === 0) {
    return (
      <p className="card text-zinc-700">
        No orders yet.{" "}
        <Link href="/new" className="underline">
          Start one
        </Link>
        .
      </p>
    );
  }
  return (
    <div className="card overflow-x-auto p-0">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-zinc-200 text-zinc-600">
          <tr>
            <th scope="col" className={TH}>Order</th>
            <th scope="col" className={TH}>Placed</th>
            <th scope="col" className={TH}>Words</th>
            <th scope="col" className={TH}>Price</th>
            <th scope="col" className={TH}>Status</th>
            <th scope="col" className={TH}>Score</th>
            <th scope="col" className={TH}>
              <span className="sr-only">Download</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100">
          {orders.map((o) => (
            <tr key={o.id}>
              <td className={TD}>
                <Link href={`/orders/${o.id}`} className="font-medium hover:underline">
                  {o.filename}
                </Link>
                <div className="font-mono text-xs text-zinc-500">{orderCode(o.id)}</div>
              </td>
              <td className={`${TD} whitespace-nowrap`}>{formatDate(o.created_at)}</td>
              <td className={TD}>{num(o.words)}</td>
              <td className={`${TD} whitespace-nowrap`}>{taka(o.price_bdt)}</td>
              <td className={TD}>{statusLabel(o)}</td>
              <td className={TD}>{o.status === "delivered" && o.score !== null ? `${Number(o.score)}%` : "–"}</td>
              <td className={TD}>
                {canDownload(o, false) && (
                  <a href={`/orders/${o.id}/download`} className="underline">
                    Download
                  </a>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
