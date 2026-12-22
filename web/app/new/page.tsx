import type { Metadata } from "next";
import { Suspense } from "react";
import { requireUser } from "@/lib/auth";
import { num, taka } from "@/lib/orders";
import { getSettings, isOpen } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { PageHead } from "../ui";
import { NewOrderForm } from "./new-order-form";

export const metadata: Metadata = { title: "New order" };

export default function NewOrderPage() {
  return (
    <div className="space-y-8">
      <PageHead title="New order" />
      <Suspense fallback={<p className="text-fg-3">Loading…</p>}>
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
  return (
    <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_19rem] lg:gap-14">
      <NewOrderForm per1000={s.price_per_1000_bdt} maxWords={s.max_words} />
      <aside aria-label="Price and limits" className="space-y-5 text-[15px] lg:pt-2">
        <div>
          <p className="figure font-display text-[44px] leading-none font-semibold text-fg">{taka(s.price_per_1000_bdt)}</p>
          <p className="mt-1.5 text-fg-2">per 1,000 words, rounded up</p>
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 border-t border-line pt-5">
          <dt className="text-fg-3">Largest order</dt>
          <dd className="figure text-fg">{num(s.max_words)} words</dd>
          <dt className="text-fg-3">Delivery</dt>
          <dd className="text-fg">within 24 hours of payment</dd>
          <dt className="text-fg-3">Payment</dt>
          <dd className="text-fg">bKash, after you see the price</dd>
        </dl>
        <p className="border-t border-line pt-5 leading-6 text-fg-3">
          Every word counts, headings and tables included. A DOCX comes back with its headings, tables and styles; a
          PDF or pasted text comes back as a plain DOCX.
        </p>
      </aside>
    </div>
  );
}
