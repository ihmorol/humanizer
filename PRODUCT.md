# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Customers:** business professionals, many writing English as a second language, who drafted a report, proposal, letter or email with AI help and need it to read as human-written before a client or employer sees it. They start in Bangladesh and pay with bKash. They arrive with a deadline and one document.
- **Operator:** the owner, alone, who checks bKash payments by hand, reviews every result before release, and handles refunds and failures.

## Product Purpose

Upload a document, see the word count and the price, pay, and get the same document back humanized, with every number, name and term intact and a human score shown. Success: delivered within 24 hours, nothing changed in meaning, nothing to reformat.

## Positioning

Not a rewriting tool the customer runs: a done-for-you service. Each ~1,000-word part gets five StealthWriter rewrites, Claude fuses the best faithful sentences, the result is scored and revised up to three rounds (target 90% human on StealthWriter's check), and a person approves it before the customer can download it. The promise others can't copy: the figures, names and terms survive.

## Operating Context

- Inputs: DOCX, PDF or pasted text. Output: DOCX with the original headings, tables and styles (a PDF comes back as a new DOCX with its headings, lists and simple tables, text as a plain DOCX). English only.
- Price per 1,000 words, counting every word, rounded up; prepaid; the admin sets it. Default limit 5,000 words per order.
- Payment: bKash Send Money to the owner's number with the order code as reference, then the customer enters the TrxID; the operator confirms by hand.
- Order states: awaiting payment → paid → processing → in review → delivered; failed orders are retried or refunded; refunds are full or partial, also after the delivery. A refunded order gives no file, except a delivered one that was refunded in part.
- Files are deleted 14 days after the order is placed. Documents pass through StealthWriter and Anthropic (Claude).
- Google sign-in only. Order history per customer. Admin review shows score per chunk, chunks below target and the fusion's "Things to check".

## Capabilities and Constraints

- Next.js 16.5 App Router + Supabase (Postgres with RLS, private storage, Auth) on Vercel. Processing runs on the operator's PC (Python worker).
- Capacity is bound by StealthWriter scans; delivery promise is 24 hours.
- Undecided: final brand name (working name "Humanizer"), logo, landing page for paid acquisition (later).

## Brand Commitments

- Business professionals only. No features, copy or marketing aimed at students or graded academic work; no Turnitin. The terms bar academic use.
- Working name "Humanizer" until the brand is chosen.
- No guarantee of any detector score; never claim 100% human.
- Customer pages describe the method, not the tools (owner's decision, 2026-12-27): "a mix of frontier large language models and a special model made to humanize text". Never name a tool there, and never say that we built or trained the models. Only the privacy policy names who gets the text (G2.4). `web/tests/site.test.ts` checks it.

## Evidence on Hand

None yet: no customers, testimonials, reviews, usage numbers or press. Do not invent any. Illustrative document text on the landing page must read as an example, not as a customer's work.

## Product Principles

1. The document stays the customer's: meaning, figures, names and terms are untouchable.
2. Prices, states and limits are stated plainly before any payment.
3. A person approves every delivery; the interface shows the operator what to check.
4. Confidential documents are handled briefly and deleted on schedule.

## Accessibility & Inclusion

WCAG 2.1 AA contrast and keyboard use. Many customers read English as a second language: short sentences, plain words. Works on a phone (bKash is on the phone).
