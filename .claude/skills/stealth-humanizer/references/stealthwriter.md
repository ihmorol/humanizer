# Getting and scoring copies with StealthWriter

Read this for the site's settings and limits, and for the optional automated path. In the usual workflow the user runs StealthWriter and the detector themselves (the manual path below). Drive the site yourself only when the user asks you to.

## What the site offers (checked December 2026)

The humanizer is at `https://stealthwriter.ai/dashboard/humanizer`.

- **Level** 1 to 10. 1 to 3 change little, 4 to 6 are balanced, 7 to 10 rewrite heavily. Keep whatever level the user already uses (8 so far), because the level changes both the human score and how far the meaning drifts.
- **Model**: Ghost 5.2 Mini on the free plan. Pro and Legacy need a paid plan.
- **Advanced Settings → Drafts** 1 to 5: how many alternative rewrites each output sentence offers. More drafts means more candidates for the fusion.
- **Freeze Keywords & Phrases**: words the humanizer must not change.
- **Free plan budget**: 10 Humanize per day, 10 "Check for AI" scans per day, 1,000 words per input. The counter resets at 6:00 AM local time.
- **Free actions** (per the site's FAQ): Rehumanize (a fresh copy from the same original), Humanize More and Re-humanize Output. So one chunk costs **one** Humanize, however many copies you take. The FAQ calls rescans free too, but in testing "Check for AI" hit "Daily limit reached" after only 4 checks on a day with about 18 copy scans, so assume copy scans count toward the 10 daily scans.
- **Sentence links**: click any output sentence and a picker shows its alternatives plus the **Original** sentence it was rewritten from. The helper records both, so the aligner knows exactly which original sentence each output sentence belongs to.
- **Detector**: V2 is the newer and more accurate one. After a scan, each output sentence is colored: green reads human, red reads AI. The whole copy gets a "% human" score.

## Manual path: the user runs StealthWriter (the usual one)

This is what the start pack from `start_segment.py` tells the user to do, per chunk:

1. Paste the chunk text into the humanizer. Choose the same level and model as in earlier rounds.
2. Open **Advanced Settings → Freeze Keywords & Phrases** and add the chunk's freeze words one at a time (the paste list in the start pack). If the site caps the number of frozen terms, enter them in the start pack's order, since the list is ranked.
3. Press **Humanize** once, then **Rehumanize** until there are 5 to 10 copies. Copy each one out before pressing Rehumanize again, because the output box shows only the latest copy.
4. Paste the copies into the chunk's `copies.txt` (or into the chat) with a `V1`, `V2`, ... line before each. A scanned copy's score goes on its V line (`V3 92%`).

After a fused version comes back, the user pastes `detector.txt` into the detector and reports the score and the flagged sentences. Scanning `detector.txt` rather than the LaTeX matters: commands such as `\cite{...}` and `\label{...}` change what the detector reads. Use the same detector every round, because V1, V2 and other detectors give different numbers for the same text.

What helps the user's budget: Rehumanize is free, so one chunk costs one daily Humanize whatever the number of copies. Scans are limited (10 a day on the free plan), so they are better spent on fused versions than on single copies.

## Automated path: the user's own Chrome (Claude in Chrome), only when asked

The user is already logged in to StealthWriter in their own Chrome, so use the Claude in Chrome extension tools. Two small files do the work:

- `scripts/sw_receiver.py`: a local server on `127.0.0.1:8765`. It serves the helper and the chunks to the page and saves every result the page sends back. Nothing leaves the computer.
- `scripts/sw_helper.js`: runs inside the StealthWriter tab. It pastes a chunk, clicks Humanize and then Rehumanize, scans each copy with V2, opens every sentence's picker, and posts the copy to the receiver as `vNN.txt` and `vNN.json`.

The browser tool cuts long results short, so the text travels through the receiver, never through the tool's return value.

Steps:

1. **Work folder.** Write the original to a work folder outside any shared repo, for example `work/sec3/original.tex`. The user's text is private: never commit it to this skill's repo.
2. **Chunks.**
   ```bash
   python scripts/prepare_chunks.py work/sec3/original.tex --out work/sec3/chunks
   ```
   Chunks are about 900 to 1,000 words of prose. Display equations, headings, labels and figure commands are left out, because the humanizer only damages them and the fusion takes them from the original.
3. **Receiver** (run it in the background):
   ```bash
   python scripts/sw_receiver.py --out work/sec3
   ```
4. **Open the humanizer** in a Claude in Chrome tab: `https://stealthwriter.ai/dashboard/humanizer`. If it shows a login page, ask the user to log in there. Never type their password.
5. **Load the helper** with the javascript tool:
   ```js
   eval(await (await fetch('http://127.0.0.1:8765/helper.js')).text())
   ```
   Load it again after any page reload.
6. **Run a chunk** (it returns at once and keeps running in the page):
   ```js
   sw.runChunk('chunk_01', {copies: 10}); 'started'
   ```
   Then read `sw.status` every 30 seconds or so, using browser waits between checks. One copy of a 500-word chunk takes about a minute: Rehumanize about 15 s, the V2 scan about 5 s, and about 1.5 s per sentence to read its picker. When the status says `done`, start the next chunk. Copies land in `work/sec3/chunk_01/`.
7. **Continue an interrupted run** from the copy shown on screen: `sw.runChunk('chunk_01', {copies: 10, startCopy: 6, useCurrent: true})`, or with a fresh Rehumanize: `{copies: 10, startCopy: 6}`. If the output was cleared, the helper pastes the chunk and presses Humanize again, which uses one more daily Humanize.
8. **Plan the scans.** Each copy scan gives sentence colors, which drive the base-copy choice, but seems to use a daily scan. A good split for one chunk: scan 4 or 5 copies (`{copies: 5}`), take the rest unscanned (`sw.runChunk('chunk_01', {copies: 10, startCopy: 6, scan: false})`), and keep 2 or 3 scans for checking the fused text.

What a `vNN.json` holds:

```json
{"chunk": "chunk_01", "copy": 3, "score": {"pct": 100, "by": "Scanned with V2"},
 "text": "...the whole copy...",
 "sentences": [{"shown": "...", "color": "emerald", "original": "...source sentence...",
                "alternatives": ["...", "...", "..."]}]}
```

`color` is `emerald` for green (human) and `red` for AI. Alternatives were never scored on their own.

## Scoring the fused text

Save the fused prose for a chunk in the same plain form as the chunk (no headings or display equations), for example `work/sec3/fused/chunk_01.txt`, then:

```js
await sw.checkFile('fused/chunk_01.txt')
```

This pastes the text into the input box, runs "Check for AI" with V2, waits until the score stops moving, and saves `fused/chunk_01.score.json`. Each call uses one of the 10 daily scans, so plan them: one for the first fused version, and a few for repairs. Score only after all copies of that chunk are saved, because it replaces the input box. The verdict and the score apply to the whole text. The input box shows no sentence colors.

## Backup path: Playwright script

If the Chrome extension is not available, `scripts/stealthwriter_run.py` drives a separate Chrome profile with Playwright. It saves plain `vNN.txt` copies only, with no sentence links, colors or alternatives, so the aligner falls back to text matching.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install playwright      # Windows (.venv/bin/python elsewhere)
.venv/Scripts/python scripts/stealthwriter_run.py work/sec3/chunks/chunk_*.txt --copies 10 --out work/sec3
```

A Chrome window opens with its own profile in `.browser-profile/`, so the user logs in there once. That folder holds login cookies: it is git-ignored and must never be committed or shared. Google sign-in is refused in a browser a script controls, so log in with email and password. The selectors are in `scripts/stealthwriter.json`.

## Things that go wrong

| Problem | What you see | What to do |
|---|---|---|
| Site timeout | `Humanize attempt 1 failed (site says: Humanizer timed out. Please try again)` | The helper waits 20 s and retries twice. If it still stops, run the chunk again with `startCopy` set to the copy it stopped at. |
| Daily limit | `stopped ... site says: ...limit...` | Tell the user how many copies and scans are left. Copies already saved stay usable. Wait for the 6:00 AM reset or fuse with fewer copies. |
| Not logged in | Login page instead of the humanizer | Ask the user to log in. Don't enter credentials. |
| Verification or CAPTCHA | A check appears | Ask the user to complete it. Never solve or bypass it. |
| Receiver not running | `Failed to fetch` | Start `sw_receiver.py` and load the helper again. |
| Score reads 0 or a low number for a good copy | The score ring counts up from 0 | Fixed in the helper: it waits until the number holds for 2.5 s. If you read the page by hand, wait too. |
| Page layout changed | `no Humanize button`, empty `sentences` | Check the selectors at the top of `sw_helper.js`: output `main div.whitespace-pre-wrap.leading-relaxed`, sentences `span[role]`, buttons by their visible text. |
| Citations damaged | `\cite` became `\citep`, a key is misspelled | Expected. The fusion restores every command and key from the original. |
| Chunk over the word limit | Humanize stays disabled | Lower `--max` in `prepare_chunks.py`. |
| Markdown warning | The site offers "Remove Markdown" | Send plain prose. LaTeX commands don't trigger it. |

Keep the pace polite: one chunk at a time, one tab, one account. The helper waits a few seconds between copies.
