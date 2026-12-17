---
name: Humanizer
colors:
  sunken: "#0f0f10"
  page: "#141415"
  surface: "#19191b"
  raised: "#232325"
  raised-hover: "#2a2a2d"
  line: "rgb(237 237 237 / 0.08)"
  line-strong: "rgb(237 237 237 / 0.16)"
  text-primary: "#ededed"
  text-secondary: "#a1a1a6"
  text-muted: "#8a8a90"
  ice-cyan: "#8bdcf4"
  ice-cyan-hover: "#ace7f8"
  ice-cyan-ink: "#08161c"
  positive: "#4cc38a"
  caution: "#e2b05a"
  negative: "#f07479"
  negative-text: "#f6b3b6"
typography:
  display:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: 52px
    fontWeight: 500
    lineHeight: 1.06
    letterSpacing: -0.025em
  headline:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: 28px
    fontWeight: 500
    lineHeight: 1.2
    letterSpacing: -0.015em
  title:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: 18px
    fontWeight: 500
    lineHeight: 1.4
  body:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
  figure:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontWeight: 400
    fontFeature: "tnum"
rounded:
  control: 10px
  card: 14px
  small: 8px
spacing:
  page-x-mobile: 20px
  page-x: 32px
  card: 24px
  section: 64px
components:
  button-primary:
    backgroundColor: "{colors.ice-cyan}"
    textColor: "{colors.ice-cyan-ink}"
    rounded: "{rounded.control}"
    height: 40px
    padding: 0 16px
  button-primary-hover:
    backgroundColor: "{colors.ice-cyan-hover}"
  button-quiet:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.text-primary}"
    rounded: "{rounded.control}"
    height: 40px
    padding: 0 16px
  input:
    backgroundColor: "{colors.sunken}"
    textColor: "{colors.text-primary}"
    rounded: "{rounded.control}"
    height: 40px
    padding: 0 12px
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.card}"
    padding: 24px
---

# Design System: Humanizer

Source of truth: the `@theme` block and `@layer components` in `web/app/globals.css`. Shared pieces live in `web/app/ui.tsx` (Item, ActionButton, ApprovalMark, Kept, StatusBadge, StatusTrack, PageHead), `web/app/client-ui.tsx` (SubmitButton, CopyButton, NavLink) and `web/app/icons.tsx`. Product truth: `PRODUCT.md`. Direction contract: `.impeccable/surfaces/web-app-page-tsx.md`.

## Overview

**North star: the kept mark.** The customer's own document is the interface, and two marks carry the brand: a thin ice cyan underline under every figure, name and term that survived unchanged, and the approval mark (a seal with a check) wherever a person approved a delivery. Everything else stays quiet graphite, so those two marks read at once.

The world is a night-shift reading desk, not a glowing AI console: near-black graphite surfaces stepped by tone, hairline borders, no shadows, no gradients, one cool accent. Restrained colour strategy: neutrals plus ice cyan on a few per cent of the screen.

Anti-references: violet-to-blue gradients, sparkles for "AI", glowing borders, stat-card heroes, emoji, uppercase tracked labels.

## Colors

### Primary
- **Ice Cyan** (#8bdcf4): the primary action on a screen, the current step of the status track, the kept-term underline, the approval mark, the focus ring and text selection. Text on it is **Ice Cyan Ink** (#08161c, 11.9:1).

### Neutral
- **Sunken Graphite** (#0f0f10): inputs, the drop zone, the document card footer.
- **Page Graphite** (#141415): the page.
- **Surface Graphite** (#19191b): cards and lists.
- **Raised Graphite** (#232325, hover #2a2a2d): quiet buttons, the selected segment, copy-button hover.
- **Hairline** (primary text at 8%, strong 16%): every border and divider.
- **Primary text** (#ededed), **Secondary text** (#a1a1a6), **Muted text** (#8a8a90). Muted is for meta and captions; it stays ≥4.5:1 on every surface (lowest: 4.57:1 on Raised).

### Semantic
- **Positive** (#4cc38a): "Ordering is open".
- **Caution** (#e2b05a): "Checking payment" dot, chunks below target.
- **Negative** (#f07479, text #f6b3b6 on an 8% tint): errors and failure reasons.

### Named Rules
- One accent per screen region. If two things want the accent, the primary action keeps it.
- Status is a dot plus words, never colour alone; delivered orders get the approval mark instead of a dot.

## Typography

Geist for the interface; Geist Mono with tabular figures (`.figure`) only for things people compare or copy: amounts, word counts, scores, order codes, TrxIDs, file names. Weights 400 and 500 only. Sentence case everywhere. JSX copy uses the typographic apostrophe ’.

### Hierarchy
- **Display** (500, 38px mobile / 52px desktop, 1.06, -0.025em): the home headline only, second line in muted text.
- **Headline** (500, 28px, 1.2, -0.015em): page titles (`.page-title`).
- **Title** (500, 18px): card and section headings.
- **Body** (400, 15px, 1.55; long text 28px line height, max 42rem): everything else.
- **Label** (400, 12px, muted): field and summary labels (`.label`).

## Layout

- Content column max 1152px (`max-w-6xl`), page padding 20px mobile, 32px desktop. Customer order pages cap at 768px.
- Header 56px, wraps to two rows on phones. Footer carries the business-only and deletion lines.
- Home: split hero (text left, document card right), then claim-and-proof rows: each claim sits beside a small interface detail that proves it.
- Lists (My orders, admin queues) are rows on a 4px rhythm that collapse to stacked cards below `md`; the status track switches from a row to a list in containers narrower than 24rem (`@container`).

## Elevation & Depth

Flat. Depth comes from tonal steps (sunken → page → surface → raised) and hairlines. No box shadows except the primary button's 1px inner top highlight.

## Shapes

Controls 10px, cards 14px, small icon buttons 8px. Status dots are 8px circles; the track uses 20px circles. Nothing is a pill except dots.

## Components

- **Buttons:** primary (ice cyan, 40px; `btn-lg` 48px for the home CTA) and quiet (raised + hairline). Press scales to 0.98. `SubmitButton` disables itself and shows a short progress label while a server action runs.
- **Inputs:** sunken field, hairline, accent border plus 1px accent ring on focus, ice cyan caret.
- **Cards:** surface, hairline, 24px padding; never nested.
- **StatusTrack:** Placed → Paid → Processing → In review → Delivered; done steps checked, the current step in ice cyan, delivered shows the approval mark.
- **StatusBadge:** dot plus the customer label from `statusLabel`.
- **Kept:** `<mark class="kept">` underline (ice cyan; muted in the draft).
- **ApprovalMark:** seal icon plus "Checked by a person".
- **CopyButton:** 32px icon button next to the bKash number, amount and reference.
- **Icons:** lucide paths, 16px, stroke 1.5, in the text colour of their role.

## Do's and Don'ts

- Do keep the chrome quiet so the kept underline and the approval mark carry the identity.
- Do pair every claim on the home page with a small proof from the real interface.
- Do put dynamic reads (`cookies`, `params`, `searchParams`, Supabase session) inside `<Suspense>`; the shared server client calls `io()` before Supabase reads the clock.
- Don't add gradients, glows, coloured shadows, glass, emoji or "AI" sparkles.
- Don't use the accent for decoration, or more than once in a row of controls.
- Don't use mono for prose or labels, or weights above 500.
- Don't add student, assignment or detector-bypass copy: the product is for business writing only.
