import type { Metadata } from "next";
import { Suspense } from "react";
import { requireUser } from "@/lib/auth";
import { num, PAUSED, taka } from "@/lib/orders";
import { getSettings, isOpen, roomFor } from "@/lib/settings";
import { queuedWords } from "@/lib/supabase/admin";
import { createClient } from "@/lib/supabase/server";
import { LoadingRows, PageHead } from "@/app/ui";
import { NewOrderForm } from "./new-order-form";

export const metadata: Metadata = { title: "New order" };

export default function NewOrderPage() {
  return (
    <div className="space-y-8">
      <PageHead title="New order" description="Send one document. You see the exact price before you pay." />
      <Suspense fallback={<LoadingRows />}>
        <OrderForm />
      </Suspense>
    </div>
  );
}

async function OrderForm() {
  await requireUser();
  const s = await getSettings(await createClient());
  if (!isOpen(s)) {
    return <p className="notice max-w-2xl">Ordering opens soon. Please check back later.</p>;
  }
  if (s.orders_paused) {
    return <p className="notice max-w-2xl">{PAUSED} The orders you already placed go on. Please check back later.</p>;
  }
  const room = roomFor(s, await queuedWords());
  if (room === 0) {
    return (
      <p className="notice max-w-2xl">
        We have all the work we can finish within 24 hours right now, so we can’t take a new order yet. Please check
        back later today or tomorrow.
      </p>
    );
  }
  return (
    <div className="grid items-start gap-8 *:min-w-0 xl:grid-cols-[minmax(0,1fr)_17rem]">
      <NewOrderForm per1000={s.price_per_1000_bdt} maxWords={room} />
      <aside aria-label="Price and limits" className="card space-y-4 p-5 text-sm">
        <div>
          <p className="figure text-[34px] leading-none font-semibold tracking-[-0.03em] text-fg">{taka(s.price_per_1000_bdt)}</p>
          <p className="mt-1.5 text-fg-2">per 1,000 words, rounded up</p>
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 border-t border-line pt-4">
          <dt className="text-fg-3">Largest order</dt>
          <dd className="figure text-fg">
            {num(room)} words{room < s.max_words && " right now"}
          </dd>
          <dt className="text-fg-3">Delivery</dt>
          <dd className="text-fg">within 24 hours of payment</dd>
          <dt className="text-fg-3">Payment</dt>
          <dd className="text-fg">bKash, after you see the price</dd>
        </dl>
        <p className="border-t border-line pt-4 text-fg-3">
          Every word counts, headings and tables included. A DOCX comes back with its headings, tables and styles. A
          PDF comes back as a new Word file with its headings, lists and simple tables, but not its exact look. So
          send the Word file if you have it.
        </p>
      </aside>
    </div>
  );
}
