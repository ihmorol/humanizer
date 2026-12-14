"""Customer files in and out.

A block is {"i": paragraph index in the DOCX, "kind": "para" | "keep", "text": str}.
Only "para" blocks are humanized. Headings, titles, captions, short lines,
paragraphs with links or fields, and everything inside tables stay exactly as they are.
"""
import docx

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
