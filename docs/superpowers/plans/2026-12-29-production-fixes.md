# Plan 8: The last fixes before production

> **For any agent:** work it task by task and tick each step (`- [ ]`) in the same commit as the code (G11.1).

**Goal:** Fix every problem that the last look before production found. Each one was proven first, with a run or a test. Nothing else changes.

**Architecture:** Small changes at the place where each problem starts. One new migration. No new dependency.

## Global Constraints

- G2.1, G2.2: only made-up text in tests. G5.1: the tests never ask the real StealthWriter site. G7.3: nothing is delivered without the operator. G10.1: test first. G10.4: no merge without the owner.
- `worker/gate.py`, `worker/meaning.py`, `worker/prompts/` and the skill do not change here. So the quality baseline is not touched (G9.2).
- Plan 7 (the Claude API engine) is open on another branch. This plan changes no file of it.

## What was found, how we fix it, and the risk of the fix

### 1. Chrome blocks the worker (stops every order)

- **Proof:** Chrome 159 refuses a call from a public page to a program on the same computer, unless the page has a permission. Our helper in the StealthWriter page needs that call. On the real address, with a stand-in page: `Failed to fetch`. With the permission: it works.
- **Strategy:** The worker gives this one permission to the StealthWriter address only, at every start. A test with the real Chrome holds it, because Chrome updates itself.
- **Risk:** Low. No other site gets the permission, and the receiver still checks who is calling. A Chrome that does not know the permission stops with a clear reason and does not hang.

### 2. An order whose files are gone can still be delivered

- **Proof:** `deliver()` on an order with deleted files makes it "delivered". The customer gets "Your document is ready", and there is nothing to download. `retry()` sends such an order back to the queue. A payment that was checked too late can't be marked paid and can't be refunded.
- **Strategy:** The database refuses both. A payment that waits on an order without files can be refunded. The page hides the buttons that can't work and says what is left to do.
- **Risk:** Low. Only orders with deleted files behave in a new way. The functions keep their names and grants.

### 3. One failed deletion blocks all later ones, and nobody hears of it

- **Proof:** One order whose file could not be removed kept the files of the next order for three passes. No email went out. We promise 14 days (G2.3).
- **Strategy:** Each order is cleaned on its own. The error still goes to the log at the end of the pass. When an order is a day late, the operator gets an email, at most one in 12 hours.
- **Risk:** Low. The order of the steps stays: files first, the mark last. A short network failure sends no email.

### 4. A broken connection fails a paid order

- **Proof:** `SSLError` and `OSError` while talking to Supabase are not seen as network errors, so the order fails at once. It should be tried again.
- **Strategy:** `_call` in `worker/supa.py` turns every operating system error into a network error. That is the one door to Supabase.
- **Risk:** Low. An answer from Supabase, such as 400 or 403, still counts as it did.

### 5. Emails get lost, and nobody hears of it

- **Proof:** Gmail answers "try again later" (4xx) for 25 minutes, and the email is dropped for good. One message that Gmail can't take blocks all later ones. When the mail password stops working, no email goes out, and every sign says that all is well.
- **Strategy:** "Try again later" and the daily limit don't count as a try. One bad message counts as refused, and the others go on. `/api/health` answers `emails_stuck` when an email waits for more than 2 hours, and then GitHub tells the owner.
- **Risk:** Low. A refused address still stops after 5 tries, and 48 hours is still the end.

### 6. Text with only short lines can be paid for

- **Proof:** 12 lines of 5 words: the site takes them, the worker finds nothing to rewrite, and the order fails after the payment. Seven words behind a typed "1." do the same, in a Word file too.
- **Strategy:** The site uses the worker's own rule for paragraphs (`web/lib/text.ts`). One file of examples (`web/tests/fixtures/pasted.json`) is read by the tests of both sides, so the rules can't drift apart. On 4,000 random texts both sides gave the same paragraphs.
- **Risk:** Medium: a wrong rule would refuse good text. So the site refuses only when not one paragraph can be rewritten.

### 7. A small Word file can take the site down

- **Proof:** A 60 KB file used 1 GB of memory and 10 seconds. Our size limit looks at parts named `.xml`, but a file can name its main part `.bin`. And 20 MB of XML full of tags, under the limit, needed 2 GB and 18 seconds.
- **Strategy:** The reader gets only the parts that we unpacked and measured, so a file is also unpacked once and not twice. The limit is 20 MB of XML and one million tags.
- **Risk:** Low. A document of 20,000 words in which every word has its own look has half of these tags, and a test takes it. mammoth accepts an open archive, but its types don't say so. Tests hold it.

### 8. A result can stay in the storage for good

- **Proof:** A result that no order points to is never deleted. It can happen when a corrected file is uploaded while the order's files are deleted.
- **Strategy:** The daily look for left files also removes every result older than 14 days. An order is never younger than its result, so such a result is always past its time.
- **Risk:** Low. No live result is that old.

### 9. Text without spaces beats the price and can hang the worker

- **Proof:** 511 words glued with invisible spaces count as 9 words. 400 KB of `1,1,1,` count as 9 words too. The number check needs 10 seconds for 8 KB of that, and four times as long for twice the text.
- **Strategy:** An invisible space counts as a space. A document with more than 20 characters per word, and 2,000 on top, is refused before the payment. In the worker one such block is not prose: it comes back as it is, like a table, and the order goes on.
- **Risk:** Low. English has about 6 characters per word, and a list of web addresses fits in the 2,000.

### 10. The tests of `main` fail since 28 December

- **Proof:** One worker test had an order with a fixed date of 14 December, but it runs with the real clock. After 14 days our own rule deletes the files of that order, so the test fails, and with it the check of every pull request.
- **Strategy:** The order of that test is placed "now". No other test mixes a fixed date with the real clock.
- **Risk:** None for the product. Only the test changes.

## Looked at, and no fix needed

- **Somebody changes their email to the owner's.** Supabase always asks the new address to confirm (`internal/api/user.go` in supabase/auth). An address that already has an account is refused.
- **The new version of Next.js** fixed security holes. Our code uses none of the risky patterns, and the new version is in `main`.
- **A PDF with only a table or short lines.** Only the worker can read its layout. The order fails, the operator gets an email and refunds it. No wrong file goes out.
- **A PDF that unpacks to gigabytes.** 300 MB in one PDF needed 1.1 GB and 4 seconds on the site. Real scans unpack to a large size too, so there is no clean limit. The worst case: one copy of the site restarts and nothing is lost. An account can send 10 files a day. The worker reads a PDF in its own process with a limit.
- **One sentence of more than 1,000 words.** StealthWriter refuses it, the order waits and the operator gets an email.
- **Two customers who order in the same second** can both get the last room. The queue is then one order over the limit.

## Tasks

- [x] **Task 1:** the Chrome permission. `worker/sw_driver.py`, `worker/tests/test_sw_driver.py`
- [x] **Task 2:** orders without files. A new migration, `web/lib/orders.ts`, the two admin pages, `web/tests/db.test.ts`, `web/tests/orders.test.ts`
- [x] **Task 3:** the deletion after 14 days, old results (8), and the test with the old date (10). `worker/queue.py`, `worker/mail.py`, `worker/tests/test_queue.py`, `worker/tests/test_mail.py`
- [x] **Task 4:** network errors. `worker/supa.py`, `worker/tests/test_supa.py`
- [x] **Task 5:** emails and the health check. `worker/mail.py`, `web/lib/health.ts`, `web/app/api/health/route.ts` and their tests
- [x] **Task 6:** what the site takes (6, 7, 9). `web/lib/docx.ts`, `web/lib/files.ts`, `web/lib/text.ts`, `web/lib/words.ts`, `worker/docio.py` and their tests
- [ ] **Task 7:** all tests, the build, one order of each kind on the local copy, `docs/handoff.md` and `docs/go-live.md`
