# Web app

Next.js 16.5 (App Router) + Supabase. Customers sign in with Google, upload or paste a document, pay by bKash and download the result; the operator checks payments and reviews results at `/admin`. Plan: `docs/superpowers/plans/2026-12-14-web-orders-app.md`.

Next.js 16.5 differs from older versions: read `AGENTS.md` and `node_modules/next/dist/docs/` before changing Next code.

## Commands (in `web/`)

```bash
npm install
npm run local   # the whole product on this PC with test users: no account, no .env (see "The local copy")
npm run dev     # http://localhost:3000, needs .env.local (copy .env.example)
npm test        # unit tests + database tests (PGlite: the real migration, no Docker)
npm run lint
npm run build
```

## The local copy

`npm run local` starts three things and keeps their data in `~/humanizer-local` (delete that folder to start again):

- `local/supabase.ts`, a stand-in for Supabase on port 54321. The database is PGlite with the real migrations, so row-level security and the functions behave as they do online. Its sign-in page takes the place of Google and offers two test customers and a test operator.
- The web app on http://localhost:3000. Its settings win over `.env.local`, so a real project is never touched.
- The practice worker (`worker/practice.py`). It takes paid orders every 10 seconds and runs the real queue, pipeline and gate. The StealthWriter copies and the AI engine are simulated: they swap a few words, and the review page says so. Emails become `.eml` files.

It needs Python with `worker/requirements.txt` installed. The stand-in answers only the calls this project makes and refuses the rest. When you use a new Supabase call, add it there with a test in `tests/local.test.ts`.

## One-time setup (owner)

`docs/go-live.md` has these steps in the order to do them, together with the worker PC.

1. **Supabase project.** Create one at supabase.com (region close to Bangladesh, e.g. Singapore). From Project Settings → API Keys copy the project URL, the publishable key and a secret key into `.env.local` (and later into Vercel).
2. **Database.** In the SQL editor, run each file in `supabase/migrations/` once, oldest first. Then make yourself admin with your Google address in lower case:
   `insert into public.admins (email) values ('you@gmail.com');`
3. **Google OAuth client.** Google Cloud Console → APIs & Services → OAuth consent screen: External, app name, support email, publish. Credentials → Create OAuth client ID → Web application. Authorized redirect URI: `https://<project-ref>.supabase.co/auth/v1/callback`.
4. **Supabase Auth.** Authentication → Sign In / Providers: enable Google with that client ID and secret. Turn off Email and every other provider, so Google is the only way in. Authentication → URL Configuration: Site URL `https://<your-app>.vercel.app`; Redirect URLs `https://<your-app>.vercel.app/**` and `http://localhost:3000/**` (the app adds `?next=...` to `/auth/callback`, and Supabase matches the allow list as globs).
5. **Vercel.** Import the GitHub repo, set Root Directory to `web`. Environment variables: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY` (mark it sensitive), `NEXT_PUBLIC_CONTACT_EMAIL`. Deploy.
6. **Open for orders.** Sign in on the site, open `/admin/settings`, set the price per 1,000 words and your bKash number. Ordering stays closed until the price, both limits and the number are set.
7. **GitHub.** Add the `web` check to `main`'s required status checks, next to `test`.
8. **Check privacy.** Sign in with two Google accounts, place an order with each, and confirm each sees only its own.
9. **Deleting a customer.** Orders keep their payment record, so Supabase won't delete a user who has orders. For a deletion request, first delete or anonymise that user's rows in `public.orders` (SQL editor), then delete the user.
