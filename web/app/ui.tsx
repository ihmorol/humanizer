import type { ReactNode } from "react";
import { statusLabel, statusTone, TRACK, trackDone, type Order, type Tone } from "@/lib/orders";
import { SubmitButton } from "./client-ui";
import { BadgeCheck, Check } from "./icons";

/** One label and value inside a <dl>. */
export function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="label">{label}</dt>
      <dd className="mt-1 truncate text-[15px] text-fg">{children}</dd>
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

/** The signature: a person approved this before it was released. */
export function ApprovalMark({ children = "Checked by a person" }: { children?: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-fg-2">
      <BadgeCheck className="shrink-0 text-accent" />
      {children}
    </span>
  );
}

/** Figures, names and terms that came through unchanged. */
export function Kept({ children, muted }: { children: ReactNode; muted?: boolean }) {
  return <mark className={muted ? "kept-muted" : "kept"}>{children}</mark>;
}

const DOT: Record<Exclude<Tone, "done">, string> = {
  wait: "border border-fg-3",
  check: "bg-warn",
  work: "bg-accent",
  closed: "bg-fg-3",
};

/** Status with a small dot; delivered orders carry the approval mark instead. */
export function StatusBadge({ order }: { order: Pick<Order, "status" | "trx_id" | "refund_bdt"> }) {
  const tone = statusTone(order);
  return (
    <span className="inline-flex items-center gap-2 text-sm whitespace-nowrap text-fg">
      {tone === "done" ? (
        <BadgeCheck className="shrink-0 text-accent" />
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
                  <BadgeCheck width={20} height={20} className="shrink-0 text-accent" />
                ) : (
                  <span
                    aria-hidden="true"
                    className={`flex size-5 shrink-0 items-center justify-center rounded-full ${
                      state === "done"
                        ? "border border-line-strong bg-raised text-fg-2"
                        : state === "current"
                          ? "border-[1.5px] border-accent"
                          : "border border-line-strong"
                    }`}
                  >
                    {state === "done" && <Check width={12} height={12} />}
                    {state === "current" && <span className="size-1.5 rounded-full bg-accent" />}
                  </span>
                )}
                {!last && (
                  <span
                    aria-hidden="true"
                    className={`hidden h-px flex-1 @sm:block ${i < done ? "bg-fg-3" : "bg-line-strong"}`}
                  />
                )}
              </div>
              <p
                className={`text-xs leading-4 @sm:mt-2 @sm:pr-1 ${
                  state === "current" ? "text-accent" : state === "done" ? "text-fg-2" : "text-fg-3"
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
        {trail && <p className="text-sm text-fg-3">{trail}</p>}
        <h1 className="page-title break-words">{title}</h1>
      </div>
      {action}
    </div>
  );
}
