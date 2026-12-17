"""Shared helpers: split LaTeX or plain prose into paragraphs and sentences."""
import os
import re

# Abbreviations whose period does not end a sentence.
ABBREVIATIONS = {
    "fig", "figs", "eq", "eqs", "sec", "secs", "ref", "refs", "tab", "tabs",
    "e.g", "i.e", "al", "cf", "vs", "no", "nos", "approx", "resp", "ch",
    "vol", "pp", "dr", "mr", "mrs", "ms", "st", "ca", "viz",
}

# Display environments that hold math or layout, never prose to humanize.
MATH_ENVS = r"equation\*?|align\*?|gather\*?|multline\*?|eqnarray\*?|displaymath|math|tabular\*?|verbatim|lstlisting|minted"
MATH_BLOCK = re.compile(
    r"\\begin\{(" + MATH_ENVS + r")\}.*?\\end\{\1\}|\\\[.*?\\\]|\$\$.*?\$\$", re.S
)
# Whole lines that are structure only.
STRUCTURE_LINE = re.compile(
    r"^\s*(\\(part|chapter|section|subsection|subsubsection|paragraph)\*?\{.*|"
    r"\\label\{[^}]*\}\s*|\\(begin|end)\{[^}]*\}(\[[^\]]*\])?\s*|\\includegraphics.*|"
    r"\\input\{.*|\\include\{.*|\\centering\s*|\\(newpage|clearpage|maketitle|noindent)\s*|%.*)$"
)
CAPTION_START = re.compile(r"\\caption\*?\{")


def plain():
    """True when STEALTH_PLAIN=1: plain prose, where $ is money, not LaTeX math."""
    return os.environ.get("STEALTH_PLAIN") == "1"


def caption_text(line):
    """Return the inner text of a \\caption{...} on this line, or None."""
    m = CAPTION_START.search(line)
    if not m:
        return None
    depth, i = 1, m.end()
    while i < len(line) and depth:
        depth += {"{": 1, "}": -1}.get(line[i], 0)
        i += 1
    return line[m.end():i - 1] if depth == 0 else line[m.end():]


def prose_paragraphs(text):
    """Paragraphs of humanizable prose, with math blocks and structure lines removed.

    A paragraph split by a display equation becomes two paragraphs, which is
    what the humanizer should see.
    """
    if not plain():
        text = MATH_BLOCK.sub("\n\n", text)
    paragraphs, current = [], []
    for line in text.splitlines():
        cap = caption_text(line)
        if cap is not None:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            paragraphs.append(cap.strip())
            continue
        if not line.strip() or STRUCTURE_LINE.match(line):
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        current.append(line.strip())
    if current:
        paragraphs.append(" ".join(current))
    return [p for p in (re.sub(r"\s+", " ", p).strip() for p in paragraphs) if p]


def _in_math(text, pos):
    return len(re.findall(r"(?<!\\)\$", text[:pos])) % 2 == 1


def _brace_depth(text, pos):
    return text[:pos].count("{") - text[:pos].count("}")


def sentences(paragraph):
    """Split one paragraph into sentences.

    Returns a list of (sentence, glued) pairs. glued is True when the sentence
    started right after a period with no space ("blocks.Queries"), which is how
    humanizers glue a duplicate sentence onto the previous one.
    """
    out, start = [], 0
    boundary = re.compile(r"[.!?](?:[\"')\]]*)(\s+|(?=[A-Z][a-z]))")
    for m in boundary.finditer(paragraph):
        end = m.end()
        if not plain() and (_in_math(paragraph, m.start()) or _brace_depth(paragraph, m.start()) > 0):
            continue
        before = paragraph[start:m.start() + 1]
        word = re.search(r"([A-Za-z.]+)\.$", before)
        if word and word.group(1).lower().rstrip(".") in ABBREVIATIONS:
            continue
        if re.search(r"(^|\s)[A-Z]\.$", before):  # an initial such as "J."
            continue
        nxt = paragraph[end:end + 1]
        if m.group(1) and nxt and not re.match(r"[A-Z\\$(\[\"'`0-9]", nxt):
            continue
        glued = not m.group(1)
        sent = paragraph[start:m.start() + 1].strip()
        if sent:
            out.append([sent, False])
        if out and glued:
            out.append(None)  # marker: next sentence is glued
        start = end
    tail = paragraph[start:].strip()
    if tail:
        out.append([tail, False])
    result, glue_next = [], False
    for item in out:
        if item is None:
            glue_next = True
            continue
        item[1] = glue_next
        glue_next = False
        result.append(tuple(item))
    return result


def word_count(text):
    return len(re.findall(r"\S+", text))
