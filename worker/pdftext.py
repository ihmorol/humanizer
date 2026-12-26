"""A PDF as headings, paragraphs, lists and tables.

    python -m worker.pdftext in.pdf      # prints them as JSON

A PDF holds pieces of text at places on a page, and no paragraphs. So the gaps between the
lines, the letter sizes and the lengths of the lines decide here what belongs together.

read() does the work in its own process, with a limit on time and memory: a broken or a hostile
file must not hang the worker or kill it.
"""
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from math import ceil, hypot
from pathlib import Path

from worker import ROOT

MEMORY = 2 * 1024 ** 3
BULLET = re.compile(r"^[•▪◦‣·●○■□➢✓\uf0b7\uf0a7\uf0d8\uf0fc*–—-]\s+(?=\S)")
NUMBER = re.compile(r"^\(?(?:\d{1,2}|[a-z]|[ivx]{2,4})[.)]\s+\S")
PAGE_NO = re.compile(r"\s*[|,·-]?\s*(?:\bpage\s*)?\b\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?\s*[|·-]?\s*", re.I)
ONLY_PAGE_NO = re.compile(r"^[-–|\s]*(?:page\s*)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?[-–|\s]*$", re.I)
FOOTNOTE = re.compile(r"^(?:\d{1,2}|[*†‡])\s*\S")
# Not allowed in a Word file, or not visible: control characters, half characters, soft hyphens.
HIDDEN = re.compile("[\x00-\x08\x0b-\x1f\x7f\u00ad\u200b\ufeff\ufffe\uffff\ud800-\udfff]")


@dataclass
class Line:
    page: int
    x: float
    y: float
    size: float
    end: float = 0                              # where the text ends, about
    cells: list = field(default_factory=list)   # [(x, [[text, bold], ...]), ...]

    @property
    def text(self):
        return " ".join(cell_text(c) for c in self.cells)

    @property
    def bold(self):
        return all(b for _, runs in self.cells for t, b in runs if t.strip())


def cell_text(cell):
    return " ".join("".join(t for t, _ in cell[1]).split())


def _times(m, n):
    return (m[0] * n[0] + m[1] * n[2], m[0] * n[1] + m[1] * n[3], m[2] * n[0] + m[3] * n[2], m[2] * n[1] + m[3] * n[3],
            m[4] * n[0] + m[5] * n[2] + n[4], m[4] * n[1] + m[5] * n[3] + n[5])


def page_lines(page, number):
    """The lines of one page, in the order the file draws them, with places in reading direction."""
    lines, box = [], page.mediabox
    left, bottom, width, height = float(box.left), float(box.bottom), float(box.width), float(box.height)
    turn = (page.rotation or 0) % 360

    def visit(text, cm, tm, font, size):
        text = HIDDEN.sub("", text.replace("\n", " ").replace("\u00a0", " "))
        if not text.strip():
            if text and lines and lines[-1].cells:  # a space drawn on its own
                lines[-1].cells[-1][1][-1][0] += " "
            return
        _, _, c, d, x, y = _times(tm, cm)
        x, y, tall = x - left, y - bottom, abs(size) * hypot(c, d) or 10.0
        x, y = {90: (y, width - x), 180: (width - x, height - y), 270: (height - y, x)}.get(turn, (x, y))
        bold = bool(re.search(r"bold|black|heavy|demi", str((font or {}).get("/BaseFont", "")), re.I))
        wide = 0.5 * tall * len(text.strip())
        last = lines[-1] if lines else None
        if last is None or abs(last.y - y) > 0.4 * max(tall, last.size) or x < last.x:
            lines.append(Line(number, x, y, round(tall, 1), x + wide, [(x, [[text, bold]])]))
            return
        if x - last.end > 1.5 * tall + 0.2 * (last.end - last.cells[-1][0]):  # a wide gap: the next column of a table
            last.cells.append((x, [[text, bold]]))
        elif last.cells[-1][1][-1][1] == bold:
            last.cells[-1][1][-1][0] += text
        else:
            last.cells[-1][1].append([text, bold])
        last.end, last.size = x + wide, max(last.size, round(tall, 1))

    page.extract_text(visitor_text=visit)
    return lines, (width if turn in (90, 270) else height)


def _furniture(pages):
    """(header, footer, pages without them): lines that stand at the edge of most pages, and page
    numbers. The numbers go: the Word file has its own pages."""
    def edge(line, height):
        return "top" if line.y > 0.9 * height else "bottom" if line.y < 0.1 * height else None

    def key(line, height):
        return edge(line, height), re.sub(r"\d+", "#", line.text)

    seen = Counter(k for lines, h in pages for k in {key(ln, h) for ln in lines if edge(ln, h)})
    often = {k for k, n in seen.items() if n >= 2 and n >= len(pages) / 2}
    kept, found = [], {"top": [], "bottom": []}
    for lines, h in pages:
        body = []
        for ln in lines:
            where = edge(ln, h)
            if where and key(ln, h) in often:
                text = ln.text if seen_same(pages, ln) else PAGE_NO.sub(" ", ln.text).strip()
                if text and not ONLY_PAGE_NO.match(text) and text not in found[where]:
                    found[where].append(text)
            elif not (where and ONLY_PAGE_NO.match(ln.text)):
                body.append(ln)
        kept.append(body)
    return "\n".join(found["top"]), "\n".join(found["bottom"]), kept


def seen_same(pages, line):
    """Does the line stand on two pages with the same numbers in it?"""
    return sum(any(ln.text == line.text for ln in lines) for lines, _ in pages) > 1


def _common(values, default):
    counts = Counter(values)
    return counts.most_common(1)[0][0] if counts else default


def _fits(a, b, width):
    """Was there room for the next line's first word? Then line a ended because its paragraph did."""
    return len(a.text) + 1 + len(b.text.split()[0]) < 0.85 * width


def _paragraphs(lines, body):
    """The lines in groups, one group per paragraph or table."""
    lengths = sorted(len(ln.text) for ln in lines if abs(ln.size - body) < 0.6 and len(ln.cells) == 1) or [0]
    usual = lengths[ceil(0.9 * len(lengths)) - 1]
    gaps = [round((a.y - b.y) * 2) / 2 for a, b in zip(lines, lines[1:])
            if a.page == b.page and a.size == b.size and len(a.text) > 0.6 * usual and 0 < a.y - b.y < 3 * a.size]
    lead = _common(gaps, 1.25 * body) / body  # one line's height, for a letter size of 1

    def hard(a, b):
        """A new paragraph whatever the lengths of the lines say."""
        if abs(a.size - b.size) > 0.6 or a.bold != b.bold and len(a.text.split()) < 15:
            return True
        if len(a.cells) > 1 and len(b.cells) > 1:  # two rows of a table may stand far apart
            return a.page == b.page and not 0 < a.y - b.y < 4 * a.size
        if BULLET.match(b.text) or NUMBER.match(b.text) or (len(a.cells) > 1) != (len(b.cells) > 1):
            return True
        if a.page != b.page and re.search(r"[.!?]$", a.text) and b.text[0].isupper():
            return True  # it may go on or not: a new paragraph after a full stop does no harm
        if a.page == b.page and 0 < a.y - b.y:
            return a.y - b.y > 1.3 * lead * a.size or \
                b.x - a.x > 0.9 * a.size and re.search(r"[.!?:]$", a.text) is not None and not NUMBER.match(a.text) \
                and not BULLET.match(a.text)
        return False

    runs = []  # lines that stand together, before their lengths are looked at
    for ln in lines:
        if runs and not hard(runs[-1][-1], ln):
            runs[-1].append(ln)
        else:
            runs.append([ln])
    groups = []
    for run in runs:
        if len(run[0].cells) > 1:
            groups.append(run)
            continue
        start, spans = 0, []  # a new page or column may have another width
        for i in range(1, len(run) + 1):
            if i == len(run) or run[i].page != run[i - 1].page or run[i].y > run[i - 1].y:
                spans.append(max(len(ln.text) for ln in run[start:i]))
                spans += [spans[-1]] * (i - start - 1)
                start = i
        group = [run[0]]
        for i, (a, b) in enumerate(zip(run, run[1:])):
            if _fits(a, b, max(spans[i], 0.4 * usual)):
                groups.append(group)
                group = []
            group.append(b)
        groups.append(group)
    return groups


def _join(group, vocabulary):
    """[[text, bold], ...] of the lines of one paragraph, one space between them."""
    out = []
    for ln in group:
        runs = [[t, b] for t, b in ln.cells[0][1] if t]
        runs[0][0] = runs[0][0].lstrip()
        runs[-1][0] = runs[-1][0].rstrip()
        if out:
            cut = re.search(r"([^\W\d_]+)-$", out[-1][0])
            rest = re.match(r"[^\W\d_]+", runs[0][0])
            if cut and rest and rest.group()[0].islower():  # a word cut at the end of the line, or a real hyphen
                if (cut.group(1) + rest.group()).lower() in vocabulary:
                    out[-1][0] = out[-1][0][:-1]
            else:
                out[-1][0] += " "
        for t, b in runs:
            if out and out[-1][1] == b:
                out[-1][0] += t
            else:
                out.append([t, b])
    for run in out:
        run[0] = re.sub(r"\s+", " ", run[0])
    return [r for r in out if r[0]]


def _table(group):
    """The rows of a table. Cells that start at about the same place are one column."""
    columns = []
    for x in sorted(x for ln in group for x, _ in ln.cells):
        if not columns or x - columns[-1] > 2 * group[0].size:
            columns.append(x)
    rows = []
    for ln in group:
        row = [""] * len(columns)
        for cell in ln.cells:
            i = max(k for k, x in enumerate(columns) if x <= cell[0] + 0.1)
            row[i] = f"{row[i]} {cell_text(cell)}".strip()
        rows.append(row)
    return rows


def _one_row_is_no_table(lines):
    """A wide gap in a single line is a gap, not a table: its cells become one."""
    def row(a, b):
        return a.page == b.page and len(a.cells) > 1 and len(b.cells) > 1 and 0 < a.y - b.y < 4 * a.size

    alone = [len(ln.cells) > 1 and not (i and row(lines[i - 1], ln)) and not (i + 1 < len(lines) and row(ln, lines[i + 1]))
             for i, ln in enumerate(lines)]
    for ln in (ln for ln, only in zip(lines, alone) if only):
        first, *rest = ln.cells
        for _, runs in rest:
            first[1][-1][0] += " "
            first[1].extend(runs)
        ln.cells = [first]


def blocks(pages):
    """{"header", "footer", "blocks"} of a PDF: pages = [(lines, height), ...]."""
    header, footer, bodies = _furniture(pages)
    sizes = Counter()
    for lines in bodies:
        for ln in lines:
            sizes[ln.size] += len(ln.text)
    if not sizes:
        return {"header": header, "footer": footer, "blocks": []}
    body = sizes.most_common(1)[0][0]
    notes = []
    for lines in bodies:  # footnotes would cut the paragraph that goes on over the page: they go to the end
        while lines and lines[-1].size < 0.93 * body and FOOTNOTE.match(lines[-1].text):
            notes.insert(0, lines.pop())
    lines = [ln for ls in bodies for ln in ls] + notes
    _one_row_is_no_table(lines)
    vocabulary = {w.lower() for ln in lines for w in re.findall(r"[^\W\d_]+", ln.text)}
    mostly_bold = sum(len(ln.text) for ln in lines if ln.bold) * 2 > sum(len(ln.text) for ln in lines)
    out = []
    for group in _paragraphs(lines, body):
        if len(group[0].cells) > 1:
            out.append({"kind": "table", "rows": _table(group)})
            continue
        runs, first = _join(group, vocabulary), group[0]
        text = "".join(t for t, _ in runs)
        large = first.size > 1.08 * body
        ends = re.search(r"[.;,:]$", text) and not (first.size > 1.25 * body and len(text.split()) <= 12)  # "Offer for ABC Ltd."
        if (large or first.bold and not mostly_bold and len(group) < 3) and len(text.split()) <= 20 and not ends:
            out.append({"kind": "heading", "text": text, "runs": runs, "size": first.size if large else 0})
        elif BULLET.match(text):
            runs[0][0] = BULLET.sub("", runs[0][0]) if BULLET.match(runs[0][0]) else ""
            runs = [r for r in runs if r[0]]
            runs[0][0] = runs[0][0].lstrip()
            out.append({"kind": "list", "text": "".join(t for t, _ in runs), "runs": runs})
        else:
            out.append({"kind": "para", "text": text, "runs": runs})
    _levels(out)
    return {"header": header, "footer": footer, "blocks": out}


def _levels(found):
    """The largest letters at the top, used once, are the title. The other sizes are levels 1, 2, 3."""
    heads = [b for b in found if b["kind"] == "heading"]
    sizes = sorted({b["size"] for b in heads if b["size"]}, reverse=True)
    if sizes and found[0]["kind"] == "heading" and found[0]["size"] == sizes[0] and \
            sum(b["size"] == sizes[0] for b in heads) == 1 and len(found) > 1:
        found[0]["kind"] = "title"
        sizes = sizes[1:]
    for b in heads:
        size = b.pop("size")
        if b["kind"] == "heading":
            b["level"] = min(3, sizes.index(size) + 1 if size else len(sizes) + 1)


def parse(path):
    """blocks() of a file. ValueError, with words the operator can use, when there is nothing to read."""
    from pypdf import PdfReader
    from pypdf.errors import DependencyError, FileNotDecryptedError, PyPdfError
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("the PDF is locked with a password")
        pages = [page_lines(page, n) for n, page in enumerate(reader.pages)]
    except FileNotDecryptedError:
        raise ValueError("the PDF is locked with a password") from None
    except (PyPdfError, DependencyError, KeyError, IndexError, TypeError, AttributeError, RecursionError) as err:
        raise ValueError(f"the PDF could not be read ({type(err).__name__})") from None
    text = "".join(ln.text for lines, _ in pages for ln in lines)
    if not text:
        raise ValueError("the PDF has no text in it, only pictures")
    if len(re.findall("[\ue000-\uf8ff\ufffd]", text)) > 0.1 * len(text):
        raise ValueError("the letters of this PDF can't be read: its fonts don't say what they are")
    return blocks(pages)


def read(path, timeout=120):
    """parse() in its own process."""
    try:
        run = subprocess.run([sys.executable, "-m", "worker.pdftext", str(Path(path).resolve())], cwd=ROOT,
                             capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ValueError(f"the PDF took longer than {timeout} s to read") from None
    if run.returncode == 0:
        return json.loads(run.stdout)
    said = run.stderr.decode("utf-8", "replace").strip().splitlines()
    raise ValueError(said[-1] if run.returncode == 3 and said else "the PDF could not be read")


def main():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    except (ImportError, ValueError, OSError):  # Windows has no such limit: only the time counts there
        pass
    try:
        found = parse(sys.argv[1])
    except (ValueError, MemoryError) as err:
        print(str(err) or "the PDF needs too much memory", file=sys.stderr)
        sys.exit(3)
    sys.stdout.buffer.write(json.dumps(found).encode("utf-8"))


if __name__ == "__main__":
    main()
