import type { Metadata } from "next";
import { Suspense } from "react";
import { requireUser } from "@/lib/auth";
import { num, taka } from "@/lib/orders";
import { getSettings, isOpen } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { NewOrderForm } from "./new-order-form";

export const metadata: Metadata = { title: "New order" };

export default function NewOrderPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">New order</h1>
      <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
        <OrderForm />
      </Suspense>
    </div>
  );
}

async function OrderForm() {
  await requireUser();
  const s = await getSettings(await createClient());
  if (!isOpen(s)) return <p className="notice">Ordering opens soon. Please check back later.</p>;
  return (
    <>
      <p className="max-w-2xl text-zinc-700">
        {taka(s.price_per_1000_bdt)} per 1,000 words, counting every word in the document and rounding up to the
        next 1,000. Up to {num(s.max_words)} words per order. You see the exact price before you pay.
      </p>
      <NewOrderForm />
    </>
  );
}
