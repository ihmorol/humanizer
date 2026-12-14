"""Turn a fused LaTeX section into plain text for an AI detector.

A detector should see what a reader sees in the PDF, not LaTeX commands.
This keeps headings as plain lines and captions as paragraphs, numbers
citations [1], [2] in order of first use, turns \\ref into a number, drops
labels, comments, display equations and tables, and strips inline math to
its letters ("$\\theta_{\\mathrm{ref}}$" becomes "theta_ref").

Usage:
    python to_plain.py work/sec3/round-1/fused.tex [--out work/sec3/round-1/detector.txt]
"""
import argparse
import re
from pathlib import Path

from textparts import MATH_BLOCK, caption_text

HEAD = re.compile(r"^\s*\\(?:part|chapter|section|subsection|subsubsection|paragraph)\*?\{(.*?)\}")
SKIP_ENVS = re.compile(r"\\begin\{(table\*?|tabular\*?|tikzpicture|algorithm\*?)\}.*?\\end\{\1\}", re.S)
SKIP_LINE = re.compile(r"^\s*(\\label\{[^}]*\}|\\(begin|end)\{[^}]*\}(\[[^\]]*\])?|\\includegraphics.*|\\input\{.*|"
                       r"\\include\{.*|\\centering|\\(newpage|clearpage|maketitle|noindent))\s*$")


def inline(text, cites, refs):
    def cite(m):
        nums = []
        for key in m.group(1).split(","):
            key = key.strip()
            cites.setdefault(key, len(cites) + 1)
            nums.append(str(cites[key]))
        return " [" + ", ".join(nums) + "]"

    def ref(m):
        refs.setdefault(m.group(1), len(refs) + 1)
        return str(refs[m.group(1)])

    text = re.sub(r"~?\\cite[a-z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}", cite, text)
    text = re.sub(r"\\(?:eq)?ref\{([^}]*)\}", ref, text)

    def math(m):
        s = m.group(1)
        s = re.sub(r"\\(?:mathrm|mathbf|mathit|text|operatorname)\{([^}]*)\}", r"\1", s)
        s = re.sub(r"\\[,;:! ]", " ", s)
        s = re.sub(r"\\([A-Za-z]+)", r"\1", s)
        return s.replace("{", "").replace("}", "")

    text = re.sub(r"(?<!\\)\$(.+?)(?<!\\)\$", math, text)
    text = re.sub(r"\\(?:emph|textit|textbf|texttt|textrm|textsc|mbox|text)\{([^}]*)\}", r"\1", text)
    text = text.replace("\\%", "%").replace("\\&", "&").replace("\\_", "_").replace("\\,", " ").replace("~", " ")
    text = text.replace("``", '"').replace("''", '"')
    text = re.sub(r"\\[A-Za-z]+\*?", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def to_plain(tex):
    tex = SKIP_ENVS.sub("\n\n", tex)
    # A display equation sits inside a sentence ("the cost is [eq] for the PINN"),
    # so join the text around it, as a reader of the PDF would read on.
    def join(m):
        body = re.sub(r"\\label\{[^}]*\}|\\end\{[^}]*\}|\\\]|\$\$|\s", "", m.group(0))
        return ". " if body.endswith(".") else ", " if body.endswith(",") else " "

    tex = re.sub(r"\n?[ \t]*(?:" + MATH_BLOCK.pattern + r")[ \t]*\n?", join, tex, flags=re.S)
    cites, refs, paras, cur = {}, {}, [], []

    def flush():
        if cur:
            paras.append(inline(" ".join(cur), cites, refs))
            cur.clear()

    for line in tex.splitlines():
        if re.match(r"^\s*%", line):
            continue
        line = re.sub(r"(?<!\\)%.*$", "", line)
        h = HEAD.match(line)
        if h:
            flush()
            paras.append(inline(h.group(1), cites, refs))
            continue
        cap = caption_text(line)
        if cap is not None:
            flush()
            paras.append(inline(cap, cites, refs))
            continue
        if not line.strip() or SKIP_LINE.match(line):
            flush()
            continue
        cur.append(line.strip())
    flush()
    return "\n\n".join(p for p in paras if p) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tex", type=Path)
    ap.add_argument("--out", type=Path, help="default: detector.txt next to the input")
    args = ap.parse_args()
    out = args.out or args.tex.with_name("detector.txt")
    plain = to_plain(args.tex.read_text(encoding="utf-8"))
    out.write_text(plain, encoding="utf-8")
    print(f"{len(plain.split())} words -> {out}")


if __name__ == "__main__":
    main()
