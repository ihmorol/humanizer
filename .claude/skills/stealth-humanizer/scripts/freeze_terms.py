"""List the words and phrases to freeze in StealthWriter for one chunk.

StealthWriter's "Freeze Keywords & Phrases" box keeps the listed terms
unchanged. Freezing the research terms stops the humanizer from swapping
them for synonyms, which is how tortured phrases appear ("finite distinction
solver" for "finite difference solver"), and keeps the paper's terminology
the same in every section.

The script proposes, in priority order:

  project   a term from the project list that occurs in this chunk
  term      a phrase of 2 or 3 content words used at least twice in the
            section ("accuracy target", "CPU package", "relative L2 error").
            These matter most: humanizers swap their words for synonyms.
  hyphen    a hyphenated compound ("break-even", "held-out", "per-query")
  acronym   PINN, AMG, L-BFGS, W1b, float64: two capitals, or letters and digits
  name      a capitalised word inside a sentence (Adam, Sobol, Robin)

Terms are ranked by how often the whole section (--context) uses them,
weighted by kind, so a theme term used once in this chunk still ranks.

Every term is a literal piece of the chunk, so it can be pasted into the
freeze box as it is. Only the first --max terms are marked to freeze:
freezing too much stops the humanizer from rewriting and lowers the human
score. Review the list. Drop a generic phrase, add a term the script missed.

Usage:
    python freeze_terms.py chunk_01.txt [--project-terms terms.txt] [--max 20]
                           [--out freeze_01.md] [--save-project terms.txt]
"""
import argparse
import re
from collections import Counter
from pathlib import Path

from textparts import jailed, prose_paragraphs

STOP = set("""a an the of to in on at by for with from and or but if then so as is are was were be been being
it its this that these those we our they their there here which who whom what when where why how than
also not no nor all any each every both either neither can could may might will would shall should must
do does did done has have had having into over under about between per only just such very more most
other same another one two three four five six seven eight nine ten first second third last next new
use used uses using make made makes give gives given take takes taken get gets got show shows shown
see seen find found need needs keep keeps kept add adds added run runs still then thus hence however
also often always never once twice whole part parts way ways case cases time times result results
value values number numbers set sets kind type types point points well like up down out off""".split())
# Capitalised words that are document furniture, not terms.
FURNITURE = {"fig", "figs", "figure", "figures", "table", "tables", "eq", "eqs", "equation", "equations",
             "section", "sections", "appendix", "stage", "chapter", "part", "step", "algorithm"}
GENERIC_HYPHEN = {"so-called", "well-known", "long-term", "short-term", "real-world", "state-of-the-art",
                  "up-to-date", "one-to-one", "trade-off", "trade-offs", "follow-up", "built-in", "high-level",
                  "low-level", "large-scale", "small-scale", "side-by-side", "step-by-step"}
TOKEN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9]))*")


def clean(text):
    """Prose with citations, references and math blanked out, so they don't
    become terms. Blanks keep phrases from spanning a removed piece."""
    text = re.sub(r"~?\\(cite[a-z]*|ref|eqref|label)\*?(\[[^\]]*\])*\{[^}]*\}", " | ", text)
    text = re.sub(r"(?<!\\)\$.+?(?<!\\)\$", " | ", text)
    text = re.sub(r"\\[a-zA-Z]+\*?\{([^{}]*)\}", r"\1", text)  # \emph{x} -> x
    text = re.sub(r"\\[a-zA-Z]+|\\.", " | ", text)
    return text.replace("~", " ")


def is_acronym(tok):
    caps = sum(c.isupper() for c in tok)
    has_digit = any(c.isdigit() for c in tok)
    has_alpha = any(c.isalpha() for c in tok)
    if tok.lower() in FURNITURE or not has_alpha:
        return False
    if has_digit and re.fullmatch(r"\d+-[a-z]+", tok):  # "7-point" is a hyphen term
        return False
    if re.fullmatch(r"\d+(st|nd|rd|th|s)", tok):  # 95th, 1990s
        return False
    return caps >= 2 or (has_digit and has_alpha)


def singular(tok):
    return tok[:-1] if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss") else tok


def candidates(raw):
    """Return {term: (kind, count)} for a text (a chunk or a whole section)."""
    text = clean(" ".join(prose_paragraphs(raw)))
    found = {}
    # Sentences, so we know which capitalised words start a sentence.
    sents = re.split(r"(?<=[.!?])\s+|\s\|\s", text)
    words_by_sent = [TOKEN.findall(s) for s in sents]
    lower_seen = Counter(w for ws in words_by_sent for w in ws if w[0].islower())

    acr, names, hyph = Counter(), Counter(), Counter()
    for ws in words_by_sent:
        for i, w in enumerate(ws):
            if is_acronym(w):
                acr[w] += 1
            elif "-" in w and w.lower() not in GENERIC_HYPHEN and not w[0].isdigit():
                hyph[w.lower() if not any(c.isupper() for c in w[1:]) else w] += 1
            elif (w[0].isupper() and len(w) >= 3 and w.lower() not in FURNITURE
                  and w.lower() not in STOP and (i > 0 or lower_seen[w.lower()] == 0)):
                if i > 0:
                    names[w] += 1

    # Merge plural forms into the singular when both appear ("PINN", "PINNs").
    for counter in (acr, hyph):
        for w in list(counter):
            s = singular(w)
            if s != w and s in counter:
                counter[s] += counter.pop(w)

    grams = Counter()
    for ws in words_by_sent:
        for n in (2, 3):
            for i in range(len(ws) - n + 1):
                g = ws[i:i + n]
                if any(t.lower() in STOP or t.lower() in FURNITURE for t in g):
                    continue
                if g[0][0].isupper() and not is_acronym(g[0]) and i == 0:
                    g = [g[0].lower()] + g[1:]
                grams[" ".join(g[:-1] + [singular(g[-1])])] += 1
    # Keep repeated phrases. Drop a shorter phrase when a longer one covers it as often.
    phrases = {g: c for g, c in grams.items() if c >= 2}
    for g in list(phrases):
        for h, c in phrases.items():
            if h != g and len(h) > len(g) and f" {g} " in f" {h} " and c >= phrases[g]:
                phrases.pop(g, None)
                break

    for w, c in acr.items():
        found[w] = ("acronym", c)
    for g, c in phrases.items():
        found.setdefault(g, ("term", c))
    for w, c in hyph.items():
        if not any(w.lower() in t.lower().split() for t in found):
            found.setdefault(w, ("hyphen", c))
    for w, c in names.items():
        found.setdefault(w, ("name", c))
    return found


def literal(raw, term):
    """The term as it is written in the chunk (first match, any case), or None.
    A plural or a capitalised first word still finds its match."""
    pat = r"(?<![A-Za-z0-9-])" + re.escape(term).replace(r"\ ", r"\s+") + r"(?:e?s)?(?![A-Za-z0-9-])"
    m = re.search(pat, raw, re.I)
    if not m:
        return None
    hit = re.sub(r"\s+", " ", m.group(0))
    # Freeze the stem, so "accuracy target" also protects "accuracy targets".
    return hit[: len(term)] if hit.lower().startswith(term.lower()) else hit


WEIGHT = {"term": 3.0, "hyphen": 2.0, "acronym": 1.5, "name": 1.0}


def count_in(raw, term):
    return len(re.findall(r"(?<![A-Za-z0-9-])" + re.escape(term).replace(r"\ ", r"\s+"), raw, re.I))


def freeze_list(raw, project_terms=(), limit=20, context=None):
    """Return [(term, kind, times in chunk, recommended)] in priority order.

    raw is the chunk. context is the whole section (or paper): terms are found
    and ranked there, then kept only if the chunk contains them."""
    found = candidates(context or raw)
    if context:
        for term, kc in candidates(raw).items():
            found.setdefault(term, kc)
    rows = {}
    for t in project_terms:
        hit = literal(raw, t)
        if hit:
            rows[hit.lower()] = (hit, "project", count_in(raw, t), float("inf"))
    for term, (kind, count) in found.items():
        hit = literal(raw, term)
        if hit and hit.lower() not in rows and not any(hit.lower() in r for r in rows):
            if kind == "term" and count < 2:
                continue
            rows[hit.lower()] = (hit, kind, count_in(raw, hit), WEIGHT[kind] * count)
    # Drop a term whose every use sits inside a longer listed term ("AMG" when
    # the chunk only says "AMG preconditioner"): it would waste a freeze slot.
    for key, (t, k, c, w) in list(rows.items()):
        inside = sum(count_in(raw, o[0]) for ok, o in rows.items()
                     if ok != key and len(ok) > len(key) and re.search(r"\b" + re.escape(key) + r"\b", ok))
        if k != "project" and inside >= c > 0:
            rows.pop(key)
    ordered = sorted(rows.values(), key=lambda r: (-r[3], r[0].lower()))
    return [(t, k, c, i < limit) for i, (t, k, c, _) in enumerate(ordered)]


def render(rows, title="Freeze words", optional=10):
    """A table of the terms to freeze plus a few optional ones, and a paste list."""
    shown = [r for r in rows if r[3]] + [r for r in rows if not r[3]][:optional]
    lines = [f"### {title}", "", "| # | Term | Kind | Times here | Freeze |", "|---|---|---|---|---|"]
    for i, (t, k, c, rec) in enumerate(shown, 1):
        lines.append(f"| {i} | {t} | {k} | {c} | {'yes' if rec else 'optional'} |")
    lines += ["", "Paste into Freeze Keywords & Phrases, one at a time:", "", "```text"]
    lines += [t for t, _, _, rec in rows if rec]
    lines += ["```", ""]
    return "\n".join(lines)


def read_terms(path):
    if not path or not Path(path).exists():
        return []
    return [ln.strip() for ln in Path(path).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]


def save_project(path, rows):
    old = read_terms(path)
    have = {t.lower() for t in old}
    new = [t for t, _, _, rec in rows if rec and t.lower() not in have]
    if new:
        Path(path).write_text("\n".join(old + new) + "\n", encoding="utf-8")
    return new


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("chunk", type=Path)
    ap.add_argument("--project-terms", type=Path, help="one term per line, kept the same across sections")
    ap.add_argument("--max", type=int, default=20, help="how many terms to mark for freezing")
    ap.add_argument("--context", type=Path, help="the whole section or paper, for ranking terms")
    ap.add_argument("--out", type=Path, help="write the table here instead of printing it")
    ap.add_argument("--save-project", type=Path, help="add this chunk's frozen terms to a project list")
    args = ap.parse_args()
    args.chunk, args.project_terms, args.context, args.out, args.save_project = jailed(
        args.chunk, args.project_terms, args.context, args.out, args.save_project)
    raw = args.chunk.read_text(encoding="utf-8")
    context = args.context.read_text(encoding="utf-8") if args.context else None
    rows = freeze_list(raw, read_terms(args.project_terms), args.max, context)
    md = render(rows)
    if args.out:
        args.out.write_text(md, encoding="utf-8")
        print(f"{sum(r[3] for r in rows)} terms to freeze, {len(rows)} candidates -> {args.out}")
    else:
        print(md)
    if args.save_project:
        added = save_project(args.save_project, rows)
        print(f"{len(added)} new terms added to {args.save_project}")


if __name__ == "__main__":
    main()
