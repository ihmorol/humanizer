# stealth-humanizer

A Claude skill for humanizing a paper, thesis or report section with StealthWriter, in rounds, while keeping the exact meaning and pushing the AI-detector score toward 100% human.

Humanizers rewrite text so it reads as human, but every copy drifts somewhere: a changed number, an invented word, a research term turned into a tortured phrase, a broken equation, a heading turned into a sentence. With this skill you run StealthWriter and the detector, and Claude does the rest:

| Round | You | Claude |
|---|---|---|
| 0. Start | name a segment: a heading or a line range | a start pack: the chunks to paste, and the research terms to freeze so they don't turn into tortured phrases |
| 1. Fuse | paste 5 to 10 StealthWriter copies per chunk | aligns every copy against the original sentence by sentence, starts from the best copy and swaps in only the sentences that must change, restores every heading, label, equation, table and citation, does a 2 to 3 word readability pass (no spaced dashes, no semicolons, plain words), and gives you version 1 plus a plain-text copy for the detector |
| 2 and on. Revise | report the detector score and the flagged sentences | changes only the flagged sentences, keeps the best version, and gives you the next one |

What was measured, and why the rules prefer one base copy over mixing copies, is in [references/benchmark.md](references/benchmark.md).

Use it only where your institution's AI-use rules allow humanizer tools, and disclose AI use as those rules require.

## Install

As a personal Claude Code skill:

```bash
git clone https://github.com/Omlan14/stealth-humanizer ~/.claude/skills/stealth-humanizer
```

The scripts need Python 3.9 or later and nothing outside the standard library.

## Prompts

Start a segment:

> Start the stealth humanizer on the "Cost Model" subsection of paper/3-methodology.tex. Give me the freeze words.

> Start lines 120 to 180 of chapters/results.tex.

Send the copies back (in the chunk's `copies.txt`, or in the chat with a `V1`, `V2`, ... line before each copy, and a score on the line if you scanned it, such as `V3 92%`):

> Copies ready for chunk 1.

Report a score:

> Round 1 scored 88% human on StealthWriter V2. Flagged: the first two sentences of the Overview, and "Each trial is repeated three times."

> Round 2: 12% AI on GPTZero, no sentences shown.

Move on:

> Next segment: Energy Measurement.

## StealthWriter, briefly

Use the same level and model every round. Before pressing Humanize, enter the start pack's freeze words under Advanced Settings, Freeze Keywords & Phrases. Press Humanize once, then Rehumanize for more copies: Rehumanize is free, so a chunk costs one Humanize. The free plan allows 10 Humanize runs and 10 scans a day and 1,000 words per input. Scan the `detector.txt` file Claude gives you, not the LaTeX.

Claude can also drive StealthWriter in your Chrome through the Claude in Chrome extension if you ask ([references/stealthwriter.md](references/stealthwriter.md)).

## Files

| File | What it is |
|---|---|
| `SKILL.md` | The workflow Claude follows |
| `references/freeze-words.md` | What to freeze, how many, and how the list is ranked |
| `references/fusion-rules.md` | Selection rules, the base copy, humanizer failure patterns, edge cases, final checklist |
| `references/feedback-loop.md` | Revising from detector reports: what to change, when to go back, when to stop, the log |
| `references/stealthwriter.md` | StealthWriter settings and limits, the manual path, and the optional browser helper |
| `references/benchmark.md` | Detector scores from test runs |
| `references/hard-words.txt` | Odd words to avoid, flagged by the aligner |
| `scripts/start_segment.py` | Round 0: cuts a segment, makes chunks, freeze lists, copy templates, the start pack and the log |
| `scripts/freeze_terms.py` | Proposes freeze words for a chunk, ranked across the whole file |
| `scripts/split_copies.py` | Splits pasted copies (`V1`, `Version 2`, `Copy 3`, ...) into files, with any scores |
| `scripts/align_versions.py` | Lines up copies against the original with flags, the base copy, and lost-term checks |
| `scripts/to_plain.py` | Turns the fused LaTeX into plain text for the detector |
| `scripts/prepare_chunks.py`, `scripts/textparts.py` | Chunking and LaTeX prose helpers |
| `scripts/sw_receiver.py`, `scripts/sw_helper.js` | Optional: run StealthWriter in your Chrome and save copies with detector colors |
| `scripts/stealthwriter_run.py`, `scripts/stealthwriter.json` | Optional backup runner with Playwright |
| `tests/` | Tests for the scripts: `python -m unittest discover -s tests` |

Work folders (`work/`), your texts, copies and any browser profile are git-ignored. Keep them out of commits.
