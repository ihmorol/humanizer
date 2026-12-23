# Go live: the owner's checklist

Everything here needs your accounts, your money or your decision, so no agent did it. Work from the top. Written 2026-12-24.

To see the finished product first, without any account: `cd web`, `npm install`, `npm run local`, then open http://localhost:3000.

## 1. Supabase

1. Open the SQL editor of the project and run these two files, in this order. The two older ones are already in.
   - `web/supabase/migrations/20261218120000_operator_columns.sql`
   - `web/supabase/migrations/20261224010000_launch_readiness.sql`
2. Turn on Google sign-in. On 24 December it was off, so nobody could sign in. Steps 3 and 4 of `web/README.md` show how to make the Google client and where to put it.
3. Turn off the Email provider. It was on. Google must be the only way in.

Do step 1 just before the merge in part 2. The old site and the new database don't fit together, and the new site needs both files.

## 2. The code

PR 20 (`feat/launch-readiness`) holds PR 17, 18 and 19 too. The simple way:

1. Mark it ready for review, wait for its two green checks, then merge it into `main` (squash).
2. Close PR 17, 18 and 19. Their work is in.

A merge puts the new site online through Vercel. Nothing can go wrong with orders yet: ordering is closed until part 6, and the worker runs no order before part 4.

Then in GitHub, Settings, Rules, `protect-main`: also require the check `web`.

## 3. Vercel

1. Check the contact address on the live site's Contact page. It comes from `NEXT_PUBLIC_CONTACT_EMAIL`.
2. Check your plan. Vercel's free Hobby plan is for personal, non-commercial use. A paid service needs Pro.

## 4. The worker PC

This PC must be on, signed in to Windows and online for orders to move and for emails to go out.

1. `git pull` on `main`, then `python -m pip install -r worker/requirements.txt`. Google Chrome must be installed.
2. Copy `worker/config.example.toml` to `worker/config.toml`. Set `supabase_url`.
3. Put the Supabase secret key in the file `.humanizer\supabase_secret_key` in your user folder. Never in the project folder.
4. Sign in to Claude Code: run `claude` once. Then stop it from updating itself, because a new version may not work on orders before it passes the check in step 6 again:

   ```powershell
   setx DISABLE_AUTOUPDATER 1
   ```

5. Buy the StealthWriter plan (the $20 one gives 50 scans a day). Then log in once and set Level 8 and the model: `python -m worker.sw_driver --login`.
6. Make the quality baseline. Until this is done the worker runs no order at all, on purpose (G9.1).
   - `python -m worker.evals.parity --make-copies` (about 15 scans)
   - Read the copies, then `python -m worker.evals.parity --engine claude`
   - Commit `worker/evals/fixtures/` and `worker/evals/parity.json` on a branch and merge it.
7. Humanize one real document of your own and read it next to the original: `python -m worker.run_local input.docx --job ~/humanizer-jobs/test-1`.

## 5. Emails

1. In your Google account turn on 2-step verification, then make an app password (myaccount.google.com/apppasswords).
2. Put it in the file `.humanizer\smtp_password` in your user folder.
3. In `worker/config.toml` set `smtp_user`, `mail_from`, `operator_email` and `site_url`.
4. Start the two scheduled tasks: `powershell -ExecutionPolicy Bypass -File worker\schedule.ps1`.

If you use another mail provider than Gmail, change its name on the privacy page first (`web/lib/legal.ts`).

## 6. Open

1. Sign in on the live site with the admin address and open `/admin/settings`. Set the price and your bKash number. Leave both word limits at 5,000 to start.
2. Order something small from a second Google account, pay it with real bKash, and take it all the way to the download. Then check that this second account can't open `/admin` and sees only its own order.
3. Tell your first customers.

To stop taking orders at any time: `/admin/settings`, "Pause new orders". Paid orders go on.

## Before you take money: decide these

- **StealthWriter's terms** ban unauthorized automation and reselling. A ban would stop the service. Ask them for written permission.
- **bKash:** a personal account is made for personal payments. Ask bKash whether you need a merchant account for this.
- **The refund page** was written from the terms. Read it, mainly "If you change your mind".
- **The 24-hour promise.** An order of 5,000 words uses about 36 to 48 scans, nearly a full day of the $20 plan. That is why the queue takes 5,000 words at once. Raise "Most work in the queue" only after you have seen how much a day really does.

## Each day

| You get | You do |
|---|---|
| "Check a payment" | Find the TrxID in bKash with the right amount, then Mark paid or Reject. Work starts only after that. |
| "Ready for review" | Download the result and the original, compare numbers and names, read "Things to check". Then approve it, correct it in Word and upload it, or refund it. |
| "Failed" or "used up its budget" | Open the order, read the reason, then Retry or refund. |
| "The worker stopped at StealthWriter" | For a login or a check: act on the worker PC. After a daily limit it goes on by itself. |
| "The worker runs no orders" | Claude Code or its model changed. Run part 4, step 6 again. |
| No emails, and Review says the worker is late | The worker PC is off, asleep, offline or signed out. |

A customer asks for an early deletion: open the order, "Delete the files early". The files are gone within 15 minutes.

## Known limits

- Emails leave from the worker PC. When it is off, nobody is told anything. Look at the Review page once a day.
- Only one PC may run the worker.
- Codex and OpenCode as second AI engines are planned (Plan 4, Tasks 0, 7 and 8) and not built. When Claude's limit is reached, orders wait.
- The site was tested with a stand-in for Supabase, Google, StealthWriter and Claude. Parts 4 to 6 are the first time the real ones work together, so do them before you announce anything.
