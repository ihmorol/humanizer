"use client";

import Link from "next/link";
import { useActionState } from "react";
import { formatDate, num, orderCode, taka } from "@/lib/orders";
import { findOrders } from "./actions";

/** Any order, closed ones too. The words go in the request, not in the address, so no email ends up in a log. */
export function FindOrder() {
  const [found, search, pending] = useActionState(findOrders, null);
  return (
    <section aria-labelledby="find-title" className="space-y-2.5">
      <h2 id="find-title" className="text-[15px]">
        Find an order
      </h2>
      <form action={search} className="flex flex-wrap gap-3">
        <input
          name="q"
          aria-label="Order code, email or TrxID"
          placeholder="Order code, email or TrxID"
          defaultValue={found?.q}
          autoComplete="off"
          spellCheck={false}
          className="input max-w-sm flex-1 basis-60"
        />
        <button type="submit" className="btn-quiet" disabled={pending}>
          {pending ? "Searching…" : "Find"}
        </button>
      </form>
      {found && (
        <div role="status" className="space-y-2.5">
          <p className="text-sm text-fg-3">
            {found.orders === null
              ? "We couldn’t search right now. Try again in a minute."
              : found.orders.length === 0
                ? "No order found. Use the first letters of the order code, a part of the email or the whole TrxID."
                : found.q
                  ? `${found.orders.length === 50 ? "The newest 50 orders" : `${found.orders.length} order${found.orders.length === 1 ? "" : "s"}`} for “${found.q}”`
                  : "The newest orders"}
          </p>
          {!!found.orders?.length && (
            <ul className="card divide-y divide-line overflow-hidden">
              {found.orders.map((o) => (
                <li key={o.id} className="grid gap-x-6 gap-y-1 px-4 py-3 @3xl:grid-cols-[minmax(0,1fr)_auto] @3xl:items-center">
                  <div className="min-w-0">
                    <Link href={`/admin/orders/${o.id}`} className="code font-medium text-fg hover:underline">
                      {orderCode(o.id)}
                    </Link>
                    <p className="truncate text-sm text-fg-3">
                      {o.email} · {formatDate(o.created_at)}
                    </p>
                  </div>
                  <p className="text-sm text-fg-2">
                    <span className="inline-block first-letter:uppercase">{o.status.replaceAll("_", " ")}</span> ·{" "}
                    <span className="figure">{num(o.words)}</span> words · <span className="figure">{taka(o.price_bdt)}</span>
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
