# Worker Pipeline (Plan 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One command turns a customer's DOCX, PDF or text file into a humanized DOCX with the same headings, tables and styles, using 5 StealthWriter copies per chunk, Claude Code fusion, and up to 3 scored rounds.

**Architecture:** A deterministic Python pipeline works one order folder (`jobs/<id>/`) step by step and skips any step whose output is already on disk, so it resumes after a stop. Judgment (fusion, revision) runs in Claude Code headless with the vendored `stealth-humanizer` skill. StealthWriter runs in a real Chrome window through Playwright, reusing the skill's `sw_helper.js` and `sw_receiver.py`.

**Tech Stack:** Python 3.13, python-docx 1.2, pypdf 6, Playwright (installed Google Chrome), pytest, Claude Code CLI (`claude -p`).

## Global Constraints

- Spec: `docs/SPEC.md`. Product is for business professionals only: no student, assignment or Turnitin features or copy.
- Branch: `feat/worker-docx-pipeline` (global naming rule: `<type>/<kebab-description>`, max 60 chars).
- Chunks: close at 900 words, never over 1,000; a tail under 150 words merges back only when the merged chunk stays at most 1,000.
- Quality loop: 5 copies per chunk, stop at ≥ 90% human (StealthWriter V2 "Check for AI"), at most 3 rounds, keep the best round.
- Humanize only DOCX body paragraphs with ≥ 8 words, no Heading/Title/Subtitle/Caption/TOC style, no hyperlinks. Never touch tables.
- StealthWriter: one account, its daily limits, the helper's pauses. On login page, CAPTCHA or limit: stop with `SWStop`. Never solve a CAPTCHA, never type a password.
- `STEALTH_PLAIN=1` for the worker and for Claude: `$` is money, not LaTeX math.
- No machine paths in code; they live in `worker/config.toml` (git-ignored).
- Customer text never goes in git (`jobs/` is ignored).
- Tests: pytest with `tmp_path` and plain fake classes. No mocking libraries.
- Every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## File Structure

| File | Responsibility |
|---|---|
| `.claude/skills/stealth-humanizer/scripts/textparts.py` (modify) | `plain()` switch: no math or brace handling in plain mode |
| `.claude/skills/stealth-humanizer/scripts/align_versions.py` (modify) | `strip_math` / `maths` respect `plain()` |
| `.claude/skills/stealth-humanizer/tests/test_plain_mode.py` | Plain-mode tests (unittest, like the skill's other tests) |
| `worker/__init__.py` | Skill path, `STEALTH_PLAIN`, `load_config` |
| `worker/requirements.txt` | Worker dependencies |
| `worker/config.example.toml` | Settings template, copied to `worker/config.toml` |
| `worker/docio.py` | Any file → DOCX; DOCX → blocks; blocks → rebuilt DOCX |
| `worker/chunker.py` | Blocks → chunks of (block index, text); fused paragraphs → block replacements |
| `worker/fuse.py` + `worker/prompts/fuse.md`, `revise.md` | Run Claude Code headless and enforce the output contract |
| `worker/pipeline.py` | One order folder start to finish, resumable |
| `worker/sw_driver.py` | Playwright StealthWriter driver and `--login` |
| `worker/run_local.py` | CLI: one file end to end |
| `worker/tests/` | `sample.py` (test DOCX builder), one test file per module |

---

### Task 1: Plain-text mode in the skill

**Files:**
- Modify: `.claude/skills/stealth-humanizer/scripts/textparts.py`
- Modify: `.claude/skills/stealth-humanizer/scripts/align_versions.py`
- Test: `.claude/skills/stealth-humanizer/tests/test_plain_mode.py`

**Interfaces:**
- Produces: `textparts.plain() -> bool` (True when env `STEALTH_PLAIN == "1"`, read on every call). `sentences()` and `prose_paragraphs()` skip math and brace handling when `plain()`. `align_versions.strip_math(s)` returns `s` unchanged and `maths(s)` returns `[]` when `plain()`.

- [ ] **Step 1: Commit the setup on `main` (skip if `git log` already shows it), then branch**

```bash
git add .gitignore CLAUDE.md docs .claude/skills/stealth-humanizer
git commit -m "chore: project setup, spec, plan, vendored stealth-humanizer skill

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git switch -c feat/worker-docx-pipeline
```

- [ ] **Step 2: Write the failing test**

Create `.claude/skills/stealth-humanizer/tests/test_plain_mode.py`:

```python
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from align_versions import flags  # noqa: E402
from textparts import sentences  # noqa: E402

TEXT = "Revenue was $5M in 2025. Costs rose to $2M. Margins held."


class PlainMode(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get("STEALTH_PLAIN")
        os.environ["STEALTH_PLAIN"] = "1"

    def tearDown(self):
        if self.old is None:
            os.environ.pop("STEALTH_PLAIN", None)
        else:
            os.environ["STEALTH_PLAIN"] = self.old

    def test_dollar_amounts_do_not_hide_sentence_ends(self):
        self.assertEqual([s for s, _ in sentences(TEXT)],
                         ["Revenue was $5M in 2025.", "Costs rose to $2M.", "Margins held."])

    def test_latex_mode_still_treats_dollars_as_math(self):
        os.environ.pop("STEALTH_PLAIN")
        self.assertEqual(len(sentences(TEXT)), 2)

    def test_semicolon_between_amounts_is_flagged(self):
        f = flags("Revenue was $5M and costs were $2M.", "Revenue was $5M; costs were $2M.",
                  False, set(), set())
        self.assertIn("SEMI", f)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: Run it to see it fail**

Run: `python -m unittest discover -s .claude/skills/stealth-humanizer/tests -p test_plain_mode.py -v`
Expected: FAIL on `test_dollar_amounts_do_not_hide_sentence_ends` (2 sentences instead of 3) and `test_semicolon_between_amounts_is_flagged` (no SEMI). `test_latex_mode_still_treats_dollars_as_math` passes.

- [ ] **Step 4: Implement plain mode in `textparts.py`**

At the top, after `import re`, add:

```python
import os
```

After `CAPTION_START = ...`, add:

```python
def plain():
    """True when STEALTH_PLAIN=1: plain prose, where $ is money, not LaTeX math."""
    return os.environ.get("STEALTH_PLAIN") == "1"
```

In `prose_paragraphs`, replace the first line of the body

```python
    text = MATH_BLOCK.sub("\n\n", text)
```

with

```python
    if not plain():
        text = MATH_BLOCK.sub("\n\n", text)
```

In `sentences`, replace

```python
        if _in_math(paragraph, m.start()) or _brace_depth(paragraph, m.start()) > 0:
            continue
```

with

```python
        if not plain() and (_in_math(paragraph, m.start()) or _brace_depth(paragraph, m.start()) > 0):
            continue
```

- [ ] **Step 5: Implement plain mode in `align_versions.py`**

Replace the import line `from textparts import prose_paragraphs, sentences` with

```python
from textparts import plain, prose_paragraphs, sentences
```

Replace `strip_math` and `maths` with

```python
def strip_math(s):
    return s if plain() else INLINE_MATH.sub(" ", s)
```

```python
def maths(s):
    return [] if plain() else sorted(re.sub(r"\s+", "", m) for m in INLINE_MATH.findall(s))
```

- [ ] **Step 6: Run all skill tests**

Run: `python -m unittest discover -s .claude/skills/stealth-humanizer/tests -v`
Expected: 19 tests, all OK (16 existing + 3 new).

- [ ] **Step 7: Commit**

```bash
git add .claude/skills/stealth-humanizer
git commit -m "feat: plain-text mode for the stealth-humanizer scripts

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Worker package, config, and DOCX extraction

**Files:**
- Create: `worker/__init__.py`, `worker/requirements.txt`, `worker/config.example.toml`, `worker/docio.py`
- Create: `worker/tests/__init__.py` (empty), `worker/tests/sample.py`
- Test: `worker/tests/test_docio.py`, `worker/tests/test_config.py`

**Interfaces:**
- Produces: `worker.ROOT: Path`, `worker.SKILL_DIR: Path`, `worker.load_config(path=ROOT/"worker"/"config.toml") -> dict` with keys `copies, target_human, max_rounds, chunk_target, chunk_max, browser_profile, headless, claude_cmd, claude_timeout_s`.
- Produces: `docio.extract(path) -> list[dict]`, each `{"i": int, "kind": "para" | "keep", "text": str}`, one per `Document.paragraphs` entry, in order.
- Produces: `worker.tests.sample.make_docx(path)` and `sample.LONG` for later tests.

- [ ] **Step 1: Write the package init and requirements**

`worker/__init__.py`:

```python
"""Humanizer worker.

Importing this package puts the stealth-humanizer scripts on sys.path and
switches them to plain-text mode (business prose, where $ is money). Child
processes, including Claude Code, inherit the switch.
"""
import os
import shutil
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / ".claude" / "skills" / "stealth-humanizer"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
os.environ.setdefault("STEALTH_PLAIN", "1")

DEFAULTS = {
    "copies": 5,
    "target_human": 90,
    "max_rounds": 3,
    "chunk_target": 900,
    "chunk_max": 1000,
    "browser_profile": str(Path.home() / ".humanizer" / "sw-profile"),
    "headless": False,
    "claude_cmd": [shutil.which("claude") or "claude"],
    "claude_timeout_s": 1800,
}


def load_config(path=ROOT / "worker" / "config.toml"):
    cfg = dict(DEFAULTS)
    path = Path(path)
    if path.exists():
        cfg.update(tomllib.loads(path.read_text(encoding="utf-8")))
    return cfg
```

`worker/requirements.txt`:

```text
python-docx>=1.2
pypdf>=6
playwright>=1.45
pytest>=8
```

`worker/config.example.toml`:

```toml
# Copy to worker/config.toml (git-ignored) on each worker PC and edit.
copies = 5            # StealthWriter copies per chunk
target_human = 90     # stop revising at this V2 % human
max_rounds = 3
chunk_target = 900    # close a chunk at this many words
chunk_max = 1000      # never more than this per chunk
browser_profile = "C:/Users/YOU/.humanizer/sw-profile"   # StealthWriter login cookies: never share or commit
headless = false      # StealthWriter may refuse headless Chrome
claude_cmd = ["C:/Users/YOU/bin/claude.cmd"]              # output of: python -c "import shutil; print(shutil.which('claude'))"
claude_timeout_s = 1800
```

`worker/tests/__init__.py`: empty file.

- [ ] **Step 2: Write the test DOCX builder**

`worker/tests/sample.py`:

```python
"""A small business DOCX for tests: heading, two long paragraphs, a short line, a table."""
import docx

LONG = "The quarterly report shows that revenue grew by twelve percent while costs stayed flat."
LONG2 = "Our main client renewed the contract for two years and asked for weekly progress calls."


def make_docx(path):
    d = docx.Document()
    d.add_heading("Quarterly Review", level=1)
    d.add_paragraph(LONG)
    d.add_paragraph("Prepared by Ana")
    table = d.add_table(rows=1, cols=1)
    table.cell(0, 0).text = LONG
    p = d.add_paragraph()
    p.add_run("Our main client ").bold = True
    p.add_run(LONG2[len("Our main client "):])
    d.save(str(path))
    return path
```

- [ ] **Step 3: Write the failing tests**

`worker/tests/test_config.py`:

```python
from worker import load_config


def test_config_file_overrides_defaults(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text("copies = 7\n", encoding="utf-8")
    cfg = load_config(f)
    assert cfg["copies"] == 7
    assert cfg["max_rounds"] == 3


def test_missing_config_uses_defaults(tmp_path):
    assert load_config(tmp_path / "none.toml")["copies"] == 5
```

`worker/tests/test_docio.py`:

```python
from worker import docio
from worker.tests.sample import LONG, LONG2, make_docx


def test_extract_marks_only_long_body_paragraphs(tmp_path):
    blocks = docio.extract(make_docx(tmp_path / "in.docx"))
    assert [(b["i"], b["kind"], b["text"]) for b in blocks] == [
        (0, "keep", "Quarterly Review"),
        (1, "para", LONG),
        (2, "keep", "Prepared by Ana"),
        (3, "para", LONG2),
    ]
```

- [ ] **Step 4: Run them to see them fail**

Run: `python -m pytest worker/tests -q`
Expected: `test_config.py` passes (init exists); `test_docio.py` FAILS with `ImportError: cannot import name 'docio'`.

- [ ] **Step 5: Implement `worker/docio.py` (extract only)**

```python
"""Customer files in and out.

A block is {"i": paragraph index in the DOCX, "kind": "para" | "keep", "text": str}.
Only "para" blocks are humanized. Headings, titles, captions, short lines,
paragraphs with links, and everything inside tables stay exactly as they are.
"""
import docx

MIN_WORDS = 8
KEEP_STYLES = ("Heading", "Title", "Subtitle", "Caption", "TOC")


def _kind(p):
    style = p.style.name if p.style is not None else ""
    if style.startswith(KEEP_STYLES) or p._p.xpath("./w:hyperlink"):
        return "keep"
    return "para" if len(p.text.split()) >= MIN_WORDS else "keep"


def extract(path):
    doc = docx.Document(str(path))
    return [{"i": i, "kind": _kind(p), "text": p.text} for i, p in enumerate(doc.paragraphs)]
```

- [ ] **Step 6: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: 3 passed.

- [ ] **Step 7: Commit**

```bash
git add worker
git commit -m "feat: worker config and DOCX paragraph extraction

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: PDF and text input, DOCX rebuild

**Files:**
- Modify: `worker/docio.py`
- Test: `worker/tests/test_docio.py`

**Interfaces:**
- Consumes: `docio.extract`, `sample.make_docx`.
- Produces: `docio.paragraphs_from_text(text) -> list[str]`, `docio.to_docx(src, out) -> Path` (`.docx` copied, `.pdf`/`.txt`/`.md` converted, anything else `ValueError`), `docio.rebuild(src, replacements: dict[int, str], out) -> None`.

- [ ] **Step 1: Write the failing tests** (append to `worker/tests/test_docio.py`)

```python
import docx
import pytest


def test_text_paragraphs_join_wrapped_lines():
    assert docio.paragraphs_from_text("First line one\nline two.\n\n\nSecond para.\r\n") == [
        "First line one line two.", "Second para."]


def test_txt_becomes_editable_docx(tmp_path):
    src = tmp_path / "in.txt"
    src.write_text("Alpha para.\n\nBeta para.", encoding="utf-8")
    out = docio.to_docx(src, tmp_path / "out.docx")
    assert [p.text for p in docx.Document(str(out)).paragraphs] == ["Alpha para.", "Beta para."]


def test_unsupported_type_is_refused(tmp_path):
    src = tmp_path / "in.odt"
    src.write_bytes(b"x")
    with pytest.raises(ValueError):
        docio.to_docx(src, tmp_path / "out.docx")


def test_rebuild_replaces_only_given_paragraphs(tmp_path):
    src = make_docx(tmp_path / "in.docx")
    out = tmp_path / "out.docx"
    docio.rebuild(src, {1: "New first text.", 3: "New second text."}, out)
    doc = docx.Document(str(out))
    assert [p.text for p in doc.paragraphs] == [
        "Quarterly Review", "New first text.", "Prepared by Ana", "New second text."]
    assert doc.paragraphs[0].style.name == "Heading 1"
    assert doc.tables[0].cell(0, 0).text == LONG
    runs = doc.paragraphs[3].runs
    assert len(runs) == 1 and runs[0].bold is True
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_docio.py -q`
Expected: 4 FAIL with `AttributeError: module 'worker.docio' has no attribute ...`.

- [ ] **Step 3: Implement** (add to `worker/docio.py`; add `import re`, `from pathlib import Path`, `from pypdf import PdfReader` to the imports)

```python
def paragraphs_from_text(text):
    """Blank-line separated paragraphs; line breaks inside one become spaces."""
    parts = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [re.sub(r"\s+", " ", p).strip() for p in parts if p.strip()]


def to_docx(src, out):
    """Turn a .docx (copied), .pdf, .txt or .md file into a DOCX the pipeline edits in place."""
    src, out = Path(src), Path(out)
    suffix = src.suffix.lower()
    if suffix == ".docx":
        out.write_bytes(src.read_bytes())
        return out
    if suffix == ".pdf":
        # ponytail: pypdf seldom emits blank lines, so a PDF page may become one
        # paragraph (the chunker still splits it at sentences). Use a layout-aware
        # extractor (pdfplumber) if customers need PDF paragraphs kept.
        text = "\n\n".join(page.extract_text() or "" for page in PdfReader(str(src)).pages)
    elif suffix in (".txt", ".md"):
        text = src.read_text(encoding="utf-8")
    else:
        raise ValueError(f"unsupported file type: {suffix}")
    doc = docx.Document()
    for para in paragraphs_from_text(text):
        doc.add_paragraph(para)
    doc.save(str(out))
    return out


def _set_text(p, text):
    # ponytail: the paragraph takes its first run's formatting; inline bold or
    # italics later in a rewritten paragraph are lost. Map runs by sentence if needed.
    runs = p.runs
    if not runs:
        p.add_run(text)
        return
    runs[0].text = text
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


def rebuild(src, replacements, out):
    """Save `src` as `out` with paragraph i's text replaced by replacements[i]."""
    doc = docx.Document(str(src))
    paras = doc.paragraphs
    for i, text in replacements.items():
        _set_text(paras[i], text)
    doc.save(str(out))
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: 7 passed.

- [ ] **Step 5: Commit**

```bash
git add worker
git commit -m "feat: PDF and text input, in-place DOCX rebuild

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Chunker with paragraph mapping

**Files:**
- Create: `worker/chunker.py`
- Test: `worker/tests/test_chunker.py`

**Interfaces:**
- Consumes: blocks from `docio.extract`; `textparts.sentences`, `textparts.word_count` (via the skill path set by `worker/__init__.py`).
- Produces: `chunker.make_chunks(blocks, target=900, limit=1000) -> list[list[tuple[int, str]]]` (pieces of a split paragraph share its index, in order); `chunker.chunk_text(chunk) -> str` (pieces joined by a blank line); `chunker.assemble(chunks, fused: list[list[str]]) -> dict[int, str]` (`ValueError` when a chunk's paragraph count differs). Chunks may come back from JSON as lists instead of tuples; all functions accept both.

- [ ] **Step 1: Write the failing tests**

`worker/tests/test_chunker.py`:

```python
import pytest

from worker import chunker


def para(i, words):
    return {"i": i, "kind": "para", "text": " ".join(["word"] * (words - 1) + ["end."])}


def indices(chunks):
    return [[i for i, _ in c] for c in chunks]


def test_groups_paragraphs_up_to_target():
    assert indices(chunker.make_chunks([para(0, 400), para(1, 400), para(2, 400)])) == [[0, 1], [2]]


def test_keep_blocks_are_left_out():
    blocks = [para(0, 50), {"i": 1, "kind": "keep", "text": "Heading"}, para(2, 50)]
    assert indices(chunker.make_chunks(blocks)) == [[0, 2]]


def test_long_paragraph_splits_at_sentences_and_rejoins():
    text = " ".join(f"This is sentence number {k} of many." for k in range(300))  # 2,100 words
    chunks = chunker.make_chunks([{"i": 5, "kind": "para", "text": text}])
    assert len(chunks) == 2
    assert all(i == 5 for c in chunks for i, _ in c)
    assert all(len(chunker.chunk_text(c).split()) <= 1150 for c in chunks)
    fused = [[t for _, t in c] for c in chunks]
    assert chunker.assemble(chunks, fused) == {5: text}


def test_assemble_rejects_wrong_paragraph_count():
    chunks = [[(0, "a"), (1, "b")]]
    with pytest.raises(ValueError):
        chunker.assemble(chunks, [["only one"]])
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_chunker.py -q`
Expected: FAIL with `ImportError: cannot import name 'chunker'`.

- [ ] **Step 3: Implement `worker/chunker.py`**

```python
"""Group humanizable paragraphs into StealthWriter-sized chunks.

A chunk is a list of pieces (block index, text). A paragraph longer than the
limit is split at sentence ends into pieces that share its index, so assemble()
can join them again after fusion.
"""
from textparts import sentences, word_count


def _pieces(block, limit):
    if word_count(block["text"]) <= limit:
        return [(block["i"], block["text"])]
    out, cur = [], []
    for sent, _ in sentences(block["text"]):
        if cur and word_count(" ".join(cur + [sent])) > limit:
            out.append((block["i"], " ".join(cur)))
            cur = []
        cur.append(sent)
    if cur:
        out.append((block["i"], " ".join(cur)))
    return out


def _words(chunk):
    return sum(word_count(t) for _, t in chunk)


def make_chunks(blocks, target=900, limit=1000):
    chunks, cur = [], []
    for block in blocks:
        if block["kind"] != "para":
            continue
        for piece in _pieces(block, limit):
            size = _words(cur)
            if cur and (size >= target or size + word_count(piece[1]) > limit):
                chunks.append(cur)
                cur = []
            cur.append(piece)
    if cur:
        # A tiny last chunk humanizes badly: merge it back when it fits.
        if chunks and _words(cur) < 150 and _words(chunks[-1] + cur) <= limit + 150:
            chunks[-1].extend(cur)
        else:
            chunks.append(cur)
    return chunks


def chunk_text(chunk):
    return "\n\n".join(t for _, t in chunk)


def assemble(chunks, fused):
    """Block index -> new text. fused[k] holds one paragraph per piece of chunks[k]."""
    out = {}
    for chunk, paras in zip(chunks, fused, strict=True):
        if len(paras) != len(chunk):
            raise ValueError(f"expected {len(chunk)} paragraphs, got {len(paras)}")
        for (i, _), text in zip(chunk, paras):
            out[i] = f"{out[i]} {text}" if i in out else text
    return out
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: 11 passed.

- [ ] **Step 5: Commit**

```bash
git add worker
git commit -m "feat: chunker that keeps paragraph indices for rebuild

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Headless Claude fusion with an output contract

**Files:**
- Create: `worker/fuse.py`, `worker/prompts/fuse.md`, `worker/prompts/revise.md`
- Test: `worker/tests/test_fuse.py`

**Interfaces:**
- Consumes: `worker.ROOT`.
- Produces: `fuse.FuseError(RuntimeError)`; `fuse.render(name, **values) -> str`; `fuse.read_fused(path, expected: int) -> list[str]`; `fuse.run_claude(prompt, cmd: list[str], timeout: int) -> str` (prompt goes on stdin, runs in `ROOT` so the project skill loads); `fuse.fuse(job, chunk, n_paras, round_no, scores: dict[int, float], cmd, timeout) -> list[str]` (writes `job/chunk/round-N.txt`).

- [ ] **Step 1: Write the prompts**

`worker/prompts/fuse.md`:

```markdown
Unattended run for the humanizer worker. There is no user: never ask questions, never open a browser, never run StealthWriter.

Use the stealth-humanizer skill, Round 1 (fuse), on one chunk of plain business prose (not LaTeX). STEALTH_PLAIN=1 is already set, so the scripts treat $ as money.

- Original chunk: {original} ({n_paras} paragraphs, separated by blank lines)
- StealthWriter copies with V2 sentence colors and links: {copies}/v*.json
- Scripts: .claude/skills/stealth-humanizer/scripts/

Do this:
1. python .claude/skills/stealth-humanizer/scripts/freeze_terms.py {original} --out {copies}/freeze.md --save-project {copies}/terms.txt
2. python .claude/skills/stealth-humanizer/scripts/align_versions.py {original} {copies}/v*.json --terms {copies}/terms.txt --out {copies}/align.md
3. Fuse by the skill's rules: start from the base copy, copy sentences exactly, replace only sentences that fail the meaning checks, keep every number, name and term, no spaced dashes, no semicolons, fixes of 2 or 3 words only.
4. If no copy has a faithful version of a paragraph, keep the original paragraph and say so in the log.

Output file: {out}
Write only the fused text there: exactly {n_paras} paragraphs, in the original order, separated by one blank line. No headings, notes or code fences.

Write the round log to {log}: the base copy, the source of every sentence, every edit, and a "Things to check" list for the operator.
```

`worker/prompts/revise.md`:

```markdown
Unattended run for the humanizer worker. There is no user: never ask questions, never open a browser, never run StealthWriter.

Use the stealth-humanizer skill, Round {round} (revise), on one chunk of plain business prose. STEALTH_PLAIN=1 is set.

- Original chunk: {original} ({n_paras} paragraphs)
- Copies: {copies}/v*.json, alignment: {copies}/align.md, log so far: {log}
- Round {prev} ({copies}/round-{prev}.txt) scored {prev_score}% human on StealthWriter V2 "Check for AI". Only the percentage is available, no flagged sentences.
- Best so far: round {best} at {best_score}% ({copies}/round-{best}.txt).

Follow the skill's references/feedback-loop.md for a score with no flagged sentences. Start from round {best}'s text. Change only sentences the copies' V2 colors marked red or that you edited yourself, using faithful candidates the log shows you have not tried. Keep the meaning exact.

Output file: {out}
Write only the text there: exactly {n_paras} paragraphs, same order, one blank line between them. No headings, notes or code fences.

Append this round to {log}: each change (S number, old source -> new source, why) and an updated "Things to check" list.
```

- [ ] **Step 2: Write the failing tests**

`worker/tests/test_fuse.py`:

```python
import sys

import pytest

from worker import fuse

FAKE_CLAUDE = r'''
import re, sys
prompt = sys.stdin.read()
out = re.search(r"Output file: (.+)", prompt).group(1).strip()
open(out, "w", encoding="utf-8").write("One.\n\nTwo.\n")
'''


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_read_fused_accepts_the_right_shape(tmp_path):
    assert fuse.read_fused(write(tmp_path / "r.txt", "A.\n\nB.\n"), 2) == ["A.", "B."]


@pytest.mark.parametrize("text", ["A.\n\nB.\n\nC.", "```\nA.\n\nB.\n```"])
def test_read_fused_rejects_a_broken_contract(tmp_path, text):
    with pytest.raises(fuse.FuseError):
        fuse.read_fused(write(tmp_path / "r.txt", text), 2)


def test_read_fused_rejects_a_missing_file(tmp_path):
    with pytest.raises(fuse.FuseError):
        fuse.read_fused(tmp_path / "missing.txt", 2)


def test_fuse_runs_claude_and_returns_paragraphs(tmp_path):
    (tmp_path / "chunk_01").mkdir()
    paras = fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", FAKE_CLAUDE], timeout=60)
    assert paras == ["One.", "Two."]
    assert (tmp_path / "chunk_01" / "round-1.txt").exists()


def test_claude_failure_raises(tmp_path):
    with pytest.raises(fuse.FuseError, match="exited 3"):
        fuse.run_claude("hi", [sys.executable, "-c", "import sys; sys.exit(3)"], 60)


def test_revise_prompt_carries_the_scores(tmp_path):
    text = fuse.render("revise", original="o", n_paras=2, copies="c", log="l", out="x",
                       round=3, prev=2, prev_score=80, best=1, best_score=85)
    assert "Round 2 (c/round-2.txt) scored 80% human" in text
    assert "round 1 at 85%" in text
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m pytest worker/tests/test_fuse.py -q`
Expected: FAIL with `ImportError: cannot import name 'fuse'`.

- [ ] **Step 4: Implement `worker/fuse.py`**

```python
"""Run the stealth-humanizer fusion through Claude Code, headless, and check its output."""
import re
import subprocess
from pathlib import Path

from worker import ROOT

PROMPTS = Path(__file__).resolve().parent / "prompts"
ALLOWED = ["Read", "Write", "Edit", "Glob", "Grep", "Bash(python:*)"]


class FuseError(RuntimeError):
    pass


def render(name, **values):
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8").format(**values)


def read_fused(path, expected):
    """The fused paragraphs, or FuseError when Claude broke the output contract."""
    path = Path(path)
    if not path.exists():
        raise FuseError(f"{path.name} was not written")
    text = path.read_text(encoding="utf-8").strip()
    if text.startswith("```"):
        raise FuseError(f"{path.name} holds a code fence, not plain paragraphs")
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paras) != expected:
        raise FuseError(f"{path.name} has {len(paras)} paragraphs, expected {expected}")
    return paras


def run_claude(prompt, cmd, timeout):
    """Claude Code headless in the project folder, so the project skill loads.
    The prompt goes on stdin: a .cmd launcher on Windows mangles long arguments."""
    done = subprocess.run(
        [*cmd, "-p", "--permission-mode", "acceptEdits", "--allowedTools", *ALLOWED],
        input=prompt, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if done.returncode != 0:
        raise FuseError(f"claude exited {done.returncode}: {done.stderr.strip()[-500:]}")
    return done.stdout


def fuse(job, chunk, n_paras, round_no, scores, cmd, timeout):
    """Write round `round_no` of a chunk and return its paragraphs. scores: {round: % human}."""
    job = Path(job)
    folder = job / chunk
    out = folder / f"round-{round_no}.txt"
    values = dict(original=job / "chunks" / f"{chunk}.txt", n_paras=n_paras, copies=folder,
                  log=folder / "log.md", out=out)
    if round_no == 1:
        prompt = render("fuse", **values)
    else:
        best = max(scores, key=lambda r: (scores[r], -r))
        prompt = render("revise", **values, round=round_no, prev=round_no - 1,
                        prev_score=scores[round_no - 1], best=best, best_score=scores[best])
    run_claude(prompt, cmd, timeout)
    return read_fused(out, n_paras)
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: 18 passed.

- [ ] **Step 6: Commit**

```bash
git add worker
git commit -m "feat: headless Claude fusion with paragraph contract

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Resumable pipeline

**Files:**
- Create: `worker/pipeline.py`
- Test: `worker/tests/test_pipeline.py`

**Interfaces:**
- Consumes: `docio.to_docx/extract/rebuild`, `chunker.make_chunks/chunk_text/assemble`, `fuse.read_fused`, `textparts.word_count`.
- Produces: `pipeline.process(job, src, sw, fuse, cfg) -> dict`. `sw` needs `.copies(chunk: str, n: int)` (writes `job/chunk/vNN.json`) and `.check(name: str) -> float | None` (name relative to `job`). `fuse(job, chunk, n_paras, round_no, scores)` writes `job/chunk/round-N.txt`. Report: `{"words": int, "score": float, "chunks": [{"chunk", "words", "best_round", "score", "below_target"}]}`, also saved as `job/report.json`; result saved as `job/result.docx`.

- [ ] **Step 1: Write the failing tests**

`worker/tests/test_pipeline.py`:

```python
import docx
import pytest

from worker import pipeline
from worker.tests.sample import LONG, LONG2, make_docx

CFG = dict(copies=5, target_human=90, max_rounds=3, chunk_target=900, chunk_max=1000)


class FakeSW:
    def __init__(self, job, scores):
        self.job, self.scores, self.calls = job, list(scores), []

    def copies(self, chunk, n):
        self.calls.append(("copies", chunk, n))
        for v in range(1, n + 1):
            (self.job / chunk / f"v{v:02d}.json").write_text("{}", encoding="utf-8")

    def check(self, name):
        self.calls.append(("check", name))
        return self.scores.pop(0)


class NoCalls:
    def copies(self, *a):
        raise AssertionError("copies called again")

    def check(self, *a):
        raise AssertionError("check called again")


def fake_fuse(job, chunk, n_paras, round_no, scores):
    original = (job / "chunks" / f"{chunk}.txt").read_text(encoding="utf-8").strip().split("\n\n")
    text = "\n\n".join(p.replace("revenue", f"income r{round_no}") for p in original)
    (job / chunk / f"round-{round_no}.txt").write_text(text, encoding="utf-8")


def no_fuse(*a):
    raise AssertionError("fuse called again")


def test_docx_in_humanized_docx_out(tmp_path):
    job = tmp_path / "job"
    sw = FakeSW(job, [80, 92])
    report = pipeline.process(job, make_docx(tmp_path / "in.docx"), sw, fake_fuse, CFG)
    doc = docx.Document(str(job / "result.docx"))
    assert [p.text for p in doc.paragraphs] == [
        "Quarterly Review", LONG.replace("revenue", "income r2"), "Prepared by Ana", LONG2]
    assert doc.tables[0].cell(0, 0).text == LONG
    assert report["score"] == 92
    assert report["chunks"][0]["best_round"] == 2
    assert [c for c in sw.calls if c[0] == "copies"] == [("copies", "chunk_01", 5)]


def test_a_second_run_resumes_without_redoing_work(tmp_path):
    job = tmp_path / "job"
    src = make_docx(tmp_path / "in.docx")
    first = pipeline.process(job, src, FakeSW(job, [95]), fake_fuse, CFG)
    assert pipeline.process(job, src, NoCalls(), no_fuse, CFG) == first


def test_keeps_the_best_round_when_the_target_is_missed(tmp_path):
    job = tmp_path / "job"
    report = pipeline.process(job, make_docx(tmp_path / "in.docx"), FakeSW(job, [70, 85, 80]), fake_fuse, CFG)
    chunk = report["chunks"][0]
    assert (chunk["best_round"], chunk["score"], chunk["below_target"]) == (2, 85, True)


def test_no_humanizable_text_is_an_error(tmp_path):
    src = tmp_path / "in.txt"
    src.write_text("Too short.", encoding="utf-8")
    with pytest.raises(ValueError, match="no paragraphs"):
        pipeline.process(tmp_path / "job", src, NoCalls(), no_fuse, CFG)
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_pipeline.py -q`
Expected: FAIL with `ImportError: cannot import name 'pipeline'`.

- [ ] **Step 3: Implement `worker/pipeline.py`**

```python
"""One order, start to finish, in its own folder. Every step skips work already
on disk, so a stopped run continues where it left off.

job/
  source.docx               the customer's file as a DOCX
  blocks.json               paragraphs, and which ones get humanized
  chunks.json, chunks/chunk_01.txt ...
  chunk_01/v01.json ...     StealthWriter copies
  chunk_01/round-1.txt, scores.json, log.md
  result.docx, report.json
"""
import json
from pathlib import Path

from textparts import word_count
from worker import chunker, docio
from worker.fuse import read_fused


def _load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _save(path, data):
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")


def _prepare(job, src, cfg):
    source = job / "source.docx"
    if not source.exists():
        docio.to_docx(src, source)
    blocks = _load(job / "blocks.json")
    if blocks is None:
        blocks = docio.extract(source)
        _save(job / "blocks.json", blocks)
    chunks = _load(job / "chunks.json")
    if chunks is None:
        chunks = chunker.make_chunks(blocks, cfg["chunk_target"], cfg["chunk_max"])
        (job / "chunks").mkdir(exist_ok=True)
        for k, chunk in enumerate(chunks, 1):
            (job / "chunks" / f"chunk_{k:02d}.txt").write_text(chunker.chunk_text(chunk) + "\n", encoding="utf-8")
        _save(job / "chunks.json", chunks)
    return source, chunks


def _rounds(job, name, n_paras, sw, fuse, cfg):
    """Fuse, score, revise until the target or max_rounds. Returns (best round, score)."""
    folder = job / name
    scores = {int(r): s for r, s in (_load(folder / "scores.json") or {}).items()}
    for r in range(1, cfg["max_rounds"] + 1):
        if r not in scores:
            if not (folder / f"round-{r}.txt").exists():
                fuse(job, name, n_paras, r, scores)
            pct = sw.check(f"{name}/round-{r}.txt")
            if pct is None:
                raise RuntimeError(f"{name} round {r}: StealthWriter gave no score")
            scores[r] = pct
            _save(folder / "scores.json", scores)
        if scores[r] >= cfg["target_human"]:
            break
    best = max(scores, key=lambda r: (scores[r], -r))
    return best, scores[best]


def process(job, src, sw, fuse, cfg):
    job = Path(job)
    job.mkdir(parents=True, exist_ok=True)
    source, chunks = _prepare(job, src, cfg)
    if not chunks:
        raise ValueError("no paragraphs long enough to humanize")
    fused, rows = [], []
    for k, chunk in enumerate(chunks, 1):
        name = f"chunk_{k:02d}"
        (job / name).mkdir(exist_ok=True)
        if len(list((job / name).glob("v*.json"))) < cfg["copies"]:
            sw.copies(name, cfg["copies"])
        best, score = _rounds(job, name, len(chunk), sw, fuse, cfg)
        fused.append(read_fused(job / name / f"round-{best}.txt", len(chunk)))
        rows.append({"chunk": name, "words": sum(word_count(t) for _, t in chunk), "best_round": best,
                     "score": score, "below_target": score < cfg["target_human"]})
    docio.rebuild(source, chunker.assemble(chunks, fused), job / "result.docx")
    words = sum(r["words"] for r in rows)
    report = {"words": words, "score": round(sum(r["score"] * r["words"] for r in rows) / words, 1),
              "chunks": rows}
    _save(job / "report.json", report)
    return report
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: 22 passed.

- [ ] **Step 5: Commit**

```bash
git add worker
git commit -m "feat: resumable per-order pipeline with score loop

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: StealthWriter driver

**Files:**
- Create: `worker/sw_driver.py`
- Test: `worker/tests/test_sw_driver.py`

**Interfaces:**
- Consumes: `worker.SKILL_DIR`, `worker.load_config`, skill `sw_receiver.make_handler(out_dir)`, skill `sw_helper.js` (`sw.runChunk`, `sw.status`, `sw.checkFile`).
- Produces: `sw_driver.SWStop(RuntimeError)`; `sw_driver.outcome(status: str) -> "done" | "stopped" | "running"`; `sw_driver.StealthWriter(job, profile, port=8765, headless=False, poll_s=15, timeout_s=3600)` context manager with `.copies(chunk, n) -> str` and `.check(name) -> float | None` (the `sw` that `pipeline.process` expects); CLI `python -m worker.sw_driver --login`.

- [ ] **Step 1: Write the failing test** (only the pure part; the browser part gets the smoke run in Task 8)

`worker/tests/test_sw_driver.py`:

```python
from worker.sw_driver import outcome


def test_outcome_reads_the_helper_status():
    assert outcome("chunk_01: done, 5 copies, V2 human % 95 90") == "done"
    assert outcome("chunk_01: stopped at copy 3: site says: Daily limit reached") == "stopped"
    assert outcome("chunk_01 copy 2: scanning") == "running"
```

- [ ] **Step 2: Run it to see it fail**

Run: `python -m pytest worker/tests/test_sw_driver.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'worker.sw_driver'`.

- [ ] **Step 3: Implement `worker/sw_driver.py`**

```python
"""Drive StealthWriter in a real Chrome window with Playwright, reusing the
skill's in-page helper (sw_helper.js) and receiver (sw_receiver.py).

One account, its daily limits, the helper's pauses. On a login page, a
verification check or a limit message it stops with SWStop and the operator
takes over. It never solves a CAPTCHA and never types a password.

Log in once per machine (also set Level and model there; the profile keeps them):
    python -m worker.sw_driver --login
"""
import argparse
import threading
import time
from http.server import HTTPServer
from pathlib import Path

from worker import SKILL_DIR, load_config  # sets sys.path for the skill scripts
from playwright.sync_api import sync_playwright  # noqa: E402
from sw_receiver import make_handler  # noqa: E402

URL = "https://stealthwriter.ai/dashboard/humanizer"
HELPER = (SKILL_DIR / "scripts" / "sw_helper.js").read_text(encoding="utf-8")
CAPTCHA = "iframe[src*='captcha'], iframe[src*='turnstile'], iframe[title*='challenge' i]"


class SWStop(RuntimeError):
    """The operator has to act: log in, complete a check, or wait for the daily reset."""


def outcome(status):
    if ": done" in status:
        return "done"
    if ": stopped" in status:
        return "stopped"
    return "running"


class StealthWriter:
    def __init__(self, job, profile, port=8765, headless=False, poll_s=15, timeout_s=3600):
        self.job, self.profile, self.port = Path(job), Path(profile), port
        self.headless, self.poll_s, self.timeout_s = headless, poll_s, timeout_s

    def __enter__(self):
        self.job.mkdir(parents=True, exist_ok=True)
        self.server = HTTPServer(("127.0.0.1", self.port), make_handler(self.job.resolve()))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.pw = sync_playwright().start()
        self.ctx = self.pw.chromium.launch_persistent_context(
            str(self.profile), channel="chrome", headless=self.headless, bypass_csp=True,
            viewport={"width": 1366, "height": 900})
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.page.goto(URL, wait_until="domcontentloaded")
        self.page.wait_for_timeout(3000)
        self._guard()
        return self

    def __exit__(self, *exc):
        self.ctx.close()
        self.pw.stop()
        self.server.shutdown()

    def _guard(self):
        if "sign-in" in self.page.url or "login" in self.page.url:
            raise SWStop("StealthWriter needs a login: run python -m worker.sw_driver --login")
        if self.page.locator(CAPTCHA).count():
            raise SWStop("StealthWriter shows a verification check: the operator must complete it")

    def _helper(self):
        if not self.page.evaluate("() => !!window.sw"):
            self.page.evaluate(HELPER)

    def copies(self, chunk, n):
        self._helper()
        self.page.evaluate("([c, n]) => { sw.runChunk(c, {copies: n}); return 'started'; }", [chunk, n])
        deadline = time.time() + self.timeout_s
        while time.time() < deadline:
            self.page.wait_for_timeout(self.poll_s * 1000)
            self._guard()
            status = self.page.evaluate("() => sw.status")
            state = outcome(status)
            if state == "done":
                return status
            if state == "stopped":
                raise SWStop(status)
        raise SWStop(f"{chunk}: no result after {self.timeout_s} s")

    def check(self, name):
        self._helper()
        s = self.page.evaluate("(n) => sw.checkFile(n)", name)
        if s.get("pct") is None:  # daily scan limit, timeout, or a disabled button
            raise SWStop(f"{name}: no score ({s.get('by')})")
        return s["pct"]


def login(profile):
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(str(profile), channel="chrome", headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL)
        print("Log in to StealthWriter in the Chrome window, set Level 8 and the model, then close the window.")
        page.wait_for_event("close", timeout=0)
        ctx.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--login", action="store_true", required=True)
    ap.add_argument("--config", type=Path)
    args = ap.parse_args()
    cfg = load_config(args.config) if args.config else load_config()
    login(cfg["browser_profile"])
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: 23 passed.

- [ ] **Step 5: Commit**

```bash
git add worker
git commit -m "feat: Playwright StealthWriter driver reusing the skill helper

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Local CLI and the live smoke run

**Files:**
- Create: `worker/run_local.py`
- Modify: `.claude/skills/stealth-humanizer/references/benchmark.md` (append the run's numbers)

**Interfaces:**
- Consumes: `load_config`, `fuse.fuse`, `pipeline.process`, `sw_driver.StealthWriter`.
- Produces: CLI `python -m worker.run_local INPUT --job JOBDIR [--config PATH]`, printing the report and the result path.

- [ ] **Step 1: Implement `worker/run_local.py`**

```python
"""Humanize one document end to end on this machine.

    python -m worker.run_local input.docx --job jobs/test-1

Needs worker/config.toml (copy config.example.toml), a StealthWriter login
(python -m worker.sw_driver --login) and Claude Code. Run the same command
again after a stop: finished steps are skipped.
"""
import argparse
import json
from functools import partial
from pathlib import Path

from worker import load_config
from worker.fuse import fuse
from worker.pipeline import process
from worker.sw_driver import StealthWriter


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path)
    ap.add_argument("--job", type=Path, required=True)
    ap.add_argument("--config", type=Path)
    args = ap.parse_args()
    cfg = load_config(args.config) if args.config else load_config()
    fuse_fn = partial(fuse, cmd=cfg["claude_cmd"], timeout=cfg["claude_timeout_s"])
    with StealthWriter(args.job, cfg["browser_profile"], headless=cfg["headless"]) as sw:
        report = process(args.job, args.input, sw, fuse_fn, cfg)
    print(json.dumps(report, indent=1))
    print(f"-> {args.job / 'result.docx'}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Confirm the CLI loads**

Run: `python -m worker.run_local --help`
Expected: the usage text, exit code 0.

- [ ] **Step 3: Set up this machine** (once)

```bash
python -m pip install -r worker/requirements.txt
cp worker/config.example.toml worker/config.toml   # then edit browser_profile and claude_cmd
python -m worker.sw_driver --login                 # log in, set Level 8 + model, close the window
```

- [ ] **Step 4: Live smoke run on the free plan**

Make `jobs/smoke/in.docx`: a 400 to 900-word AI-written business report with one heading, one table and a few dollar amounts. One chunk uses 1 Humanize, 5 copy scans and up to 3 checks: 8 of the free plan's 10 daily scans.

Run: `python -m worker.run_local jobs/smoke/in.docx --job jobs/smoke/run`
Expected: `jobs/smoke/run/chunk_01/v01.json` to `v05.json` with `"color"` on every sentence, `round-1.txt` (and later rounds if below 90), `scores.json`, `log.md`, `result.docx`, `report.json` printed.

If it stops: `SWStop` names the reason (login, check, daily limit; wait for the 6:00 AM reset and run the same command again). If `claude exited` with a permission error, run once interactively in the project to approve the tools, or check the `--allowedTools` value in `worker/fuse.py`.

- [ ] **Step 5: Check the result by hand**

Open `result.docx`: heading, table and styles unchanged; every number, name and dollar amount matches the input; paragraphs read naturally. Read `chunk_01/log.md` "Things to check".

- [ ] **Step 6: Record the numbers**

Append to `.claude/skills/stealth-humanizer/references/benchmark.md`, under a new heading `## Business text, worker run (date)`: words, the 5 copy scores, each round's score, and any meaning error you found by hand.

- [ ] **Step 7: Commit** (the run folder stays out of git)

```bash
git add worker/run_local.py .claude/skills/stealth-humanizer/references/benchmark.md
git commit -m "feat: run one document end to end, first live numbers

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Verify and finish the branch

- [ ] **Step 1: Run everything**

```bash
python -m pytest worker/tests -q
python -m unittest discover -s .claude/skills/stealth-humanizer/tests
```

Expected: 23 passed; 19 tests OK.

- [ ] **Step 2: Finish** with `superpowers:verification-before-completion`, then `superpowers:finishing-a-development-branch`.

---

## Next plans (outline: full plans get written when Plan 1 lands)

The smoke run may change StealthWriter details (selectors, timings, scan budget), so Plans 2 and 3 are written in full after it.

### Plan 2: Web app (`web/`, branch `feat/web-orders-app`)

1. **Scaffold:** Next.js App Router + TypeScript + Tailwind in `web/`, `@supabase/ssr`, `.env.example`. Skill: `nextjs-app-router-patterns`.
2. **Schema + RLS:** `orders`, `settings`, `admins(email)` tables; RLS so a customer sees and inserts only their own orders and admins see all; private buckets `inputs`, `outputs`. Test: two test users, A cannot read B's order or file. Skills: `database-design:postgresql`, `security-review`.
3. **Google login only:** Supabase Google provider, session middleware, sign-in page. Skill: `developer-essentials:auth-implementation-patterns`.
4. **Upload → words → price:** DOCX (mammoth), PDF (unpdf), pasted text; `price = ceil(words / 1000) × price_per_1000_bdt`. Unit tests for word count and price.
5. **Manual bKash payment:** order page shows amount, bKash number and order code; customer enters TrxID.
6. **My orders:** status list, final score, DOCX download through a short-lived signed URL.
7. **Admin:** payments queue (mark paid / reject), review queue (score per chunk, below-target chunks, "Things to check", Deliver / Refund / Partial refund), price setting.
8. **Privacy and terms pages:** documents pass through StealthWriter and Anthropic, deletion after 14 days, non-academic use only.

### Plan 3: Queue, retention, schedule (branch `feat/worker-supabase-queue`)

1. **`worker/queue.py`:** claim `paid` orders atomically (`update … set status='processing' where id=… and status='paid'`), download the input, upload `result.docx` + report + logs, set `review` or `failed` with the reason. Tests with a fake client class.
2. **`worker/run_queue.py`:** process claimed orders with `pipeline.process`; on `SWStop` mark the order failed with the reason and end the run (a login or limit problem blocks every order).
3. **Single-run lock:** an `O_EXCL` lock file in `jobs/`, so a 30-minute schedule never starts a second run while a long one is going. Test.
4. **Retention:** delete storage files and local `jobs/<id>/` for orders older than 14 days, set `files_deleted_at`. Test with the fake client.
5. **Schedule:** `schtasks /Create /SC MINUTE /MO 30 /TN HumanizerWorker /TR "<python> -m worker.run_queue"` with the project as start-in folder, plus a runbook for moving the worker to another PC (copy `config.toml`, run `--login`).
