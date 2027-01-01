# Spec: done-for-you humanizer for business professionals

Status: agreed 2026-12-14 (grilling session). Working name: placeholder until the landing page is designed.

**Two versions (owner's decision, 2026-12-27).** Version 1 opens first: the operator humanizes each paid document outside the system and uploads the finished file. Claude and StealthWriter are not connected. Version 2 is the automatic work that the rest of this spec describes. It is built and stays in the repo. The setting `automatic` in the database says which one runs, and `python3 -m worker.golive` writes it.

## Problem Statement

Business professionals, many of them non-native English writers, draft reports, proposals and emails with AI help. Clients and employers increasingly run AI detectors (GPTZero, Originality.ai, Copyleaks) or simply react to AI-sounding text. Humanizer tools exist, but every humanized copy drifts somewhere: a wrong number, an invented name, a garbled term, a dropped clause. The buyer has to compare copies and fix them by hand, or pay a freelancer and hope.

## Solution

Upload a document, see the price, pay, and get back the same document, humanized, with every number, name and term intact and a human score shown. Behind it: the document is split into ~1,000-word chunks, StealthWriter makes 5 copies of each chunk, Claude Code fuses the best faithful sentences from those copies (the stealth-humanizer skill), the fused text is scored and revised up to 3 rounds, and an operator approves the result before the customer can download it.

## User Stories

Customer
1. As a customer, I want to sign in with Google, so that I don't need another password.
2. As a customer, I want to upload a DOCX, a PDF, or paste text, so that I can use whatever I have.
3. As a customer, I want to see the word count and the price before I pay, so that there are no surprises.
4. As a customer, I want to pay by bKash and enter my transaction ID, so that I can pay the way I already do.
5. As a customer, I want to see each order's status (awaiting payment, paid, processing, in review, delivered), so that I know where it is.
6. As a customer, I want to download the result as a DOCX with my headings, tables and styles intact, so that I don't have to reformat.
7. As a customer, I want to see the final human score, so that I know what I'm getting.
8. As a customer, I want my order history, so that I can re-download within 14 days.
9. As a customer, I want my files deleted after 14 days, so that my confidential documents don't sit on someone's server.
10. As a customer, I want delivery within 24 hours, so that I can meet my deadline.

Operator
11. As the operator, I want a list of orders awaiting payment with their transaction IDs, so that I can check bKash and mark them paid.
12. As the operator, I want to set the price per 1,000 words, so that I can change pricing without a deploy.
13. As the operator, I want paid orders processed automatically on a schedule, so that I don't run each step by hand.
14. As the operator, I want a review queue showing each result's score per chunk, the chunks below target, and the fusion's "things to check", so that I catch meaning errors before delivery. I can download the original to compare, and replace the result with a file I corrected.
15. As the operator, I want to click Deliver, or mark an order (or part of it) refunded, so that I stay in control of what customers receive. After the delivery I can still correct the file or refund it, because customers find mistakes when they read.
16. As the operator, I want failed orders flagged with the reason (fusion error, a bad file, StealthWriter stopping on the order for 36 hours, a network error 5 times), so that I can fix and retry them. A login page, the daily limit, a CAPTCHA, an AI limit or a spent budget pauses the order instead. Its page shows the reason, and I can retry or refund it.
17. As the operator, I want the worker to resume a half-finished order where it stopped, so that a daily limit or a closed window costs nothing.
18. As the operator, I want to move the worker to another PC by copying a config file and logging in once, so that I'm not tied to one machine.
19. As the operator, I want to pause new orders and to limit the work in the queue, so that I can keep the 24-hour promise.
20. As the operator, I want an email when a payment, a review, a failure or a stopped worker needs me, so that I don't watch the site.
21. As a customer, I want an email when my payment is confirmed or not found, when the result is ready and when I'm refunded.
22. As a customer, I want my files deleted earlier when I ask for it.
23. As the operator, I want to find any order by its code, the email or the TrxID, closed ones too, so that I can answer a message about it.

## Implementation Decisions

**Version 1, by hand** (`automatic` is false)
- On the page of a paid order the operator downloads the original and uploads the finished DOCX (`hand_in()` in the database). The order goes to `review`, and "Approve and deliver" stays a step of its own. A measured score is optional, and without one the customer sees none.
- The same form is there for an order that the worker failed or paused in version 2, so the operator can always finish it by hand.
- The worker PC still runs: it sends the emails, deletes the files after 14 days and saves the list of orders. A paid order waits for the operator and not for the worker, so it does not count as a silent worker.

**Modules** (version 2, except the web app)
- **Worker (Python, runs on the operator's PC).** A deterministic pipeline per order folder, resumable at every step. It calls Claude Code headless (`claude -p`) only for the judgment step (fusion and revision), and Playwright only for StealthWriter. Steps: extract → chunk → copies → fuse → score/revise → rebuild → report.
- **Document I/O.** DOCX body paragraphs are the unit. Headings, title, short lines (< 8 words), paragraphs with hyperlinks, and tables are never sent to StealthWriter and stay untouched. PDF and pasted text are first turned into a DOCX, then handled the same way. For a PDF, `worker/pdftext.py` works out the headings, paragraphs, lists and simple tables from where the text stands on the page; repeated headers and footers become one, page numbers go. It runs in its own process with a time and a memory limit. In pasted text a line break ends a paragraph, unless the text was wrapped at a fixed width as in an email. Rebuild edits the original DOCX in place, paragraph by paragraph, so styles survive. A rewritten paragraph takes the look that most of it had; words with a look of their own (a bold "Note:") keep it where they come back. A typed list number or bullet is not sent to anyone and stays in place.
- **Checks before payment.** The site refuses what the worker could not do: a broken, locked, scanned or oversized file, text that is not English, and a file with no text to rewrite (`web/lib/words.ts`). Tables, headings, short lines and paragraphs with a link, a footnote, a comment, a tracked change or a line break come back unchanged. When they are a quarter or more of a Word file, the order page says so before the payment. The site and the worker decide this by the same rule (`web/lib/docx.ts`, `_kind()` in `worker/docio.py`), and a test compares them.
- **Chunker.** Paragraphs grouped into chunks: close at 900 words, never over 1,000. A paragraph over 1,000 words is split at sentence boundaries; its pieces keep the paragraph's index so rebuild rejoins them. A last chunk under 150 words merges back when it fits.
- **Plain-text mode for the skill.** The skill was written for LaTeX and treats `$...$` as math, which breaks business text ("$5M. Costs rose."). `STEALTH_PLAIN=1` turns math and brace handling off in its sentence splitter and aligner. The worker sets it for itself and for Claude.
- **StealthWriter driver.** Playwright with a persistent Chrome profile (logged in once by the operator), the skill's `sw_receiver.py` in a thread, and the skill's `sw_helper.js` injected into the page. One account, its daily limits, the helper's pauses. Login page, CAPTCHA, daily limit, or a browser that will not start → the browser stays closed for an hour (`sw_rest_minutes`), the order stays `processing` with the reason on its page, and paid orders behind it are not started. A login with `--login` ends the rest at once. A stop that may be about one text (over the word limit, no score) rests only that order and the next one goes on; two of those in one pass count as a stop of the site. The browser opens at the first copy or scan, so an order that only waits for the engine opens none. An order StealthWriter keeps stopping on for 36 hours (over the word limit, no score) fails, and so does one that meets a network error on 5 passes. Freeze words are not entered automatically in v1.
- **Fusion contract.** Claude gets the chunk, the 5 JSON copies (with V2 sentence colors and links) and the skill. It writes only the fused text: exactly as many paragraphs as the chunk, same order, blank-line separated. The worker rejects any other shape. Claude works on a desk, a fresh copy of these files inside the order's folder. The worker takes back only the draft, the log and new terms, so no other file of the order can come from a run.
- **Quality loop.** Score each round with StealthWriter "Check for AI" (V2). Stop at ≥ 90% human or after 3 rounds; keep the best round. The overall score is the word-weighted mean of chunk scores. Chunks below 90% are listed for the operator.
- **Web app.** Next.js (App Router) on Vercel, Supabase for Postgres, Storage and Auth (Google provider only). Admin is decided by an email allowlist, and only for an account that was made with Google, so nobody gets in with the owner's address over another sign-in method. Private storage buckets, signed download URLs. The service-role key lives only on the worker and in server code, never in the browser.
- **Queue.** The worker polls Supabase for `paid` orders, sets `processing`, works the order folder, uploads the result, and sets `review` with the scores. It deletes storage files of orders older than 14 days on each run, and once a day the uploads that never became an order. The order folders and the key files are private to the user of that PC.

- **Gate and engines.** Plain code (`worker/gate.py`) checks every fused text against the original before a scan is spent. The worker tries the engines in `fusion_engines` in order, and only those with a pass in `worker/evals/parity.json` for their exact version, model, prompts, gate and skill. Today that is Claude, once its baseline is recorded.
- **Taking work.** The queue holds the words of paid and running orders, and of unpaid ones that gave a TrxID and whose customer had none rejected in the last 30 days. An order that doesn't fit under `max_queue_words` is refused, and an unpaid one that no longer fits is told not to pay yet.
- **Payments.** The first TrxID comes within 10 days of the order, so the work and the download fit in the 14 days. After five rejected TrxIDs in 30 days a customer writes to us, and the operator enters the payment on the order's page.
- **What stays after 14 days.** The order record: date, email address, word count, price, status, score and TrxID. The database drops the file name, the "things to check" and the failure reason together with the files.
- **A second copy of the records.** Once a day the worker saves a list of all orders on its PC, without anything of a document, and keeps the last 30 (`save_records()` in `worker/queue.py`). The free Supabase plan makes no backups.
- **Budgets.** Each order has a number of AI calls per chunk and of detector scans (`worker/budget.py`). A spent budget pauses it until the operator decides.
- **Emails.** A trigger on `orders` writes to the `notices` table, the worker adds its own stops, and `worker/mail.py` sends them over SMTP from the worker PC. An email holds an order code, a status, an amount and a link.
- **A look from outside.** The emails leave from the worker PC, so that PC can't tell anybody that it is off. `/api/health` on the site says whether the worker was seen lately and whether its emails go out, and GitHub asks it once an hour (`.github/workflows/watch.yml`). A failed look makes GitHub email the owner.
- **Staying awake.** A free Supabase project is paused after about a week with hardly any requests. `/api/health` reads the database, and Vercel asks it four times a day (`web/vercel.json`), next to GitHub's hourly look and the worker.
- **Going live.** `python3 -m worker.golive` sets up the accounts and the worker PC from one form file outside the project. It changes nothing that is fine already, and it opens for orders as the last step. The site also builds and runs without any key, and then it says that ordering is closed. The owner's guide is `docs/go-live.md`.
- **The local copy.** `npm run local` in `web/` runs the web app, a Supabase stand-in with the real migrations and a practice worker with simulated copies. It needs no account.

**Order states**

```
awaiting_payment → paid → processing → review → delivered      version 2
awaiting_payment → paid → review (the operator's upload) → delivered      version 1
failed | paused → review (the operator's upload)
                                 ↘ failed (reason) → paid (retry)
processing with a pause reason → paid (retry)
paid | review | failed | paused | delivered → refunded | partially_refunded
```

An order is refunded once. After a part refund of a delivered order the customer keeps the file, after a full refund not. A corrected file can replace the result in `review`, and after the delivery; then the customer gets an email.

**Schema.** The migrations in `web/supabase/migrations/` define it: `orders`, `settings`, `admins`, `notices`, `upload_claims`, `worker_seen`.

**Pricing.** Per 1,000 words (rounded up), prepaid, BDT, set by the admin in `settings`.

**Scheduling.** `python -m worker.schedule` runs the worker every 15 minutes and the emails every 5 minutes on whichever PC holds `worker/config.toml` and the StealthWriter login: with systemd timers on Linux, with the Task Scheduler on Windows. When nobody is signed in to the desktop, Chrome can't open, so the orders wait and the operator gets an email.

**Capacity.** The binding limit is StealthWriter scans. Free plan: about 1 chunk a day (building and testing only). Starter ($20/mo, 50 scans/day): about 5,000 words a day. Each chunk of about 900 words needs 5 scans for the copies and 1 to 3 for its rounds, so an order of 5,000 words needs 36 to 48. Measure it with real orders before raising `max_queue_words`. The limits of the Claude account are the next ceiling: a personal plan has a session limit and a weekly one, an API key has a rate limit.

## Testing Decisions

- Test external behavior at the highest seam: `pipeline.process(job_dir, source, sw, fuse)` with a fake StealthWriter (writes copy files) and a fake fusion (writes fused text). One test proves a DOCX goes in and a DOCX with the same headings and rewritten paragraphs comes out.
- Unit tests only where logic branches: extraction rules, chunking limits and index mapping, fused-output validation, score loop stopping rules, plain-mode sentence splitting.
- The live StealthWriter site is not in the tests. Its driver is tested against a made-up page, and Plan 1, Task 8 describes the run with the real one.
- `python -m worker.fence` runs the real Claude Code against a scripted model on this PC. It costs nothing, and the worker tests run it where `claude` is installed.
- The go-live command is tested against made-up servers that answer like Supabase, Vercel, Google and Anthropic (`worker/tests/fakecloud.py`).
- Prior art: the skill's own `tests/` (unittest, temp folders, no fixtures). Worker tests use pytest with `tmp_path`, no frameworks or mocks libraries: plain fake classes.
- Web app: route handlers and price calculation tested; RLS policies checked with two test users (customer A cannot read B's orders).

## Out of Scope

- **Students and graded academic work.** No marketing, features or checks aimed at assignments, theses or Turnitin. Decided 2026-12-14.
- Futuristic motion-graphics landing page (later, separate spec).
- Card or international payments, merchant-of-record services.
- StealthWriter's API, and the Claude API without Claude Code (the copy files make swapping the engine a local change).
- Entering freeze words in StealthWriter automatically.
- Multiple StealthWriter accounts, account rotation, CAPTCHA solving.
- Customer-facing guarantee of 100% human.

## Further Notes

- Accepted risks: StealthWriter's terms forbid reselling without written permission and abuse by automated means; an account ban stops the service. Sending StealthWriter a request for written permission is recommended. Quality evidence so far is StealthWriter scoring itself.
- Open risk: Anthropic asks services to use an API key, and a personal Claude plan is made for ordinary, individual use. On a personal plan one setting also lets Anthropic keep the texts for 5 years and train on them. So go-live takes an API key first, and without one it asks the owner if that setting is off.
- Accepted risk (owner's decision, 2026-12-14): the fusion step runs Claude Code unattended on untrusted customer text with edit rights and `Bash(python:*)` in the project folder, so a document with hidden instructions could try to change files or run code on the worker PC. The operator's review before delivery is the control. Consequence for Plan 3: keep secrets (the Supabase service key) outside the project folder, because Claude can read files there.
  Plan 3 narrowed this once the worker PC started holding the Supabase secret key: the key is read from a file outside the project folder, never from the environment.
  Plan 6 closed the rest: Claude has file tools only and no shell, it reads the skill and the order's own folder and nothing else, and nothing personal of the PC reaches its prompt. `python -m worker.fence` tries to break this with the real program.
- Accepted limits of the worker queue: retention deletes an order's files 14 days after `created_at` whatever its status, so an order still in `review` after 14 days loses its output. Only one worker PC may be scheduled at a time: the lock is per PC, and a second PC would process the same orders.
- The privacy policy must say documents pass through StealthWriter and Anthropic (Claude) and are deleted after 14 days.
- Build order: **Plan 1** worker pipeline on local files → **Plan 2** web app (auth, upload, price, payment, orders, admin) → **Plan 3** queue integration, retention and scheduler. Plans 2 and 3 are outlined in `docs/superpowers/plans/2026-12-14-worker-pipeline.md` (end) and get full plans when Plan 1 lands, because its smoke run may change the StealthWriter details.
