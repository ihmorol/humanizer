# Handoff: where the project stands and what comes next

Written 2026-12-29. For any coding agent that continues this work. Rules come from `AGENTS.md` and `docs/agents/guardrails.md`. This file only says where things stand. Check it against git first, because git wins:

```bash
gh pr list --state all --limit 8
git log --oneline -8 origin/main
```

## State

| Piece | Where | State |
|---|---|---|
| Worker pipeline, web orders app, order queue (Plans 1 to 3) | `main` | Merged. Plan 1, Task 8 (one real document end to end) has no record of a run. |
| Plan 4, Tasks 1 to 6 and 9: the gate, prompts, engine interface, limit pauses, parity eval, budgets | `main` | Merged. The parity baseline is not made. |
| Plan 5: launch readiness | `main`, PR 20 | Merged |
| Plan 6: review fixes and one-command go-live | `main`, PR 21 | Merged |
| Plan 7: version 1 by hand | `main`, PR 29 | Merged |
| Plan 8: problems found before the first real customer | `main`, PR 27 | Merged |
| Plan 9: the site goes online from any Vercel account | `feat/vercel-direct-upload` | Done, in a pull request |
| Plan 4, Tasks 0, 7, 8: Codex and OpenCode | not started | Not needed to open |
| The site | https://humanizer-chi-plum.vercel.app | The old site, in the Vercel account of the repo's first owner (`ihmorol`). The repo moved to `paradox-223` on 2027-01-01. It has no keys and takes no orders. Vercel builds it from `main` by itself, and each branch gets a private preview there. Go-live puts the real site in the business account (Plan 9), and a merge does not change that one: run go-live again. |

Everything a person must do is in `docs/go-live.md`. Only the owner merges, or asks for a merge in the chat (G10.4). Only the owner runs `worker/golive.py` with real keys (G3.4).

## What was tested, and what was not

- Tested on the local copy (`npm run local`) in a browser: DOCX, PDF and pasted text from the order to the download; a rejected and a reused TrxID; a spent budget with Retry; a corrected result, also after the delivery; a refund of a part; an early deletion; the pause switch; a full queue; every page from 320 to 1536 px; every email.
- Tested with the real program: the fence around Claude Code 2.1.220 (`python -m worker.fence`), the systemd timers with a real Chrome window, and Google's answers to a wrong client.
- The go-live command ran as a whole with real packages, Chrome, Claude Code and Postgres (PGlite), and with made-up accounts. Its requests were compared with the published API descriptions of Supabase and Vercel.
- Plan 7 on the local copy in a browser: a paid order, the upload of the finished document, the approval and the customer's download.
- Plan 8 ran three orders (DOCX, PDF, pasted email) on the local copy again, with a refused file of each kind, an early deletion and an order whose files went after 14 days.
- **Never tested with the real services:** Vercel's four requests a day, the go-live command on real accounts, Google sign-in, a real StealthWriter run, a real Claude fusion, sending through Gmail, and the schedule on Windows after Plan 6.

## Next, in order

1. **The public pages.** They describe version 2 (StealthWriter and Claude). Before the first order they must say what the operator really does by hand and name every tool that sees a customer's text (G2.4). `web/tests/legal.test.ts` and `web/tests/site.test.ts` hold the names, so they change together.
2. **The owner** works through `docs/go-live.md` with the accounts of the business. The form says `automatic = false`: version 1. The quality baseline belongs to version 2.
3. **Version 2: measure one real day.** How many scans does an order of 5,000 words really use, and how long does it take? Then set `max_queue_words` and correct the capacity line in `docs/SPEC.md`.
4. **Version 2: a second engine**, so that orders move when Claude Code is at its limit. Two ways:
   - An engine that calls the Claude API without Claude Code. It needs no file tools, so there is almost nothing to fence in. A new version of a program can't turn it off, and an API key is what Anthropic asks services to use. It needs its own plan and a parity pass (G9.1).
   - Plan 4, Tasks 0, 7 and 8: Codex and OpenCode. First check each one against the contract C1 to C7 with the canary file, never with a real key or a real order.

## Smaller open points

- The `protect-main` ruleset requires `test` only. `web` should be required too (G10.3).
- The logo is a working mark (`Mark` in `web/app/ui.tsx` and `web/app/icon.svg`), and the name is a working name (`web/lib/site.ts`).
- Only one PC may run the worker. The lock is per PC, so a second one would work on the same orders.

## Watch out

- A change to the prompts, `worker/gate.py`, `worker/meaning.py` or the skill turns every engine off until the parity eval runs again (G9.2). So make such changes before the baseline, not after it.
- The engine works on its desk only, a copy inside the order's folder (`lay_out()` and `take_back()` in `worker/fuse.py`). Take nothing else back from there: before Plan 6 the engine could write a finished round that no gate had seen.
- A new Supabase secret key (`sb_secret_...`) goes in the `apikey` header only, never as a Bearer token. `worker/supa.py` and its tests hold the rule.
- Every admin page calls `requireAdmin()` itself. A check in the layout is not enough: Next renders the page beside its layout, and its content reaches the browser. `web/tests/site.test.ts` checks it.
- supabase-js 2.120 encodes the file name of a signed download twice. Use `downloadUrl()` in `web/lib/orders.ts`.
- A new Supabase call also needs a place in `web/local/supabase.ts`, with a test in `web/tests/local.test.ts`. The stand-in refuses what it doesn't know.
- A new kind of notice needs three places: the check in the newest migration, `MESSAGES` in `worker/mail.py` and a test. A test compares the first two.
- What the site takes and what the worker rewrites are one rule in two languages: `web/lib/text.ts` and `worker/docio.py`. Change both, and add an example to `web/tests/fixtures/pasted.json`. The tests of both sides read it.
- A test that runs with the real clock must place its orders "now". The worker deletes the files of old orders, so a fixed date fails 14 days later.
- `/api/health` also says `emails_stuck`, because a broken mail login can't be told by email.
- A new migration needs no line in `web/supabase/applied.sql`. Go-live runs it and records it. That file is only for the first five, because some were run by hand.
- The setting `automatic` says which version runs. Only a plain `true` is version 2, on the site (`web/lib/settings.ts`) and in the worker (`worker/supa.py`). It is not in `SETTING_KEYS`, because saving the admin form would write over it.
- Vercel's free plan refuses a cron that runs more than once a day, and then the deploy fails. So `web/vercel.json` has four lines with one time each.
- A new line in the go-live form needs a shape in `SHAPES` and a step that reads it (`worker/golive.py`). A test compares them.
- The public pages promise only what `web/lib/legal.ts` and the worker do. `web/tests/site.test.ts` and `web/tests/legal.test.ts` check the main points. No student copy, no detector promise, no invented reviews (G1.1).
- The look is explained in `DESIGN.md`. The five versions on the home page live in `web/lib/versions.ts`, and a test checks each verdict.
- Signed-in pages are in `web/app/(app)/` and public pages in `web/app/(site)/`. The folder names in brackets are not part of the URL. Quote these paths in the shell.
