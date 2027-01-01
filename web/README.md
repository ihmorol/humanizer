# Web app

Next.js 16.5 (App Router) + Supabase. Customers sign in with Google, upload or paste a document, pay by bKash and download the result; the operator checks payments and reviews results at `/admin`. First plan: `docs/superpowers/plans/2026-12-14-web-orders-app.md`.

Next.js 16.5 differs from older versions: read `AGENTS.md` and `node_modules/next/dist/docs/` before changing Next code.

## Commands (in `web/`)

```bash
npm install
npm run local   # the whole product on this PC with test users: no account, no .env (see "The local copy")
npm run local -- --automatic   # the same as version 2: a practice worker humanizes the paid orders
npm run dev     # http://localhost:3000 with a real Supabase project: needs .env.local (copy .env.example)
npm test        # unit tests + database tests (PGlite: the real migrations, no Docker)
npm run lint
npm run build   # works without keys too: the site then says that ordering is closed
```

## The local copy

`npm run local` starts three things and keeps their data in `~/humanizer-local` (delete that folder to start again):

- `local/supabase.ts`, a stand-in for Supabase on port 54321. The database is PGlite with the real migrations, so row-level security and the functions behave as they do online. Its sign-in page takes the place of Google and offers two test customers and a test operator.
- The web app on http://localhost:3000. Its settings win over `.env.local`, so a real project is never touched.
- The practice worker (`worker/practice.py`). It deletes old files, and emails become `.eml` files. In version 1 the operator does the rest: upload a finished document on the page of a paid order. With `--automatic` the practice worker takes paid orders every 10 seconds and runs the real queue, pipeline and gate. The StealthWriter copies and the AI engine are simulated: they swap a few words, and the review page says so.

It needs Python with the worker's packages. In the project folder: `python3 -m venv .venv`, then `.venv/bin/pip install -r worker/requirements.txt`. Without them the site runs, but there are no emails, and with `--automatic` a paid order stays in the queue. The stand-in answers only the calls this project makes and refuses the rest. When you use a new Supabase call, add it there with a test in `tests/local.test.ts`.

## The site from outside

`/api/health` answers 200 with `{"ok": true, "problem": null}` while all is well, and 503 with the problem when it is not: `not_configured` (no keys), `database`, `worker_silent` (the worker PC was not seen for too long), or `emails_stuck` (an email waits for more than 2 hours). It asks the database once a minute at most. `.github/workflows/watch.yml` looks there once an hour, and Vercel four times a day (`crons` in `vercel.json`). Each look reads the database, so a free Supabase project is not paused. In version 1 a paid order waits for the operator, so it is no reason for `worker_silent`.

## Setup (owner)

`python3 -m worker.golive` on the worker PC does all of this: see `docs/go-live.md`. The steps by hand are here for the day when the command can't do one of them.

1. **Supabase project.** Create one at supabase.com (region close to Bangladesh, e.g. Singapore). From Project Settings, API Keys copy the project URL, the publishable key and a secret key for the site. The worker gets a secret key of its own.
2. **Database.** In the SQL editor, run each file in `supabase/migrations/` once, oldest first. Skip the ones that are in already. Then make yourself admin with your Google address in lower case:
   `insert into public.admins (email) values ('you@gmail.com');`
3. **Google OAuth client.** At https://console.cloud.google.com/auth/clients/create choose Web application. Authorized redirect URI: `https://<project-ref>.supabase.co/auth/v1/callback`. Under Audience choose External and press "Publish app".
4. **Supabase Auth.** Authentication, Sign In / Providers: enable Google with that client ID and secret. Turn off Email and every other provider, so Google is the only way in. Authentication, URL Configuration: Site URL `https://<your-app>.vercel.app`; Redirect URLs `https://<your-app>.vercel.app/**` (the app adds `?next=...` to `/auth/callback`, and Supabase matches the allow list as globs). Add `http://localhost:3000/**` only while you use `npm run dev` with this project.
5. **Vercel.** Import the GitHub repo, set Root Directory to `web`. Environment variables: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY` (mark it sensitive), `NEXT_PUBLIC_CONTACT_EMAIL`. Deploy.
6. **Open for orders.** Sign in on the site, open `/admin/settings`, set the price per 1,000 words and your bKash number. Ordering stays closed until the price, both limits and the number are set.
7. **The hourly look.** In GitHub, Settings, Secrets and variables, Actions, Variables: `SITE_URL` with the site's address.
8. **Check privacy.** Sign in with two Google accounts, place an order with each, and confirm that each sees only its own.

**Deleting a customer.** Orders keep their payment record, so Supabase won't delete a user who has orders. For a deletion request, first delete or anonymise that user's rows in `public.orders` (SQL editor), then delete the user. The daily lists of orders on the worker PC (`~/humanizer-jobs/records`) hold the email address too: delete the old lists there.
