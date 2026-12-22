---
name: Humanizer
colors:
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
  display:
    fontFamily: "Figtree, Anek Bangla, sans-serif"
    fontSize: 56px
    fontWeight: 550
    lineHeight: 1.08
    letterSpacing: -0.04em
  section:
    fontFamily: "Figtree, Anek Bangla, sans-serif"
    fontSize: 44px
    fontWeight: 600
    lineHeight: 1.1
    letterSpacing: -0.035em
  page-title:
    fontFamily: "Inter, Anek Bangla, sans-serif"
    fontSize: 22.5px
    fontWeight: 600
    letterSpacing: -0.02em
  body-site:
    fontFamily: "Figtree, Anek Bangla, sans-serif"
    fontSize: 16px
    lineHeight: 1.55
  body-app:
    fontFamily: "Inter, Anek Bangla, sans-serif"
    fontSize: 15px
    lineHeight: 1.5
  code:
    fontFamily: "IBM Plex Mono, monospace"
rounded:
  site: 2px
  control: 9.6px
  card: 12px
spacing:
  site-width: 1248px
  app-width: 1024px
  section: 112px
  rail: 64px
  list: 248px
---

# Design System: Humanizer

Source of truth: `web/app/globals.css`. Shared pieces: `web/app/ui.tsx`, `web/app/client-ui.tsx`, `web/app/icons.tsx`. Public pages: `web/app/(site)/`. Signed-in pages: `web/app/(app)/`. Product truth: `PRODUCT.md`.

## Overview

Owner decision, 2026-12-23: take the look of OpenBot (github.com/CopilotKit/openbot, MIT) and make it fit this product. We took its color scheme, type, spacing, corners, sidebar and motion. We did not take its orb, logo, pictures or words.

**North star: many versions, one checked document.** Five lines come in and one goes out. The mark, the first picture on the home page and the order pages all say this.

## Two places, one system

- **Public pages** (`.site`): Figtree, large tight headings, 2px corners, sections that switch between the page and the tint. Home, how it works, pricing, your document, questions, contact, refunds, privacy, terms.
- **The app**: Inter at 15px, 12px cards, 9.6px controls, a sidebar. New order, my orders, one order, review, settings.
- Sign in stands between them and uses the public style.

## Colors

- Three surfaces, darkest to lightest: **frame** (sidebar), **page**, **surface** (cards). Neighbors never match.
- **Ink** is the text and the main action. Buttons are black or white, never colored.
- **Indigo** (`select`, `ring`) marks what is selected, focused, or kept from the draft.
- **Green** (`ok`) means it is right: a fact is the same, a part met the target, a person approved it.
- **Warn** means the reader has to do something. **Busy** means we are working. **Bad** means it failed or a version was refused. Always with words, never color alone.
- `.aura`, the soft blue and violet light, goes behind product pictures, the sign-in example and the closing section. Nowhere else.

## Typography

- Sentence case everywhere. JSX copy uses the typographic apostrophe ’.
- Amounts use `.figure` (tabular numbers). Codes people compare letter by letter use `.code`.
- Anek Bangla is only there for the ৳ sign.

## Depth

In the page, a level is a color and a thin line, not a shadow. A card has a fainter top line, as if lit from above. Shadows are only for menus (`--shadow-menu`) and product pictures (`--shadow-sheet`).

## Components

- **Sidebar**: a 64px strip of sections and beside it the open section's list. Customers see their orders grouped by who acts next. The operator sees the queues with counts. Ctrl or ⌘ B folds the list, and a cookie remembers it. On phones both are in a drawer.
- **FiveIntoOne**, **BeforeAfter**, **AppPicture** (home): real product pictures, drawn in code, always labelled as an example.
- **Kept**: a fact that is the same in the draft and the result. Indigo tint, or an outline in the draft.
- **Approved**: a green check. Only where a person approved a delivery.
- **StatusBadge**, **StatusTrack**: the order's state in words, and its five steps.
- **Calculator** (pricing): uses the same price rule as the order.

## Motion

- A page fades in over 200ms. Buttons shrink to 97% when pressed. The sidebar list folds in 300ms.
- One moment on the home page: the words rise, the lines draw, the marks tint. Once.
- Curve: `cubic-bezier(0.23, 1, 0.32, 1)`. With reduced motion there is none.

## Do's and Don'ts

- Do show the product with a worked example instead of describing it.
- Do keep the public pages true to `lib/legal.ts` and the worker. `web/tests/site.test.ts` checks the main points.
- Do put dynamic reads (`cookies`, `params`, `searchParams`, Supabase session) inside `<Suspense>`.
- Don't invent customers, logos, numbers or reviews, and don't promise a detector score.
- Don't add student, assignment or detector-bypass copy: the product is for business writing only.
- Don't put a card inside a card, and don't add stat-card rows, emoji or sparkles.
