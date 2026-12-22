import type { ReactNode } from "react";
import { statusLabel, statusTone, TRACK, trackDone, type Order, type Tone } from "@/lib/orders";
import { SubmitButton } from "./client-ui";
import { Check } from "./icons";

/** One label and value inside a <dl>. */
export function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="label">{label}</dt>
      <dd className="mt-0.5 truncate text-base font-medium text-fg">{children}</dd>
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
      <SubmitButton quiet={quiet} pending="Saving…">
        {children}
      </SubmitButton>
    </form>
  );
}

const SEAL =
  "M3.85 8.62a4 4 0 0 1 4.78-4.77 4 4 0 0 1 6.74 0 4 4 0 0 1 4.78 4.78 4 4 0 0 1 0 6.74 4 4 0 0 1-4.77 4.78 4 4 0 0 1-6.75 0 4 4 0 0 1-4.78-4.77 4 4 0 0 1 0-6.76Z";

/** The approval seal, stamped in green glaze. Only where a person approved a delivery. */
export function Seal({ size = 20, className = "" }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="2 2 20 20"
      aria-hidden="true"
      focusable="false"
      className={`shrink-0 drop-shadow-[0_1px_1px_rgb(27_38_34/0.35)] ${className}`}
    >
      <path d={SEAL} className="fill-accent" />
      <path
        d="m8.8 12.2 2.2 2.2 4.3-4.6"
        fill="none"
        className="stroke-accent-ink"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Figures, names and terms that came through unchanged. */
export function Kept({ children, muted }: { children: ReactNode; muted?: boolean }) {
  return <mark className={muted ? "kept-muted" : "kept"}>{children}</mark>;
}

const DOT: Record<Exclude<Tone, "done">, string> = {
  wait: "border-[1.5px] border-fg-3",
  check: "bg-warn",
  work: "bg-accent",
  closed: "bg-fg-3",
};

/** Status with a small dot; delivered orders carry the seal instead. */
export function StatusBadge({ order }: { order: Pick<Order, "status" | "trx_id" | "refund_bdt"> }) {
  const tone = statusTone(order);
  return (
    <span className="inline-flex items-center gap-2 text-[15px] whitespace-nowrap text-fg">
      {tone === "done" ? (
        <Seal size={18} />
      ) : (
        <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${DOT[tone]}`} />
      )}
      {statusLabel(order)}
    </span>
  );
}

/** Placed → Paid → Processing → In review → Delivered: a row when there is room, a list when narrow.
 *  Renders nothing for refunded orders. */
export function StatusTrack({ status }: { status: Order["status"] }) {
  const done = trackDone(status);
  if (done === null) return null;
  return (
    <div className="@container">
      <ol className="grid gap-3 @sm:grid-cols-5 @sm:gap-0" aria-label="Order progress">
        {TRACK.map((step, i) => {
          const state = i < done ? "done" : i === done ? "current" : "next";
          const last = i === TRACK.length - 1;
          return (
            <li
              key={step}
              aria-current={state === "current" ? "step" : undefined}
              className="flex min-w-0 items-center gap-3 @sm:block"
            >
              <div className="flex items-center">
                {last && state === "done" ? (
                  <Seal size={28} />
                ) : (
                  <span
                    aria-hidden="true"
                    className={`flex size-7 shrink-0 items-center justify-center rounded-full ${
                      state === "done"
                        ? "bg-accent text-accent-ink shadow-(--shadow-glaze)"
                        : state === "current"
                          ? "bg-surface shadow-(--shadow-chip) ring-2 ring-accent"
                          : "bg-sunken shadow-(--shadow-tray)"
                    }`}
                  >
                    {state === "done" && <Check width={14} height={14} strokeWidth={2.5} />}
                    {state === "current" && <span className="size-2.5 rounded-full bg-accent" />}
                  </span>
                )}
                {!last && (
                  <span
                    aria-hidden="true"
                    className={`mx-1.5 hidden h-1.5 flex-1 rounded-full @sm:block ${
                      i < done ? "bg-accent" : "bg-sunken shadow-(--shadow-tray)"
                    }`}
                  />
                )}
              </div>
              <p
                className={`text-sm leading-5 @sm:mt-2.5 @sm:pr-1 ${
                  state === "current" ? "font-semibold text-fg" : state === "done" ? "text-fg-2" : "text-fg-3"
                }`}
              >
                {step}
                <span className="sr-only">{state === "done" ? ", done" : state === "current" ? ", in progress" : ""}</span>
              </p>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** Page heading row: title, optional trail above it, optional action on the right. */
export function PageHead({ title, trail, action }: { title: ReactNode; trail?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0 space-y-2">
        {trail && <p className="text-[15px] text-fg-3">{trail}</p>}
        <h1 className="page-title break-words">{title}</h1>
      </div>
      {action}
    </div>
  );
}
