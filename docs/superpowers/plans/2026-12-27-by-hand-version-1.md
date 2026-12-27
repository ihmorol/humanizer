# Plan 7: Version 1 by hand

> **For any agent:** work it task by task and tick each step (`- [ ]`) in the same commit as the code (G11.1). Claude Code can use `superpowers:executing-plans`.

**Goal:** Version 1 takes orders and payments, and the operator humanizes each document outside the system and uploads the finished file. Claude and StealthWriter are not connected. Everything that was built for them stays in the repo for version 2, behind one switch. A free Supabase project never falls asleep.

**Architecture:** One new row in `public.settings`, `automatic`, says which version runs. It is `false` until the owner turns it on in the go-live form, so the site, the worker and the health check read the same answer. While it is `false`, the worker only cleans up, saves the list of orders and sends the emails. A new database function, `hand_in()`, takes a paid order to `review` with the file that the operator uploaded, and "Approve and deliver" stays a step of its own (G7.3). Vercel asks `/api/health` four times a day, next to GitHub's hourly look, and each of these reads the database.

**Tech Stack:** As before. No new dependency.

## Global Constraints

- G2.1, G2.2: only synthetic text in tests. G3.4: no agent runs `worker/golive.py` with real keys. G7.3: nothing is delivered without the operator. G9.1 stays: version 2 still needs the parity pass before Claude touches a customer's text. G10.1: test first. G10.4: no merge.
- Nothing of version 2 is deleted: `worker/engines`, `worker/fuse.py`, `worker/sw_driver.py`, the gate, the parity eval and their tests stay as they are.
- `worker/gate.py`, `worker/meaning.py`, `worker/prompts/` and the skill don't change (G9.2).
- The public pages are not changed here, because another agent works on their content. What they must say is under "After the tasks".
- The new migration must be safe on a database that already has orders.

## File Structure

| File | Job |
|---|---|
| `web/supabase/migrations/20261227200000_by_hand.sql` | The setting `automatic`, `hand_in()`, and no "ready for review" email about the operator's own upload |
| `web/lib/settings.ts`, `web/lib/orders.ts`, `web/lib/health.ts` | The switch in the settings, `canHandIn()`, `resultPath()`, `parseScore()`, what waits for the worker |
| `web/app/(app)/admin/actions.ts` | `startUpload()` for both kinds of file, `finishHandIn()` |
| `web/app/(app)/admin/orders/[id]/upload-result.tsx` | The upload form: a finished document or a corrected one (was `correct-result.tsx`) |
| `web/app/(app)/admin/orders/[id]/page.tsx`, `web/app/(app)/admin/page.tsx` | The form on the order, the paid orders as the operator's own work |
| `web/app/api/health/route.ts`, `web/vercel.json` | The health check knows the version; four requests a day |
| `web/local/run.ts` | `npm run local` shows version 1, `npm run local -- --automatic` version 2 |
| `worker/supa.py`, `worker/queue.py` | `automatic()`; a pass by hand runs no order |
| `worker/golive.py` | The form line `automatic`; without it the steps for Chrome, Claude and StealthWriter are left out |
| `docs/` | Spec, go-live guide, handoff, web README |

## Tasks

### Task 1: The database

**Interfaces:** `public.hand_in(order_id uuid, score numeric)`, admins only. From `paid`, `failed`, or `processing` with a pause reason, to `review`. Errors: `not_allowed`, `bad_score`. Setting `automatic`: `true` or `false`.

- [x] Failing tests in `web/tests/db.test.ts`: hand in and deliver; who may not; the states that refuse; a score out of range; no email to the operator about their own upload; the settings list; old orders stay as they are.
- [x] The migration. Run the tests. Commit.

### Task 2: The web app

- [x] Failing tests: `toSettings` reads `automatic`, and anything but `true` is by hand; `canHandIn`, `resultPath`, `parseScore`; by hand only the emails wait for the worker; `vercel.json` asks an address that needs no login, each entry once a day.
- [x] The code, the pages and `vercel.json`. Tests, lint, build. Commit.
- [x] Look at it in the browser with `npm run local`: pay, upload, approve, download as the customer.

### Task 3: The worker

- [x] Failing tests in `worker/tests/test_queue.py` and `test_supa.py`: by hand a pass cleans up and saves the list, claims no order, asks for no engine and sends no `no_engine` email; a missing or odd value is by hand.
- [x] The code. Tests. Commit.

### Task 4: Go-live

- [x] Failing tests in `worker/tests/test_golive.py`: without `automatic = true` the command needs no Chrome, Claude or StealthWriter and still opens the shop; with it all steps run as before; an old form without the line still works; a change of the line asks for the Supabase token again.
- [x] The code. Tests. Commit.

### Task 5: The docs

- [x] Spec, go-live guide, handoff, web README and `worker/config.example.toml`. Run all tests, lint and build. Commit.

## After the tasks

What a person must do:

1. **Before the first order: the public pages.** The privacy page, the trust page, "How it works", the questions and the pricing page say that StealthWriter makes five versions and that Claude combines them. By hand that is true only if the operator really works that way. Every tool that sees a customer's text must be named on the privacy page first (G2.4), and `web/tests/legal.test.ts` holds the names.
2. The rules G5 and G6.6 allow StealthWriter only, for people too. The owner decides if another tool may be used, and then these rules change first.
3. Run `python -m worker.golive` with the keys of the new accounts (`docs/go-live.md`).
