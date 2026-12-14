"""Split an original section into humanizer-sized chunks of prose.

Display math, headings, labels, figure commands and comments are left out,
because the humanizer only damages them and the fusion step restores them from
the original anyway. Captions are kept as prose.

Usage:
    python prepare_chunks.py original.tex --out work/ [--target 900] [--max 1000]

Writes work/chunk_01.txt, chunk_02.txt, ... and work/manifest.json.
"""
import argparse
import json
from pathlib import Path

from textparts import prose_paragraphs, sentences, word_count


def split_long(paragraph, limit):
    """Split one paragraph that is over the limit at sentence boundaries."""
    parts, current = [], []
    for sent, _ in sentences(paragraph):
        if current and word_count(" ".join(current + [sent])) > limit:
            parts.append(" ".join(current))
            current = []
        current.append(sent)
    if current:
        parts.append(" ".join(current))
    return parts


def make_chunks(paragraphs, target, limit):
    pieces = []
    for p in paragraphs:
        pieces.extend(split_long(p, limit) if word_count(p) > limit else [p])
    chunks, current = [], []
    for p in pieces:
        size = word_count("\n\n".join(current))
        if current and (size >= target or size + word_count(p) > limit):
            chunks.append(current)
            current = []
        current.append(p)
    if current:
        # A tiny last chunk humanizes badly; merge it back when it fits.
        if chunks and word_count("\n\n".join(current)) < 150 and \
                word_count("\n\n".join(chunks[-1] + current)) <= limit + 150:
            chunks[-1].extend(current)
        else:
            chunks.append(current)
    return chunks


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--target", type=int, default=900, help="close a chunk once it reaches this many words")
    ap.add_argument("--max", type=int, default=1000, help="never go over this many words (unless one sentence is longer)")
    args = ap.parse_args()

    text = args.original.read_text(encoding="utf-8")
    paragraphs = prose_paragraphs(text)
    if not paragraphs:
        raise SystemExit("No prose found in the input. Is it only equations or structure?")
    chunks = make_chunks(paragraphs, args.target, args.max)

    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {"original": str(args.original), "chunks": []}
    for i, chunk in enumerate(chunks, 1):
        body = "\n\n".join(chunk)
        name = f"chunk_{i:02d}.txt"
        (args.out / name).write_text(body + "\n", encoding="utf-8")
        manifest["chunks"].append({
            "file": name,
            "words": word_count(body),
            "first_words": " ".join(body.split()[:12]),
        })
        print(f"{name}: {word_count(body)} words")
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
