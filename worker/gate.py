"""The deterministic gate: every fusion is checked here before a StealthWriter scan is
spent on it (G5.4, G7.2). Plain code, so the quality floor is the same whatever engine
wrote the text (C6). What counts as the same amount or name is in worker/meaning.py.

Errors (the text is rejected):
  contract   the paragraph count differs from the chunk (G7.1)
  number     a number of the original paragraph is missing, or a new one appears. The size
             counts: 5 million is not 5 billion (G6.1)
  unit       a number lost its unit or got another one: 12% and 12, $5 and ৳5 (G6.1)
  direction  a number that went up goes down, or "at least" became "at most" (G6.1)
  term       a freeze term of the original paragraph is gone (G6.1)
  name       a name or acronym of the original paragraph is gone (G6.1)
  new_name   a name or acronym that is not in the original. Copies invent names too, so a
             copy is no proof (G6.1)
  dash       a spaced dash, an en dash or an em dash (G6.4)
  semicolon  a semicolon (G6.4)
  source     a sentence more than `max_edit_words` words away from every copy sentence
             and alternative, or for a short sentence more than half its words: the
             engine wrote it (G6.2)
Warnings (the text passes, the operator checks it):
  not_humanized  a paragraph or sentence kept exactly as the original (G6.2). It skips
                 the other checks: it is the customer's own text.
  negation       a "not" went away or came in, with no word that says the same.
  direction      words without a number turned from up to down.
  unit           a number got a unit that the original does not write.

A finding's detail names a sentence number or one token, never a whole sentence: the
findings go into logs and the engine's retry prompt (G2.2).
"""
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from align_versions import DASH, term_pattern
from textparts import sentences

from worker import meaning

THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


@dataclass
class Finding:
    para: int    # 0-based paragraph; -1 for the whole chunk
    rule: str    # one of the rules above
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


def _copy_texts(copies):
    """Every text the copies hold: the paragraphs, the shown sentences and the alternatives."""
    texts = []
    for c in copies:
        texts += [p for p in re.split(r"\n+", c.get("text") or "") if p.strip()]
        for s in c.get("sentences") or []:
            texts += [s.get("shown") or "", *(s.get("alternatives") or [])]
    return texts


class Sources:
    """Every sentence the copies offer: their text, the shown sentences and the alternatives."""

    def __init__(self, copies):
        pool = set()
        for t in _copy_texts(copies):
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


def _check_meaning(report, k, orig, text, seen):
    """The amounts, the names, the direction and the "not" of paragraph k."""
    pairs = meaning.pair(meaning.numbers(orig), meaning.numbers(text))
    for n in pairs.missing:
        report.errors.append(Finding(k, "number", f"{n.shown} is missing"))
    for n in pairs.new:
        report.errors.append(Finding(k, "number", f"{n.shown} is new"))
    for a, b in pairs.same:
        kind, detail = meaning.unit_change(a, b) or (None, None)
        if kind:
            (report.warnings if kind == "new" else report.errors).append(Finding(k, "unit", detail))
    turned = meaning.turned(orig, text, split)
    for detail in turned:
        report.errors.append(Finding(k, "direction", detail))
    if not turned and meaning.direction_flip(orig, text):
        report.warnings.append(Finding(k, "direction", "up and down may have changed places"))
    change = meaning.negation_change(orig, text)
    if change:
        report.warnings.append(Finding(k, "negation", 'a "not" was lost' if change == "lost" else 'a "not" is new'))
    have = meaning.text_words(text)
    for name in dict.fromkeys(n for s in split(orig) for n in meaning.names(s, seen)):
        if not meaning.has_name(name, have):
            report.errors.append(Finding(k, "name", f"{name} is missing"))


def check(original, fused, copies, terms, max_edit_words=3):
    """Check fused paragraphs against the original chunk's paragraphs, the StealthWriter
    copies (loaded v*.json: text, sentences[].shown, sentences[].alternatives) and the
    freeze terms. Returns a Report; report.ok is False when the text must be rejected."""
    report = Report()
    if len(fused) != len(original):
        report.errors.append(Finding(-1, "contract", f"{len(fused)} paragraphs, expected {len(original)}"))
        return report
    sources = Sources(copies)
    seen = meaning.Words([*original, *_copy_texts(copies)], split)
    vocab = {w for p in original for w in meaning.text_words(p)}
    patterns = [(t, term_pattern(t)) for t in terms if t.strip()]
    for k, (orig, text) in enumerate(zip(original, fused)):
        if " ".join(text.split()) == " ".join(orig.split()):
            report.warnings.append(Finding(k, "not_humanized", "the paragraph is the original"))
            continue
        _check_meaning(report, k, orig, text, seen)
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
            for name in meaning.names(sent, seen):
                if not meaning.has_name(name, vocab):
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
