# Benchmark: does the fusion keep the human score?

The skill's goal is a final text that keeps the original meaning **and** scores as close to 100% human as possible. This file records what was measured, so the rules in `fusion-rules.md` (section 3a) rest on numbers rather than guesses. Add new runs at the end.

## Setup (2026-12-09)

- StealthWriter humanizer, Level 8, Ghost 5.2 Mini, Drafts 3, free plan.
- Scores are StealthWriter's **V2 detector**, "% human".
- Two kinds of scan, which may not agree:
  - **copy scan**: "Scan with V2" on a humanized output. It also colors each sentence.
  - **text check**: "Check for AI" on text pasted into the input box. It gives one number for the whole text, with no sentence colors.
- Test texts were written by Claude in a deliberately AI style. Sample A is a 234-word methods paragraph (12 sentences). Sample B is a 470-word LaTeX section on carbon-aware scheduling (22 sentences) with `\cite`, inline math and an equation gap, full of "Moreover", "It is worth noting", a semicolon and a colon.

## Results

| Text | How it was made | Scan | V2 % human |
|---|---|---|---|
| A original | AI draft | text check | **0** |
| A copies | 10 copies | copy scan | 100 (v01, v10). The rest were misread at the time (see notes) |
| A fused, exact | best-meaning sentence per original sentence, from 8 copies, no edits | text check | **100** |
| A fused, polished | the same plus 4 small readability fixes | text check | **100** |
| B copies | 8 copies | copy scan | 95, 95, 91, 87, 86, 86, 86, 82 |
| B fused, exact | best-meaning green sentence per original sentence, switching copy 17 times in 22 sentences | text check | **73** |
| B fused, polished | the same plus 6 small fixes | text check | not run (daily limit) |
| B with 2 AI sentences | polished, with 2 of 22 sentences left as the AI original | text check | not run (daily limit) |
| B base copy | v07 (95%) kept, 9 sentences swapped for v07's own alternatives, 0 copy switches | text check | not run yet |
| B base copy, polished | the same plus 3 small fixes | text check | not run yet |

## What this shows so far

1. **The humanizer does the heavy lifting.** AI text at 0% became copies at 82 to 100%.
2. **A copy's score is its share of green sentences.** Sample B: 19 of 22 green gave 86%, 21 of 22 gave 95%, 18 of 22 gave 82%. So every red sentence costs about 4 to 5 points in a 22-sentence chunk.
3. **Red sentences cluster at the start.** In sample B, sentence 3 was red in 6 of 8 copies, and sentences 1 to 3 were all red in 3 of them. The opening of a chunk is the riskiest part.
4. **Small readability fixes did not hurt** on sample A (100 before and after 4 fixes).
5. **Switching copies at almost every sentence may hurt.** Sample B's all-green, sentence-by-sentence fusion checked at 73%, below every copy. Two causes are possible, and the pending runs separate them: (a) the detector reads each sentence in its context, so a sentence that was green in its own copy can turn red among strangers, or (b) the text check scores lower than the copy scan for the same text. Until then the rules prefer the base copy and its own alternatives, which keeps the meaning checks and costs nothing.

## The user's own result

Before this benchmark, the user fused 5 copies per section by hand with these rules (one sentence per original sentence, exact copy wording, 2 to 3 word fixes) and reported the result as 100% human on StealthWriter. That is the target the round-by-round workflow aims to reach every time.

## From automated runs to the user's reports (2026-12-09)

Driving StealthWriter from the browser hit timeouts and the daily scan limit, so the skill now works in rounds: the user runs StealthWriter and the detector, and Claude fuses and revises from the user's score reports (`feedback-loop.md`). Each segment's `log.md` records every round's sources, edits and scores, so new findings come from those logs. Add a row to the table above when a round gives a clear lesson, for example a score change caused by one kind of edit.

The runs below were planned for the automated path. They still answer useful questions, so run them if scans are spare.

## Pending runs (need scans after the 6:00 AM reset)

In this order, one text check each:

1. **v07 raw** (`sample_b/v07.txt`): the same text by both scan kinds, which settles cause (b).
2. **B base copy** and **B base copy, polished**: does the base-copy rule beat 73%?
3. **B fused, polished** and **B with 2 AI sentences**: the cost of small edits, and the cost of leaving AI sentences.

## Budget notes

- One chunk costs one Humanize. Rehumanize is free.
- The site timed out 3 times in about 25 Rehumanize clicks. A timeout clears the output, so the next copy needs a new Humanize.
- "Check for AI" hit "Daily limit reached" after 4 checks, while about 18 copy scans had run the same day. Copy scans seem to count toward the 10 daily scans. When the day's scans matter more for the fused text, collect copies with `{scan: false}`.

## Notes on the method

- The first run read copy scores while the score ring was still counting up from 0, so A copies v03 to v09 have wrong numbers. The helper now waits until the number holds for 2.5 s.
- Sample texts and copies stay in the local work folder, not in this repo.
