---
name: Humanizer
colors:
  site-page: "#1a1a1a"
  site-surface: "#232323"
  site-text-secondary: "#dcdcdc"
  site-text-muted: "#a6a6a6"
  lilac: "#d3b0f2"
  leaf: "#7fce93"
  honey: "#ecbd62"
  ember: "#f28a5c"
  cream: "#efeae1"
  night: "#141414"
  frame: "oklch(0.96 0.004 272)"
  page: "oklch(0.986 0 0)"
  surface: "oklch(1 0 0)"
  tint: "oklch(0.963 0.006 272)"
  muted: "oklch(0.937 0.0054 272)"
  ink: "oklch(0.179 0.0108 272)"
  text-secondary: "oklch(0.34 0.01 272)"
  text-muted: "oklch(0.46 0.0078 272)"
  line: "oklch(0.179 0.0108 272 / 10%)"
  ring: "oklch(0.567 0.1585 275.2)"
  select: "oklch(0.767 0.0951 275.2 / 30%)"
  ok: "oklch(0.451 0.0903 168.6)"
  warn: "oklch(0.477 0.143 44)"
  bad: "oklch(0.46 0.173 22.6)"
  busy: "oklch(0.448 0.189 261.7)"
typography:
  hero:
    fontFamily: "Inter, Anek Bangla, sans-serif"
    fontSize: "clamp(2.9rem, 12.6vw, 6.5rem)"
    fontWeight: 500
    lineHeight: 1.06
    letterSpacing: -0.06em
  display:
    fontFamily: "Inter, Anek Bangla, sans-serif"
    fontSize: 72px
    fontWeight: 500
    lineHeight: 1
    letterSpacing: -0.055em
  section:
    fontFamily: "Inter, Anek Bangla, sans-serif"
    fontSize: 64px
    fontWeight: 500
    lineHeight: 1
    letterSpacing: -0.055em
  page-title:
    fontFamily: "Inter, Anek Bangla, sans-serif"
    fontSize: 22.5px
    fontWeight: 600
    letterSpacing: -0.02em
  body-site:
    fontFamily: "Inter, Anek Bangla, sans-serif"
    fontSize: 16px
    lineHeight: 1.55
  body-app:
    fontFamily: "Inter, Anek Bangla, sans-serif"
    fontSize: 15px
    lineHeight: 1.5
  code:
    fontFamily: "IBM Plex Mono, monospace"
rounded:
  site-card: 20px
  site-control: 999px
  site-note: 14px
  control: 9.6px
  note: 9.6px
  card: 12px
spacing:
  site-width: 1248px
  app-width: 1024px
  section: 176px
  rail: 64px
  list: 248px
---

# Design System: Humanizer

Source of truth: `web/app/globals.css`. Shared pieces: `web/app/ui.tsx`, `web/app/client-ui.tsx`, `web/app/icons.tsx`. Public pages: `web/app/(site)/`. Signed-in pages: `web/app/(app)/`. Product truth: `PRODUCT.md`.

## Overview

Owner decision, 2026-12-23: two references, one for each place.

- **The landing page and the other public pages** follow openbot.run: a dark stage, one very large centered title, the app window under it, a machine with keys to press, a price as large as the screen, colored cards that slide over each other, and a wall of tiles at the end.
- **The app** follows OpenBot's design system (github.com/CopilotKit/openbot, MIT): color scheme, type, spacing, corners, sidebar and motion.

We did not take a mascot, logo, picture or sentence from either.

**North star: the figure that doesn't move.** "14% stays 14%". Every colored block on the public pages holds a fact, a check or a result from this product.

## Two places, one system

- **Public pages** (`.site`): always dark. Large tight Inter, 20px cards, pill buttons. Home, how it works, pricing, your document, questions, contact, refunds, privacy, terms.
- **The app** (`.app`): light or dark, as the computer is set. Inter at 15px, 12px cards, 9.6px controls, a sidebar. New order, my orders, one order, review, settings.
- Sign in stands between them and uses the public style.

## Colors

- Three surfaces: **frame** (sidebar), **page**, **surface** (cards). Neighbors never match.
- **Ink** is the text and the main action. Buttons are black or white, never colored.
- **Lilac** on the public pages means: this fact was kept. In the app the same job, and selected or focused, is **indigo** (`select`, `ring`).
- **Green** (`ok`, `leaf`) means it is right: a fact is the same, a part met the target, a person approved it.
- **Ember** is refused, **honey** is passed over or being revised. In the app: **warn**, the reader has to do something, **busy**, we are working, **bad**, it failed. Always with words, never color alone.
- Text on lilac, leaf, honey, ember and cream is always `night`.
- `.glow` goes behind the app window on the home page and the sign-in example. Nowhere else.

## Typography

- Sentence case everywhere. JSX copy uses the typographic apostrophe ’.
- Amounts use `.figure` (tabular numbers). Codes people compare letter by letter use `.code`.
- Anek Bangla is only there for the ৳ sign. Large prices use `Price`, which keeps the sign clear of the first digit.

## Depth

In the page, a level is a color and a thin line, not a shadow. A card has a fainter top line, as if lit from above. Shadows are only for menus (`--shadow-menu`), the keys of the check machine (`--shadow-key`) and the cards that slide over each other.

## Components

- **Sidebar**: a 64px strip of sections and beside it the open section's list. Customers see their orders grouped by who acts next. The operator sees the queues with counts. Ctrl or ⌘ B folds the list, and a cookie remembers it. On phones both are in a drawer.
- **CheckMachine** (home): five versions of one sentence. Press a key and see which facts it kept and what happens to it. The verdicts come from `web/lib/versions.ts`, and `web/tests/versions.test.ts` checks them against the sentences.
- **AppPicture**, **BeforeAfter** (home): the product drawn in code, always labelled as an example.
- **Closing**: the wall of facts and the last call to order.
- **Kept**: a fact that is the same in the draft and the result. A lilac block, or an outline in the draft.
- **Approved**: a green check. Only where a person approved a delivery.
- **StatusBadge**, **StatusTrack**: the order's state in words, and its five steps.
- **Notices** (`.notice`, `.error`): their own corner (`--radius-note`), because a pill with several lines looks broken. Long words break, so a file name never makes the page wider than the phone.
- **My orders**: one line per order with the file name first. It becomes a table when its own space is 52rem wide, not when the window is, because the sidebar takes a part of the window.
- **Calculator** (pricing): uses the same price rule as the order.

## Motion

- A page fades in over 200ms. Buttons shrink to 97% when pressed. The sidebar list folds in 300ms.
- One moment on the home page: the words rise, then the second 14% is stamped in lilac. Once.
- Curve: `cubic-bezier(0.23, 1, 0.32, 1)`. With reduced motion there is none.

## Do's and Don'ts

- Do show the product with a worked example instead of describing it.
- Do keep the public pages true to `lib/legal.ts` and the worker. `web/tests/site.test.ts` checks the main points.
- Do put dynamic reads (`cookies`, `params`, `searchParams`, Supabase session) inside `<Suspense>`.
- Don't invent customers, logos, numbers or reviews, and don't promise a detector score.
- Don't add student, assignment or detector-bypass copy: the product is for business writing only.
- Don't put a card inside a card, and don't add stat-card rows, emoji or sparkles.
