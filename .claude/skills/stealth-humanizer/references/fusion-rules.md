# Fusion rules, failure patterns and edge cases

Read this the first time you fuse in a conversation. It is the detailed version of steps 3 to 5 of round 1 in SKILL.md.

## Contents

1. How to judge a candidate sentence
2. Humanizer failure patterns (what to reject)
3. Tie-breaking between faithful candidates
3a. The base copy and detector-aware choices
4. The readability pass: allowed fixes, with examples
5. Structure and math restoration
6. Edge cases
7. Final checklist

## 1. How to judge a candidate sentence

Compare each candidate with the original sentence on these points. A candidate that fails any of the first five is out, however good it sounds.

1. **Same claim.** The subject does the same thing to the same object. Watch for flipped logic: above/below, includes/excludes, passes/fails, before/after, the same/another, separately/side by side.
2. **Same facts.** Every number, unit, range, percentage, count, symbol, variable name, citation key and reference label matches.
3. **Nothing invented.** No new noun, name, device, method, place, person or claim. Common inventions: "Coriolis meter", "Waveform Editor", "Justice mentioned", "an electrician", "a nickel", "chimerical", an acronym the original never uses ("PAU", "CGO", "SFD").
4. **Nothing important dropped.** A qualifier that changes the claim ("about", "at least", "only", "within the measured queries", "fixed in advance") counts as important.
5. **Same mapping.** In "A and B are measured in joules and seconds", a copy that says "respectively" assigns joules to A and seconds to B, which is wrong when both are measured in both.
6. **Readable.** Grammar can be fixed with a word or two in step 5. A sentence that needs a full rewrite is not a candidate.

One original sentence can match two short candidate sentences, and two original sentences can match one candidate. Choose by meaning unit, not sentence count. Keep the original's order.

## 2. Humanizer failure patterns (what to reject)

| Pattern | Example of the damage | What to do |
|---|---|---|
| Hallucinated content | "after the bubble of a meter has risen in the Coriolis meter" | Reject the sentence. |
| Changed number or unit | "about two minutes" → "two or more minutes"; "few percent" → "less than 5%"; "W/(m K)" → "W/mK" | Reject, or fix in step 5 if it is the only otherwise faithful copy. |
| Changed symbol | `\SC` → `\SP`; `c_0` → `C_0`; "CPU board" for "GPU board" | Reject or fix the symbol from the original. |
| Tortured phrase (a research term swapped for a synonym) | "metered block" → "meter block"; "finite difference" → "finite distinction"; "break-even point" → "equal-gain point"; "warm start" → "hot launch"; "PINN" → "PAU" | Reject. If no copy keeps the term, take the best sentence and put the term back in step 5. The `TERM` flag marks these when the aligner gets the freeze list. |
| Flipped logic | "above a limit" → "below a limit"; "measures both" → "does not take into account either" | Reject. |
| Wrong object | "the same solver" → "another solver"; "PINN" → "the angle θ" | Reject. |
| Dropped qualifier | "a crossing within the measured queries" → "a crossing" | Prefer another copy, else restore the words in step 5. |
| Heading turned into a sentence | "This is where PINN comes into play along with Training Cost." | Drop it and use the original `\subsection`. |
| Glued duplicate | "...per-block basis.Queries are addressed on a block basis." | Keep the first sentence only (or the better one). |
| Broken or verbalised math | "epsilon relative = norm 2 of (theta - theta ref)" | Never pick. Math comes from the original. |
| Broken citation | `\citep{}`, `~cite{}`, `[eshaghi 2026]`, `(:~idnusg2024)` | Pick the sentence for its words, then restore the original citation command and keys. |
| Spaced dash or semicolon | "two boundaries – the CPU and the GPU"; a list joined by ";" | Prefer a copy without. If none, see section 4. |
| Hard or odd word | chimerical, embodied, sans, gadget, drag, perimeter, appliances, affords, deemed, tackling, persistently, ridgy | Prefer a plain copy; else swap the word in step 5. |
| Over-formal filler | "It is the case that...", "In this module..." when the original says "section" | Prefer a direct copy. |
| Wrong document word | "In this module", "in §5.1", "Part (b) of the problem" | Use a copy that says what the original says. |

The aligner flags many of these automatically (`DASH`, `SEMI`, `GLUED`, `NUM`, `CITE`, `MATH`, `NEW`, `HARD`, and `TERM` with `--terms`), but a missing flag doesn't prove the sentence is faithful. `TERM` ignores hyphen versus space ("second order" for "second-order") and plurals, so it fires only when the words changed. It can still fire on a fair shortening, such as "the solver" for "the classical solver" right after the full term, so read the sentence before rejecting it.

## 3. Tie-breaking between faithful candidates

When two or more candidates keep the meaning, prefer in this order:

1. green (`HUMAN`) over unscored (`ALT`) over red (`AI`), when the copies carry detector colors,
2. no spaced dash and no semicolon,
3. plain words,
4. correct grammar (fewer step 5 fixes needed),
5. the same copy as the neighbouring sentences, above all the base copy (section 3a). Fewer switches between copies keeps the style even, and the detector judges each sentence in its context,
6. closer in length and structure to the original.

Don't prefer a copy because it is word-for-word the original. A sentence identical to the original is fine when every copy has it ("Table 1 gives the notation.") or the sentence is very short. Otherwise a humanized wording is the point.

## 3a. The base copy and detector-aware choices

**Pasted copies (the usual case).** The aligner marks a base copy: the one with the best score the user gave on its V line, or, with no scores, the one with the most faithful sentences (a good match and no `NUM`, `CITE`, `MATH`, `NEW` or `TERM` flag). Check that choice by reading. A copy with a few more faithful sentences but one hallucinated paragraph is a worse base than a steady copy. Then follow points 2, 4 and 5 below, with the next best copy standing in for green.

**Copies with detector colors.** Copies saved by `sw_helper.js` carry the V2 detector's verdict: a "% human" score per copy and a color per sentence. A copy's score is close to its share of green sentences (19 of 22 green gave 86%, 21 of 22 gave 95%). The aligner lists the copies by score at the top of `alignment.md` and tags each candidate.

1. **Start from the base copy**, the copy with the highest score (fewest red sentences). Keep its sentence wherever it is faithful and green.
2. **Replace only what must change**: a base sentence that is red, or that fails the meaning checks in section 1. Take the replacement from, in order: the base copy's own alternatives (`ALT` from the same copy, written for the same spot), then a green sentence from the next best copy.
3. **Never keep a red sentence** when a faithful green or `ALT` candidate exists. A red sentence is one the detector already reads as AI.
4. **Don't chase variety.** Switching copies at almost every sentence is what the benchmark punished: an all-green fusion that switched copy 17 times in 22 sentences scored 73%, while its copies scored 82 to 95% on their own (see `benchmark.md`. The two scores came from different scan buttons, so treat the gap as a warning, not a measurement).
5. **Never fall back to the original AI sentence** for convenience. If nothing faithful exists, mark it `NOT HUMANIZED` as section 5 says, and the score check will show its cost.

A sentence word-for-word identical to the original can still be green (short or math-heavy sentences often are). Use it only when it is the base copy's or nothing else is faithful.

## 4. The readability pass: allowed fixes, with examples

Fix only what is unclear, wrong or ungrammatical. Aim for 2 to 3 words per fix. A few sentences may need a little more, for example a caption sentence that mixes up two costs, or a list of classes that lost an item. Keep those rare and mention them to the user.

| Kind of fix | Before | After |
|---|---|---|
| Missing article | "Second, classical solver is verified" | "Second, the classical solver is verified" |
| Restore a dropped detail | "five classes: a crossing, a crossing that..." | "five classes: a crossing within the measured queries, a crossing that..." |
| Restore a correct fact | "after two or more minutes" | "after about two minutes" |
| Wrong word | "a comparison with another AMG-preconditioned CG" | "a comparison with the same AMG-preconditioned CG" |
| Plain word | "The classical sweep affords S_C" | "The classical sweep provides S_C" |
| Unclear pronoun | "the expected value of it is" | "the expected value of this setup cost is" |
| Grammar | "There is no gate runs ... in S or e." | "Gate runs ... are not included in S or e." |
| Punctuation rule | "A, B and C – all measured" | "A, B and C, all measured" |
| Semicolon list | "a; b; c" (only copy left) | "a, b, c" |
| Garbled clause tail | "...during training, confusions surfaced on such realizations~\cite{...}" | "...during training~\cite{...}" |

Don't add new facts, opinions or transitions. Don't make sentences more formal. Don't merge or split sentences unless the grammar forces it.

## 5. Structure and math restoration

Take these from the original verbatim, in place:

- sectioning commands with their `\label`s,
- environments (`figure`, `table`, `equation`, `align`, `itemize`, ...), `\caption{` and its closing `}` plus any `\label` after it,
- display math, inline math (`$...$`), `\cite` commands with exact keys and `~`, `\ref`, `\eqref`, `Eq.~(\ref{...})`,
- `\input`, `\include`, `\includegraphics`, comments, macros such as `\Nstar`,
- tables and code blocks (don't humanize table cells or code).

If the original itself has a gap (for example "its expected value is" followed by blank lines where an equation should be), keep the gap and tell the user. Don't invent the equation.

## 6. Edge cases

**Copies differ in length or order.** Align by meaning, not position. A copy that drops a paragraph still contributes elsewhere.

**Fewer copies than usual (2 to 4).** Same process. Expect more step 5 fixes and more "NOT HUMANIZED" comments. Tell the user that more copies would give a cleaner result.

**A section missing from every copy.** Keep the original text under the `% NOT HUMANIZED` comment, with its heading, and say so in "Things to check".

**Chunked input.** StealthWriter copies come per chunk. Align each chunk against its own part of the original (the `chunk_XX.txt` files and `manifest.json` from `prepare_chunks.py`), then join the fused chunks in order. A paragraph cut at a chunk border is joined back as one paragraph.

**Original has a dash or semicolon.** The no-dash and no-semicolon rules apply to prose you deliver, not to math, citations, code, URLs or number ranges inside references. If the original's prose uses one, the fused sentence shouldn't.

**Non-LaTeX input (Markdown, Word text, plain prose).** Same process. Restore Markdown headings, list markers, links, bold and italics from the original. Deliver in a block tagged with the right language (`markdown` or plain).

**Text with quotations.** A direct quotation must stay exactly as in the original. Never take a humanized quotation.

**Abstracts and word limits.** If the original has a word limit, count the fused version's words and report the count.

**Spelling variety.** Follow the original: British (centred, millimetres, optimised) or American. Don't mix.

**Bilingual or non-English text.** The same rules apply, but only fuse in the language the original is in. If a copy switched language, reject it.

**The user gives extra lines separately** ("these equations were missing from the original I pasted"). Insert them at the right place in the original before aligning, and never paraphrase them.

**The user asks for changes after delivery.** Edit the delivered version in place with the same small-fix rules. Don't refuse with "it would cause AI detection again". Explain the risk in one line and make the change.

**Input that isn't research prose** (emails, marketing text). The same method works, and the meaning checks are just lighter.

## 7. Final checklist

Before sending, check:

- [ ] every original sentence is covered once, in order, or marked NOT HUMANIZED,
- [ ] every heading, label, equation, citation and reference is the original's,
- [ ] numbers, units and symbols match the original,
- [ ] no spaced dash, en dash, em dash or semicolon in prose,
- [ ] no invented word, name or claim,
- [ ] LaTeX braces balance (`\caption{...}` closed),
- [ ] no red sentence kept where a faithful green or ALT one existed,
- [ ] every frozen research term in the original is in the fused text, spelled the same way,
- [ ] `fused.tex`, `detector.txt` and the round's entry in `log.md` are saved,
- [ ] the source map and "Things to check" are included, and the reply says what to send back.
