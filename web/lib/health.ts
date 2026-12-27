import { BUSY_MINUTES, SILENT_MINUTES, type Order } from "@/lib/orders";

export type Problem = "not_configured" | "database" | "worker_silent";

/** With nothing to do the worker PC may be off for a night. After a day it is a problem anyway:
 * the worker also deletes the files that are 14 days old. */
const IDLE_MINUTES = 26 * 60;

/** What waits for the worker. `open`: the paid and the processing orders. By hand (version 1) these wait for the
 * operator, and the worker only sends the emails and deletes old files. */
export function waitsForWorker(
  open: { status: string; pause_reason: Order["pause_reason"] }[],
  emails: boolean,
  automatic: boolean,
): { waiting: boolean; busy: boolean } {
  return {
    waiting: emails || (automatic && open.length > 0),
    busy: automatic && open.some((o) => o.status === "processing" && !o.pause_reason),
  };
}

/** Is the worker silent for too long? `waiting`: an order or an email waits for it. `busy`: it works on an order. */
export function workerProblem(
  { seenAt, waiting, busy }: { seenAt: string | null; waiting: boolean; busy: boolean },
  now: Date,
): Problem | null {
  const silent = seenAt ? (now.getTime() - Date.parse(seenAt)) / 60_000 : Infinity;
  return silent > (busy ? BUSY_MINUTES : waiting ? SILENT_MINUTES : IDLE_MINUTES) ? "worker_silent" : null;
}
