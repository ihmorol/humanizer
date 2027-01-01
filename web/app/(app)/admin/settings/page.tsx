import { Suspense } from "react";
import { SubmitButton } from "@/app/client-ui";
import { LoadingRows, PageHead } from "@/app/ui";
import { requireAdmin } from "@/lib/auth";
import { errorMessage, num } from "@/lib/orders";
import { getSettings, isOpen } from "@/lib/settings";
import { queuedWords } from "@/lib/supabase/admin";
import { createClient } from "@/lib/supabase/server";
import { saveSettings } from "../actions";

export default function SettingsPage({ searchParams }: PageProps<"/admin/settings">) {
  return (
    <div className="space-y-8">
      <PageHead title="Settings" description="The price, the limits and the number customers pay to." />
      <Suspense fallback={<LoadingRows />}>
        <SettingsForm searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function SettingsForm({ searchParams }: Pick<PageProps<"/admin/settings">, "searchParams">) {
  await requireAdmin();
  const { error, saved } = await searchParams;
  const [s, queued] = await Promise.all([createClient().then(getSettings), queuedWords()]);
  const message = errorMessage(error);
  const open = isOpen(s) && !s.orders_paused;
  return (
    <form action={saveSettings} className="card max-w-lg space-y-5 p-5 sm:p-6">
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      {saved && (
        <p role="status" className="notice">
          Saved
        </p>
      )}
      <p className="inline-flex items-center gap-2 font-medium text-fg">
        <span aria-hidden="true" className={`size-2 rounded-full ${open ? "bg-ok" : "border border-fg-3"}`} />
        {open ? "Ordering is open" : s.orders_paused && isOpen(s) ? "Ordering is paused" : "Ordering is closed"}
      </p>
      <label className="flex cursor-pointer items-start gap-3 rounded-(--radius-control) bg-tint px-3.5 py-3">
        <input type="checkbox" name="orders_paused" defaultChecked={s.orders_paused} className="mt-1 size-4 shrink-0 accent-ink" />
        <span>
          <span className="block font-medium text-fg">Pause new orders</span>
          <span className="block text-sm text-fg-3">
            Nobody can start or pay for a new order. Paid orders go on.
          </span>
        </span>
      </label>
      <Field
        name="price_per_1000_bdt"
        label="Price per 1,000 words, ৳"
        type="number"
        defaultValue={s.price_per_1000_bdt || ""}
      />
      <Field name="max_words" label="Largest order, words" type="number" defaultValue={s.max_words || ""} />
      <Field
        name="max_queue_words"
        label="Most work in the queue, words"
        type="number"
        defaultValue={s.max_queue_words || ""}
        note={`The queue holds ${num(queued)} words now. When it is full, new customers are asked to come back later. Set it to the work that gets finished in a day.`}
      />
      <Field
        name="bkash_number"
        label="bKash number customers send money to"
        type="tel"
        defaultValue={s.bkash_number}
        placeholder="01XXXXXXXXX"
      />
      <p className="text-sm text-fg-3">
        A new price applies to new orders only. Ordering stays closed until all four are set.
      </p>
      <div className="border-t border-line pt-4">
        <SubmitButton pending="Saving…">Save settings</SubmitButton>
      </div>
    </form>
  );
}

function Field({
  name,
  label,
  type,
  defaultValue,
  placeholder,
  note,
}: {
  name: string;
  label: string;
  type: "number" | "tel";
  defaultValue: string | number;
  placeholder?: string;
  note?: string;
}) {
  return (
    <div className="space-y-2">
      <label htmlFor={name} className="block text-sm font-medium text-fg">
        {label}
      </label>
      <input
        id={name}
        name={name}
        type={type}
        inputMode="numeric"
        min={type === "number" ? 1 : undefined}
        step={type === "number" ? 1 : undefined}
        defaultValue={defaultValue}
        placeholder={placeholder}
        required
        className="input figure"
        aria-describedby={note ? `${name}-note` : undefined}
      />
      {note && (
        <p id={`${name}-note`} className="text-sm text-fg-3">
          {note}
        </p>
      )}
    </div>
  );
}
