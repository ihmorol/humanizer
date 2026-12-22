---
name: Humanizer
colors:
  page: "#eaede7"
  sunken: "#e0e4dc"
  surface: "#fafbf8"
  raised: "#f3f5f0"
  line: "rgb(27 38 34 / 0.1)"
  line-strong: "rgb(27 38 34 / 0.24)"
  text-primary: "#1b2622"
  text-secondary: "#44514b"
  text-muted: "#56625c"
  green-glaze: "#1c5b47"
  green-glaze-hover: "#164b3a"
  green-glaze-ink: "#f6faf5"
  green-glaze-soft: "#d5e5db"
  kept-ochre: "#f3d77f"
  kept-ochre-ink: "#33270a"
  caution: "#c98a12"
  caution-text: "#7d5200"
  negative: "#b23c26"
  negative-text: "#8c2a18"
  negative-soft: "#f8e4de"
typography:
  display:
    fontFamily: "Anek Latin, Anek Bangla, Figtree, sans-serif"
    fontSize: 62px
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: -0.025em
  section:
    fontFamily: "Anek Latin, Anek Bangla, Figtree, sans-serif"
    fontSize: 38px
    fontWeight: 600
    lineHeight: 1.12
    letterSpacing: -0.015em
  headline:
    fontFamily: "Anek Latin, Anek Bangla, Figtree, sans-serif"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 1.15
  body:
    fontFamily: "Figtree, ui-sans-serif, system-ui, sans-serif"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Figtree, ui-sans-serif, system-ui, sans-serif"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 20px
  code:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontWeight: 400
rounded:
  control: 12px
  card: 20px
  inner: 8px
spacing:
  page-x-mobile: 20px
  page-x: 32px
  card: 24px
  section: 112px
components:
  button-primary:
    backgroundColor: "{colors.green-glaze}"
    textColor: "{colors.green-glaze-ink}"
    rounded: "{rounded.control}"
    height: 44px
    padding: 0 20px
  button-quiet:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.text-primary}"
    rounded: "{rounded.control}"
    height: 44px
    padding: 0 20px
  input:
    backgroundColor: "{colors.sunken}"
    textColor: "{colors.text-primary}"
    rounded: "{rounded.control}"
    height: 44px
    padding: 0 14px
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.card}"
    padding: 24px
---

# Design System: Humanizer

Source of truth: the `@theme` block and `@layer components` in `web/app/globals.css`. Shared pieces live in `web/app/ui.tsx` (Item, ActionButton, Seal, Kept, StatusBadge, StatusTrack, PageHead), `web/app/client-ui.tsx` (SubmitButton, CopyButton, NavLink) and `web/app/icons.tsx`. Product truth: `PRODUCT.md`. Direction contract: `.impeccable/surfaces/web-app-page-tsx.md`.

## Overview

**North star: pressed in, and sealed.** The first business records were pressed into clay so that nobody could change them, and a seal closed them. The product makes the same promise. A figure, name or term that survived is pressed into the page in ochre. A document a person approved carries the green seal.

The world is clay, used with restraint for business people: unglazed stone for the page, porcelain slabs for content, trays pressed into the slabs for inputs and records. It is not toy clay: no pastels, no puffy shapes, no floating blobs.

Owner decision, 2026-12-23: this replaces the dark graphite and ice cyan design. It must look professional and show this product, not a general template.

## Colors

- **Stone** (#eaede7) is the page, **Porcelain** (#fafbf8) the slabs, **Tray** (#e0e4dc) everything pressed in: inputs, the drop zone, records.
- **Green glaze** (#1c5b47): the primary action, finished steps, the seal, the focus ring.
- **Kept ochre** (#f3d77f): only behind a kept figure, name or term. Text selection uses it too. Never use it for a button, a badge or decoration.
- **Text** has three roles: primary, secondary, muted. Muted stays at 4.5:1 or more on all three surfaces.
- **Caution** and **Negative** only carry meaning, always with words.

## Typography

- **Anek Latin** 600 for headings and the large price. Anek Bangla, from the same family, draws the ৳ sign.
- **Figtree** 400, 500 and 600 for everything else. Amounts use tabular figures (`.figure`).
- **IBM Plex Mono** (`.code`) only for codes people compare letter by letter: order codes and TrxIDs. Not for amounts, labels or file names.
- Sentence case everywhere. JSX copy uses the typographic apostrophe ’.

## Layout

- Content column max 1152px, page padding 20px on phones and 32px on desktop.
- Home: headline in two lines, then the worked example at full width. Next comes the sentence bench, the order steps, the price, and the limits.
- Order page: the work on the left, the order's facts on the right.
- Lists collapse to stacked rows below `md`. The status track becomes a list in containers under 24rem.

## Elevation & Depth

Light comes from above. There are two directions only:

- **Raised** (`--shadow-slab`, `--shadow-chip`, `--shadow-glaze`): a short neutral shadow below, a thin light edge on top, a soft shade at the bottom edge.
- **Pressed** (`--shadow-tray`, `--shadow-kept`): the shade is inside the top edge.

A raised control presses in when it is clicked. Shadows are tinted with the text colour, never with a bright colour. Slabs have no border.

## Shapes

Slabs 20px, controls and trays 12px, items inside a tray 8px. Only dots, steps and bars are fully round.

## Components

- **Comparison** (home): draft, result, and the list of facts checked, for one example document. Its label says it is an example.
- **SentenceBench** (home): one sentence in five versions, with the reason each one is refused or used. This is how the service works, so keep it true to the worker.
- **Kept**: `<mark class="kept">`, or `kept-muted` in the draft.
- **Seal**: green glaze with a check. Only where a person approved a delivery.
- **StatusTrack**: beads joined by a bar. Done is green, the current step is ringed, later steps are pressed in.
- **StatusBadge**: a dot and words. Delivered orders get the seal.
- **CopyButton**: a 36px raised chip next to each bKash value.
- **Icons**: lucide paths, 16px, stroke 1.5 (2 or more for checks).

## Motion

One moment, on the home page: the kept figures press in one after another, then the seal lands. Everything else is a 150ms press or colour change. With reduced motion there is none.

## Do's and Don'ts

- Do show the product with a worked example instead of describing it.
- Do put dynamic reads (`cookies`, `params`, `searchParams`, Supabase session) inside `<Suspense>`; the shared server client calls `io()` before Supabase reads the clock.
- Don't use ochre or the seal as decoration. They are the two marks that carry the promise.
- Don't add gradients between colours, glows, glass, emoji, sparkles or stat-card rows.
- Don't put a slab inside a slab.
- Don't invent customers, numbers or reviews, and don't promise a detector score.
- Don't add student, assignment or detector-bypass copy: the product is for business writing only.
