"""The parity eval: does an engine fuse as well as Claude's baseline? (G9.1, G9.2)

    python -m worker.evals.parity --make-copies           # the operator, once: StealthWriter copies
    python -m worker.evals.parity --engine claude         # Claude's first pass sets the baseline
    python -m worker.evals.parity --engine claude --scan  # also score each case with V2

Each fixture in worker/evals/fixtures/ is a synthetic business chunk (chunk.txt), its
freeze terms (terms.txt) and 5 StealthWriter copies (v01.json to v05.json), made once
with the worker's driver (G9.3). The engine fuses each chunk as it would for an order:
the same prompt, the same gate, one retry (worker/fuse.py). The run's files stay in
<jobs_dir>/parity/ for the operator to read.

Metrics per case: the gate result, the share of sentences taken unchanged from the base
copy, the mean edited words per sentence, NOT HUMANIZED paragraphs, seconds and tokens.
A run passes when every case passes the gate and, over all cases, the base-copy share
is at least the baseline's minus 5 points, the mean edits at most the baseline's plus
1 word, and NOT HUMANIZED paragraphs no more than the baseline's. With V2 scores in both
runs, the mean score must be at least the baseline's minus 5 points. Claude's first
passing run is the baseline.

The result goes into worker/evals/parity.json. Commit it: fuser() reads it, and an
engine fuses customer text only with a passing entry for its CLI version and model, made
with the prompts, gate and skill of today.
"""
import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from worker import engines, evals, fence, fuse, gate, load_config
from worker.engines.base import EnginesPaused
from align_versions import HUMAN_COLORS  # the skill's scripts are on sys.path once worker is imported

FIXTURES = Path(__file__).resolve().parent / "fixtures"
COPIES = 5         # v01.json to v05.json per fixture
CHUNK = "chunk_01"  # each case runs as the only chunk of its own job folder
SHARE_POINTS = 5   # the base-copy share may be this many points below the baseline
EDIT_WORDS = 1     # the mean edits may be this many words above the baseline
V2_POINTS = 5      # the mean V2 score may be this many points below the baseline
COUNTS = ("sentences", "from_base", "humanized_sentences", "edit_words", "not_humanized")


class ParityError(RuntimeError):
    """The eval cannot run until this is fixed. Nothing is recorded."""


def base_copy(copies):
    """The copy fusion starts from, picked as align_versions.py picks it: the best V2 score,
    then the fewest red sentences (G6.3). copies: {name: loaded v*.json}."""
    def rank(name):
        data = copies[name]
        pct = (data.get("score") or {}).get("pct")
        colors = [s.get("color") for s in data.get("sentences") or []]
        reds = sum(1 for c in colors if c and c not in HUMAN_COLORS and c != "none")
        return (pct if pct is not None else -1, -reds, name)
    return max(copies, key=rank, default=None)


def _copy_sentences(data):
    """A copy's own sentences, as word tuples: its text line by line, and its shown sentences."""
    found = set()
    for line in (data.get("text") or "").splitlines():
        found.update(gate.words(s) for s in gate.split(line.strip()) if line.strip())
    found.update(gate.words(s.get("shown") or "") for s in data.get("sentences") or [])
    found.discard(())
    return found


def _same(a, b):
    return " ".join(a.split()) == " ".join(b.split())


def _pct(part, whole):
    return round(100 * part / whole, 1) if whole else 0.0


def _mean(total, count):
    return round(total / count, 2) if count else 0.0


def metrics(original, fused, copies, terms):
    """One case's numbers: fused paragraphs against the original paragraphs, the copies
    ({name: loaded v*.json}) and the freeze terms. The gate is worker/gate.py itself.
    A sentence kept from the original (NOT HUMANIZED) counts as a sentence, never as an edit."""
    report = gate.check(original, fused, list(copies.values()), terms)
    m = {"gate": "pass" if report.ok else "fail", "gate_errors": sorted({f.rule for f in report.errors}),
         "base": base_copy(copies)}
    if len(fused) != len(original):
        return m
    base = _copy_sentences(copies[m["base"]]) if m["base"] else set()
    sources = gate.Sources(list(copies.values()))
    sentences = from_base = humanized = edits = kept_paras = 0
    for orig, text in zip(original, fused):
        kept_para = _same(orig, text)
        kept_paras += kept_para
        kept = {" ".join(s.split()) for s in gate.split(orig)}
        for sent in gate.split(text):
            sentences += 1
            words = gate.words(sent)
            from_base += words in base
            if kept_para or " ".join(sent.split()) in kept:
                continue
            humanized += 1
            edits += sources.fewest_edits(words)
    m.update(sentences=sentences, from_base=from_base, base_share=_pct(from_base, sentences),
             humanized_sentences=humanized, edit_words=edits, mean_edits=_mean(edits, humanized),
             not_humanized=kept_paras)
    return m


def totals(cases):
    """The numbers over every case that was measured, from the counts, not from averages."""
    measured = [c for c in cases.values() if "sentences" in c]
    total = {k: sum(c[k] for c in measured) for k in COUNTS}
    total["base_share"] = _pct(total["from_base"], total["sentences"])
    total["mean_edits"] = _mean(total["edit_words"], total["humanized_sentences"])
    total["seconds"] = round(sum(c.get("seconds") or 0 for c in cases.values()), 1)
    tokens = [c.get("tokens") for c in cases.values()]
    total["tokens"] = sum(tokens) if tokens and None not in tokens else None
    return total


def judge(cases, total, baseline):
    """Why the run does not pass, or [] when it does. baseline: Claude's first passing run,
    or None for that first run, which only has to pass the gate on every case."""
    reasons = []
    for name, c in cases.items():
        if c["gate"] != "pass":
            rules = f" ({', '.join(c['gate_errors'])})" if c.get("gate_errors") else ""
            reasons.append(f"{name}: the gate result is {c['gate']}{rules}")
    if baseline is None:
        return reasons
    base = baseline["metrics"]["total"]
    if total["base_share"] < round(base["base_share"] - SHARE_POINTS, 1):
        reasons.append(f"base_share {total['base_share']} is more than {SHARE_POINTS} points below "
                       f"the baseline's {base['base_share']}")
    if total["mean_edits"] > round(base["mean_edits"] + EDIT_WORDS, 2):
        reasons.append(f"mean_edits {total['mean_edits']} is more than {EDIT_WORDS} word above "
                       f"the baseline's {base['mean_edits']}")
    if total["not_humanized"] > base["not_humanized"]:
        reasons.append(f"not_humanized {total['not_humanized']} is above the baseline's {base['not_humanized']}")
    theirs = baseline["metrics"].get("cases") or {}
    both = [n for n, c in cases.items() if c.get("v2") is not None and (theirs.get(n) or {}).get("v2") is not None]
    if both:
        mine = sum(cases[n]["v2"] for n in both) / len(both)
        base_v2 = sum(theirs[n]["v2"] for n in both) / len(both)
        if mine < base_v2 - V2_POINTS:
            reasons.append(f"the mean V2 score {mine:.1f} is more than {V2_POINTS} points below "
                           f"the baseline's {base_v2:.1f}")
    return reasons


def _have(case):
    """How many copies a fixture has, counted from v01 without a gap."""
    n = 0
    while n < COPIES and (case / f"v{n + 1:02d}.json").is_file():
        n += 1
    return n


def _cases(fixtures):
    return sorted(p for p in Path(fixtures).iterdir() if (p / "chunk.txt").is_file())


def _read(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _cost(tries):
    used = [t["usage"] for t in tries if isinstance(t.get("usage"), dict)]
    known = used and all(u.get("input_tokens") is not None and u.get("output_tokens") is not None for u in used)
    return {"seconds": round(sum(u.get("seconds") or 0 for u in used), 1),
            "tokens": sum(u["input_tokens"] + u["output_tokens"] for u in used) if known else None,
            "tries": len(tries)}


def run_case(engine, case, job, scan=None):
    """Fuse one fixture in its own job folder with fuse.fuse(), as for an order, and measure
    it. A limit raises EnginesPaused: the eval stops and records nothing (G8.1)."""
    folder = job / CHUNK
    folder.mkdir(parents=True)
    (job / "chunks").mkdir()
    shutil.copyfile(case / "chunk.txt", job / "chunks" / f"{CHUNK}.txt")
    shutil.copyfile(case / "terms.txt", job / "terms.txt")
    copies = {}
    for k in range(1, COPIES + 1):
        path = case / f"v{k:02d}.json"
        shutil.copyfile(path, folder / path.name)
        copies[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    inputs = fuse.snapshot(job, CHUNK)  # the same original and terms the gate checks against
    try:
        paras = fuse.fuse(job, CHUNK, len(inputs.original), 1, {}, engines=[engine])
    except EnginesPaused:
        raise
    except fuse.FuseError as err:
        tries = _read(folder / "round-1.failed.meta.json").get("tries") or []
        last = tries[-1] if tries else {}
        if last.get("result") == "gate_fail":
            m = {"gate": "fail", "gate_errors": sorted({e["rule"] for e in last["gate"]["errors"]})}
        else:
            m = {"gate": "error", "detail": str(err).strip().splitlines()[-1][:300]}
    else:
        tries = _read(folder / "round-1.meta.json").get("tries") or []
        m = metrics(inputs.original, paras, copies, inputs.terms)
        if scan and m["gate"] == "pass":  # a scan only on text that passed the gate (G5.4)
            m["v2"] = scan(job, f"{CHUNK}/round-1.txt")
    m.update(_cost(tries))
    return m


def _save(path, record):
    """LF line endings on every OS: the record is committed."""
    Path(path).write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def evaluate(engine, provider, fixtures, jobs_root, record_path, scan=None, now=None, log=print):
    """Run the eval for one engine and write its entry into the record. Returns the entry.
    provider: who sees the text the engine fuses (engines.PROVIDERS). scan(job, name):
    a V2 score for a passing case, or None to skip scoring."""
    now = now or datetime.now(timezone.utc)
    version, model = engine.version(), engine.model
    if not model:
        raise ParityError(f"set [engines.{engine.name}] model in worker/config.toml: a parity pass "
                          "holds for one model, and the CLI's own default can change (G8.3, G9.2)")
    if not version or version == "unknown":
        raise ParityError(f"could not read the CLI version of {engine.name}: a parity pass holds "
                          "for one CLI version (G9.2)")
    cases = _cases(fixtures)
    if not cases:
        raise ParityError(f"no fixtures in {fixtures}")
    missing = [c.name for c in cases if _have(c) < COPIES]
    if missing:
        raise ParityError(f"these fixtures have fewer than {COPIES} StealthWriter copies: {', '.join(missing)}. "
                          "The operator makes them once with: python -m worker.evals.parity --make-copies")
    record = evals.load_record(record_path)
    baseline = record.get("baseline")
    if baseline is None and engine.name != "claude":
        raise ParityError("Claude's baseline comes first: python -m worker.evals.parity --engine claude")
    root = Path(jobs_root) / f"{engine.name}-{now:%Y%m%d-%H%M%S}"
    results = {}
    for case in cases:
        log(f"{case.name}: fusing with {engine.name} {version} ({model})")
        results[case.name] = run_case(engine, case, root / case.name, scan)
    total = totals(results)
    reasons = judge(results, total, baseline)
    entry = {"engine": engine.name, "version": version, "model": model, "provider": provider,
             "at": now.isoformat(), "fingerprint": evals.fingerprint(),
             "metrics": {"cases": results, "total": total}, "passed": not reasons, "reasons": reasons}
    key = (engine.name, version, model)
    record["entries"] = [e for e in record["entries"]
                         if (e.get("engine"), e.get("version"), e.get("model")) != key] + [entry]
    if baseline is None and entry["passed"]:
        record["baseline"] = {"engine": engine.name, "version": version, "model": model,
                              "at": entry["at"], "metrics": entry["metrics"]}
    _save(record_path, record)
    return entry


def make_copies(fixtures, job, sw):
    """Fill each fixture up to 5 StealthWriter copies with the worker's driver, as for an
    order (one Humanize run and 5 V2 scans per fixture). Copies saved before a stop are
    kept, so the next run goes on from there. Returns the fixtures it worked on."""
    job, made = Path(job), []
    for case in _cases(fixtures):
        have = _have(case)
        if have >= COPIES:
            continue
        (job / "chunks").mkdir(parents=True, exist_ok=True)
        (job / case.name).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(case / "chunk.txt", job / "chunks" / f"{case.name}.txt")
        made.append(case.name)
        try:
            sw.copies(case.name, COPIES, have + 1)
        finally:
            for path in sorted((job / case.name).glob("v*.json")):
                shutil.copyfile(path, case / path.name)
    return made


def summary(entry):
    """The entry as a short table for the operator."""
    head = f"{entry['engine']} {entry['version']} ({entry['model']}): {'PASS' if entry['passed'] else 'FAIL'}"
    rows = [head, f"{'case':18} {'gate':5} {'base share':>10} {'mean edits':>10} {'kept':>4} {'seconds':>8} {'tokens':>8}"]

    def row(name, c):
        return (f"{name:18} {c.get('gate', ''):5} {c.get('base_share', '-')!s:>10} {c.get('mean_edits', '-')!s:>10} "
                f"{c.get('not_humanized', '-')!s:>4} {c.get('seconds', '-')!s:>8} {c.get('tokens', '-')!s:>8}")

    rows += [row(name, c) for name, c in entry["metrics"]["cases"].items()]
    rows.append(row("total", entry["metrics"]["total"]))
    rows += [f"- {r}" for r in entry["reasons"]]
    rows.append(f"Recorded in worker/evals/parity.json. Commit it; the privacy page must name {entry['provider']} (G2.4).")
    return "\n".join(rows)


def _scanner(cfg):
    from worker.sw_driver import StealthWriter

    def scan(job, name):
        with StealthWriter(job, cfg["browser_profile"], headless=cfg["headless"]) as sw:
            return sw.check(name)
    return scan


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--engine", choices=engines.NAMES, help="run the eval for this engine")
    what.add_argument("--make-copies", action="store_true",
                      help="make the fixtures' StealthWriter copies (the operator, once)")
    ap.add_argument("--scan", action="store_true", help="also score each passing case with V2 (1 daily scan each)")
    ap.add_argument("--config", type=Path)
    args = ap.parse_args(argv)
    cfg = load_config(args.config) if args.config else load_config()
    try:
        root = fuse.check_job(Path(cfg["jobs_dir"]) / "parity")
    except fuse.FuseError as err:
        ap.error(f"jobs_dir: {err}")
    from worker.sw_driver import StealthWriter, SWStop
    stamp = f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"
    if args.make_copies:
        job = root / f"copies-{stamp}"
        try:
            with StealthWriter(job, cfg["browser_profile"], headless=cfg["headless"]) as sw:
                made = make_copies(FIXTURES, job, sw)
        except SWStop as err:
            sys.exit(f"StealthWriter stopped: {err}. The copies saved so far are kept; run this again later.")
        print(f"copies made for: {', '.join(made) or 'none, every fixture has 5'}. "
              "Read them, then commit worker/evals/fixtures/.")
        return 0
    problems = fence.check(cfg) if args.engine == "claude" else []
    if problems:
        sys.exit(f"the fence around {args.engine} does not hold (C2 to C4), so nothing was recorded:\n"
                 + "\n".join(f"- {p}" for p in problems))
    try:
        entry = evaluate(engines.get(args.engine, cfg), engines.PROVIDERS[args.engine], FIXTURES, root,
                         evals.RECORD, scan=_scanner(cfg) if args.scan else None)
    except ParityError as err:
        sys.exit(str(err))
    except (EnginesPaused, SWStop) as err:
        sys.exit(f"stopped, nothing recorded: {err}. Run the eval again later.")
    print(summary(entry))
    return 0 if entry["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
