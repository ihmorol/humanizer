# The feedback loop: revising from the user's detector reports

Read this when the user reports a score for a version you delivered. Round 1 (the first fused version) is in SKILL.md. This covers round 2 and later.

## Contents

1. What to ask for and how to log it
2. Mapping the report to sentences
3. What to change, in order
4. When the score drops
5. With only a percentage
6. The re-humanize pack
7. When to stop
8. The log template

## 1. What to ask for and how to log it

The most useful report has: the detector and its version (StealthWriter V2, GPTZero, Turnitin and so on), the score with its direction ("92% human" or "8% AI"), the version it scored ("round 2"), and the flagged sentences, pasted or as a screenshot. If the user sends only a number, work with it (section 5) and ask for the flagged sentences next time.

Write the report into `log.md` under the round it scored before you change anything. Convert AI percentages to human ones (8% AI = 92% human) so the log compares like with like, but keep the user's wording too. Scores from different detectors are not comparable. Track each detector in its own column.

## 2. Mapping the report to sentences

Find each flagged sentence in the scored version's `fused.tex` and note its S number from the log's source line. Detectors split sentences a little differently from the aligner: a flagged span can cover two S numbers, or part of one. Count the S numbers it touches.

Also note the sentences that passed. They are now known good, and they stay as they are in every later round.

## 3. What to change, in order

Change only flagged sentences. For each one, take the first of these that is faithful and not yet tried (the log lists what was tried):

1. **Undo your own edit.** If the sentence carries a `*` in the log (you changed words in the readability pass), go back to the copy's exact words if they are faithful, or make a smaller fix. Edited sentences are the first suspects.
2. **The base copy's sentence**, if you took this one from another copy. A sentence from the same copy as its neighbours reads more evenly.
3. **The next faithful candidate** from the alignment report (`align.md`), by the tie-breaking order in fusion-rules.md section 3. For JSON copies, `ALT` sentences of the same copy come before other copies.
4. **A split or merge.** If two copies each covered the meaning in two short sentences or one long one, a different split can change how the detector reads the passage. Take both sentences from the same copy.
5. **The re-humanize pack** (section 6), when nothing above is left.

Keep the meaning rules from round 1. A candidate that changes a number, term or claim is still out, whatever it might do to the score.

Change several flagged sentences in one round when the report flags several, but keep a note of each change so the next report can show which change helped.

## 4. When the score drops

Keep the best version so far (its round number goes at the top of the log). If a round scores lower than the best:

1. Go back to the best version's text.
2. Look at what the worse round changed. A change that moved a passed sentence, or a run of sentences switched to another copy, is the likely cause.
3. Try a different change for the same flagged sentences, never stacking on the worse version.

A drop of a few points between two scans of near-identical text can be noise. If the user can, a second scan of the same version tells you how much a score moves on its own.

## 5. With only a percentage

| Score (human) | What it usually means | What to do |
|---|---|---|
| 95 to 100 | Done, or one sentence left | Ask whether they want to stop. If not, ask for the flagged sentence. |
| 85 to 94 | Two to four sentences read as AI | Undo your own edits first (they are the usual cause), then switch sentences from other copies back to the base copy. |
| 60 to 84 | A passage reads as AI | Look for runs where you switched copies at almost every sentence, a `NOT HUMANIZED` passage, or the original's wording kept for convenience. Rebuild that passage from the base copy. |
| below 60 | The whole text reads as AI | Check that the user scanned `detector.txt` and not the LaTeX or the original. Then check the base copy choice: a copy with a low score of its own gives a low fusion. Ask for per-copy scores and restart from the best copy. |

Without flagged sentences, change fewer sentences per round, so the next score tells you more.

## 6. The re-humanize pack

When a flagged sentence has no faithful candidate left, give the user a small pack:

- the sentence with one sentence before and after it, as plain text (the detector reads context, and so does the humanizer),
- the freeze words that appear in those sentences,
- a request for 5 copies, pasted back under `V1` to `V5` lines into `chunk_NN/patch_SN/copies.txt`.

Align the new copies against those three sentences only, pick the middle one by the usual rules, and keep the neighbours as they are in your version unless the new copy's neighbours are needed for the sentence to read well.

## 7. When to stop

- The score reaches the user's target (aim for 95% human or more if they haven't set one).
- Two rounds in a row bring no gain over the best version.
- The only way left to raise the score would change the meaning. Say so plainly, and name the sentence.

Then deliver the best version again in full, with its score and round number, and leave the log in the work folder.

## 8. The log template

```markdown
# Log: Cost Model

Source: `paper/3-methodology.tex`, lines 17 to 47. Started 2026-12-09.
Chunks: 1. Freeze words: chunk_01 (20).
Best so far: round 2, 96% human (StealthWriter V2).

## Round 1

Copies: 10 (V3 92%, V7 88%, others unscored). Base: v03.
Sources: S1 v03, S2 v03, S3 v07*, S4 v03, ...
Edits: S3 "the same solver" (copy said "another solver").
Score: StealthWriter V2 88% human. Flagged: S3, S9.

## Round 2

Changed: S3 v07* -> v03 (undid edit, v03 keeps the meaning), S9 v03 -> v05 (v03 was flagged).
Score: StealthWriter V2 96% human. Flagged: none shown.
```
