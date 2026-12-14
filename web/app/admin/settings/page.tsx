import { Suspense } from "react";
import { errorMessage } from "@/lib/orders";
import { getSettings } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { saveSettings } from "../actions";

export default function SettingsPage({ searchParams }: PageProps<"/admin/settings">) {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
        <SettingsForm searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function SettingsForm({ searchParams }: Pick<PageProps<"/admin/settings">, "searchParams">) {
  const { error, saved } = await searchParams;
  const s = await getSettings(await createClient());
  const message = errorMessage(error);
  return (
    <form action={saveSettings} className="card max-w-md space-y-4">
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      {saved && (
        <p role="status" className="notice">
          Saved.
        </p>
      )}
      <Field name="price_per_1000_bdt" label="Price per 1,000 words (৳)" type="number" defaultValue={s.price_per_1000_bdt || ""} />
      <Field name="max_words" label="Largest order (words)" type="number" defaultValue={s.max_words} />
      <Field name="bkash_number" label="bKash number customers send money to" type="tel" defaultValue={s.bkash_number} placeholder="01XXXXXXXXX" />
      <p className="text-sm text-zinc-600">
        A new price applies to new orders only. Ordering stays closed while the price is empty or the bKash number is
        missing.
      </p>
      <button type="submit" className="btn">
        Save
      </button>
    </form>
  );
}

function Field({
  name,
  label,
  type,
  defaultValue,
  placeholder,
}: {
  name: string;
  label: string;
  type: "number" | "tel";
  defaultValue: string | number;
  placeholder?: string;
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={name} className="block text-sm font-medium">
        {label}
      </label>
      <input
        id={name}
        name={name}
        type={type}
        min={type === "number" ? 1 : undefined}
        step={type === "number" ? 1 : undefined}
        defaultValue={defaultValue}
        placeholder={placeholder}
        required
        className="input"
      />
    </div>
  );
}
