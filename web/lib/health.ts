import { BUSY_MINUTES, SILENT_MINUTES } from "@/lib/orders";

export type Problem = "not_configured" | "database" | "worker_silent";

/** With nothing to do the worker PC may be off for a night. After a day it is a problem anyway:
 * the worker also deletes the files that are 14 days old. */
const IDLE_MINUTES = 26 * 60;

/** Is the worker silent for too long? `waiting`: an order or an email waits for it. `busy`: it works on an order. */
export function workerProblem(
  { seenAt, waiting, busy }: { seenAt: string | null; waiting: boolean; busy: boolean },
  now: Date,
): Problem | null {
  const silent = seenAt ? (now.getTime() - Date.parse(seenAt)) / 60_000 : Infinity;
  return silent > (busy ? BUSY_MINUTES : waiting ? SILENT_MINUTES : IDLE_MINUTES) ? "worker_silent" : null;
}
