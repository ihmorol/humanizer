"""Split pasted humanized copies into one file per copy.

Reads text with a header line before each copy and writes v01.txt, v02.txt,
and so on, plus scores.json when a header carries a score. Headers can look
like any of these (case does not matter):

  V1        V 1:      Version 1       Humanized version 2:     Copy 3
  ### V4    **V5**    V6 92%          V7 (88% human)           Draft 8

Lines starting with # that are not headers are ignored, so the copies.txt
template from start_segment.py can be filled in as it is. Empty copies are
skipped.

Usage:
    python split_copies.py work/sec3/chunk_01/copies.txt [--out work/sec3/chunk_01]
"""
import argparse
import json
import re
from pathlib import Path

HEADER = re.compile(
    r"^\s*[#*>_\s]*(?:humani[sz]ed?\s+)?(?:v|version|copy|draft)\s*[-_#.:]?\s*(\d{1,2})\b"
    r"[\s*:.)_]*(?:[(\[:-]?\s*(\d{1,3}(?:\.\d+)?)\s*%\s*(?:human)?\s*[)\]]?)?[\s*:._]*$",
    re.I,
)


def split(text):
    """Return ({number: copy text}, {number: score})."""
    copies, scores, current, buf = {}, {}, None, []

    def close():
        if current is not None:
            body = "\n".join(buf).strip()
            if body:
                copies[current] = re.sub(r"\n{3,}", "\n\n", body)

    for line in text.splitlines():
        m = HEADER.match(line)
        if m:
            close()
            current, buf = int(m.group(1)), []
            if m.group(2):
                scores[current] = float(m.group(2))
            continue
        if line.lstrip().startswith("#"):
            continue
        if current is not None:
            buf.append(line.rstrip())
    close()
    return copies, scores


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pasted", type=Path)
    ap.add_argument("--out", type=Path, help="default: the folder of the pasted file")
    args = ap.parse_args()
    out = args.out or args.pasted.parent
    copies, scores = split(args.pasted.read_text(encoding="utf-8"))
    if not copies:
        raise SystemExit("No copies found. Put a line such as 'V1' before each copy.")
    out.mkdir(parents=True, exist_ok=True)
    for n, body in sorted(copies.items()):
        (out / f"v{n:02d}.txt").write_text(body + "\n", encoding="utf-8")
    if scores:
        (out / "scores.json").write_text(json.dumps({f"v{n:02d}": s for n, s in sorted(scores.items())}, indent=1),
                                         encoding="utf-8")
    words = ", ".join(f"v{n:02d} {len(b.split())}w" + (f" {scores[n]:g}%" if n in scores else "")
                      for n, b in sorted(copies.items()))
    print(f"{len(copies)} copies -> {out}: {words}")


if __name__ == "__main__":
    main()
