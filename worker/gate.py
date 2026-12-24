"""The deterministic gate: every fusion is checked here before a StealthWriter scan is
spent on it (G5.4, G7.2). Plain code, so the quality floor is the same whatever engine
wrote the text (C6).

Errors (the text is rejected):
  contract   the paragraph count differs from the chunk (G7.1)
  number     a number of the original paragraph is missing, or a new one appears (G6.1)
  term       a freeze term of the original paragraph is gone (G6.1)
  dash       a spaced dash, an en dash or an em dash (G6.4)
  semicolon  a semicolon (G6.4)
  new_name   a capitalised name or acronym that is not in the original. Copies invent
             names too, so a copy is no proof (G6.1)
  source     a sentence more than `max_edit_words` words away from every copy sentence
             and alternative, or for a short sentence more than half its words: the
             engine wrote it (G6.2)
Warnings (the text passes, the operator checks it):
  not_humanized  a paragraph or sentence kept exactly as the original (G6.2). It skips
                 the other checks: it is the customer's own text.

A finding's detail names a sentence number or one token, never a whole sentence: the
findings go into logs and the engine's retry prompt (G2.2).
"""
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from align_versions import DASH, term_pattern
from textparts import sentences

# Number words, as digits. "one", "first" and "second" are left out on their own: in
# prose they are mostly not counts ("one of our clients", "a second supplier"). They
# count inside a compound such as "twenty-one".
UNITS = {w: i for i, w in enumerate("one two three four five six seven eight nine".split(), 1)}
TEENS = {w: i for i, w in enumerate(
    "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 10)}
TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
UNIT_ORDINALS = {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth".split(), 1)}
ORDINALS = {**{w: i for i, w in enumerate(
    "tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth "
    "nineteenth".split(), 10)},
    **{w: 10 * i for i, w in enumerate(
        "twentieth thirtieth fortieth fiftieth sixtieth seventieth eightieth ninetieth".split(), 2)}}
ALONE = {**{w: n for w, n in UNITS.items() if w != "one"}, **TEENS, **TENS,
         **{w: n for w, n in UNIT_ORDINALS.items() if w not in ("first", "second")}, **ORDINALS}
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


@dataclass
class Finding:
    para: int    # 0-based paragraph; -1 for the whole chunk
    rule: str    # contract | number | term | dash | semicolon | new_name | source | not_humanized
    detail: str  # short: a sentence number or one token, never customer sentences


@dataclass
class Report:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.errors

    def to_dict(self):
        return {"ok": self.ok, "errors": [asdict(f) for f in self.errors],
                "warnings": [asdict(f) for f in self.warnings]}

    def text(self):
        """One line per finding, for the operator and for an engine's retry prompt."""
        def line(f):
            where = "the whole chunk" if f.para < 0 else f"paragraph {f.para + 1}"
            return f"- {where}, {f.rule}: {f.detail}"
        return "\n".join(line(f) for f in self.errors + self.warnings)


def _plain(text):
    return THOUSANDS.sub("", text)


def _word_numbers(text):
    out, tokens, i = [], re.findall(r"[a-z]+", text.lower()), 0
    while i < len(tokens):
        w = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if w in TENS and (nxt in UNITS or nxt in UNIT_ORDINALS):  # twenty-five, twenty-first
            out.append(str(TENS[w] + UNITS.get(nxt, UNIT_ORDINALS.get(nxt, 0))))
            i += 2
            continue
        if w in ALONE:
            out.append(str(ALONE[w]))
        i += 1
    return out


def numbers(text):
    """Digits (thousands separators removed; 3rd and Q3 give 3) and number words, as digits."""
    found = [n.rstrip(",").replace(",", "") for n in NUMBER.findall(text)]
    return Counter(found + _word_numbers(text))


def words(text):
    return tuple(re.findall(r"[a-z0-9]+", _plain(text).lower()))


def split(paragraph):
    return [s for s, _ in sentences(paragraph)]


def _distance(a, b, limit):
    """Word-level edit distance of a and b, or limit + 1 when it is over the limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, wa in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, wb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (wa != wb))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return min(prev[-1], limit + 1)


class Sources:
    """Every sentence the copies offer: their text, the shown sentences and the alternatives."""

    def __init__(self, copies):
        texts = []
        for c in copies:
            texts += [p for p in re.split(r"\n+", c.get("text") or "") if p.strip()]
            for s in c.get("sentences") or []:
                texts += [s.get("shown") or "", *(s.get("alternatives") or [])]
        pool = set()
        for t in texts:
            pool.add(words(t))
            pool.update(words(s) for s in split(t.strip()))
        self.by_len = {}
        for w in pool:
            if w:
                self.by_len.setdefault(len(w), []).append((w, Counter(w)))

    def near(self, sent, limit):
        """True when some copy sentence is within `limit` edited words of sent, and within
        half the words of a short sentence: a 2-word sentence is 2 edits from almost any
        other 2-word sentence."""
        limit = min(limit, len(sent) // 2)
        bag = Counter(sent)
        for n in range(len(sent) - limit, len(sent) + limit + 1):
            for cand, cbag in self.by_len.get(n, ()):
                if max(n, len(sent)) - sum((bag & cbag).values()) > limit:
                    continue  # a lower bound of the distance is already over the limit
                if _distance(sent, cand, limit) <= limit:
                    return True
        return False

    def fewest_edits(self, sent):
        """The fewest edited words between sent and any copy sentence or alternative (the
        parity eval's edit measure). Candidates closest in length come first, and the bag
        bound skips the ones that cannot beat the best so far."""
        bag, best = Counter(sent), None
        for n in sorted(self.by_len, key=lambda n: abs(n - len(sent))):
            if best is not None and abs(n - len(sent)) >= best:
                break
            for cand, cbag in self.by_len[n]:
                longest = max(n, len(sent))
                if best is not None and longest - sum((bag & cbag).values()) >= best:
                    continue
                limit = longest if best is None else best - 1
                d = _distance(sent, cand, limit)
                if d <= limit:
                    best = d
                if best == 0:
                    return 0
        return len(sent) if best is None else best


def _names(sentence):
    """Capitalised words after the first, and acronyms anywhere."""
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9]*", sentence)
    return [t for i, t in enumerate(tokens) if (t.isupper() and len(t) > 1) or (i > 0 and t[0].isupper())]


def check(original, fused, copies, terms, max_edit_words=3):
    """Check fused paragraphs against the original chunk's paragraphs, the StealthWriter
    copies (loaded v*.json: text, sentences[].shown, sentences[].alternatives) and the
    freeze terms. Returns a Report; report.ok is False when the text must be rejected."""
    report = Report()
    if len(fused) != len(original):
        report.errors.append(Finding(-1, "contract", f"{len(fused)} paragraphs, expected {len(original)}"))
        return report
    sources = Sources(copies)
    vocab = {w.lower() for p in original for w in re.findall(r"[A-Za-z][A-Za-z0-9]*", p)}
    patterns = [(t, term_pattern(t)) for t in terms if t.strip()]
    for k, (orig, text) in enumerate(zip(original, fused)):
        if " ".join(text.split()) == " ".join(orig.split()):
            report.warnings.append(Finding(k, "not_humanized", "the paragraph is the original"))
            continue
        want, have = numbers(orig), numbers(text)
        for n in sorted((want - have).elements()):
            report.errors.append(Finding(k, "number", f"{n} is missing"))
        for n in sorted((have - want).elements()):
            report.errors.append(Finding(k, "number", f"{n} is new"))
        for term, pat in patterns:
            if pat.search(orig) and not pat.search(text):
                report.errors.append(Finding(k, "term", f"{term} is missing"))
        kept_text = {" ".join(s.split()) for s in split(orig)}
        kept = {words(s) for s in split(orig)}
        for i, sent in enumerate(split(text), 1):
            if " ".join(sent.split()) in kept_text:  # the same rule as a kept paragraph
                report.warnings.append(Finding(k, "not_humanized", f"S{i} is the original sentence"))
                continue
            if DASH.search(sent):
                report.errors.append(Finding(k, "dash", f"S{i} has a spaced dash, en dash or em dash"))
            if ";" in sent:
                report.errors.append(Finding(k, "semicolon", f"S{i} has a semicolon"))
            for name in dict.fromkeys(_names(sent)):
                if name.lower() not in vocab:
                    report.errors.append(Finding(k, "new_name", f"S{i}: {name}"))
            w = words(sent)
            if sources.near(w, max_edit_words):
                continue
            if w in kept:
                report.warnings.append(Finding(k, "not_humanized", f"S{i} is the original sentence"))
            else:
                report.errors.append(Finding(
                    k, "source", f"S{i} is more than {max_edit_words} words away from every copy sentence"))
    return report
