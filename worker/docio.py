"""Customer files in and out.

A block is {"i": paragraph index in the DOCX, "kind": "para" | "keep", "text": str}.
Only "para" blocks are humanized. Headings, titles, captions, short lines,
paragraphs with links or fields, and everything inside tables stay exactly as they are.
"""
import re
from pathlib import Path

import docx
from pypdf import PdfReader

MIN_WORDS = 8
KEEP_STYLES = ("Heading", "Title", "Subtitle", "Caption", "TOC")


def _kind(p):
    style = p.style.name if p.style is not None else ""
    if style.startswith(KEEP_STYLES) or p._p.xpath(".//w:hyperlink | .//w:fldSimple | .//w:instrText"):
        return "keep"
    return "para" if len(p.text.split()) >= MIN_WORDS else "keep"


def extract(path):
    doc = docx.Document(str(path))
    return [{"i": i, "kind": _kind(p), "text": p.text} for i, p in enumerate(doc.paragraphs)]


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
