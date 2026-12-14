"""Start work on one segment of a paper: the start pack for StealthWriter.

Takes a part of a LaTeX (or Markdown, or plain text) file, by heading or by
line range, and writes a work folder:

  original.tex           the segment exactly as in the source
  chunks/chunk_NN.txt    prose to paste into StealthWriter (900 to 1,000 words
                         each, no headings, labels, equations or tables)
  freeze_NN.txt          the terms to freeze for each chunk, one per line
  chunk_NN/copies.txt    a template where the user pastes the copies back
  start.md               the start pack to show the user
  log.md                 the round log, started here

Usage:
    python start_segment.py paper/3-methodology.tex --heading "Cost Model"
    python start_segment.py paper/3-methodology.tex --heading sec:m-cost --until "Test Problems"
    python start_segment.py paper/3-methodology.tex --lines 13:47 --name overview-cost
Options: --work DIR (default: <skill>/work/<name>), --project-terms FILE
(default: the work folder's parent/project-terms.txt), --copies 10,
--max-freeze 20, --target 900, --limit 1000.
"""
import argparse
import json
import re
from datetime import date
from pathlib import Path

from freeze_terms import freeze_list, read_terms, render, save_project
from prepare_chunks import make_chunks
from textparts import MATH_BLOCK, prose_paragraphs, word_count

LEVELS = {"part": 0, "chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4, "paragraph": 5}
HEADING = re.compile(r"^\s*\\(part|chapter|section|subsection|subsubsection|paragraph)\*?\{(.*?)\}"
                     r"(?:\s*\\label\{([^}]*)\})?")
MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)")
SKILL_DIR = Path(__file__).resolve().parent.parent


def headings(lines):
    """[(line index, level, title, label)] for LaTeX or Markdown headings."""
    out = []
    for i, line in enumerate(lines):
        m = HEADING.match(line)
        if m:
            label = m.group(3)
            if not label and i + 1 < len(lines):
                lm = re.match(r"\s*\\label\{([^}]*)\}", lines[i + 1])
                label = lm.group(1) if lm else None
            out.append((i, LEVELS[m.group(1)], m.group(2), label))
            continue
        m = MD_HEADING.match(line)
        if m:
            out.append((i, len(m.group(1)) + 1, m.group(2).strip(), None))
    return out


def find_heading(heads, key):
    key_l = key.lower().strip()
    for h in heads:
        if h[3] and h[3].lower() == key_l:
            return h
    for h in heads:
        if h[2].lower() == key_l:
            return h
    hits = [h for h in heads if key_l in h[2].lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise SystemExit(f"No heading matches {key!r}. Headings: " + "; ".join(h[2] for h in heads))
    raise SystemExit(f"{key!r} matches several headings: " + "; ".join(h[2] for h in hits))


def select(lines, heading=None, until=None, line_range=None):
    """Return (start, end) line indexes, end exclusive."""
    if line_range:
        a, b = (int(x) for x in line_range.split(":"))
        if not 1 <= a <= min(b, len(lines)):
            raise SystemExit(f"--lines {line_range} is outside the file's {len(lines)} lines.")
        return a - 1, min(b, len(lines))
    heads = headings(lines)
    h = find_heading(heads, heading)
    start = h[0]
    if until:
        end = find_heading(heads, until)[0]
        if end <= start:
            raise SystemExit("--until must come after --heading.")
        return start, end
    later = [x for x in heads if x[0] > start and x[1] <= h[1]]
    return start, later[0][0] if later else len(lines)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "segment"


def left_out(segment):
    """What stays out of StealthWriter and comes back from the original."""
    blocks = MATH_BLOCK.findall(segment)
    counts = {
        "headings": len(re.findall(r"^\s*\\(?:part|chapter|section|subsection|subsubsection|paragraph)\*?\{", segment, re.M))
        + len(re.findall(r"^#{1,6}\s", segment, re.M)),
        "labels": len(re.findall(r"\\label\{", segment)),
        "equations": sum(1 for b in blocks if b and not b.startswith("tabular")) + len(re.findall(r"\\\[|\$\$", segment)) // 2,
        "tables": len(re.findall(r"\\begin\{table\*?\}", segment)) + len(re.findall(r"\\input\{tables/", segment)),
        "figures": len(re.findall(r"\\includegraphics", segment)),
        "comments": len(re.findall(r"^\s*%", segment, re.M)),
    }
    return ", ".join(f"{n} {k}" for k, n in counts.items() if n)


COPIES_TEMPLATE = """# Paste each StealthWriter copy under its V line. Lines starting with # are ignored.
# If you scanned a copy, put its score on the V line, for example: V3 92%
# Then tell Claude: copies ready for {chunk}.

{lines}
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path)
    ap.add_argument("--heading", help="heading title or \\label key to start from")
    ap.add_argument("--until", help="stop before this heading (default: the next heading of the same level)")
    ap.add_argument("--lines", help="line range A:B, 1-based and inclusive, instead of --heading")
    ap.add_argument("--name", help="short name for the work folder")
    ap.add_argument("--work", type=Path)
    ap.add_argument("--project-terms", type=Path)
    ap.add_argument("--copies", type=int, default=10)
    ap.add_argument("--max-freeze", type=int, default=20)
    ap.add_argument("--target", type=int, default=900)
    ap.add_argument("--limit", type=int, default=1000)
    args = ap.parse_args()
    if not args.heading and not args.lines:
        raise SystemExit("Give --heading or --lines.")

    text = args.source.read_text(encoding="utf-8")
    lines = text.splitlines()
    start, end = select(lines, args.heading, args.until, args.lines)
    segment = "\n".join(lines[start:end]).strip() + "\n"
    first = HEADING.match(lines[start]) or MD_HEADING.match(lines[start])
    title = (first.group(2) if first else args.name or f"lines {start + 1} to {end}").strip()
    name = args.name or slug(title)
    work = args.work or SKILL_DIR / "work" / name
    project_terms = args.project_terms or work.parent / "project-terms.txt"
    work.mkdir(parents=True, exist_ok=True)
    (work / "chunks").mkdir(exist_ok=True)
    (work / "original.tex").write_text(segment, encoding="utf-8")

    paragraphs = prose_paragraphs(segment)
    if not paragraphs:
        raise SystemExit("No prose in this segment. Is it only equations or tables?")
    chunks = make_chunks(paragraphs, args.target, args.limit)
    terms = read_terms(project_terms)

    pack = [f"# Start pack: {title}", "",
            f"Source: `{args.source.name}`, lines {start + 1} to {end}. Work folder: `{work}`.", "",
            f"**Kept out of StealthWriter** (put back from the original afterwards): {left_out(segment) or 'nothing'}.", "",
            "**StealthWriter settings:** use the same ones every round (the level you used before, for example 8, "
            "and Ghost 5.2 Mini). Put the freeze words into Advanced Settings, Freeze Keywords & Phrases, before you press Humanize.", "",
            f"**Copies:** press Humanize once, then Rehumanize until you have {args.copies} copies (Rehumanize is free). "
            "Five is the minimum. If you scan a copy, note its score.", "",
            "**Send them back:** paste the copies into the `copies.txt` file named under each chunk, with a `V1`, `V2`, ... "
            "line before each copy, and say \"copies ready\". Or paste them in chat with the same V lines.", ""]
    manifest = {"source": str(args.source), "lines": [start + 1, end], "title": title, "chunks": []}
    all_frozen = []
    for i, chunk in enumerate(chunks, 1):
        body = "\n\n".join(chunk)
        cid = f"chunk_{i:02d}"
        (work / "chunks" / f"{cid}.txt").write_text(body + "\n", encoding="utf-8")
        rows = freeze_list(body, terms, args.max_freeze, context=text)
        frozen = [t for t, _, _, rec in rows if rec]
        all_frozen += [r for r in rows if r[3]]
        (work / f"freeze_{i:02d}.txt").write_text("\n".join(frozen) + "\n", encoding="utf-8")
        (work / cid).mkdir(exist_ok=True)
        tmpl = work / cid / "copies.txt"
        if not tmpl.exists():
            v_lines = "\n\n".join(f"V{n}" for n in range(1, args.copies + 1))
            tmpl.write_text(COPIES_TEMPLATE.format(chunk=cid, lines=v_lines), encoding="utf-8")
        words = word_count(body)
        manifest["chunks"].append({"id": cid, "words": words, "freeze": len(frozen)})
        pack += [f"## Chunk {i} of {len(chunks)} ({words} words)", "",
                 f"Paste the copies into `{tmpl}`.", "",
                 render(rows, title=f"Freeze words for chunk {i}"),
                 "### Text to paste into StealthWriter", "", "```text", body, "```", ""]
    (work / "start.md").write_text("\n".join(pack), encoding="utf-8")
    (work / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log = work / "log.md"
    if not log.exists():
        log.write_text(
            f"# Log: {title}\n\nSource: `{args.source}`, lines {start + 1} to {end}. Started {date.today()}.\n"
            f"Chunks: {len(chunks)}. Freeze words: "
            + ", ".join(f"{c['id']} ({c['freeze']})" for c in manifest["chunks"])
            + ".\n\n## Round 1\n\nCopies: waiting for the user.\n", encoding="utf-8")
    added = save_project(project_terms, all_frozen)
    print(f"{title}: lines {start + 1} to {end}, {len(chunks)} chunk(s), "
          + ", ".join(f"{c['id']} {c['words']} words / {c['freeze']} freeze words" for c in manifest["chunks"]))
    print(f"start pack: {work / 'start.md'}")
    print(f"project terms: {len(added)} added to {project_terms}")


if __name__ == "__main__":
    main()
