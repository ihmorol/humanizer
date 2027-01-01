# Go live: the owner's guide

One command puts the whole service online. You give it the keys. Written 2026-12-27.

There are two versions, and the line `automatic` in the form says which one runs:

- **Version 1, by hand** (`automatic = false`, and what you get without a choice). The site takes the orders and the payments. You download each paid document, humanize it yourself, upload the finished Word file on the order's page and approve it. It needs no Claude and no StealthWriter login on the worker PC.
- **Version 2, automatic** (`automatic = true`). The worker humanizes the document with StealthWriter and Claude, and you approve it. Everything for it is built and tested, and stays switched off until you change the line. Parts of this guide that only it needs say "Version 2".

To see the product first, without any account: `cd web`, `npm install`, `npm run local`, then open http://localhost:3000. For version 2: `npm run local -- --automatic`.

## 1. Decide these before you take money

These need your decision, so no agent made it for you.

| What | Why it matters | What to do |
|---|---|---|
| The tools that see a customer's text | The privacy page promises where a document goes. It names StealthWriter and Anthropic's Claude today. By hand you may use others, or only one of these. | Before the first order, make `/privacy`, `/trust`, `/how-it-works`, `/pricing` and the questions say what you really do, and name every tool (G2.4). Our rules G5 and G6.6 allow only StealthWriter for rewriting, so change them first if you want another tool. |
| StealthWriter's terms | They forbid reselling without written permission, and abuse by automated means. A ban stops the whole service, because the copies come from nowhere else. | Ask them for written permission. |
| Version 2. Claude: an API key, or your own plan | Anthropic asks services to use an API key ([their page](https://code.claude.com/docs/en/legal-and-compliance)). A personal plan is made for ordinary, individual use. On a personal plan one setting also lets Anthropic keep the texts for 5 years and train on them. | Use a key. Without a key the command asks you if that setting is off. |
| bKash | A personal account is made for personal payments. | Ask bKash if you need a merchant account. |
| Vercel | The terms keep the free Hobby plan for "personal or non-commercial use". Vercel can switch such a site off. | Take the Pro plan before the first paid order. |
| The legal pages | An agent wrote them from what the code does. They are your promises. | Read `/refunds`, `/terms`, `/privacy` and `/trust` on your site. |
| The 24-hour promise | One order of 5,000 words needs 36 to 48 scans. The $20 StealthWriter plan has 50 a day. So the site takes 5,000 words of work at once. By hand your own time is the limit. | Raise "Most work in the queue" only after you have seen how much one day really does. |

## 2. Put the code on `main`

1. Merge the pull request of the version that you want online, when its checks are green. The command of part 3 then puts that version online. When your Vercel project is linked to this repo, Vercel builds the site after the merge by itself, and ordering stays closed there until the command opens it. Then run the command soon after the merge, because the order pages need the new database file.
2. On the worker PC, in the project folder: `git switch main && git pull`. The command stops when this PC and `main` are different.
3. In GitHub, Settings, Rules, `protect-main`: also require the check `web`.

## 3. Run the command

```bash
python3 -m worker.golive
```

The first run writes a form for your keys, `~/.humanizer/keys.toml`. Only you can read that file. It also starts everything that needs no key. Then:

1. Fill in the form. Above each line stands where you get the key. Start with Supabase, because the command then prints the address that your Google client needs.
2. Run the command again, in a terminal, as often as you like. An empty line makes only its own part wait. A step that is done stays done.
3. Version 2: it asks you before it does something that only you may start: the StealthWriter login, the 5 copies of our 3 sample texts (about 15 scans), and the quality check on your Claude account. Read the copies when it asks for it.
4. At the end it says "The service is live", or it lists what is left.

On Windows the command is `python -m worker.golive`.

What you need for the form. Make all of these in the accounts of the business, not in a private one: they are hard to move later. The free plans of Supabase and Google are enough, and Google sign-in costs nothing.

| Part | What to get |
|---|---|
| Your prices | The price of 1,000 words in taka, and your bKash number. Without them the site is up but takes no orders. |
| Supabase | A project, and an access token. The list below says what the token must be allowed to do. |
| Google | An OAuth client for a website, with the published app. Without "Publish app" only your test users can sign in. |
| Vercel | Any account, and an access token with the scope of your team and All Projects. The account does not have to own this GitHub repo. |
| Emails | The service sends its emails from this address: to a customer when the payment is confirmed or not found and when the document is ready, and to you when there is a payment to check. It is free. A Gmail address with 2-Step Verification, and an app password. For another mail provider, first change its name on the privacy page (`web/lib/legal.ts`). |
| Version 2: Claude | An API key. Claude Opus 5.6 needs an Anthropic account that keeps data for 30 days. That is the normal setting. |
| Version 2: StealthWriter | The $20 plan. You log in yourself, in a Chrome window. Set Level 8 and the model there. |

The Supabase token can be one with limits (Resource access: your project). It needs these permissions, and they can't be changed later:

- **Read and write:** Project settings, Database, Auth config, API keys.
- **Read only:** API key secrets, Projects (account-wide).

What it changes in your accounts:

- **Supabase:** makes two secret keys (`humanizer_web` for the site, `humanizer_worker` for this PC), runs the database files that are missing, adds you as the admin, and makes Google the only way to sign in.
- **Vercel:** finds or makes the project of this repo, sets four variables and builds `main`. Only the owner of a GitHub repo can link it to Vercel. So a project that the command makes has no link, and the command sends the files of `main` itself. It takes them from git, and never from the folder on this PC. The variables are for the live site only. When you once set them for the previews too, it takes them away there, because a preview builds code that nobody has checked yet.
- **This PC:** packages in `.venv`, settings in `worker/config.toml`, key files in `~/.humanizer` and two timers. Version 2: also an own copy of Claude Code for the worker.
- **GitHub:** the variable `SITE_URL`. With it GitHub looks at the site once an hour and emails you when something is wrong.

Ordering opens as the last step. In version 2 that is after the quality check passed, and only then the worker gets the orders.

**From version 1 to version 2, or back:** change the line `automatic` in the form, put a new Supabase token in it, and run the command.

## 4. When it says "The service is live"

1. Version 2: humanize one real document of your own and read it next to the original: `.venv/bin/python -m worker.run_local input.docx --job ~/humanizer-jobs/test-1`.
2. Order something small from a second Google account. Pay it with real bKash, upload the finished document (version 1), and take it to the download. Check that this account can't open `/admin` and sees only its own order.
3. Version 2: keep the quality record: put `worker/evals` on a branch, commit it, and merge its pull request.
4. Delete the Supabase token and the Vercel token, because they can do anything in your accounts. The service does not need them. Then empty their two lines in the form. When the command names old Supabase secret keys, delete these too.
5. Tell your first customers.

To stop taking orders at any time: `/admin/settings`, "Pause new orders". Paid orders go on.

## Each day

| You get | You do |
|---|---|
| "Check a payment" | Find the TrxID in bKash with the right amount, then Mark paid or Reject. Work starts only after that. |
| Version 1: a paid order under "To humanize" at `/admin` | Open it. Download the original, humanize it, and compare every number and name with the original. Upload the finished Word file. Enter a human score only when you measured it on this file, because the customer sees it. Then "Approve and deliver". No email reminds you of a paid order, so look at the list after you marked a payment. |
| Version 2: "Ready for review" | Download the result and the original. Compare the numbers and the names, and read "Things to check". Then approve it, or correct it in Word and upload it, or refund it. |
| Version 2: "Failed" or "used up its budget" | Open the order, read the reason, then Retry or refund. |
| Version 2: "The worker stopped at StealthWriter" | For a login or a check: act on the worker PC. After a daily limit it goes on by itself. |
| Version 2: "StealthWriter gives no result" | Only this order waits. Look at its text, or refund it. |
| Version 2: "The worker waits for the AI engine" | After a limit or a lost connection it goes on by itself. For a login or a key, do what the reason says. |
| Version 2: "The worker runs no orders" | Claude Code, the model or our checks changed. Run the command of part 3 again. |
| "Customer files are not deleted yet" | Files are more than a day late. Close files of these orders that are open on the worker PC, then read the end of `worker.log`. |
| An email from GitHub: "Watch the live site" failed | Open `/api/health` on your site. `worker_silent`: the worker PC is off, asleep, offline or signed out. `emails_stuck`: the worker runs, but its emails don't go out. The reason is in `mail.log`, most often a Google password that changed: make a new app password, put it in the form and run the command of part 3. `database`: look at Supabase. |

A customer writes to you: find the order at `/admin` by its code, the email or the TrxID. Closed orders are there too.

- An early deletion: open the order, "Delete the files early". The files are gone within 15 minutes.
- A mistake in a delivered document: correct it in Word and upload it on the order's page. The customer gets an email.
- Money back: refund a part or all of it on the order's page, once. You send the money yourself in bKash.

## The worker PC

- It must be on, awake, online and signed in to the desktop. In version 1 it sends the emails, deletes old files after 14 days and saves the list of orders. In version 2 it also does the work, and StealthWriter needs a Chrome window.
- After a restart, sign in once. To send the emails before that too: `loginctl enable-linger`.
- Is it running? `systemctl --user list-timers 'humanizer-*'`. The logs are `worker.log` and `mail.log` in `~/.humanizer`.
- Turn it off: `.venv/bin/python -m worker.schedule --remove`. Turn it on: the same without `--remove`.
- **Your accounts.** Once a day the worker saves a list of all orders in `~/humanizer-jobs/records`: the date, the email, the price, the TrxID and the refund. It opens in a spreadsheet, and the last 30 lists stay. No document is in it.
- **A newer Claude Code.** The worker keeps its own copy, because a new version must pass the quality check first. To take a new version, delete the file in `~/.humanizer/claude`, then run the command of part 3. Orders wait until the check has passed.
- **Another PC.** Only one PC may run the worker. Turn it off on the old one. On the new one clone the repo, copy `~/.humanizer/keys.toml` and `~/humanizer-jobs` there, put new tokens in the form, and run the command. Then log in to StealthWriter there.

## A later version of the code

1. When it has a new file in `web/supabase/migrations/`, pause new orders first and put a new Supabase token in the form.
2. Merge it. When your Vercel project is linked to this repo, Vercel builds the site by itself. Else put a new Vercel token in the form, and the next step builds it.
3. On the worker PC: `git pull`, then the command of part 3. It runs the new database files. When the prompts or the checks changed, it asks for the quality check again.
4. Open for orders again.

## Known limits

- **It was never run with the real services.** The command, the site and the worker were tested with stand-ins for Supabase, Vercel, Google, StealthWriter and Claude. Every request to Supabase and Vercel was compared with their published API descriptions. So do part 4 before you announce anything.
- The Supabase call that runs our database files is marked as experimental by Supabase. If it is gone one day, run the files in the SQL editor by hand, oldest first (`web/README.md`).
- About 5,000 words a day on the $20 StealthWriter plan. More needs a bigger plan, not a second account.
- When Claude's limit is reached, orders wait. Codex and OpenCode as second engines are planned (Plan 4) and not built.
- The free Supabase plan makes no backups. The daily list keeps who paid what, but it can't bring the database back. The Pro plan keeps the backups of the last 7 days.
- A free Supabase project is paused after about a week with hardly any requests. Three things ask its database, each without the others: Vercel four times a day (`web/vercel.json`), GitHub once an hour, and the worker PC. So this happens only when all three stand still. The command starts the project again.
- Vercel's four requests run on Vercel only. If the site moves to another host, set up the same four there, or rely on the other two.
- GitHub turns the hourly look off after 60 days without a change in the repo. Turn it on again under Actions, "Watch the live site".
