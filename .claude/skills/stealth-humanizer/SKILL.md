---
name: stealth-humanizer
description: Humanize a paper, thesis or report section with StealthWriter in rounds, keeping the exact meaning while pushing the AI-detector score toward 100% human. Round 0 builds a start pack for a segment, with the chunks to paste into StealthWriter and the research terms to freeze so they don't turn into tortured phrases. Round 1 fuses the 5 to 10 copies the user pastes back. It aligns them sentence by sentence, starts from the best copy and swaps in only the sentences that must change. It then restores every heading, label, equation, table and citation from the original and does a light 2 to 3 word readability pass with no spaced dashes, no semicolons and plain words. Later rounds take the user's detector score and report and change only the flagged sentences. Use this whenever the user wants to humanize a section or line range, asks for freeze words, pastes humanized versions or copies, says "copies ready", reports a detector percentage or AI report on a fused version, mentions StealthWriter, or says "do the same process", "next round" or "next segment", even if they don't name the skill.
---

# Stealth humanizer: humanize a section in rounds

The user drafts with AI help and runs the text through StealthWriter. Every humanized copy drifts somewhere: a wrong number, a hallucinated word ("Coriolis meter"), a research term turned into a tortured phrase ("meter block" for "metered block", "PAU" for "PINN"), a dropped clause, a heading turned into a sentence. No single copy is usable. Across 5 to 10 copies, though, almost every original sentence has at least one faithful rewrite. You find it, stitch the section back together, and then improve it round by round from the user's detector reports.

The work is a loop. The user runs StealthWriter and the detector. You do everything else.

| Round | The user | You |
|---|---|---|
| 0. Start | names a segment (heading or line range) | a start pack: the chunks to paste and the words to freeze |
| 1. Fuse | pastes 5 to 10 copies per chunk | version 1 of the section |
| 2 and on. Revise | reports the score and the flagged sentences | the next version, changing only what was flagged |

Don't open StealthWriter yourself unless the user asks you to. If they do, [references/stealthwriter.md](references/stealthwriter.md) has a browser helper.

Three things matter, in this order:

1. **The meaning must match the original exactly.** This is a research text. A changed number, unit, citation, symbol, term or claim is a real error, however human it sounds.
2. **The text must stay the humanizer's wording.** Rewriting a sentence in your own words brings back the AI style the user is removing. You choose sentences, you don't write them. Your own edits are the small fixes in step 5 of round 1.
3. **The detector score should end close to 100% human.** The user measures it and tells you. What raised or lowered scores in tests is in [references/benchmark.md](references/benchmark.md).

Use this only where the user's institution allows humanizer tools. The user is responsible for its AI-use and disclosure rules. If that is unclear for a new user or institution, ask once.

## The work folder

Keep one folder per segment, by default `work/<segment>/` inside this skill's folder (git-ignored), unless the user named another place. It holds `original.tex`, `chunks/`, the freeze lists, the copies, one `round-N/` folder per version, and `log.md`. Never put the user's text in a shared or public repo. When the user comes back to a segment, read its `log.md` first.

## Round 0: start a segment

1. **Find the segment.** The user names a file and a heading ("Cost Model") or a line range. If they paste the text instead, save it to the work folder as `source.tex` first.
2. **Build the start pack:**
   ```bash
   python scripts/start_segment.py paper/3-methodology.tex --heading "Cost Model" --until "Test Problems"
   python scripts/start_segment.py paper/3-methodology.tex --lines 13:47 --name overview
   ```
   It cuts the segment, splits its prose into chunks of 900 to 1,000 words (headings, labels, equations, tables and figure commands are kept out), proposes freeze words per chunk ranked by how often the whole file uses them, writes a `copies.txt` template per chunk, starts `log.md`, and adds the frozen terms to `project-terms.txt` so later segments freeze the same terms.
3. **Review the freeze words** before showing them. Read [references/freeze-words.md](references/freeze-words.md) the first time. Drop generic phrases that are just ordinary words, add research terms the script missed (a method or quantity named once), and keep about 15 to 25 per chunk. Freezing more leaves the humanizer less to rewrite, which lowers the human score.
4. **Show the start pack** (`start.md`): per chunk, the freeze words as a table plus a paste list, and the text to paste into StealthWriter. Also say what was kept out (it comes back from the original), the settings to keep the same every round, and how to send the copies back: in the chunk's `copies.txt` with a `V1`, `V2`, ... line before each copy, or pasted in chat the same way. Per-copy scores are welcome ("V3 92%").

## Round 1: fuse the copies

### 1. Get the copies into files

If the user filled in `copies.txt`, split it. If they pasted the copies in chat, write them into `copies.txt` unchanged, with their V lines, and split that:

```bash
python scripts/split_copies.py work/cost-model/chunk_01/copies.txt
```

This writes `v01.txt`, `v02.txt`, and so on, plus `scores.json` for any scores on the V lines. If the user pasted their own humanized versions of a text you never chunked, save the original too and treat the whole text as one chunk.

If the original is a PDF or Word file, get plain text first. Never fuse from a PDF rendering where equations are already broken.

### 2. Align the copies against the original

```bash
python scripts/align_versions.py work/cost-model/chunks/chunk_01.txt work/cost-model/chunk_01/v*.txt \
    --terms work/cost-model/freeze_01.txt --out work/cost-model/chunk_01/align.md
```

The report opens with a table of the copies and marks the **base copy**: the copy with the user's best score, or without scores the copy with the most faithful sentences. For each original sentence it lists every copy's closest sentence with flags: `DASH`, `SEMI`, `GLUED`, `NUM`, `CITE`, `MATH`, `NEW` (invented name), `HARD` (odd word), `LEN`, `TERM` (a frozen research term is gone, often a tortured phrase) and `BASE`. The scores only rank candidates. Judge the meaning yourself. For one short paragraph, aligning by reading is fine.

### 3. Pick one sentence per original sentence

Work from the base copy. Keep its sentence wherever it is faithful. Replace a sentence only when it fails the meaning checks or carries a `TERM`, `NUM`, `CITE` or `NEW` problem, and take the replacement from the copy with the next best score or match. Switching copies at nearly every sentence scored worse in testing, because detectors read each sentence in its context. So don't mix copies for variety. When several candidates are equally faithful, prefer, in this order:

1. the base copy, or the copy its neighbours came from,
2. no spaced dash (` - `, `–`, `—`) and no semicolon,
3. plain, common words over unusual ones,
4. correct grammar,
5. closer to the original's length and structure.

Copy the chosen sentence exactly. The full rules, the catalogue of humanizer failures and the edge cases are in [references/fusion-rules.md](references/fusion-rules.md). Read it the first time you use this skill in a conversation. The checks that catch most errors:

- **Never pick a sentence with invented content**: new nouns or names that aren't in the original (devices, people, software, places), new claims, new numbers.
- **Check every number, unit, symbol, research term, citation key and reference label** against the original. Copies change "about two minutes" to "a few minutes", "W/(m K)" to "W/mK", `\SC` to `\SP`, "metered block" to "meter block".
- **Check the direction of a claim**: "above the limit" vs "below", "includes" vs "does not include", "passes" vs "fails", "the same" vs "another".
- **Drop glued duplicates** ("...blocks.Queries are..."). Keep one.
- **Lists with semicolons**: pick a copy that uses commas, then fix the detail in step 5.

### 4. Rebuild the structure from the original

Take all structure from the original, in its original place:

- `\section`, `\subsection`, `\label`, `\caption{...}` braces, `\begin{...}`/`\end{...}`, `\includegraphics`, `\input`, tables, code blocks and comments.
- Every display equation, exactly as in the original. Equations don't read as AI text.
- Inline math, citation commands and keys, `\ref`/`\eqref` labels, and `~` before `\cite` and `\ref`.

When a copy has turned a heading into a sentence ("Test problems and accuracy are discussed in this section."), drop that sentence and use the original heading. If no copy has a usable sentence for a part of the original, keep the original text there under a comment and say so:

```latex
% NOT HUMANIZED: this paragraph was missing from all copies, so it is still the original text.
```

### 5. Readability pass: small fixes only

Fix a sentence only where its meaning is unclear or wrong, or its grammar is broken, and keep each fix to about 2 or 3 words: add a missing "the", fix a verb form, restore a dropped detail or research term, put back a correct number or unit, swap a hard word for a plain one ("affords" → "provides"), replace a wrong word ("another solver" → "the same solver"). Don't polish sentences that already work: every extra edit moves the text back toward your own style, and edited sentences are the first suspects when a detector flags something.

Keep these rules in the final text:

- no spaced dash, en dash or em dash in prose (hyphens inside words such as "GPU-only" are fine, and math, citations and code are untouched),
- no semicolon in prose,
- plain, common words, keeping the necessary research terms,
- the original's spelling variety (British "centred" stays British).

### 6. Save the round

Write the section to `round-1/fused.tex`, make the detector copy with `python scripts/to_plain.py work/<segment>/round-1/fused.tex` (plain text as the PDF reads: no LaTeX commands, citations as [1]), and add the round to `log.md`: the base copy, the source of every sentence (`S1 v03, S2 v03, S3 v07*`, with `*` for an edited sentence), and each edit. Number sentences per chunk in the original's order, so the log, the report and your changes all use the same S numbers.

### 7. Deliver

1. One or two sentences on what you did.
2. The final text in one fenced block (```` ```latex ```` for LaTeX), ready to paste.
3. **Sources**, paragraph by paragraph ("Opening: V3, V3, V7*, V3").
4. **Things to check**: content still missing, parts left NOT HUMANIZED, meaning fixes you made, and sentences where no copy kept a research term.
5. Where the detector copy is (`round-1/detector.txt`), and what to send back: the score, which detector, and the flagged sentences if the detector shows them.

Don't send a draft first and a polished version later. The text you deliver is the version the user will test.

## Round 2 and later: revise from the user's report

Read [references/feedback-loop.md](references/feedback-loop.md). In short:

1. **Log the report** in `log.md`: detector, score (human or AI %, as given), flagged sentences, and which round it scored.
2. **Map each flagged sentence** to its S number in the version that was scored.
3. **Change only the flagged sentences.** Sentences that passed stay as they are. For each flagged one, try in order: undo your own edit if it had one, the base copy's sentence if you took another copy's, then the next faithful candidate from the other copies that the log shows you haven't tried.
4. **If a round scored lower than the best round so far**, go back to the best round's text and try a different change. Never stack changes on a worse version.
5. **If a flagged sentence has no candidates left**, give the user a small re-humanize pack: that sentence with its neighbours and the freeze words it contains, for 5 more copies.
6. **With only a percentage and no flagged sentences**, use the score bands in the feedback-loop reference.
7. **Deliver** version N as in round 1, with a short "Changed since round N-1" list (S number, old source → new source, why).

Stop when the score reaches the user's target (ask in round 1 if they haven't said, and aim for 95% human or more) or when two rounds bring no gain. Then give the best version, its score, and the log.

## When something doesn't fit

Read the edge cases in [references/fusion-rules.md](references/fusion-rules.md) before improvising. They cover copies that are shorter or reordered, chunks that cut a paragraph, originals with tables or code, fewer than five copies, non-LaTeX input and word limits.
