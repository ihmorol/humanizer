import type { ReactNode } from "react";

/** One label and value inside a <dl>. */
export function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="mt-1 font-medium">{children}</dd>
    </div>
  );
}

/** A one-button form that posts an order id to an admin action and comes back to `back`. */
export function ActionButton({
  action,
  id,
  back,
  quiet,
  trx,
  children,
}: {
  action: (form: FormData) => Promise<void>;
  id: string;
  back: string;
  quiet?: boolean;
  trx?: string;
  children: ReactNode;
}) {
  return (
    <form action={action}>
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="back" value={back} />
      {trx !== undefined && <input type="hidden" name="trx" value={trx} />}
      <button type="submit" className={quiet ? "btn-quiet" : "btn"}>
        {children}
      </button>
    </form>
  );
}
