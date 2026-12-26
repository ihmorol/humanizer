# Humanization playbook: the best case, every time

This is the run book for the humanizing itself. It holds for every fusion engine (Claude Code today, Codex or OpenCode once cleared by G9.1) and for a person doing a manual round. It gathers the settings, the order of the work and the checks that gave the best results.

The source of the fusion rules is the vendored skill: `.claude/skills/stealth-humanizer/SKILL.md` and `.claude/skills/stealth-humanizer/references/fusion-rules.md`. This page sums them up and adds the project's settings. **If this page and the skill disagree, the skill wins. Fix this page in the same PR.**

## The goal, in order of importance

1. **The meaning matches the original exactly** (G6.1). A changed number, amount, date, name, term or claim is a real error, even when it sounds human.
2. **The words are StealthWriter's, not the engine's** (G6.2). The engine chooses sentences. It does not write them.
3. **The score is as close to 100% human as the first two allow.** The worker's target is 90% (`target_human`). Aim for 95% or more.

Never trade 1 or 2 for 3.

## The pipeline

| Step | Who does it | Where |
|---|---|---|
| 1. Extract body paragraphs. Titles, headings, short lines, linked paragraphs and tables stay out and come back untouched (G6.5). | Worker | `worker/docio.py` |
| 2. Chunk: close at 900 words, never over 1,000. A long paragraph splits at sentence ends. | Worker | `worker/chunker.py` |
| 3. Copies: StealthWriter makes 5 copies per chunk, each scanned with V2 (sentence colors and score). | Worker | `worker/sw_driver.py` |
| 4. Freeze terms: the terms that must not change, kept per order. | Worker, with `freeze_terms.py` | `worker/fuse.py` |
| 5. Align the copies against the original and mark the base copy. | Worker, with `align_versions.py` | `worker/fuse.py` |
| 6. Fuse: one faithful sentence per original sentence, from the base copy first. | Engine | `worker/prompts/fuse.md` |
| 7. Gate: the deterministic checks below. | Worker | `worker/gate.py` |
| 8. Score the fused text with V2 "Check for AI". | Worker | `worker/sw_driver.py` |
| 9. Revise: up to 3 rounds, keep the best. | Engine | `worker/prompts/revise.md` |
| 10. Rebuild the DOCX in place and write the report. | Worker | `worker/pipeline.py` |
| 11. Review and deliver. | Operator | web app, admin review |

## Best-case settings

| Setting | Value | Why |
|---|---|---|
| Chunk size | Close at 900 words, never over 1,000 | StealthWriter's input limit, and smaller chunks keep the engine's prompt small |
| Copies per chunk | 5 (`copies`). Up to 10 for a chunk that keeps failing | More copies give more faithful candidates. Rehumanize is free, a new Humanize costs one run. |
| StealthWriter level | 8 | Used in every benchmark. Level changes both score and drift (G5.3) |
| StealthWriter model | The same model in every round of an order | Same reason |
| Detector | StealthWriter V2, "Check for AI" on the plain text | Other detectors give numbers that don't compare (G5.3) |
| Freeze words | 15 to 25 per chunk | Freezing more leaves less to rewrite, which lowers the score |
| Target | 90% human to stop (`target_human`), 95% or more is the aim | The spec and the skill |
| Rounds | At most 3 (`max_rounds`). Keep the best round, not the last | A worse round is never the base for the next one |
| Base copy | The copy with the best V2 score. Without scores, the most faithful one | Mixing copies scored 73% in the benchmark, below every copy (G6.3) |

## Fusion rules, short form

1. Start from the base copy. Keep its sentence wherever it is faithful and green.
2. Swap a sentence only when it is red or fails a meaning check. Take the replacement from the base copy's own alternatives first, then a green sentence from the next best copy.
3. Copy the chosen sentence exactly. Never write a new one.
4. Check every number, unit, amount, date, name, term and the direction of every claim against the original.
5. Reject a sentence with invented content: a new name, device, place, claim or number.
6. Drop glued duplicates ("...the budget.The budget..."). Keep one.
7. When a heading turned into a sentence, drop the sentence. The heading comes from the original.
8. Fixes are small: about 2 or 3 words, only where the meaning or grammar is wrong. Put back a dropped term or number, swap a hard word for a plain one.
9. No spaced dash, en dash or em dash, no semicolon. Prefer a copy without them before you fix one.
10. If no copy has a faithful version of a paragraph, keep the original paragraph and log it as NOT HUMANIZED.
11. Write exactly as many paragraphs as the chunk, in order, one blank line between them, and nothing else (G7.1).
12. Log the base copy, the source of every sentence (S1 v03, S2 v03, S3 v07* with * for an edit), every edit, and a "Things to check" list.

## What usually goes wrong in the copies

| Failure | Example | What to do |
|---|---|---|
| Changed number or unit | "about two minutes" becomes "a few minutes" | Reject, or fix from the original if it is the only faithful copy |
| Tortured term | "break-even point" becomes "equal-gain point" | Reject. If no copy keeps the term, put it back as a small fix |
| Invented content | a device, a person or a place the original never named | Reject |
| Flipped claim | "above the limit" becomes "below the limit" | Reject |
| Wrong object | "the same supplier" becomes "another supplier" | Reject |
| Dropped qualifier | "within the measured quarter" becomes "within the quarter" | Prefer another copy, else restore the words |
| Glued duplicate | "...per region.Sales are..." | Keep one |
| Heading as a sentence | "This section discusses the budget." | Drop it |
| Hard or odd word | "affords", "deemed", "tackling" | Prefer a plain copy, else swap the word |

The aligner flags many of these (`NUM`, `NEW`, `TERM`, `DASH`, `SEMI`, `GLUED`, `HARD`). A missing flag does not prove a sentence is faithful. Read it.

## The gate (`worker/gate.py` and `worker/meaning.py`)

Every engine's output passes the same checks before any scan is spent (G5.4, G7.2). The gate is code, so it does not depend on the engine or on its budget. It checks against the original, the copies and the freeze terms as they were before the engine ran, so an engine cannot change them to pass.

- The output contract: paragraph count and order, no notes, headings or code fences.
- Every number, amount, percent and date in an original paragraph is in the fused paragraph, with the same size and the same unit. "$5M" is "$5 million", and "17 to 9 days" is "17 days to 9 days". "5 billion", "12" for "12%" and "17 weeks" for "17 days" are errors.
- What went up with a number still goes up, and "at least 8" is not "at most 8".
- Every name and acronym in an original paragraph is in the fused paragraph.
- Every freeze term in an original paragraph is in the fused paragraph, spelled the same way.
- No spaced dash, en dash, em dash or semicolon.
- No name or acronym that is not in the original. Copies invent names too, so a copy is no proof.
- Every fused sentence is close to a sentence in some copy (or is the original, logged as NOT HUMANIZED): at most about 3 changed words, and at most half the words of a short sentence.

A fail gets one retry with the findings, then the next engine (G8.8). A pass with warnings sends the warnings to the operator's "Things to check": text kept as the customer wrote it, a "not" that was lost or is new, and words that turned from up to down without a number.

The checks on meaning compare with the original only, and the original sentence always passes. So when they refuse a good rewording, the text is still right: that sentence stays as the customer wrote it.

## Revision rounds

Round 2 and later follow `.claude/skills/stealth-humanizer/references/feedback-loop.md`. In short:

- Start from the best round's text, never from a worse one.
- Change only red sentences and your own edits. Sentences that passed stay.
- For each one, try in order: undo your edit, the base copy's sentence, the next faithful candidate not tried yet.
- With only a percentage: 95 to 100 means done or one sentence left. 85 to 94 means undo your edits first. 60 to 84 means a passage reads as AI, so rebuild it from the base copy. Below 60, check the base copy choice.
- Stop at the target, after two rounds with no gain, or when the only way up would change the meaning.

## The operator's review

Before approving an order, the operator checks:

- every chunk's score, and any chunk below the target,
- each chunk's "Things to check" list and every NOT HUMANIZED paragraph,
- a side-by-side read of numbers, names and amounts in the result against the original,
- which engine and model fused the round that was kept.

Then deliver it, correct a small mistake in Word and upload the corrected file, or refund the order. Never deliver text you would not sign yourself (G7.3).

## When limits hit

- **StealthWriter's daily limit, a login page or a CAPTCHA:** the order pauses and resumes on a later pass (G5.2).
- **An engine's usage, rate or token limit:** the order pauses or moves to the next cleared engine. It never fails for this, and it never drops quality (G8.1 to G8.3).
- **An engine that cannot be reached** (a dropped connection, a server error, an expired login, a refused key): it is skipped until the next pass, and with no other engine the order waits. For a login or a key the reason tells the operator what to do.
- **The order's own budget runs out:** it pauses with the reason, and the operator decides (G8.5).
