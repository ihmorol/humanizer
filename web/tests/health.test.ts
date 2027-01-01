import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, test } from "vitest";
import { mailProblem, workerProblem } from "@/lib/health";
import { needsLogin } from "@/lib/paths";

describe("the watch from outside", () => {
  const now = new Date("2026-12-27T12:00:00Z");
  const ago = (minutes: number) => new Date(now.getTime() - minutes * 60_000).toISOString();
  const state = (minutes: number | null, waiting = false, busy = false) =>
    workerProblem({ seenAt: minutes === null ? null : ago(minutes), waiting, busy }, now);

  test("a worker that ran a short time ago is fine, whatever waits", () => {
    expect(state(5)).toBeNull();
    expect(state(40, true)).toBeNull();
  });

  test("work that waits while the worker is silent is a problem", () => {
    expect(state(50, true)).toBe("worker_silent");
    expect(state(null, true)).toBe("worker_silent");
  });

  test("a long order may keep it silent for up to 4 hours", () => {
    expect(state(200, true, true)).toBeNull();
    expect(state(250, true, true)).toBe("worker_silent");
  });

  test("with nothing to do the PC may sleep for a night, but the files must go on time", () => {
    expect(state(60 * 12)).toBeNull();
    expect(state(60 * 27)).toBe("worker_silent");
    expect(state(null)).toBe("worker_silent"); // never ran: go-live isn't finished
  });

  test("an email that waits for hours is a problem: a broken mail login can't be told by email", () => {
    expect(mailProblem(null, now)).toBeNull();
    expect(mailProblem(ago(90), now)).toBeNull(); // a refused one is tried again for a while
    expect(mailProblem(ago(125), now)).toBe("emails_stuck");
  });

  test("the address is open to a monitor, and says no more than what is wrong", () => {
    expect(needsLogin("/api/health")).toBe(false);
    const route = readFileSync(fileURLToPath(new URL("../app/api/health/route.ts", import.meta.url)), "utf8");
    // The whole answer: one of the fixed codes of Problem. No error text, and nothing about an order.
    expect(route).toContain("Response.json({ ok: !problem, problem }, { status: problem ? 503 : 200");
  });
});
