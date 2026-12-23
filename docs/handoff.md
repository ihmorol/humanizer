# Handoff: where the project stands and what comes next

Written 2026-12-23. For any coding agent that continues this work. Rules come from `AGENTS.md` and `docs/agents/guardrails.md`. This file only says where things stand. Check it against git first, because git wins:

```bash
gh pr list --state all --limit 8
git log --oneline -8 origin/main
```

## State

| Piece | Where | State |
|---|---|---|
| Worker pipeline, web orders app, order queue (Plans 1 to 3) | `main` | Merged. Plan 1, Task 8 (one real document end to end) has no record of a run. |
| Plan 4, Tasks 1 to 5: the gate, prompts, engine interface, limit pauses | `main`, PR 16 | Merged |
| Operator columns, engine file access, upload cap | PR 17, `fix/report-leak-upload-cap` | Ready. Its migration must run in Supabase before the merge. |
| New design, sidebar app, public pages | PR 18, `feat/web-clay-redesign` | Ready. Stacked on PR 17, so it goes after it. |
| Plan 4, Task 6: the parity eval | PR 19, `feat/parity-eval` | Code done. The baseline is not made. Do not merge before it is. |
| Plan 4, Tasks 0, 7, 8, 9, 10 | not started | See "Next phase" |

## Merge order

1. **The owner** runs `web/supabase/migrations/20261218120000_operator_columns.sql` in the Supabase SQL editor. Before it, this must return no rows, or the unique index fails:

   ```sql
   select input_path, count(*) from public.orders group by 1 having count(*) > 1;
   ```

2. Merge PR 17 (squash).
3. Change the base of PR 18 to `main`. Merge `origin/main` into its branch, because PR 17 was squashed. Wait for green checks, then merge (squash).
4. PR 19 waits for the baseline below.

A merge to `main` deploys the live site through Vercel. If step 1 is skipped, the operator's review page fails, because it calls `admin_orders()`, which the migration creates. Only the owner merges, or asks for a merge in the chat (G10.4).

## What only the owner can do

- Run the migration (step 1 above).
- Set `NEXT_PUBLIC_CONTACT_EMAIL` in Vercel. The contact page needs it.
- Read the refunds page (`REFUNDS` in `web/lib/legal.ts`), mainly "If you change your mind". It was written from the terms.
- Log in to StealthWriter and to Claude Code on the worker PC. Agents never type a password (G5.2).
- `git pull` on the worker PC after each worker merge.

## Next phase, in order

1. **Finish Plan 4, Task 6 (PR 19).** The owner does the logins, then on the branch:
   - Set `[engines.claude] model` in `worker/config.toml` to the model that real orders will use.
   - `python -m worker.evals.parity --make-copies` (3 Humanize runs and about 15 scans, over some days if the daily limit stops it).
   - Read the copies, then run `python -m worker.evals.parity --engine claude`.
   - Commit `worker/evals/fixtures/` and `worker/evals/parity.json`, tick Step 3 in the plan, then PR 19 can merge.
2. **One real document end to end** (Plan 1, Task 8): `python -m worker.run_local input.docx --job ~/humanizer-jobs/test-1`. Look for `round-1.draft.txt` and `log.md` in the job folder. PR 17 made the engine's file access smaller, and that was never tried live.
3. **Plan 4, Task 0:** check Codex and OpenCode against the contract C1 to C7. Use the canary file, never a real key or a real order. This needs no StealthWriter.
4. **Plan 4, Task 9:** order budgets and the engine shown in the operator's review.
5. **Plan 4, Tasks 7 and 8:** the Codex and OpenCode adapters, only for an engine that passed Task 0.
6. **Plan 4, Task 10:** the docs.

An agent that can't wait for the owner starts with Task 0. Each task is in `docs/superpowers/plans/2026-12-17-agent-neutral-fusion.md`.

## Smaller open points

- The daily upload cap counts stored files (`dailyLimit` in `web/app/(app)/new/actions.ts`). A script could ask for many upload links before it stores the first file. Count the links too.
- The `protect-main` ruleset requires `test` only. `web` should be required too (G10.3).
- The logo is a working mark (`Mark` in `web/app/ui.tsx` and `web/app/icon.svg`).
- The new pages were checked with a fake Supabase and made-up orders, never with a live one.

## Watch out

- A change to the prompts, `worker/gate.py` or the skill turns every engine off until the parity eval runs again (G9.2). So make such changes before the baseline, not after it.
- The public pages promise only what `web/lib/legal.ts` and the worker do. `web/tests/site.test.ts` checks the main points. No student copy, no detector promise, no invented reviews (G1.1).
- The look is explained in `DESIGN.md`. The five versions on the home page live in `web/lib/versions.ts`, and a test checks each verdict.
- Signed-in pages are in `web/app/(app)/` and public pages in `web/app/(site)/`. The folder names in brackets are not part of the URL. Quote these paths in the shell.
