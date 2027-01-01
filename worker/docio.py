"""Customer files in and out.

A block is {"i": paragraph index in the DOCX, "kind": "para" | "keep", "text": str}, and "lead"
for a number or a bullet that somebody typed in front of the text. The lead stays as it is.
Only "para" blocks are humanized. Headings, titles, captions, short lines, blocks without spaces,
paragraphs that hold anything but plain text runs (links, fields, footnotes, images,
comments, tracked changes, line breaks, content controls, math) and everything
inside tables stay exactly as they are.
"""
import copy
import re
import zipfile
from math import ceil
from pathlib import Path

import docx
from lxml import etree

from worker import pdftext

MIN_WORDS = 8
# More characters than this many per word, and some on top, are no prose: a word has about 6, and a web
# address up to 200. The checks of the gate would need hours for a page of digits without a space.
CHARS_PER_WORD, CHARS_FREE = 20, 2000
MAX_UNPACKED_MB = 300  # a small archive can unpack to gigabytes
KEEP_STYLES = ("Heading", "Title", "Subtitle", "Caption", "TOC")
# Humanize only paragraphs made of plain text runs. Anything else (links, fields,
# footnote refs, images, comments, tracked changes, line breaks, content controls,
# math) would be lost or garbled when the paragraph's text is replaced.
NOT_PLAIN = ("./*[not(self::w:pPr or self::w:r or self::w:proofErr or self::w:bookmarkStart or self::w:bookmarkEnd)]"
             " | ./w:r/*[not(self::w:rPr or self::w:t or self::w:tab or self::w:lastRenderedPageBreak)]")


# A typed "1.", "2)", "(b)", "2.3" or bullet. "A. Rahman" and "1.5 million" are none.
LEAD = re.compile(r"\s*(?:[-*\u2022\u2013\u2014\u25aa\u25e6\u2023\u00b7]|\(?\d{1,3}[.)]|\(?[a-z][.)]|\([A-Z]\)|\(?[ivxIVX]{2,4}[.)]|"
                  r"\d{1,2}(?:\.\d{1,2})+\.?(?=\s+[A-Z(\"\u201c]))\s+(?=\S)")


def _lead(text):
    found = LEAD.match(text)
    return found.group(0) if found else ""


def _kind(p, text):
    style = p.style.name if p.style is not None else ""
    if style.startswith(KEEP_STYLES) or p._p.xpath(NOT_PLAIN):
        return "keep"
    words = text.split()
    prose = len(words) >= MIN_WORDS and sum(map(len, words)) <= CHARS_PER_WORD * len(words) + CHARS_FREE
    return "para" if prose else "keep"


def extract(path):
    found = []
    for i, p in enumerate(docx.Document(str(path)).paragraphs):
        lead = _lead(p.text)
        text = p.text[len(lead):]
        found.append({"i": i, "kind": _kind(p, text), "text": text, **({"lead": lead} if lead else {})})
    return found


def clean(text):
    """Text that a Word file can hold: without control characters, and with one kind of line break."""
    text = re.sub("\r\n?|[\x0b\u2028]", "\n", text)
    return pdftext.HIDDEN.sub("", re.sub("[\x0c\u2029]", "\n\n", text))


ENDS = re.compile(r"[.!?:;][\"'\u201d\u2019)]*$")


def _wrap_width(blocks):
    """The width at which the text was wrapped, as in an email, or 0 when each line is a paragraph,
    as in text pasted from Word."""
    pairs = [(a, b) for lines in blocks for a, b in zip(lines, lines[1:]) if not LEAD.match(b)]
    if not pairs:
        return 0
    lengths = sorted(len(a) for a, _ in pairs)
    width = lengths[ceil(0.9 * len(lengths)) - 1]
    if not 40 <= width <= 120 and not (len(pairs) == 1 and pairs[0][1][0].islower()):
        return 0
    full = [(a, b) for a, b in pairs if len(a) >= 0.6 * width]
    if any(b[0].islower() and not ENDS.search(a) for a, b in full):
        return width
    return width if sum(not ENDS.search(a) for a, _ in full) * 2 >= len(full) else 0


def _goes_on(a, b, width):
    """Is line b the rest of line a's paragraph?"""
    if not width or LEAD.match(b):
        return False
    if ENDS.search(a):  # a full stop at the end of a full line: the next word had no room
        return len(a) + 1 + len(b.split()[0]) > 0.9 * width
    return b[0].islower() or len(a) >= 0.7 * width


def paragraphs_from_text(text):
    """The paragraphs of plain text. A blank line always ends one. A single line break ends one too,
    unless the text was wrapped at a fixed width."""
    blocks = [[ln.strip() for ln in part.split("\n") if ln.strip()] for part in re.split(r"\n\s*\n", clean(text))]
    width, out = _wrap_width(blocks), []
    for lines in blocks:
        for i, line in enumerate(lines):
            if i and _goes_on(lines[i - 1], line, width):
                out[-1] += " " + line
            else:
                out.append(line)
    return [re.sub(r"\s+", " ", p) for p in out]


def _decode(data):
    """Text of a .txt file: UTF-8 from the site, or what Windows programs write."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def check_docx(path):
    """ValueError for a file Word could not open, or one that unpacks to a huge size."""
    try:
        with zipfile.ZipFile(path) as z:
            names, size = set(z.namelist()), sum(i.file_size for i in z.infolist())
    except zipfile.BadZipFile:
        raise ValueError("the file is not a Word file") from None
    if "[Content_Types].xml" not in names:
        raise ValueError("the file is not a Word file")
    if size > MAX_UNPACKED_MB * 1024 * 1024:
        raise ValueError("the Word file is too large when it is unpacked")


def _pdf_to_docx(src):
    """A plain Word file with the PDF's headings, lists, tables and bold words."""
    found, doc = pdftext.read(src), docx.Document()
    section = doc.sections[0]
    for part, text in ((section.header, found["header"]), (section.footer, found["footer"])):
        if text:
            part.paragraphs[0].text = text
    for b in found["blocks"]:
        if b["kind"] == "table":
            table = doc.add_table(rows=len(b["rows"]), cols=len(b["rows"][0]), style="Table Grid")
            for row, cells in zip(table.rows, b["rows"]):
                for cell, text in zip(row.cells, cells):
                    cell.text = text
            continue
        style = {"title": "Title", "heading": f"Heading {b.get('level')}", "list": "List Bullet"}.get(b["kind"])
        p = doc.add_paragraph(style=style)
        for text, bold in b["runs"]:
            p.add_run(text).bold = True if bold and b["kind"] in ("para", "list") else None
    return doc


def to_docx(src, out):
    """Turn a .docx (copied), .pdf, .txt or .md file into a DOCX the pipeline edits in place."""
    src, out = Path(src), Path(out)
    suffix = src.suffix.lower()
    if suffix == ".docx":
        check_docx(src)
        out.write_bytes(src.read_bytes())
        return out
    if suffix == ".pdf":
        doc = _pdf_to_docx(src)
    elif suffix in (".txt", ".md"):
        doc = docx.Document()
        for para in paragraphs_from_text(_decode(src.read_bytes())):
            doc.add_paragraph(para)
    else:
        raise ValueError(f"unsupported file type: {suffix}")
    doc.save(str(out))
    return out


def _look(run):
    """(key, w:rPr) of a run's formatting, without what does not show: the language and the
    spelling marks, which cut a plain sentence into many runs."""
    look = copy.deepcopy(run._r.rPr) if run._r.rPr is not None else None
    if look is not None:
        for el in look.xpath("./w:lang | ./w:noProof"):
            look.remove(el)
    return (etree.tostring(look, method="c14n") if look is not None and len(look) else b""), look


def _spans(runs):
    """[[key, look, text]] with neighbours of the same look made one."""
    out = []
    for r in runs:
        key, look = _look(r)
        if out and out[-1][0] == key:
            out[-1][2] += r.text
        else:
            out.append([key, look, r.text])
    return out


def _place(text, before, words, after, taken):
    """Where `words` stand in the new text, or None. A piece of a word ("m" and a raised "2") only
    counts next to the rest of that word."""
    left, right = re.search(r"\w+$", before), re.match(r"\w+", after)
    left, right = re.escape(left.group()) if left else "", re.escape(right.group()) if right else ""
    for m in re.finditer(rf"(?<!\w){left}({re.escape(words)}){right}(?!\w)", text):
        if all(m.end(1) <= a or m.start(1) >= b for a, b, _ in taken):
            return m.start(1), m.end(1)
    return None


def _set_text(p, text):
    """New text in the look that most of the paragraph had. Words with a look of their own (a bold
    "Note:", a client's name in italics) keep it where they come back in the new text."""
    runs = p.runs
    if not runs:
        p.add_run(text)
        return
    spans = _spans(runs)
    size = {}
    for key, _, t in spans:
        size[key] = size.get(key, 0) + len(t.strip())
    base = max(size, key=size.get)
    base_look = next(look for key, look, _ in spans if key == base)
    taken = []
    for i, (key, look, t) in enumerate(spans):
        if key != base and t.strip():
            before = "".join(s[2] for s in spans[:i]) + t[:len(t) - len(t.lstrip())]
            after = t[len(t.rstrip()):] + "".join(s[2] for s in spans[i + 1:])
            at = _place(text, before, t.strip(), after, taken)
            if at:
                taken.append((*at, look))
    pieces, pos = [], 0
    for a, b, look in sorted(taken, key=lambda x: x[0]):
        pieces += [(text[pos:a], base_look), (text[a:b], look)]
        pos = b
    pieces.append((text[pos:], base_look))
    last = runs[0]._r
    for piece, look in pieces:
        if not piece:
            continue
        run = p.add_run(piece)
        if look is not None:
            if run._r.rPr is not None:
                run._r.remove(run._r.rPr)
            run._r.insert(0, copy.deepcopy(look))
        last.addnext(run._r)
        last = run._r
    for r in runs:
        r._r.getparent().remove(r._r)


def rebuild(src, replacements, out):
    """Save `src` as `out` with paragraph i's text replaced by replacements[i]."""
    doc = docx.Document(str(src))
    paras = doc.paragraphs
    for i, text in replacements.items():
        _set_text(paras[i], _lead(paras[i].text) + text)
    doc.save(str(out))
