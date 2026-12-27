import type { ReactNode } from "react";
import { statusLabel, statusTone, TRACK, trackDone, type Order, type Tone } from "@/lib/orders";
import { SubmitButton } from "./client-ui";
import { Check } from "./icons";

/** One label and value inside a <dl>. */
export function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="label">{label}</dt>
      <dd className="mt-0.5 font-medium break-words text-fg">{children}</dd>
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

/** Lines that join into one: many versions, one document. A working mark until the brand is chosen (PRODUCT.md). */
export function Mark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false" className="shrink-0">
      <rect width="32" height="32" rx="7" className="fill-lilac" />
      <g fill="none" stroke="#141414" strokeWidth="2.2" strokeLinecap="round">
        <path d="M7 8.5c7 0 5.5 7.5 12 7.5" />
        <path d="M7 16h12" />
        <path d="M7 23.5c7 0 5.5-7.5 12-7.5" />
      </g>
      <circle cx="22.5" cy="16" r="3.2" fill="#141414" />
    </svg>
  );
}

/** A green check. Only where a person approved a delivery. */
export function Approved({ size = 20, className = "" }: { size?: number; className?: string }) {
  return (
    <span
      aria-hidden="true"
      style={{ width: size, height: size }}
      className={`inline-flex shrink-0 items-center justify-center rounded-full bg-ok text-surface ${className}`}
    >
      <Check width={size * 0.6} height={size * 0.6} strokeWidth={3} />
    </span>
  );
}

/** Figures, names and terms that came through unchanged. */
export function Kept({ children, muted }: { children: ReactNode; muted?: boolean }) {
  return <mark className={muted ? "kept-muted" : "kept"}>{children}</mark>;
}

const TINT: Record<Tone, string> = {
  wait: "bg-warn/10 text-warn",
  check: "bg-busy/10 text-busy",
  work: "bg-busy/10 text-busy",
  done: "bg-ok/10 text-ok",
  closed: "bg-muted text-fg-3",
};

/** Status in words, on a tint of what it means: yours to do, under way, delivered or closed. */
export function StatusBadge({ order }: { order: Pick<Order, "status" | "trx_id" | "refund_bdt"> }) {
  const tone = statusTone(order);
  return (
    <span
      className={`inline-flex h-6 w-fit items-center gap-1 rounded-full px-2.5 text-[13px] whitespace-nowrap ${TINT[tone]}`}
    >
      {tone === "done" && <Check width={13} height={13} strokeWidth={2.5} />}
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
                  <Approved size={20} />
                ) : (
                  <span
                    aria-hidden="true"
                    className={`flex size-5 shrink-0 items-center justify-center rounded-full ${
                      state === "done"
                        ? "bg-ink text-ink-fg"
                        : state === "current"
                          ? "border-[5px] border-busy bg-surface"
                          : "border-[1.5px] border-line-strong bg-surface"
                    }`}
                  >
                    {state === "done" && <Check width={12} height={12} strokeWidth={3} />}
                  </span>
                )}
                {!last && (
                  <span
                    aria-hidden="true"
                    className={`mx-2 hidden h-px flex-1 @sm:block ${i < done - 1 ? "bg-ink" : "bg-line-strong"}`}
                  />
                )}
              </div>
              <p
                className={`text-sm leading-5 @sm:mt-2 @sm:pr-1 ${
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

/** The top of a page in the app: title, a line under it, a trail above it, an action on the right. */
export function PageHead({
  title,
  description,
  trail,
  action,
}: {
  title: ReactNode;
  description?: ReactNode;
  trail?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
      <div className="min-w-0 space-y-1">
        {trail && <p className="pb-1 text-sm text-fg-3">{trail}</p>}
        <h1 className="text-[22.5px] leading-tight font-semibold tracking-[-0.02em] break-words">{title}</h1>
        {description && <p className="text-fg-3">{description}</p>}
      </div>
      {action}
    </div>
  );
}

/** Where a page's rows will be, while they load. */
export function LoadingRows() {
  return (
    <div role="status" className="card arrive-late divide-y divide-line">
      <span className="sr-only">Loading</span>
      {["w-1/2", "w-2/5", "w-3/5"].map((w) => (
        <div key={w} className="flex flex-col gap-2.5 px-4 py-4">
          <span className={`h-3 rounded bg-muted ${w}`} />
          <span className="h-2.5 w-24 rounded bg-tint" />
        </div>
      ))}
    </div>
  );
}
