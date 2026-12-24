# Plan 5: Launch readiness

> **For any agent:** work it task by task and tick each step (`- [ ]`) in the same commit as the code (G11.1). Claude Code can use `superpowers:executing-plans`.

**Goal:** Everything the product needs before the first paying customer, except the steps that need the owner's accounts. The whole product also runs on one PC with one command, without any account.

**Architecture:** One new migration adds the order controls, an outbox of notices and early deletion. A small Supabase stand-in (PGlite with the real migrations, on localhost) and a practice worker let the web app and the worker run without Supabase, Google, StealthWriter or Claude. The worker PC sends the emails from the outbox. Order budgets finish Plan 4, Task 9.

**Tech Stack:** Next.js 16, Supabase, PGlite (already a dev dependency), Python 3.13 standard library (`smtplib`, `email`). No new dependency.

## Global Constraints

- G1.1, G1.3: no student copy, no detector promise. G2.1, G2.2: only synthetic text in tests. G3.1: secrets in files outside the project. G5.1: the practice worker never opens StealthWriter. G7.3: nothing is delivered without the operator. G8.1, G8.5: a limit or a spent budget pauses, it never fails an order early. G9.1: the practice engine can never run against a real project. G10.1: test first. G10.4: no merge.
- `worker/gate.py`, `worker/prompts/` and the skill stay unchanged, so a parity pass made before this plan stays valid (G9.2).
- The migration runs in Supabase before this branch is merged, after `20261218120000_operator_columns.sql`.
- An email holds an order code, a status, an amount and a link. Never a file name, never document text (G2.2).

## Decisions made without the owner (change them here first)

| Decision | Default | Why |
|---|---|---|
| Accepting work | `max_queue_words` = 5,000 words in the queue at once | An order of 5,000 words needs about 36 to 48 StealthWriter scans, close to a whole day of the $20 plan (50 scans a day). More would break the 24-hour promise. |
| What fills the queue | Paid and processing orders, and unpaid ones that already gave a TrxID | Counting every unpaid order would let one visitor who only looks at the price close the shop. An unpaid order that no longer fits is told not to pay yet. |
| Pausing | One switch in the admin settings, `orders_paused` | The settings form can't close ordering once it is open. |
| Upload cap | 10 links a day per customer, counted when the link is made | Counting stored files let a script take many links before it stored the first file. |
| Early deletion | The operator starts it from the order page, on request. Not for a paid order that is still in work: refund it first. | The trust and contact pages promise it, and there was no way to do it. |
| A paused order | Shows its reason to the operator, who can press Retry (a fresh budget) or refund it | Plan 4 says the operator decides, but there was no button for it. |
| Emails | Sent by the worker PC every 5 minutes, through any SMTP account. Gmail is the default. | No new service and no new dependency. The PC must be on for orders to move anyway. |
| Old emails | Not sent when older than 48 hours | After a long outage, late emails only confuse. |

## File Structure

| File | Job |
|---|---|
| `web/supabase/migrations/20261224010000_launch_readiness.sql` | Settings keys, `queue_words()`, `claim_upload()`, `notices` and its trigger, pause reason, early deletion, worker heartbeat |
| `web/local/db.ts`, `web/local/supabase-stub.sql` | A PGlite database with the real migrations, in memory for tests or in a folder for local runs |
| `web/local/supabase.ts` | The Supabase stand-in: the REST, auth and storage calls that the app and the worker make |
| `web/local/run.ts` | `npm run local`: the stand-in, the web app and the practice worker |
| `web/tests/local.test.ts` | The stand-in, driven by the real supabase-js client |
| `web/tests/db.test.ts` | The migration's rules |
| `web/lib/settings.ts`, `web/lib/orders.ts` | Pause, room in the queue, pause reason, engine label |
| `web/app/(app)/`, `web/app/(site)/` | The order form, the order page, admin settings and review, pricing |
| `web/app/robots.ts`, `web/app/sitemap.ts`, `web/next.config.ts` | Search engines, response headers |
| `worker/practice.py` | The practice worker: the real queue, pipeline and gate with a simulated StealthWriter and engine, localhost only |
| `worker/mail.py` | Sends the notices |
| `worker/budget.py` | Counts of one order: fusion calls and scans |
| `worker/queue.py`, `worker/supa.py`, `worker/fuse.py`, `worker/pipeline.py` | Notices, pause reasons, early deletion, budgets, engine details |
| `docs/go-live.md` | The owner's checklist |

---

### Task 1: The database

**Files:** create the migration, `web/local/db.ts`; move `web/tests/helpers/supabase-stub.sql` to `web/local/`. Modify `web/tests/helpers/db.ts`, `web/tests/db.test.ts`.

**Interfaces, for later tasks:**

```sql
settings: orders_paused (false), max_queue_words (5000)
queue_words() -> int                       -- service_role only
claim_upload(uid uuid, cap int) -> boolean -- service_role only, atomic
orders.pause_reason text                   -- operator only, set by the worker while processing
orders.delete_requested_at timestamptz     -- customers may read it
request_deletion(order_id uuid)            -- admin; awaiting_payment, delivered, refunded, partially_refunded
retry(order_id), refund(order_id, amount)  -- now also for a processing order with a pause_reason
notices(id, kind, order_id, detail, created_at, closed_at, result, tries)  -- service_role only
worker_seen(id, seen_at)                   -- service_role writes; admin_worker_seen() -> timestamptz
```

- [x] **Step 1: Write the failing tests** in `web/tests/db.test.ts`: the queue count, the upload claim under a full cap, notices for each status change (and none for a retry), the pause reason hidden from customers, retry and refund of a paused order, who may request a deletion and in which states, no TrxID and no payment after a deletion request.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all web tests.**
- [x] **Step 5: Commit.** `feat(web): database rules for the pause switch, the work limit, notices and early deletion`

### Task 2: The Supabase stand-in

**Files:** create `web/local/supabase.ts`, `web/tests/local.test.ts`.

**Interfaces:** `startLocal({ port, dir?, publishable, secret }) -> Promise<{ url, db, close() }>`. It listens on 127.0.0.1 only. The sign-in page at `/auth/v1/authorize` offers a test customer, a second customer and a test operator, so the app itself gets no test login.

- [x] **Step 1: Write the failing tests** with the real `@supabase/supabase-js` client: the PKCE sign-in; row-level security for two customers; `single`, `maybeSingle`, `in`, `order`, `limit`; an insert and an update that return rows; error codes `23505` and `not_allowed`; a signed upload, the size and type limits, list, download, a signed download with a file name, remove; the calls `worker/supa.py` makes.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all web tests and lint.**
- [x] **Step 5: Commit.** `feat(web): a local Supabase stand-in with the real migrations`

### Task 3: The practice worker and `npm run local`

**Files:** create `worker/practice.py`, `worker/tests/test_practice.py`, `web/local/run.ts`. Modify `worker/queue.py` (split `main()` into `main()` and `one_pass()`), `web/package.json`.

- [x] **Step 1: Write the failing tests:** a practice order reaches `review` through the real gate; the report says it is simulated; a Supabase URL that is not localhost is refused; the practice engine is not in the engine registry.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all worker tests, then one order through `npm run local`.**
- [x] **Step 5: Commit.** `feat: the whole product runs locally with one command`

### Task 4: Order controls in the web app

**Files:** modify `web/lib/settings.ts`, `web/lib/orders.ts`, `web/lib/files.ts`, `web/app/(app)/new/`, `web/app/(app)/orders/[id]/page.tsx`, `web/app/(app)/admin/`, `web/app/(app)/app-sidebar.tsx`, `web/app/(app)/sidebar.tsx`, `web/app/(site)/price.tsx`, `web/app/(site)/pricing/page.tsx`; tests in `web/tests/settings.test.ts`, `web/tests/orders.test.ts`.

- [x] **Step 1: Write the failing tests:** paused and full quotes; the largest order right now; the queue limit can't be under the largest order; a missing queue limit keeps ordering closed; no download after a deletion request; which paused orders the operator can retry; a failed sidebar read is not a zero.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.** The order page hides the bKash number while the order doesn't fit, and still takes a TrxID from someone who already paid.
- [x] **Step 4: Run all web tests, lint and build.**
- [x] **Step 5: Commit.** `feat(web): pause switch, work limit, early deletion and the worker's state for the operator`

### Task 5: Notices from the worker, and emails

**Files:** create `worker/mail.py`, `worker/tests/test_mail.py`. Modify `worker/supa.py`, `worker/queue.py`, `worker/__init__.py`, `worker/engines/claude.py` (deny the mail password file, C3), `worker/config.example.toml`, `worker/schedule.ps1`, `web/lib/legal.ts`, their tests.

Settings: `smtp_host`, `smtp_port`, `smtp_user`, `smtp_password_file`, `mail_from`, `operator_email`, `site_url`, `mail_dir` (write `.eml` files instead of sending).

- [x] **Step 1: Write the failing tests.** Queue: a stop adds one notice per kind in 12 hours, and shows its reason on the order; the reason goes away when work goes on; an early deletion is swept on the next pass; the pass records that the worker ran. Mail: each kind goes to the right person with the code and the link and nothing else; a sent notice is closed; an old one is skipped; a refused address stops after 5 tries; a failed login sends nothing and closes nothing; the password file must be outside the project.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all worker and web tests.**
- [x] **Step 5: Commit.** `feat(worker): email alerts for the operator and the customer`

### Task 6: Budgets and engine details (Plan 4, Task 9)

**Files:** create `worker/budget.py`, `worker/tests/test_budget.py`. Modify `worker/fuse.py`, `worker/pipeline.py`, `worker/queue.py`, `worker/__init__.py`, `worker/config.example.toml`, `web/lib/orders.ts`, `web/app/(app)/admin/orders/[id]/page.tsx`, their tests.

`max_fuse_calls_per_chunk = 6`, `max_scans_per_order = 0` (0: `max_rounds` for each chunk, and one spare for each). A call is counted in `budget.json` before it starts, so a worker that dies during the call still counts it. A limit or an unreachable engine gives the call back. A spent budget pauses that order only: the queue goes on.

- [x] **Step 1: Write the failing tests:** `test_a_spent_budget_pauses_the_order`, `test_a_limit_does_not_use_the_budget`, `test_a_crash_during_a_call_counts`, `test_retry_gives_a_fresh_budget`, `test_the_report_carries_engine_model_and_usage`, `test_gate_warnings_reach_things_to_check`, and the engine label in `web/tests/orders.test.ts`.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all worker and web tests, lint and build.**
- [x] **Step 5: Commit.** `feat: order budgets pause instead of burning limits; the review shows each engine`

### Task 7: Small launch gaps

**Files:** create `web/app/robots.ts`, `web/app/sitemap.ts`. Modify `web/next.config.ts`, `web/app/layout.tsx`, `worker/engines/claude.py`, tests.

- [x] **Step 1: Write the failing tests:** the sitemap lists every public page and no private one; Claude runs with `DISABLE_AUTOUPDATER=1` (an update would turn the engine off, G9.2).
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.** Response headers: no framing, no type sniffing, a short referrer.
- [x] **Step 4: Run all tests, lint and build.**
- [x] **Step 5: Commit.** `feat(web): sitemap, robots and response headers`

### Task 9: Correct a result by hand

Found in Task 8: the operator could only deliver a result or refund it. A wrong word had no fix.

**Files:** create `web/app/(app)/admin/orders/[id]/correct-result.tsx`. Modify `web/app/(app)/admin/actions.ts`, `web/app/(app)/admin/orders/[id]/page.tsx`, `web/lib/orders.ts`, `web/local/supabase.ts`, tests.

The operator downloads the result, fixes it in Word and uploads it. The browser sends the file straight to storage with a one-time link that only an admin gets, and only while the order is in review.

- [x] **Step 1: Write the failing tests:** when a result may be replaced; an upload link made for replacing works a second time on the same file; the action checks for an admin.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all web tests, lint and build, and try it in the browser.**
- [x] **Step 5: Commit.** `feat(web): the operator can replace a result with a corrected file`

### Task 8: Full orders, review and docs

- [x] **Step 1:** On the local stack, in a browser: a DOCX, a PDF and pasted text; payment, rejection, processing, review, delivery, download, refund, early deletion, the pause switch, a full queue, a phone-size screen. Fix what breaks, test first.
- [x] **Step 2:** Review the whole branch against the guardrails and fix what is found.
- [x] **Step 3:** Update `docs/SPEC.md`, `docs/agents/guardrails.md` (the "Checked by" cells), `AGENTS.md`, `docs/handoff.md`, and write `docs/go-live.md`.
- [x] **Step 4:** Run every suite, lint and build, and open a draft PR.

---

## After the tasks (a person, not an agent)

`docs/go-live.md` holds the owner's steps in order: the migrations, Google sign-in, the merges, the worker PC and its logins, the parity baseline, the mail account, one real order, then the price and the bKash number.
