# Handoff: where the project stands and what comes next

Written 2026-12-24. For any coding agent that continues this work. Rules come from `AGENTS.md` and `docs/agents/guardrails.md`. This file only says where things stand. Check it against git first, because git wins:

```bash
gh pr list --state all --limit 8
git log --oneline -8 origin/main
```

## State

| Piece | Where | State |
|---|---|---|
| Worker pipeline, web orders app, order queue (Plans 1 to 3) | `main` | Merged. Plan 1, Task 8 (one real document end to end) has no record of a run. |
| Plan 4, Tasks 1 to 5: the gate, prompts, engine interface, limit pauses | `main`, PR 16 | Merged |
| Operator columns, engine file access, upload cap | PR 17 | Ready, and part of the branch below |
| New design, sidebar app, public pages | PR 18 | Ready, and part of the branch below |
| Plan 4, Task 6: the parity eval | PR 19 | Code done, and part of the branch below. The baseline is not made. |
| Plan 5: launch readiness | PR 20, `feat/launch-readiness` | Done. It contains PR 17, 18 and 19, so it can go to `main` alone. |
| Plan 4, Task 9: budgets and engine details | in Plan 5 | Done |
| Plan 4, Tasks 0, 7, 8: Codex and OpenCode | not started | Not needed to open |

Everything a person must do is in `docs/go-live.md`, in order. Only the owner merges, or asks for a merge in the chat (G10.4).

## What was tested, and what was not

- Tested on the local copy (`npm run local`) in a browser: DOCX, PDF and pasted text from order to download; a rejected and a reused TrxID; a spent budget with Retry; a corrected result; a partial refund; an early deletion; the pause switch; a full queue; a phone-size screen; every email.
- The local copy uses a stand-in for Supabase and Google, and a simulated StealthWriter and engine. **Never tested with the real ones:** Google sign-in, the new migration on the live database, a real StealthWriter run, a real Claude fusion, sending through Gmail.

## Next, in order

1. **The owner** works through `docs/go-live.md`. The parity baseline (part 4, step 6) is the step that turns the worker on.
2. **Measure one real day.** How many scans does an order of 5,000 words really use, and how long does it take? Then set `max_queue_words` and correct the capacity line in `docs/SPEC.md`.
3. **Plan 4, Task 0:** check Codex and OpenCode against the contract C1 to C7. Use the canary file, never a real key or a real order. This needs no StealthWriter.
4. **Plan 4, Tasks 7 and 8:** the adapters, only for an engine that passed Task 0. A second engine keeps orders moving when Claude's limit is reached.

## Smaller open points

- Emails leave from the worker PC. When it is off, nobody is told. A check from outside (for example a scheduled function that looks at `worker_seen`) would close that gap.
- The `protect-main` ruleset requires `test` only. `web` should be required too (G10.3).
- The logo is a working mark (`Mark` in `web/app/ui.tsx` and `web/app/icon.svg`), and the name is a working name (`web/lib/site.ts`).
- A customer can fill the queue with a made-up TrxID until the operator rejects it.

## Watch out

- A change to the prompts, `worker/gate.py` or the skill turns every engine off until the parity eval runs again (G9.2). So make such changes before the baseline, not after it.
- Every admin page calls `requireAdmin()` itself. A check in the layout is not enough: Next renders the page beside its layout, and its content reaches the browser. `web/tests/site.test.ts` checks it.
- supabase-js 2.120 encodes the file name of a signed download twice. Use `downloadUrl()` in `web/lib/orders.ts`.
- A new Supabase call also needs a place in `web/local/supabase.ts`, with a test in `web/tests/local.test.ts`. The stand-in refuses what it doesn't know.
- A new kind of notice needs three places: the check in the migration, `MESSAGES` in `worker/mail.py` and a test. A test compares the first two.
- The public pages promise only what `web/lib/legal.ts` and the worker do. `web/tests/site.test.ts` checks the main points. No student copy, no detector promise, no invented reviews (G1.1).
- The look is explained in `DESIGN.md`. The five versions on the home page live in `web/lib/versions.ts`, and a test checks each verdict.
- Signed-in pages are in `web/app/(app)/` and public pages in `web/app/(site)/`. The folder names in brackets are not part of the URL. Quote these paths in the shell.
