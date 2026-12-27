# Plan 6: Review fixes and one-command go-live

> **For any agent:** work it task by task and tick each step (`- [ ]`) in the same commit as the code (G11.1). Claude Code can use `superpowers:executing-plans`.

**Goal:** Fix every problem found in the full review of 2026-12-27 (code, security, risk, UI, product, scale). Then make go-live one command: the owner puts the keys in one file, runs it, and the system comes up.

**Architecture:** The AI engine gets a tighter fence, and a check that runs the real `claude` program against a scripted model on this PC. The gate learns units, names and direction. Documents keep their paragraphs and their bold words. One new migration closes the holes in the database. The web app builds and runs without keys. `worker/golive.py` sets up the worker PC, Supabase and Vercel from one form file.

**Tech Stack:** Python 3.11 or newer with its standard library, Next.js 16, Supabase, PGlite. No new dependency.

## Global Constraints

- G1.1, G1.3: no student copy, no detector promise. G2.1, G2.2: only synthetic text in tests. G3.1: secrets stay in files outside the project. G5.1, G5.2: one StealthWriter account, stop at a login, a CAPTCHA or a limit. G6.1: meaning first. G7.3: nothing is delivered without the operator. G8.1: a limit pauses, it never fails an order early. G10.1: test first. G10.4: no merge.
- `worker/gate.py`, `worker/prompts/` and the engine change here. That is fine now, because `worker/evals/parity.json` has no baseline yet (G9.2). Make the baseline only after this plan is merged.
- The new migration runs after `20261224010000_launch_readiness.sql`. It must also be safe on a database that already has orders.
- No agent runs `worker/golive.py` with real keys. The owner does (G12.1).

## What the review found

Each line was seen in a run, a test or the code. The task that fixes it is in brackets.

**Can hurt a customer or the owner**
1. The AI engine starts with the owner's private writing rules, 78 personal skills (one is `humanizer`, which G6.6 bans), a tool server and web tools. So the owner's own style can change a customer's text. (1)
2. The engine can read the whole project folder, a local `web/.env.local` with the secret key too. Through its shell it can read any file on the disk (`cat < file`). (1)
3. An expired `claude` login, a lost connection and "You've hit your session limit" fail every paid order, one after another. They should pause it. (1)
4. Claude Code keeps a transcript of each run, with the customer's text, longer than the 14 days we promise. (1)
5. The gate lets these pass: million changed to billion, a dropped name, a lost percent sign, dollars changed to taka, "fell" changed to "rose", a lost "not". (2)
6. A PDF comes back as one big paragraph, with its headings glued into the text. Pasted text without blank lines does the same. (3)
7. One control character in a paste or a PDF fails the order after the payment. (3)
8. When the first words of a paragraph are bold, the whole rewritten paragraph becomes bold. (3)
9. A small file that unpacks to gigabytes can take the worker PC down. (3)
10. `report` (it can quote the document), the failure reason and the file name stay in the database after the 14 days. (5)
11. Admin rights follow the email address alone. With the Email provider on, somebody else could sign up with the owner's address. (5)

**Stops the service or loses orders**
12. The real worker has no schedule on Linux, and Linux has no `python` command. (7)
13. The site can't be built when Google Fonts is out of reach, and every page fails when the keys are missing. (6)
14. One order's "budget spent" email hides the same email of another order for 12 hours. (4)
15. After a StealthWriter limit the worker opens the site again every 15 minutes, all day. (4)
16. One made-up TrxID can fill the queue and close the shop. (5)
17. A payment on day 13 is accepted, and on day 14 the file is deleted. (5)
18. Nobody hears about it when the worker PC is off, because the emails leave from that PC. (6)
19. When Claude Code updates itself, the worker runs no order until the parity eval passes again. (8)

**Found later, in the last check**
26. A Word file with most of its words in tables, or in paragraphs with tracked changes, comments or links, is charged in full and comes back nearly unchanged. Nobody says so before the payment. (9)
27. With a personal Claude plan, Anthropic can keep a customer's text for 5 years and train on it, if one setting is on. Nobody asks the owner about it. (9)
28. The worker sent a new Supabase secret key as a Bearer token too, and Supabase says never to do that. (8)
29. The free Supabase plan makes no backups, and who paid what stands nowhere else. (9)
30. The development server prints the text that somebody pastes into an order, against G2.2. (9)
31. Some worker tests used the default folders. On the worker PC these are the live ones. (9)
32. A site key that was once set by hand for all environments stays open to every preview build, also of a branch from Dependabot with a new package. Go-live changed only its value. (9)

**The operator and the customer miss something**
20. The operator can't find an order after it is delivered, so an early deletion, a refund or a correction is not possible then. (5, 6)
21. "My orders" loses the file name at a window width of 1,024 px, and every public page is too wide for a 320 px phone. (6)
22. In the local copy a development button covers the account menu. (6)
23. Google refuses its sign-in inside the Facebook and Messenger apps, and the login page does not say so. (6)
24. The trust page says Vercel only sees "the pages you open", but Vercel also counts the words. (6)
25. A shared link has no preview. (6)

## Decisions made without the owner (change them here first)

| Decision | Default | Why |
|---|---|---|
| The engine's tools | File tools only, no shell. The worker runs the skill's two scripts before the engine starts | The shell had a way around every rule we could write. It also ends the need for a `python` command on Linux. |
| Claude's key | A file, `~/.humanizer/anthropic_api_key`. Without it, the `claude` login of the PC | Anthropic's terms ask services to use an API key, not a personal subscription login. The owner decides. |
| The fusion model | `claude-opus-5-6` | It is newer than `claude-opus-5-5`, and there is no baseline yet, so the change costs nothing now. |
| A lost "not" | A warning for the operator, not a refusal | "Did not approve" and "rejected" say the same. Code can't tell, a person can. |
| A dropped name, a changed unit, a turned direction | The gate refuses the text | The core promise. The engine can always put the word back or keep the original sentence. |
| Rest after a StealthWriter stop | 60 minutes, or until the operator logs in again | A visit every 15 minutes gets nothing done and looks like a robot. |
| Payment window | 10 days from the order | The work and the download still fit in the 14 days. |
| Made-up TrxIDs | After one rejection the unpaid orders of that customer hold no place in the queue. After 5 in 30 days the customer writes to us, and the operator can enter the payment | A typo costs nothing, and a joker can't close the shop. |
| A delivered order | Can be refunded once, all or in part, and corrected. After a part refund the customer keeps the file | The refund page asks customers to report wrong sentences. |
| After 14 days | The file name, the failure reason and the "Things to check" text go too | The privacy page names what we keep, and these are not on it. |

## File Structure

| File | Job |
|---|---|
| `worker/engines/claude.py`, `worker/engines/base.py` | The fence, the key file, the login pause |
| `worker/fence.py` | The real `claude` against a scripted model on this PC: does the fence hold? |
| `worker/gate.py`, `worker/meaning.py` | Units, names, direction, "not" |
| `worker/docio.py`, `worker/pdftext.py` | Clean text, paragraphs from a PDF, kept formatting, safe archives |
| `worker/queue.py`, `worker/supa.py`, `worker/__init__.py` | One notice per order, the rest after a stop, private files |
| `web/supabase/migrations/20261227010000_review_fixes.sql` | The database rules |
| `web/lib/`, `web/app/` | The site without keys, fonts in the repo, layout, order search, health address |
| `worker/schedule.py` | The schedule on Linux and on Windows |
| `worker/golive.py`, `worker/cloud.py` | The go-live command, and its Supabase and Vercel calls |
| `docs/go-live.md` | The owner's checklist, rewritten around the command |

---

### Task 1: The engine's fence

**Files:** modify `worker/engines/claude.py`, `worker/engines/base.py`, `worker/fuse.py`, `worker/mail.py`, `worker/__init__.py`, `worker/config.example.toml`; create `worker/fence.py`, `worker/tests/test_fence.py`; tests in `worker/tests/test_engine_claude.py`, `worker/tests/test_fuse.py`.

- [x] **Step 1: Write the failing tests:** the command asks for the five file tools only, no settings files, no tool servers, no skills, no saved session; the engine works from the skill folder; the worker makes the freeze list and the alignment before each run; a key file reaches Claude through a helper and never through the environment; a login error raises `EngineBlocked` with the words the operator needs; every limit and connection wording of Claude Code 2.1.220 pauses.
- [x] **Step 2: Write `test_fence.py`:** the real `claude` with a scripted model. It can read the job and the skill and write in the job. It can't read another job, the key or the project, write anywhere else, run a command or reach the web. Skipped when `claude` is not installed.
- [x] **Step 3: Run them and see them fail.**
- [x] **Step 4: Implement.** The parity eval runs the same check first.
- [x] **Step 5: Run all worker tests, commit.** `fix(worker): fence the engine off from personal settings, skills and the project folder`
- [x] **Step 6: The desk (found while working on Task 4).** A run could write any file in the order's folder, and the worker trusts a later round, a score and a finished result without a second gate. Now each run gets a desk, a fresh copy, and only the draft, the log and new terms come back. `fix(worker): the engine works on its own desk, so nothing skips the gate`

### Task 2: The gate

**Files:** create `worker/meaning.py` (amounts, names, direction, "not"); modify `worker/gate.py`, `worker/evals/__init__.py` (the fingerprint covers it), `worker/prompts/rules.md`, `docs/agents/humanization-playbook.md`, `worker/queue.py`; tests in `worker/tests/test_gate.py`, `worker/tests/test_budget.py`.

- [x] **Step 1: Write the failing tests:** "$5 million" to "$5 billion", "5M" equal to "5 million", 12% to 12, dollars to taka, 17 days to 17 weeks, a dropped name, a name at the start of a sentence, "fell" to "rose", a lost "not" as a warning; and rewordings that must still pass.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.** Three full honest rewrites of the parity fixtures must pass with no finding. On 60 new honest sentence pairs it refused one.
- [x] **Step 4: Run all worker tests, commit.** `fix(worker): the gate checks units, names and direction`

### Task 3: Documents in and out

**Files:** modify `worker/docio.py`, `web/lib/words.ts`, `web/app/(app)/new/actions.ts`; create `worker/pdftext.py`, `worker/tests/test_pdftext.py`; tests in `worker/tests/test_docio.py`, `web/tests/words.test.ts`.

- [x] **Step 1: Write the failing tests:** control characters are dropped; a Windows text file is read; pasted text with one line per paragraph keeps its paragraphs, and a wrapped email joins its lines but not its sign-off; a PDF keeps headings, paragraphs and lists, across a page break too; a bold lead-in stays bold and the rest does not; an archive that unpacks too large is refused in the worker and on the site; the site refuses a locked or scanned PDF, text that is not English and a file with nothing to rewrite before anyone pays; a typed list number stays in place.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.** The PDF reader was tried on files from LibreOffice, Chrome and TeX.
- [x] **Step 4: Run all tests, commit.** `fix: documents keep their paragraphs and their formatting`

### Task 4: The queue

**Files:** modify `worker/queue.py`, `worker/supa.py`, `worker/sw_driver.py`, `worker/mail.py`, `worker/__init__.py`; create `web/supabase/migrations/20261227010000_review_fixes.sql` with the new notice kind; tests in `worker/tests/test_queue.py`, `worker/tests/test_config.py`, `worker/tests/test_mail.py`, `worker/tests/test_sw_driver.py`, `worker/tests/test_supa.py`.

- [x] **Step 1: Write the failing tests:** two orders with a spent budget give two notices; after a StealthWriter stop the browser stays closed for the rest time, and a login ends the rest; a stop of one text rests only that order; an order that waits for the engine opens no browser; abandoned uploads are looked for once a day; new files are private on Linux and a key file others can read is closed; the failure reason names the file with the details.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all worker tests, commit.** `fix(worker): notices per order, a rest after a stop, private files`

### Task 5: The database

**Files:** create `web/supabase/migrations/20261227010000_review_fixes.sql`; modify `web/local/supabase.ts`, `web/tests/helpers/db.ts`, `worker/mail.py`; tests in `web/tests/db.test.ts`, `web/tests/local.test.ts`, `worker/tests/test_mail.py`.

- [x] **Step 1: Write the failing tests** for every database rule in the tables above: admin only through Google, rejected TrxIDs, the payment window, refund and correction after delivery, the search, what is forgotten after 14 days, and the migration on a database with old orders.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all web tests, commit.** `fix(web): database rules for payments, admins, corrections and retention`

### Task 6: The web app

**Files:** `web/proxy.ts`, `web/next.config.ts`, `web/lib/`, `web/app/`, tests in `web/tests/`.

- [x] **Step 1: Without keys.** The site builds, every public page works, sign-in and ordering say that they open soon. Fonts come from the repo.
- [x] **Step 2: Layout.** The order table follows its own width, and nothing is wider than a 320 px screen. The development button moves out of the way.
- [x] **Step 3: The operator.** Find any order by code, email or TrxID. Refund and correct a delivered order.
- [x] **Step 4: The customer.** The order page refreshes itself, the login page helps inside Facebook and Messenger, the contact link carries the order code, a shared link has a preview.
- [x] **Step 5: The watch from outside.** `/api/health` answers 503 when the worker has been silent too long. A GitHub workflow asks once an hour, and a failed run emails the owner.
- [x] **Step 6: The words.** Trust, privacy and refund pages say what really happens.
- [x] **Step 7: Run all web tests, lint, types and build. Check every page in a browser. Commit in small steps.** Every page at six widths, the app in both themes, and one full order of each kind.

### Task 7: Linux

**Files:** create `worker/schedule.py`, `worker/tests/test_schedule.py`, `web/local/python.ts`, `web/tests/python.test.ts`; modify `worker/schedule.ps1`, `worker/sw_driver.py`, `worker/queue.py`, `web/local/run.ts`, `worker/requirements.txt`, `.github/dependabot.yml`.

- [x] **Step 1: Write the failing tests:** the unit files for systemd; the Windows path still calls `schedule.ps1`; `npm run local` finds `python3`. When nobody is signed in to the desktop (a restart after a power cut), the pass says so by email and starts no rest.
- [x] **Step 2: Implement, run all tests, commit.** `feat(worker): run on a schedule on Linux`

### Task 8: One command to go live

**Files:** create `worker/golive.py`, `worker/cloud.py`, `worker/tests/test_golive.py`, `worker/tests/test_cloud.py`, `worker/tests/fakecloud.py`, `web/supabase/applied.sql`, `web/tests/applied.test.ts`; modify `worker/sw_driver.py` (it remembers a login that worked) and `worker/supa.py` (a new secret key goes in the `apikey` header only).

- [x] **Step 1: Check each call** against the published API descriptions of Supabase and Vercel.
- [x] **Step 2: Write the failing tests** against fake servers: an empty form, a half-filled form, a wrong key, a second run that changes nothing, the migrations on a new and on an old database. No key ever appears in the output.
- [x] **Step 3: Implement.** Every step can run again. Each one ends as done, waiting for you, or failed with the reason.
- [x] **Step 4: Run all worker tests, commit.** `feat(worker): one command to go live`

### Task 9: Docs and the last check

- [x] **Step 1:** Rewrite `docs/go-live.md`. Update `docs/SPEC.md`, `docs/agents/guardrails.md`, `docs/handoff.md`, `AGENTS.md`, `web/README.md` and `DESIGN.md` where they changed.
- [x] **Step 2:** One full order on the local copy in a browser, on the new code: DOCX, PDF and pasted text.
- [x] **Step 3:** Review the whole branch against the guardrails and fix what is found.
- [x] **Step 4:** Run every suite, lint, types and build. Open a draft PR.

---

## After the tasks (a person, not an agent)

`docs/go-live.md`: the keys, the command, the two logins, the parity baseline, one real order.
