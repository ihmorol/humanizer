"""Align humanized copies against the original, sentence by sentence.

For every original sentence, lists the closest sentence (or pair of
consecutive sentences) from each copy, best first, with warning flags:

  DASH   spaced dash, en dash or em dash in prose
  SEMI   semicolon in prose
  GLUED  glued onto the previous sentence with no space (often a duplicate)
  NUM    numbers differ from the original sentence
  CITE   citation keys or command differ
  MATH   inline math differs or was dropped
  NEW    capitalised word or acronym that never appears in the original
  HARD   word from the hard-words list
  LEN    much shorter or longer than the original sentence
  TERM   a frozen term (--terms) is missing: the copy changed a research
         term, often into a tortured phrase
  BASE   comes from the base copy: the best score the user gave
         (scores.json from split_copies.py), else the most faithful copy

Copies saved by sw_helper.js as vNN.json carry more: StealthWriter's own
link from each output sentence to the original sentence it rewrote, the
detector color of that sentence (green = reads human, red = reads AI) and
its alternative rewrites. With JSON copies every original sentence gets all
of those candidates, green ones first, and these tags:

  HUMAN  shown in a copy and colored green by the V2 detector
  AI     shown in a copy and colored red or amber by the detector
  ALT    an alternative rewrite, never scored on its own
  BASE   comes from the base copy (highest score, fewest red sentences)
  xN     the same sentence came up N times across copies

The top of the report lists the copies by score, so you can start from the
base copy and replace only what must change (fusion-rules.md, section 3a).

The score only ranks candidates. Always judge the meaning yourself.

Usage:
    python align_versions.py original.tex v01.txt v02.txt ... --out alignment.md
    python align_versions.py original.tex work/copies/chunk_01/v*.json --out alignment.md
"""
import argparse
import difflib
import json
import re
from pathlib import Path

from textparts import jailed, plain, prose_paragraphs, sentences

STOP = set("""a an the of to in on at by for with from and or but if then so as is are was were be been
being it its this that these those we our they their there here which who what when where than
also not no all each every both either can could may might will would should must do does did
has have had into over under about between per only just such very more most other same""".split())
NUMBER_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
                "seven": "7", "eight": "8", "nine": "9", "ten": "10"}
CITE = re.compile(r"\\(cite[a-z]*)\*?(?:\[[^\]]*\])*\{([^}]*)\}")
REFLIKE = re.compile(r"\\(?:ref|eqref|label|cite[a-z]*)\*?(?:\[[^\]]*\])*\{[^}]*\}")
INLINE_MATH = re.compile(r"(?<!\\)\$(.+?)(?<!\\)\$")
DASH = re.compile(r"\s[-\u2013\u2014]\s|[\u2013\u2014]")


def strip_math(s):
    return s if plain() else INLINE_MATH.sub(" ", s)


def stem(w):
    for suffix in ("ing", "ed", "es", "s", "ly"):
        if len(w) > len(suffix) + 3 and w.endswith(suffix):
            return w[: -len(suffix)]
    return w


def content_words(s):
    s = REFLIKE.sub(" ", s)
    words = re.findall(r"[a-z0-9]+", s.lower())
    return {stem(NUMBER_WORDS.get(w, w)) for w in words if w not in STOP}


def numbers(s):
    s = REFLIKE.sub(" ", s).lower()
    found = re.findall(r"\d+(?:\.\d+)?", s)
    found += [NUMBER_WORDS[w] for w in re.findall(r"[a-z]+", s) if w in NUMBER_WORDS]
    return sorted(found)


def cites(s):
    return sorted((cmd, tuple(sorted(k.strip() for k in keys.split(",")))) for cmd, keys in CITE.findall(s))


def maths(s):
    return [] if plain() else sorted(re.sub(r"\s+", "", m) for m in INLINE_MATH.findall(s))


def score(orig, cand, pos_gap):
    a, b = orig.lower().split(), cand.lower().split()
    seq = difflib.SequenceMatcher(None, a, b).ratio()
    wa, wb = content_words(orig), content_words(cand)
    jac = len(wa & wb) / len(wa | wb) if wa | wb else 0.0
    return 0.45 * seq + 0.55 * jac - 0.3 * max(0.0, pos_gap - 0.1)


def term_pattern(term):
    body = re.escape(term).replace(r"\ ", r"\s+").replace(r"\-", r"[-\s]")  # "second-order" = "second order"
    return re.compile(r"(?<![A-Za-z0-9-])" + body + r"(?:e?s)?(?![A-Za-z0-9-])", re.I)


def lost_terms(orig, cand, terms):
    """Frozen terms in the original sentence that the candidate no longer has.
    A lost term is how a tortured phrase starts ("finite distinction solver")."""
    return [t for t, pat in terms if pat.search(orig) and not pat.search(cand)]


def flags(orig, cand, glued, original_vocab, hard_words, terms=()):
    out = []
    prose = strip_math(cand)
    lost = lost_terms(orig, cand, terms)
    if lost:
        out.append("TERM:" + ",".join(lost[:3]))
    if DASH.search(prose):
        out.append("DASH")
    if ";" in prose:
        out.append("SEMI")
    if glued:
        out.append("GLUED")
    if numbers(orig) != numbers(cand):
        out.append("NUM")
    if cites(orig) != cites(cand):
        out.append("CITE")
    if maths(orig) != maths(cand):
        out.append("MATH")
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9]*", REFLIKE.sub(" ", prose))
    new = [t for i, t in enumerate(tokens)
           if (t.isupper() and len(t) > 1 or (i > 0 and t[0].isupper()))
           and t.lower() not in original_vocab]
    if new:
        out.append("NEW:" + ",".join(sorted(set(new))[:4]))
    hard = sorted({t.lower() for t in tokens} & hard_words)
    if hard:
        out.append("HARD:" + ",".join(hard[:4]))
    lo, lc = len(orig.split()), len(cand.split())
    if lo and not 0.6 <= lc / lo <= 1.7:
        out.append("LEN")
    return out


def sentence_list(text, lines_are_paragraphs=False):
    """Sentences of a text. Humanizer output puts each paragraph on its own
    line, so for copies a single line break also ends a paragraph."""
    if lines_are_paragraphs:
        text = re.sub(r"\n+", "\n\n", text)
        # Humanizers sometimes pull the full stop inside math: "$c_0.$ Next".
        text = re.sub(r"\.\$(?=\s+[A-Z])", "$.", text)
    items = []
    for p in prose_paragraphs(text):
        items.extend(sentences(p))
    return items


HUMAN_COLORS = {"emerald", "green", "teal", "lime"}
# "...the day.The savings..." inside one shown sentence: a glued duplicate.
GLUED_INSIDE = re.compile(r"[a-z0-9)]\.[A-Z][a-z]")


def json_candidates(path, orig):
    """Candidates per original sentence from a sw_helper.js copy.
    Returns ({orig_index: [(text, tag)]}, full text)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    per = {}
    for entry in data.get("sentences", []):
        src = entry.get("original") or ""
        if not src:
            continue
        best = max(range(len(orig)), key=lambda i: score(orig[i], src, 0))
        if score(orig[best], src, 0) < 0.5:
            continue
        human = entry.get("color") in HUMAN_COLORS
        items = per.setdefault(best, [])
        shown = entry["shown"].strip()
        items.append((shown, "HUMAN" if human else "AI:" + str(entry.get("color"))))
        # The picker lists the shown sentence again as one of its options.
        items.extend((alt, "ALT") for alt in entry.get("alternatives", []) if alt.strip() != shown)
    return per, data.get("text", "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original", type=Path)
    ap.add_argument("versions", type=Path, nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--top", type=int, default=12, help="candidates listed per sentence for JSON copies")
    ap.add_argument("--terms", type=Path, help="freeze list (one term per line): flags candidates that lost a term")
    ap.add_argument("--scores", type=Path,
                    help="scores.json from split_copies.py (default: scores.json next to the copies, if any)")
    ap.add_argument("--hard-words", type=Path, help="default: the skill's references/hard-words.txt")
    args = ap.parse_args()
    score_file = args.scores or args.versions[0].parent / "scores.json"
    args.original, args.out, args.terms, score_file, args.hard_words, *args.versions = jailed(
        args.original, args.out, args.terms, score_file, args.hard_words, *args.versions)
    args.hard_words = args.hard_words or Path(__file__).resolve().parent.parent / "references" / "hard-words.txt"
    terms = []
    if args.terms and args.terms.exists():
        terms = [(t.strip(), term_pattern(t.strip())) for t in args.terms.read_text(encoding="utf-8").splitlines()
                 if t.strip() and not t.startswith("#")]
    user_scores = {}
    if score_file.exists():
        user_scores = json.loads(score_file.read_text(encoding="utf-8"))

    original_text = args.original.read_text(encoding="utf-8")
    orig = [s for s, _ in sentence_list(original_text)]
    if not orig:
        raise SystemExit("No prose sentences found in the original.")
    vocab = set(re.findall(r"[a-z0-9]+", original_text.lower()))
    hard_words = set()
    if args.hard_words.exists():
        hard_words = {w.strip().lower() for w in args.hard_words.read_text(encoding="utf-8").splitlines()
                      if w.strip() and not w.startswith("#")}

    copies = []
    linked = {}
    scored = []
    for path in args.versions:
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".json":
            meta = json.loads(text)
            colors = [e.get("color") for e in meta.get("sentences", [])]
            reds = sum(1 for c in colors if c and c not in HUMAN_COLORS and c != "none")
            pct = (meta.get("score") or {}).get("pct")
            scored.append((pct if pct is not None else -1, -reds, path.stem, len(colors)))
            per, text = json_candidates(path, orig)
            for i, items in per.items():
                linked.setdefault(i, []).extend((t, tag, path.stem) for t, tag in items)
        sents = sentence_list(text, lines_are_paragraphs=True)
        cands = []
        n = max(len(sents), 1)
        for j, (s, glued) in enumerate(sents):
            cands.append((s, glued, j / n))
            if j + 1 < len(sents):
                cands.append((s + " " + sents[j + 1][0], glued, j / n))
        copies.append((path.stem, cands))

    # Best candidate of every copy for every original sentence (text matching).
    ranked_all = []
    for i, o in enumerate(orig):
        pos = i / len(orig)
        ranked = []
        for name, cands in copies:
            if not cands:
                continue
            best = max(cands, key=lambda c: score(o, c[0], abs(pos - c[2])))
            ranked.append((score(o, best[0], abs(pos - best[2])), name, best))
        ranked.sort(reverse=True)
        ranked_all.append(ranked)

    lines = [f"# Alignment: {args.original.name} against {len(copies)} copies", ""]
    base = None
    if scored:
        scored.sort(reverse=True)
        base = scored[0][2]
        lines += ["| Copy | V2 % human | Red sentences |", "|---|---|---|"]
        lines += [f"| {name}{' (base)' if name == base else ''} | {'?' if pct < 0 else pct} | {-neg}/{n} |"
                  for pct, neg, name, n in scored]
        lines.append("")
    elif copies:
        # Pasted copies: the base is the copy with the user's best score, else the
        # copy with the most sentences that match well and carry no hard flag.
        serious = ("NUM", "CITE", "MATH", "NEW", "TERM")
        stats = {name: [0, 0.0] for name, _ in copies}
        for i, ranked in enumerate(ranked_all):
            for sc, name, (text, glued, _) in ranked:
                stats[name][1] += sc / len(orig)
                f = flags(orig[i], text, glued, vocab, hard_words, terms)
                if sc >= 0.45 and not any(x.startswith(serious) for x in f):
                    stats[name][0] += 1
        order = sorted(stats, key=lambda n: (user_scores.get(n, -1), stats[n][0], stats[n][1]), reverse=True)
        base = order[0]
        lines += ["| Copy | Your score | Faithful sentences | Mean match |", "|---|---|---|---|"]
        lines += [f"| {n}{' (base)' if n == base else ''} | {user_scores.get(n, '')} | {stats[n][0]}/{len(orig)} | {stats[n][1]:.2f} |"
                  for n in order]
        lines += ["", "_Faithful: matches well (0.45 or more) with no NUM, CITE, MATH, NEW or TERM flag. Judge meaning yourself._", ""]
    weak = 0
    for i, o in enumerate(orig):
        lines += [f"## S{i + 1}", "", f"**Original:** {o}", ""]
        if i in linked:
            pooled = {}
            for t, tag, name in linked[i]:
                key = re.sub(r"\s+", " ", t.strip())
                if key not in pooled:
                    pooled[key] = {"tags": set(), "copies": []}
                pooled[key]["tags"].add(tag.split(":")[0])
                pooled[key]["copies"].append(name)
            order = sorted(pooled.items(), key=lambda kv: (
                "HUMAN" in kv[1]["tags"], "AI" not in kv[1]["tags"], score(o, kv[0], 0)), reverse=True)
            shown = order[: args.top]
            # Always show the base copy's own sentence, even when it ranks low.
            shown += [kv for kv in order[args.top:] if base in kv[1]["copies"] and "ALT" not in kv[1]["tags"]]
            for text, info in shown:
                f = flags(o, text, False, vocab, hard_words, terms)
                seen = sorted(set(info["copies"]))
                f = (["GLUED"] if GLUED_INSIDE.search(text) else []) + f
                tags = (sorted(info["tags"]) + (["BASE"] if base in seen else [])
                        + ([f"x{len(seen)}"] if len(seen) > 1 else []) + f)
                copies_seen = ",".join(seen)
                lines.append(f"- **{copies_seen}** ({score(o, text, 0):.2f}) `{' '.join(tags)}`: {text}")
            lines += ["", f"_{len(pooled)} distinct candidates from StealthWriter's sentence links, top {min(args.top, len(pooled))} shown._", ""]
            continue
        ranked = ranked_all[i]
        if not ranked or ranked[0][0] < 0.2:
            weak += 1
            lines += ["> WEAK: every candidate scores low. Read the copies around this spot by hand, since a free paraphrase can score low. If none keeps the meaning, keep the original under a NOT HUMANIZED comment.", ""]
        for sc, name, (text, glued, _) in ranked:
            f = (["BASE"] if name == base else []) + flags(o, text, glued, vocab, hard_words, terms)
            tag = f" `{' '.join(f)}`" if f else ""
            lines.append(f"- **{name}** ({sc:.2f}){tag}: {text}")
        lines.append("")

    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(orig)} original sentences, {len(copies)} copies, {weak} weak matches -> {args.out}")


if __name__ == "__main__":
    main()
