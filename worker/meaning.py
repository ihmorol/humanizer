"""What a rewrite may not change: amounts with their size and unit, names, the direction of a
change, and a "not" (G6.1). Plain code for the gate, no model in it.

The checks compare a paragraph with its original, never with a copy: StealthWriter turns
"5 million" into "5 billion" and "fell" into "rose" too. They are strict on amounts and names,
because the original sentence is always a safe way out. Where a word can mean more than one
thing ("up to", "set up", "over 5 years"), they make no claim.
"""
import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

# ---------------------------------------------------------------- words that hold a number

UNITS = {w: i for i, w in enumerate("one two three four five six seven eight nine".split(), 1)}
TEENS = {w: i for i, w in enumerate(
    "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 10)}
TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
UNIT_ORDINALS = {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth".split(), 1)}
ORDINALS = {**UNIT_ORDINALS, **{w: i for i, w in enumerate(
    "tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth "
    "nineteenth".split(), 10)},
    **{w: 10 * i for i, w in enumerate(
        "twentieth thirtieth fortieth fiftieth sixtieth seventieth eightieth ninetieth".split(), 2)}}
CARDINALS = {**UNITS, **TEENS, **TENS}
# In prose these are mostly not counts ("one of our clients", "a second supplier"), so they
# may come and go. They still stand for a "1" or a "2nd" on the other side.
OPTIONAL = {"one", "first", "second", "double", "doubled", "doubles", "doubling", "twofold"}
SIZES = {"dozen": 12, "hundred": 100, "thousand": 10 ** 3, "lakh": 10 ** 5, "lac": 10 ** 5, "million": 10 ** 6,
         "crore": 10 ** 7, "billion": 10 ** 9, "trillion": 10 ** 12}
FOLDS = {"twice": 2, "thrice": 3, "double": 2, "doubled": 2, "doubles": 2, "doubling": 2, "twofold": 2}
SHORT_SIZES = {"k": 10 ** 3, "mn": 10 ** 6, "mln": 10 ** 6, "bn": 10 ** 9, "cr": 10 ** 7, "tn": 10 ** 12}

# ---------------------------------------------------------------- units

SIGNS = {"us$": "$", "a$": "A$", "c$": "C$", "s$": "S$", "hk$": "HK$", "nz$": "NZ$", "$": "$", "€": "€", "£": "£",
         "৳": "৳", "₹": "₹", "¥": "¥", "usd": "$", "eur": "€", "gbp": "£", "bdt": "৳", "tk": "৳", "tk.": "৳",
         "inr": "₹", "rs": "₹", "rs.": "₹", "jpy": "¥", "aud": "A$", "cad": "C$", "sgd": "S$", "aed": "AED",
         "sar": "SAR", "chf": "CHF", "cny": "CNY", "rmb": "CNY", "myr": "MYR", "qar": "QAR"}
_UNIT_WORDS = """
$: usd dollar dollars
€: eur euro euros
£: gbp pound pounds lb lbs
৳: bdt tk taka
₹: inr rupee rupees
¥: jpy yen
A$: aud
C$: cad
S$: sgd
AED: aed dirham dirhams
SAR: sar riyal riyals
CHF: chf
CNY: cny rmb yuan
%: % percent pct
point: ppt
bp: bps
sec: second seconds sec secs
min: minute minutes min mins
hour: hour hours hr hrs
day: day days
workday: workday workdays
week: week weeks wk wks
month: month months
quarter: quarters
year: year years yr yrs
decade: decade decades
am: am
pm: pm
mm: mm millimetre millimetres millimeter millimeters
cm: cm centimetre centimetres centimeter centimeters
metre: metre metres meter meters
km: km kms kilometre kilometres kilometer kilometers
inch: inch inches
foot: foot feet ft
yard: yard yards
mile: mile miles
sq foot: sqfoot sqft sft
sq metre: sqmetre sqm
sq km: sqkm
acre: acre acres
hectare: hectare hectares
mg: mg
gram: gram grams
kg: kg kgs kilo kilos kilogram kilograms
tonne: tonne tonnes ton tons
oz: oz ounce ounces
litre: litre litres liter liters
ml: ml
MB: mb megabyte megabytes
GB: gb gigabyte gigabytes
TB: tb terabyte terabytes
kW: kw kilowatt kilowatts
MW: mw megawatt megawatts
kWh: kwh
MWh: mwh
degree: degree degrees °
times: times x
"""
UNIT = {w: name.strip() for name, ws in (ln.split(":") for ln in _UNIT_WORDS.strip().splitlines()) for w in ws.split()}
# Two words that are one unit, made one word before the text is read.
JOINED = [(re.compile(p, re.I), r) for p, r in (
    (r"\b([ap])\.\s?m\b\.?", r"\1m"), (r"\bper cent\b", "percent"), (r"\b(?:percentage|percent|pct)[\s-]points?\b", "ppt"),
    (r"\bbasis[\s-]points?\b", "bps"), (r"\b(?:working|business)[\s-]day(s?)\b", r"workday\1"),
    (r"\b(?:square|sq\.?)[\s-]*(?:feet|foot|ft)\b", "sqft"), (r"\b(?:square|sq\.?)[\s-]*(?:met(?:re|er)s?|m)\b", "sqm"),
    (r"\b(?:square|sq\.?)[\s-]*(?:kilomet(?:re|er)s?|km)\b", "sqkm"), (r"\bm²", "sqm"), (r"\bkm²", "sqkm"), (r"\bft²", "sqft"))]
# Words that may stand between a number and its unit: "17 full days".
BETWEEN = set("full whole calendar consecutive straight entire long short more extra additional further "
              "total net paid complete successive".split())
# Words that join two numbers of one kind: "17 to 9 days", "30, 40 and 30%".
LINKS = set("to and or through until , - / & by from".split())
MONTHS = set("january february march april may june july august september october november december "
             "jan feb mar apr jun jul aug sep sept oct nov dec".split())

SIGN = "|".join(sorted((re.escape(s) for s in SIGNS), key=len, reverse=True))
TOKEN = re.compile(
    r"(?P<time>\d{1,2}:\d{2}(?!\d))"
    r"|(?P<num>\d{1,3}(?:,\d{2,3})*,\d{3}(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?)"
    rf"|(?P<sign>(?<![^\W\d_])(?:{SIGN})(?![^\W\d_]))"
    r"|(?P<word>[^\W\d_]+(?:['’][^\W\d_]+)*)"
    r"|(?P<mark>[^\w\s])", re.I)


@dataclass
class Num:
    shown: str               # as the text writes it, for a finding
    value: object            # Decimal, or the digits when they are a code ("01712", "3.10")
    unit: str = None
    at: int = 0              # the first token
    end: int = 0             # the token after the number and its unit
    optional: bool = False   # "one", "first": need not come back
    alts: list = field(default_factory=list)  # (value, unit) another reading: "18.9 and 19.6 million"
    near: tuple = ()         # units a few words further on: "two strong years"

    def readings(self):
        return [(self.value, self.unit), *self.alts]


def _join(text):
    for pattern, joined in JOINED:
        text = pattern.sub(joined, text)
    return text


def _tokens(text):
    """[(kind, text, glued to the token before it)]"""
    out, last = [], None
    for m in TOKEN.finditer(_join(text)):
        out.append((m.lastgroup, m.group(), m.start() == last))
        last = m.end()
    return out


def _is(tokens, i, *kinds):
    return 0 <= i < len(tokens) and tokens[i][0] in kinds


def _low(tokens, i):
    return tokens[i][1].lower().replace("’", "'") if 0 <= i < len(tokens) else ""


def _digits(text):
    """The value of digits. A code keeps its digits: a leading zero in a longer number (a phone
    number), and is told apart from a plain amount."""
    plain = text.replace(",", "")
    if re.fullmatch(r"0\d{2,}", plain):
        return plain
    return Decimal(plain)


def _word_number(tokens, i):
    """(value, next token, ordinal) of a number in words at token i, or None:
    two hundred and fifty, twenty-one, a million, half a million, a dozen."""
    def word(j):
        return _low(tokens, j) if _is(tokens, j, "word") else ""

    def skip(j):  # the hyphen in twenty-one
        return j + 1 if _is(tokens, j, "mark") and tokens[j][1] == "-" and tokens[j][2] else j

    j, total, current, seen = i, Decimal(0), None, False
    if word(j) == "half" and word(j + 1) in ("a", "an") and SIZES.get(word(j + 2), 0) >= 1000:
        return Decimal(SIZES[word(j + 2)]) / 2, j + 3, False
    if word(j) in ("a", "an") and word(j + 1) in SIZES:
        current, j = Decimal(1), j + 1
    elif word(j) not in CARDINALS and word(j) not in ORDINALS:
        return None
    while True:
        w = word(j)
        if w in TENS and current in (None, 0) or w in TENS and current is not None and current % 100 == 0:
            nxt = word(skip(j + 1))
            current, seen, j = (current or 0) + TENS[w], True, j + 1
            if nxt in UNITS:
                current, j = current + UNITS[nxt], skip(j) + 1
            elif nxt in UNIT_ORDINALS:
                return total + current + UNIT_ORDINALS[nxt], skip(j) + 1, True
        elif w in CARDINALS and (current is None or current and current % 100 == 0):
            current, seen, j = (current or 0) + CARDINALS[w], True, j + 1
        elif w in ORDINALS and (current is None or current and current % 100 == 0):
            return total + (current or 0) + ORDINALS[w], j + 1, True
        elif w in SIZES and current is not None and SIZES[w] < 1000:
            current, seen, j = current * SIZES[w], True, j + 1
        elif w in SIZES and current is not None and (not total or SIZES[w] < total):
            total, current, seen, j = total + current * SIZES[w], None, True, j + 1
        elif w == "and" and seen and (current and current % 100 == 0 or current is None and total) and \
                (word(j + 1) in CARDINALS or word(j + 1) in ORDINALS):
            j += 1
        else:
            return total + (current or 0), j, False


def _unit_after(tokens, j):
    """(unit, next token) behind the number that ends at token j: 17 days, 14-week, 17 full days, 12%."""
    k = j + 1 if _is(tokens, j, "mark") and tokens[j][1] in "-+" and tokens[j][2] else j
    for skipped in range(3):
        w = _low(tokens, k)
        if w.replace("'", "") in UNIT and not (w == "x" and not tokens[k][2]):
            return UNIT[w.replace("'", "")], k + 1
        if w.endswith("'s") and w[:-2] in UNIT:  # 30 day's notice
            return UNIT[w[:-2]], k + 1
        if not _is(tokens, k, "word") or w not in BETWEEN:
            break
        k += 1
    return None, j


def _units_near(tokens, j):
    """The units in the next three words after token j, up to the next number."""
    found = []
    for k in range(j, min(j + 4, len(tokens))):
        if _is(tokens, k, "num", "time", "sign") or _low(tokens, k) in CARDINALS or _low(tokens, k) in CLAUSE:
            break
        if _low(tokens, k) in UNIT:
            found.append(UNIT[_low(tokens, k)])
    return tuple(found)


def _size_after(tokens, j, money):
    """(size, next token, other reading) behind digits: 5 million, 5M, 5 lakh, 5bn. "5m" without a
    currency is five million or five metres."""
    w = _low(tokens, j)
    if not _is(tokens, j, "word"):
        return 1, j, None
    if w in SIZES:
        return SIZES[w], j + 1, None
    if w in SHORT_SIZES and (tokens[j][2] or money):
        return SHORT_SIZES[w], j + 1, None
    if w == "m" and (money or tokens[j][2] and tokens[j][1] == "M"):
        return SIZES["million"], j + 1, None
    if w == "m":
        return 1, j + 1, SIZES["million"]
    if w == "b" and tokens[j][1] == "B" and tokens[j][2]:
        return SIZES["billion"], j + 1, None
    return 1, j, None


def _clock(shown, unit):
    """6:00 pm, 6 pm and 18:00 are one time."""
    hour, minute = (int(x) for x in shown.split(":"))
    if unit is None and 12 < hour < 24:
        hour, unit = hour - 12, "pm"
    return (Decimal(hour) if not minute else f"{hour}:{minute:02}"), unit


def _numbers(tokens):
    found, i = [], 0
    while i < len(tokens):
        kind, shown, glued = tokens[i]
        at, currency, minus = i, None, False
        if kind in ("sign", "mark"):  # $5, -5, -$5, $-5
            j = i
            for _ in range(2):
                if _is(tokens, j, "sign") and currency is None:
                    currency, j = SIGNS[_low(tokens, j)], j + 1
                elif _is(tokens, j, "mark") and tokens[j][1] in "-−" and not minus and \
                        (j > at or j == 0 or not tokens[j][2]) and j + 1 < len(tokens) and tokens[j + 1][2]:
                    minus, j = True, j + 1
            if j == i or not (_is(tokens, j, "num") or currency and _word_number(tokens, j)):
                i += 1
                continue
            i = j
            kind, shown, glued = tokens[i]
        if kind in ("num", "time"):
            ordinal = _is(tokens, i + 1, "word") and tokens[i + 1][2] and _low(tokens, i + 1) in ("st", "nd", "rd", "th")
            if kind == "time":
                unit, end = _unit_after(tokens, i + 1)
                value, unit = _clock(shown, unit if unit in ("am", "pm") else None)
                found.append(Num(shown, value, unit, at, end))
            elif ordinal:
                found.append(Num(shown + _low(tokens, i + 1), _digits(shown), None, at, i + 2))
            else:
                value, end, other = _digits(shown), i + 1, None
                size = 1
                if isinstance(value, Decimal):
                    size, end, other = _size_after(tokens, end, currency)
                    if size != 1:
                        shown, value = f"{shown} {tokens[end - 1][1]}" if not tokens[end - 1][2] else shown + tokens[end - 1][1], value * size
                        while _is(tokens, end, "num") and SIZES.get(_low(tokens, end + 1), size) < size and \
                                isinstance(_digits(tokens[end][1]), Decimal):  # 5 crore 20 lakh
                            size = SIZES[_low(tokens, end + 1)]
                            value += _digits(tokens[end][1]) * size
                            shown, end = f"{shown} {tokens[end][1]} {tokens[end + 1][1]}", end + 2
                unit, end = (currency, end) if currency else _unit_after(tokens, end)
                alts = []
                if other:
                    alts, unit = [(value * other, unit)], unit or "metre"
                if isinstance(value, Decimal) and size == 1 and unit is None and "." in shown:
                    value = shown.replace(",", "")  # Section 3.10 is not Section 3.1
                if minus and isinstance(value, Decimal):
                    value = -value
                found.append(Num(("-" if minus else "") + shown, value, unit, at, end, alts=alts))
            i = found[-1].end
            continue
        if kind == "word" and shown.lower() in FOLDS:  # "twice" is "two times"
            found.append(Num(shown, Decimal(FOLDS[shown.lower()]), "times", at, i + 1, shown.lower() in OPTIONAL))
        elif kind == "word":
            got = _word_number(tokens, i)
            if got:
                value, end, ordinal = got
                shown = " ".join(t[1] for t in tokens[i:end] if t[1] != "-")
                unit, stop = (currency, end) if currency else (None, end) if ordinal else _unit_after(tokens, end)
                found.append(Num(shown, value, unit, at, stop, optional=shown.lower() in OPTIONAL))
                i = max(stop, i + 1)
                continue
        i += 1
    for n in found:
        if n.unit in TIME_UNITS and n.shown.isdigit() and 1900 <= n.value <= 2100:
            n.unit = None  # "the 2026 year-end audit"
        if n.unit is None:
            n.near = _units_near(tokens, n.end)
    _share(tokens, found)
    return found


def _share(tokens, found):
    """17 to 9 days, $18.9 and $19.6 million, 30, 40 and 30%: the size and the unit of one number
    may be written at the next one only, a currency at the one before."""
    for a, b in reversed(list(zip(found, found[1:]))):
        # A currency belongs to the number, so what stands between them is links only.
        if not all(_low(tokens, i) in LINKS for i in range(a.end, b.at)) or a.end == b.at:
            continue
        for value, unit in [*b.readings(), *([(b.value, "am")] if b.unit == "pm" else [])]:  # "9 to 5 pm"
            size = _size_of(b, value)
            if a.unit is None or a.unit == unit:
                a.alts.append((a.value, a.unit or unit))
                if size != 1 and isinstance(a.value, Decimal) and abs(a.value) < 1000:
                    a.alts.append((a.value * size, a.unit or unit))
    for a, b in zip(found, found[1:]):
        if a.unit in CURRENCIES and b.unit is None and a.end < b.at and \
                all(_low(tokens, i) in LINKS for i in range(a.end, b.at)):
            b.alts.append((b.value, a.unit))


CURRENCIES = set(SIGNS.values())


def _size_of(num, value):
    """The size word a number was written with: 19.6 million gives 1,000,000."""
    word = num.shown.split()[-1].lower() if " " in num.shown else re.sub(r"[\d.,-]", "", num.shown).lower()
    if not isinstance(value, Decimal) or not word:
        return 1
    return SIZES.get(word) or SHORT_SIZES.get(word) or {"m": 10 ** 6, "b": 10 ** 9}.get(word, 1)


def numbers(text):
    """Every amount in the text, with its size and its unit."""
    return _numbers(_tokens(text))


@dataclass
class Pairs:
    """The numbers of an original next to those of its rewrite."""
    same: list      # (original, rewrite)
    missing: list
    new: list


def pair(original, rewrite):
    """Match the numbers of two texts by value: the same unit first, then another reading of
    either, then the value alone (the unit changed)."""
    want, have, same = list(original), list(rewrite), []

    def take(fits):
        for a in list(want):
            for b in have:
                if fits(a, b):
                    same.append((a, b))
                    want.remove(a)
                    have.remove(b)
                    break

    def any_reading(a, b):
        return any(x == y for x in a.readings() for y in b.readings())

    def value_only(a, b):
        return any(x[0] == y[0] for x in a.readings() for y in b.readings())

    take(lambda a, b: (a.value, a.unit) == (b.value, b.unit))
    take(any_reading)
    take(lambda a, b: value_only(a, b) and not (a.optional and b.optional and not (a.unit and b.unit)))
    return Pairs(same, [a for a in want if not a.optional], [b for b in have if not b.optional])


def unit_change(a, b):
    """What happened to the unit of a paired number, or None. A unit the original only implies
    ("in week 3") is no change of meaning, so a new unit is told apart: ("new", ...)."""
    if any(x == y for x in a.readings() for y in b.readings()) or a.unit in b.near or b.unit in a.near:
        return None
    if a.unit and b.unit:
        return "changed", f"{a.shown} {a.unit} became {b.unit}"
    if a.unit:
        return "lost", f"{a.shown} lost its {a.unit}"
    return "new", f"{b.shown} got a new {b.unit}"


# ---------------------------------------------------------------- the direction of a change

UP = set("rise rises rising rose risen grow grows growing grew grown increase increases increased increasing climb "
         "climbs climbed climbing jump jumps jumped jumping surge surges surged soar soars soared raise raises raised "
         "raising higher boost boosts boosted lift lifted lifting expand expands expanded expanding double doubles "
         "doubled triple triples tripled extend extends extended widen widens widened hike hikes hiked spike spiked "
         "up more growth".split())
DOWN = set("fall falls falling fell fallen drop drops dropped dropping decrease decreases decreased decreasing reduce "
           "reduces reduced reducing reduction reductions cut cuts cutting lower lowers lowered lowering decline "
           "declines declined declining shrink shrinks shrank shrunk slump slumped plunge plunged tumble tumbled dip "
           "dipped slip slipped sank slid trim trimmed slash slashed halve halves halved shorten shortens shortened "
           "narrow narrowed slow slows slowed slowing down less fewer".split())
# "up" and "down" say a direction only after one of these, or right before an amount.
MOVES = set("go goes went gone going come comes came coming is are was were be been being move moves moved moving push "
            "pushed drive drove driven bring brings brought trend trending trended edge edged tick ticked".split())
# "set up 5 offices", "makes up 37%", "write down 25 names": part of another verb.
PHRASAL = set("make makes made making set sets setting sign signs signed sum sums summed end ends ended follow follows "
              "followed pick picks picked back backs backed open opens opened take takes took taken give gives gave given "
              "start starts started build builds built clean cleaned wrap wrapped line lined show shows showed look "
              "looked use used catch caught divide split hold held keep kept free freed break breaks broke broken shut "
              "shuts sit sat write writes wrote written note noted track tracked turn turned lay laid step stepped close "
              "closed".split())
AWAY = set("to in of for by from with at".split())
CLAUSE = set("and but while which whereas although though so because ; : ( ) ,".split())


def _directions(tokens):
    """[(token, +1 or -1, word)] for each word that says up or down."""
    found = []
    for i, (kind, _, _) in enumerate(tokens):
        w = _low(tokens, i)
        if kind != "word" or w not in UP and w not in DOWN:
            continue
        before, after = _low(tokens, i - 1), _low(tokens, i + 1)
        if before in ("no", "not") or w in ("cut", "drop") and after in ("off", "-"):
            continue
        if w in ("up", "down") and (before in PHRASAL or before not in MOVES and
                                    (after == "to" or not _is(tokens, i + 1, "num", "sign") and after != "by")):
            continue
        found.append((i, 1 if w in UP else -1, w))
    return found


def _claims(tokens, nums):
    """{index of a number: +1 or -1}, from the closest direction word in the same clause."""
    clause, clauses = 0, []
    for i in range(len(tokens)):
        # The comma of "In May, costs fell" ends a clause, the one in "30, 40 and 30%" harms nothing.
        clause += _low(tokens, i) in CLAUSE
        clauses.append(clause)
    words, out = _directions(tokens), {}
    for k, n in enumerate(nums):
        near = []
        for i, sign, w in words:
            gap = n.at - i if i < n.at else i - n.end + 1
            if i >= n.end and AWAY & {_low(tokens, j) for j in range(n.end, i)}:
                continue  # "by 10% to raise profit" says nothing about the 10%
            if gap <= 0 or gap > 8 or clauses[i] != clauses[n.at] and clauses[i] != clauses[min(n.end, len(tokens)) - 1]:
                continue
            if w in ("more", "less", "fewer") and not (i >= n.end and gap <= 2 and _low(tokens, i - 1) != "or"):
                continue  # only "12% more", not "more than 12" or "12 or more"
            if w == "growth" and not (i >= n.end and gap <= 3 or i < n.at and _low(tokens, i + 1) in ("of", "rate") and gap <= 4):
                continue  # "growth slowed to 5%" is no growth of 5%
            if w in ("higher", "lower") and _low(tokens, i + 1) == "than" and i < n.at:
                continue  # a bound, not a change
            near.append((gap, sign))
        if near and not _is_date(tokens, n):
            out[k] = min(near)[1]
    return out


def _is_date(tokens, n):
    """A year, or a day of a month: "in 2026 costs fell" says nothing about 2026."""
    if n.unit is None and isinstance(n.value, Decimal) and 1900 <= n.value <= 2100 and n.shown.isdigit():
        return True
    return n.unit is None and (_low(tokens, n.at - 1) in MONTHS or _low(tokens, n.end) in MONTHS)


# "at least 5" against "at most 5". (words before the number, words after it)
BOUNDS = [
    (1, r"(?:at least|a minimum of|minimum of|no less than|not less than|no fewer than|not below|not under)$", None),
    (-1, r"(?:at most|a maximum of|maximum of|no more than|not more than|not over|not above|not exceed(?:ing)?|"
         r"not go (?:over|above|beyond)|no higher than|within|up to)$", None),
    (1, r"(?:more than|greater than|above|over|exceed(?:s|ed|ing)?|higher than|beyond)$", None),
    (-1, r"(?:less than|fewer than|below|under|lower than)$", None),
    (1, None, r"^(?:or more|or above|or higher|minimum)\b"),
    (-1, None, r"^(?:or less|or fewer|or below|or lower|maximum)\b"),
]
TIME_UNITS = {"sec", "min", "hour", "day", "workday", "week", "month", "quarter", "year", "decade"}


def _bound(tokens, n):
    """+1 when the text says "at least n", -1 when it says "at most n", else None."""
    before = " ".join(_low(tokens, i) for i in range(max(0, n.at - 5), n.at))
    after = " ".join(_low(tokens, i) for i in range(n.end, min(len(tokens), n.end + 2)))
    for sign, pre, post in BOUNDS:
        if pre and re.search(r"(?:^|\s)" + pre, before):
            word = before.split()[-1]
            # "over 5 years" is mostly "during", and "within" and "up to" fit both a time and a share.
            return None if n.unit in TIME_UNITS and word in ("over", "under") else sign
        if post and re.search(post, after):
            return sign
    return None


def turned(original, rewrite, sentences):
    """The numbers whose direction or bound is the opposite one in the rewrite: ["12: down became up"].
    sentences: splits a text into sentences."""
    def read(text):
        out = []
        for s in sentences(text):
            tokens = _tokens(s)
            nums = _numbers(tokens)
            claims = _claims(tokens, nums)
            out += [(n, claims.get(k), _bound(tokens, n)) for k, n in enumerate(nums)]
        return out

    want, have = read(original), read(rewrite)
    info = {id(n): (d, b) for n, d, b in want + have}
    found = []
    for a, b in pair([n for n, _, _ in want], [n for n, _, _ in have]).same:
        (da, ba), (db, bb) = info[id(a)], info[id(b)]
        if da and db and da != db:
            found.append((a, b, f"{a.shown}: {_word(da)} became {_word(db)}"))
        elif ba and bb and ba != bb:
            found.append((a, b, f"{a.shown}: {_least(ba)} became {_least(bb)}"))
    # The same number twice with two directions ("fell 5%, then rose 5%") can be paired the wrong
    # way round: no claim when the rewrite holds the same directions for that value.
    def bag(rows, value):
        return Counter((d, b) for n, d, b in rows if n.value == value)
    return [text for a, _, text in found if bag(want, a.value) != bag(have, a.value)]


def _word(sign):
    return "up" if sign > 0 else "down"


def _least(sign):
    return "at least" if sign > 0 else "at most"


def direction_flip(original, rewrite):
    """True when the original only goes one way and the rewrite only the other."""
    def ways(text):
        return {sign for _, sign, w in _directions(_tokens(text)) if w not in ("more", "less", "fewer")}
    a, b = ways(original), ways(rewrite)
    return len(a) == len(b) == 1 and a != b


# ---------------------------------------------------------------- not

NOT = re.compile(r"\b(?:not|no|never|none|nor|neither|nobody|nothing|nowhere|cannot|without)\b|n['’]t\b", re.I)
# Said with a "not" and meant without one.
NOT_REALLY = re.compile(
    r"\b(?:do not|don['’]t) hesitate\b|\bnot only\b|\bno later than\b|\bnot later than\b|\bno (?:more|less|fewer|higher|lower) than\b|"
    r"\bnot (?:more|less|fewer) than\b|\bnot (?:exceed(?:ing)?|over|under|above|below|go (?:over|above|beyond))\b|\bno doubt\b|\bnot to mention\b|\bwhether or not\b|\bno matter\b|\bnot least\b|"
    r"\bno\.? ?\d", re.I)
SOFT_NOT = re.compile(
    r"\b(?:reject\w*|refus\w+|fail\w*|lack\w*|unable|den(?:y|ies|ied)|prevent\w*|avoid\w*|stop\w*|miss\w*|unless|except\w*|"
    r"exclud\w+|against|instead|rather than|declin\w+|turn(?:s|ed)? down|absen\w+|missing|only|but|yet to|too \w+ to|"
    r"un(?:available|clear|likely|changed|paid|finished|able|resolved|approved|certain|known|used)|still|in(?:complete|valid|correct|accessible|active)|"
    r"im(?:possible|practical)|ir\w+|il\w+|out of|hardly|barely|little|few|free (?:to|of)|zero)\b", re.I)


def negation_change(original, rewrite):
    """"lost" or "new" when a "not" went away or came in with nothing that says the same."""
    a, b = NOT_REALLY.sub(" ", original), NOT_REALLY.sub(" ", rewrite)
    hard_a, hard_b = len(NOT.findall(a)), len(NOT.findall(b))
    if hard_b + len(SOFT_NOT.findall(b)) < hard_a:
        return "lost"
    if hard_a + len(SOFT_NOT.findall(a)) < hard_b:
        return "new"
    return None


# ---------------------------------------------------------------- names

NAME_WORD = re.compile(r"[^\W\d_][^\W_]*")
# A first word with a capital is a name only when something shows it. These never are one.
FIRST_WORDS = set("a an the this that these those our my your his her its their we i you he she it they who what which "
                  "when where why how if as at by for from in into of off on onto out over per since than then through "
                  "till to under until up upon via with within without about above after against along among around "
                  "before behind below beneath beside besides between beyond despite down during except inside near "
                  "outside regarding throughout toward towards and but or nor so yet because although though while "
                  "whereas unless both each either every neither no not any all some many most much more few several "
                  "other another such same first second third last next dear hi hello thanks thank please also only "
                  "even now here there today yesterday tomorrow late early mid former new old see contact call visit email meet send "
                  "ask join refer review note read check follow use open click sign pay ship buy choose select keep make "
                  "let get give take bring start begin stop add remove update complete submit confirm schedule plan "
                  "prepare provide include consider remember ensure according based following including using "
                  "concerning compared given being having until our yes".split())
SMALL = {"may", "march"}  # a month only with its capital


AMOUNT_BEFORE = re.compile(rf"(?:\d|\b(?:{'|'.join(SIZES)}))[\s-]?$", re.I)
AMOUNT_AFTER = re.compile(r"\.?\s?[-−]?\d")


def _of_an_amount(text, m):
    """The M of 5M, the USD of USD 500 and the PM of 6 PM: the amount's own check covers them."""
    if m.start() and text[m.start() - 1].isdigit():
        return True
    word = m.group().lower()
    return (word in UNIT or word in SIGNS or word in SIZES or word in SHORT_SIZES) and \
        bool(AMOUNT_BEFORE.search(text[:m.start()]) or AMOUNT_AFTER.match(text, m.end()))


def _words_at(text):
    """[(word, starts a sentence or a quote, followed by a word with a capital)] of one sentence."""
    out, last = [], 0
    found = [m for m in NAME_WORD.finditer(text) if not _of_an_amount(text, m)]
    for i, m in enumerate(found):
        gap = text[last:m.start()]
        first = i == 0 or re.search(r"[:(\[\"“‘•]\s*$|\s['*]$", gap) is not None
        nxt = found[i + 1] if i + 1 < len(found) else None
        joined = bool(nxt and nxt.group()[0].isupper() and re.fullmatch(r"[ -]", text[m.end():nxt.start()]))
        out.append((m.group(), first, joined))
        last = m.end()
    return out


class Words:
    """How the original and the copies write a word: with a capital inside a sentence, or small."""

    def __init__(self, texts, sentences):
        self.capital, self.small = set(), set()
        for text in texts:
            for sentence in sentences(text):
                for word, first, _ in _words_at(sentence):
                    if word[0].islower():
                        self.small.add(word)
                    elif not first:
                        self.capital.add(word.lower())

    def name_at_start(self, word, joined):
        """Is a sentence's first word a name? Yes, when a copy uses it with a capital inside a
        sentence or a second name follows, and nobody writes it small."""
        low = word.lower()
        return low not in FIRST_WORDS and low not in self.small and (joined or low in self.capital)


def names(sentence, seen):
    """The names and the acronyms of one sentence. seen: Words."""
    words = _words_at(sentence)
    shouted = [w for w, _, _ in words if w.isupper() and len(w) > 1]
    if len(words) > 3 and len(shouted) * 2 > len(words):  # A SENTENCE IN CAPITALS holds no names we can see
        return []
    out = []
    for word, first, joined in words:
        if word == "I" or not word[0].isupper():
            continue
        if word.isupper() and len(word) > 1 or not first or seen.name_at_start(word, joined):
            out.append(word)
    return list(dict.fromkeys(out))


def has_name(name, text_words):
    """Is the name in the text? In any case ("the Company", "the company"), and with a plural s.
    May and March need their capital. text_words: set of the words as written."""
    if name.lower() in SMALL:
        return name in text_words or name.upper() in text_words
    low = {w.lower() for w in text_words}
    n = name.lower()
    return n in low or n + "s" in low or n.endswith("s") and n[:-1] in low


def text_words(text):
    return set(NAME_WORD.findall(text))
