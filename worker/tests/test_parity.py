"""The parity eval (G9.1, G9.2): which engine and model may fuse customer text.
All text here is synthetic business prose (G2.2, G9.3)."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from worker import engines, evals, fuse, load_config
from worker.engines.base import EngineError, EngineLimit, EnginesPaused, Usage
from worker.evals import parity
from worker.sw_driver import SWStop

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)

# A hand-made fusion with known numbers. v01 has the best V2 score, so it is the base copy.
ORIGINAL = ["Revenue grew 12% to $5M in the third quarter. Costs stayed flat at $2M.",
            "The board approved the deal with Northwind for two years.",
            "We will report again in March."]
COPIES = {
    "v01": {"score": {"pct": 92}, "sentences": [],
            "text": "Revenue rose 12% to $5M in the third quarter. Costs held steady at $2M.\n"
                    "The board signed off on the deal with Northwind for two years.\n"
                    "Our next report comes in March."},
    "v02": {"score": {"pct": 85}, "sentences": [],
            "text": "In the third quarter, revenue climbed 12% to $5M. Costs did not move from $2M.\n"
                    "The deal with Northwind for two years got the approval of the board.\n"
                    "We plan to report again in March."},
}
FUSED = ["Revenue rose 12% to $5M in the third quarter. Costs did not move from $2M.",  # v01, then v02
         "The board signed off on the new deal with Northwind for two years.",          # v01 and 1 new word
         "We will report again in March."]                                              # the original


def test_metrics_of_a_known_fusion():
    m = parity.metrics(ORIGINAL, FUSED, COPIES, terms=["Northwind"])
    assert m == {"gate": "pass", "gate_errors": [], "base": "v01",
                 "sentences": 4, "from_base": 1, "base_share": 25.0,
                 "humanized_sentences": 3, "edit_words": 1, "mean_edits": 0.33,
                 "not_humanized": 1}


def test_metrics_carry_the_gate_errors():
    lost = [FUSED[0].replace("12% ", ""), *FUSED[1:]]
    m = parity.metrics(ORIGINAL, lost, COPIES, terms=["Northwind"])
    assert (m["gate"], m["gate_errors"]) == ("fail", ["number"])


def test_the_base_copy_is_the_best_v2_score_then_the_fewest_red_sentences():
    def copy(pct, colors):
        return {"score": {"pct": pct}, "text": "", "sentences": [{"shown": "", "color": c} for c in colors]}

    assert parity.base_copy({"v01": copy(80, []), "v02": copy(90, ["red"])}) == "v02"
    assert parity.base_copy({"v01": copy(90, ["red", "green"]), "v02": copy(90, ["green", "green"])}) == "v02"
    assert parity.base_copy({"v01": copy(None, ["green"]), "v02": copy(None, ["red"])}) == "v01"


# The check in fuser() (G9.1, G9.2): an engine fuses only with a matching pass.
def entry(engine="claude", version="2.1.220", model="claude-opus-5-5", passed=True, **extra):
    return {"engine": engine, "version": version, "model": model, "provider": "Anthropic",
            "fingerprint": evals.fingerprint(), "metrics": {}, "passed": passed, **extra}


class Candidate:
    """A fake engine with only what the parity check reads. It must never run."""
    timeout = 60

    def __init__(self, name="claude", version="2.1.220", model="claude-opus-5-5"):
        self.name, self._version, self.model = name, version, model

    def version(self):
        return self._version

    def run(self, prompt, job, timeout):
        raise AssertionError("the parity check never runs an engine")


def claude_config(tmp_path, version="2.1.220", model="claude-opus-5-5"):
    """The worker config with a fake `claude` that only prints its version."""
    cmd = [sys.executable, "-c", f"print('{version} (Claude Code)')"]
    return {**load_config(tmp_path / "none.toml"), "jobs_dir": str(tmp_path / "jobs"),
            "engines": {"claude": {"cmd": cmd, "model": model}}}


@pytest.mark.parametrize("record", [{"baseline": None, "entries": []},
                                    {"baseline": None, "entries": [entry(passed=False)]}],
                         ids=["no entry", "a failed entry"])
def test_an_engine_without_a_pass_is_refused(tmp_path, record):
    lines = []
    with pytest.raises(fuse.FuseError, match="no fusion engine has a parity pass"):
        fuse.fuser(claude_config(tmp_path), record=record, log=lines.append)
    assert len(lines) == 1
    assert "claude is off" in lines[0] and "python -m worker.evals.parity --engine claude" in lines[0]


def test_a_matching_pass_keeps_the_engine(tmp_path):
    lines = []
    fn = fuse.fuser(claude_config(tmp_path), record={"baseline": None, "entries": [entry()]}, log=lines.append)
    (engine,) = fn.keywords["engines"]
    assert (engine.name, engine.version(), engine.model) == ("claude", "2.1.220", "claude-opus-5-5")
    assert lines == []


def test_a_new_cli_version_turns_the_engine_off():
    record = {"entries": [entry(), entry("spare", "1.0.0", "spare-model")]}
    lines = []
    kept = fuse.cleared_engines([Candidate(version="2.1.221"), Candidate("spare", "1.0.0", "spare-model")],
                                record, log=lines.append)
    assert [e.name for e in kept] == ["spare"]
    assert len(lines) == 1 and "claude is off" in lines[0] and "2.1.221" in lines[0]


def test_a_new_model_turns_the_engine_off():
    record = {"entries": [entry(), entry("spare", "1.0.0", "spare-model")]}
    lines = []
    kept = fuse.cleared_engines([Candidate(model="claude-sonnet-5-5"), Candidate("spare", "1.0.0", "spare-model")],
                                record, log=lines.append)
    assert [e.name for e in kept] == ["spare"]
    assert len(lines) == 1 and "claude is off" in lines[0] and "claude-sonnet-5-5" in lines[0]


def test_an_unknown_version_or_an_unset_model_is_never_cleared():
    # Claude Code's own default model can change under the same CLI version (G8.3).
    record = {"entries": [entry(version="unknown"), entry(model="")]}
    lines = []
    assert fuse.cleared_engines([Candidate(version="unknown"), Candidate(model="")], record, log=lines.append) == []
    assert len(lines) == 2


def test_a_change_to_the_prompts_skill_or_gate_turns_the_engine_off():
    lines = []
    assert fuse.cleared_engines([Candidate()], {"entries": [entry(fingerprint="0" * 16)]}, log=lines.append) == []
    assert len(lines) == 1 and "changed since its parity pass" in lines[0]


def test_the_fingerprint_covers_every_file_that_decides_a_fusion():
    names = {p.relative_to(fuse.ROOT).as_posix() for p in evals._sources()}
    assert {"worker/gate.py", "worker/meaning.py", "worker/prompts/rules.md",
            ".claude/skills/stealth-humanizer/SKILL.md"} <= names


def test_every_engine_names_its_provider():
    # The privacy page must name the provider before it sees customer text (G2.4).
    assert set(engines.PROVIDERS) == set(engines.NAMES)


def test_the_record_in_git_is_valid():
    record = evals.load_record()
    assert "baseline" in record and isinstance(record["entries"], list)
    for e in record["entries"]:
        assert {"engine", "version", "model", "provider", "metrics", "passed"} <= set(e)
        assert e["provider"] == engines.PROVIDERS[e["engine"]]


def test_a_missing_record_clears_no_engine(tmp_path):
    assert evals.load_record(tmp_path / "none.json") == {"baseline": None, "entries": []}


def test_a_broken_record_is_an_error(tmp_path):
    (tmp_path / "parity.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="parity.json"):
        evals.load_record(tmp_path / "parity.json")


# The pass rules: every case passes the gate, and Claude's first run is the baseline.
TOTAL = {"sentences": 20, "from_base": 12, "base_share": 60.0, "humanized_sentences": 20,
         "edit_words": 10, "mean_edits": 0.5, "not_humanized": 0}
BASELINE = {"engine": "claude", "metrics": {"cases": {"report": {"gate": "pass", **TOTAL, "v2": 90}},
                                            "total": TOTAL}}


@pytest.mark.parametrize("change, ok", [
    ({}, True),
    ({"base_share": 55.0}, True),
    ({"base_share": 54.9}, False),
    ({"mean_edits": 1.5}, True),
    ({"mean_edits": 1.51}, False),
    ({"not_humanized": 1}, False),
])
def test_the_pass_rules_compare_with_claudes_baseline(change, ok):
    total = {**TOTAL, **change}
    reasons = parity.judge({"report": {"gate": "pass", **total}}, total, BASELINE)
    assert (reasons == []) is ok, reasons


def test_every_case_must_pass_the_gate():
    cases = {"report": {"gate": "pass", **TOTAL}, "email": {"gate": "fail", "gate_errors": ["number"]}}
    reasons = parity.judge(cases, TOTAL, BASELINE)
    assert len(reasons) == 1 and "email" in reasons[0]
    assert parity.judge(cases, TOTAL, None) == reasons  # also for Claude's first run


@pytest.mark.parametrize("v2, ok", [(85, True), (84, False), (None, True)])
def test_a_v2_score_is_compared_when_both_runs_have_one(v2, ok):
    case = {"gate": "pass", **TOTAL, **({"v2": v2} if v2 is not None else {})}
    assert (parity.judge({"report": case}, TOTAL, BASELINE) == []) is ok


# The eval itself, with a fake engine and fixtures made here.
def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def make_case(root, name, original=ORIGINAL, copies=COPIES, n=parity.COPIES, terms="Northwind\n"):
    """A fixture: chunk.txt, terms.txt and n copies (v01 and v02 above, then lower-scored v02s)."""
    case = root / name
    write(case / "chunk.txt", "\n\n".join(original) + "\n")
    write(case / "terms.txt", terms)
    extra = {f"v{k:02d}": {**copies["v02"], "score": {"pct": 80 - k}} for k in range(3, 10)}
    for k, (stem, data) in enumerate({**copies, **extra}.items()):
        if k < n:
            write(case / f"{stem}.json", json.dumps(data))
    return case


class Writer:
    """A fake engine that writes the given text for each case, or raises `error`."""
    timeout = 60

    def __init__(self, name="claude", version="2.1.220", model="claude-opus-5-5", texts=None, error=None):
        self.name, self._version, self.model = name, version, model
        self.texts, self.error, self.runs = texts or {}, error, []

    def version(self):
        return self._version

    def run(self, prompt, job, timeout):
        case = Path(job).parent.name  # job: the engine's desk in the folder of the case
        self.runs.append(case)
        if self.error:
            raise self.error
        out = re.search(r"Output file: (.+)", prompt).group(1).strip()
        Path(out).write_text(self.texts[case], encoding="utf-8")
        return Usage(self.name, self.model, self._version, 2.5, 1000, 200, 0.05)


def empty_record(tmp_path):
    return write(tmp_path / "parity.json", json.dumps({"baseline": None, "entries": []}))


def evaluate(engine, tmp_path, provider="Anthropic", **kw):
    return parity.evaluate(engine, provider, tmp_path / "fixtures", tmp_path / "jobs",
                           tmp_path / "parity.json", now=NOW, log=lambda *a: None, **kw)


def test_claudes_first_pass_sets_the_baseline(tmp_path):
    make_case(tmp_path / "fixtures", "report")
    empty_record(tmp_path)
    engine = Writer(texts={"report": "\n\n".join(FUSED) + "\n"})
    result = evaluate(engine, tmp_path)
    record = json.loads((tmp_path / "parity.json").read_text(encoding="utf-8"))
    (e,) = record["entries"]
    assert e == result
    assert {k: e[k] for k in ("engine", "version", "model", "provider", "passed", "reasons", "at")} == {
        "engine": "claude", "version": "2.1.220", "model": "claude-opus-5-5", "provider": "Anthropic",
        "passed": True, "reasons": [], "at": NOW.isoformat()}
    assert e["fingerprint"] == evals.fingerprint()
    case = e["metrics"]["cases"]["report"]
    assert (case["gate"], case["base_share"], case["mean_edits"], case["not_humanized"]) == ("pass", 25.0, 0.33, 1)
    assert (case["seconds"], case["tokens"], case["tries"]) == (2.5, 1200, 1)
    assert e["metrics"]["total"]["base_share"] == 25.0
    assert record["baseline"] == {"engine": "claude", "version": "2.1.220", "model": "claude-opus-5-5",
                                  "at": NOW.isoformat(), "metrics": e["metrics"]}
    assert engine.runs == ["report"]
    assert (tmp_path / "jobs" / "claude-20261218-090000" / "report" / "chunk_01" / "round-1.txt").exists()


def test_a_rerun_replaces_the_entry_and_keeps_the_baseline(tmp_path):
    make_case(tmp_path / "fixtures", "report")
    empty_record(tmp_path)
    evaluate(Writer(texts={"report": "\n\n".join(FUSED)}), tmp_path)
    first = json.loads((tmp_path / "parity.json").read_text(encoding="utf-8"))["baseline"]
    later = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
    parity.evaluate(Writer(texts={"report": "\n\n".join(FUSED)}), "Anthropic", tmp_path / "fixtures",
                    tmp_path / "jobs", tmp_path / "parity.json", now=later, log=lambda *a: None)
    record = json.loads((tmp_path / "parity.json").read_text(encoding="utf-8"))
    assert [e["at"] for e in record["entries"]] == [later.isoformat()]
    assert record["baseline"] == first


def test_an_engine_below_the_baseline_does_not_pass(tmp_path):
    make_case(tmp_path / "fixtures", "report")
    write(tmp_path / "parity.json", json.dumps({"baseline": BASELINE, "entries": []}))
    e = evaluate(Writer("spare", "1.0.0", "spare-model", texts={"report": "\n\n".join(FUSED)}), tmp_path,
                 provider="Spare provider")
    assert e["passed"] is False
    assert any("base_share" in r for r in e["reasons"])
    assert json.loads((tmp_path / "parity.json").read_text(encoding="utf-8"))["baseline"] == BASELINE


def test_a_gate_fail_is_recorded_as_a_fail(tmp_path):
    make_case(tmp_path / "fixtures", "report")
    empty_record(tmp_path)
    bad = "\n\n".join(FUSED).replace("Northwind", "Contoso")
    e = evaluate(Writer(texts={"report": bad}), tmp_path)
    case = e["metrics"]["cases"]["report"]
    assert (case["gate"], case["tries"]) == ("fail", 2)  # one retry with the findings (G8.8)
    assert "new_name" in case["gate_errors"]
    assert e["passed"] is False
    assert json.loads((tmp_path / "parity.json").read_text(encoding="utf-8"))["baseline"] is None


def test_an_engine_error_is_recorded_as_a_fail(tmp_path):
    make_case(tmp_path / "fixtures", "report")
    empty_record(tmp_path)
    e = evaluate(Writer(error=EngineError("claude timed out after 60 s")), tmp_path)
    assert e["metrics"]["cases"]["report"]["gate"] == "error"
    assert e["passed"] is False


def test_a_limit_stops_the_eval_without_a_record(tmp_path):
    # A limit pauses the work. It is never a fail and never a pass (G8.1).
    make_case(tmp_path / "fixtures", "report")
    before = empty_record(tmp_path).read_text(encoding="utf-8")
    with pytest.raises(EnginesPaused):
        evaluate(Writer(error=EngineLimit("claude hit a usage, rate or token limit (usage limit)")), tmp_path)
    assert (tmp_path / "parity.json").read_text(encoding="utf-8") == before


def test_missing_copies_stop_the_eval_before_any_engine_runs(tmp_path):
    make_case(tmp_path / "fixtures", "report")
    make_case(tmp_path / "fixtures", "email", n=0)
    empty_record(tmp_path)
    engine = Writer(texts={"report": "\n\n".join(FUSED)})
    with pytest.raises(parity.ParityError, match="email") as err:
        evaluate(engine, tmp_path)
    assert "--make-copies" in str(err.value)
    assert engine.runs == []


@pytest.mark.parametrize("kw, word", [({"model": ""}, "model"), ({"version": "unknown"}, "version")])
def test_the_eval_needs_a_set_model_and_a_known_version(tmp_path, kw, word):
    make_case(tmp_path / "fixtures", "report")
    empty_record(tmp_path)
    engine = Writer(texts={"report": "\n\n".join(FUSED)}, **kw)
    with pytest.raises(parity.ParityError, match=word):
        evaluate(engine, tmp_path)
    assert engine.runs == []


def test_another_engine_waits_for_claudes_baseline(tmp_path):
    make_case(tmp_path / "fixtures", "report")
    empty_record(tmp_path)
    engine = Writer("spare", "1.0.0", "spare-model", texts={"report": "\n\n".join(FUSED)})
    with pytest.raises(parity.ParityError, match="--engine claude"):
        evaluate(engine, tmp_path, provider="Spare provider")
    assert engine.runs == []


def test_a_scan_scores_only_cases_that_passed_the_gate(tmp_path):
    # A detector scan is spent only on text that passed the gate (G5.4).
    make_case(tmp_path / "fixtures", "report")
    make_case(tmp_path / "fixtures", "email")
    empty_record(tmp_path)
    scanned = []

    def scan(job, name):
        scanned.append((Path(job).name, name))
        return 93

    texts = {"report": "\n\n".join(FUSED), "email": "\n\n".join(FUSED).replace("Northwind", "Contoso")}
    e = evaluate(Writer(texts=texts), tmp_path, scan=scan)
    assert scanned == [("report", "chunk_01/round-1.txt")]
    assert e["metrics"]["cases"]["report"]["v2"] == 93
    assert "v2" not in e["metrics"]["cases"]["email"]


# The copies come from StealthWriter, made by the operator with the worker's driver.
class FakeSW:
    """Saves copies the way the receiver does: <job>/<chunk>/vNN.json and vNN.txt."""

    def __init__(self, job, stop_after=None):
        self.job, self.calls, self.stop_after = job, [], stop_after

    def copies(self, chunk, n, start=1):
        self.calls.append((chunk, n, start))
        for v in range(start, n + 1):
            if self.stop_after is not None and v > self.stop_after:
                raise SWStop("the daily Humanize limit is reached")
            write(self.job / chunk / f"v{v:02d}.json", json.dumps({"chunk": chunk, "copy": v, "text": "",
                                                                    "sentences": []}))
            write(self.job / chunk / f"v{v:02d}.txt", "")


def test_an_open_fence_stops_the_eval_before_any_engine_runs(tmp_path, monkeypatch):
    # A new CLI version brings new permission code. It is tried before the engine is cleared (G4.2).
    monkeypatch.setattr(parity.fence, "check", lambda cfg: ["read a key: it must be refused"])
    monkeypatch.setattr(parity, "evaluate", lambda *a, **k: pytest.fail("the engine ran"))
    config = tmp_path / "c.toml"
    config.write_text(f'jobs_dir = "{(tmp_path / "jobs").as_posix()}"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="read a key"):
        parity.main(["--engine", "claude", "--config", str(config)])


def test_make_copies_fills_the_fixtures_from_stealthwriter(tmp_path):
    cases = tmp_path / "fixtures"
    make_case(cases, "email", n=0)
    make_case(cases, "report")
    job = tmp_path / "jobs" / "copies"
    sw = FakeSW(job)
    assert parity.make_copies(cases, job, sw) == ["email"]
    assert sw.calls == [("email", parity.COPIES, 1)]
    assert sorted(p.name for p in (cases / "email").glob("v*")) == [f"v{k:02d}.json" for k in range(1, 6)]
    assert (job / "chunks" / "email.txt").read_text(encoding="utf-8") == \
        (cases / "email" / "chunk.txt").read_text(encoding="utf-8")


def test_make_copies_keeps_what_was_saved_before_a_stop(tmp_path):
    cases = tmp_path / "fixtures"
    make_case(cases, "email", n=0)
    with pytest.raises(SWStop):
        parity.make_copies(cases, tmp_path / "jobs" / "a", FakeSW(tmp_path / "jobs" / "a", stop_after=2))
    assert sorted(p.name for p in (cases / "email").glob("v*.json")) == ["v01.json", "v02.json"]
    sw = FakeSW(tmp_path / "jobs" / "b")
    parity.make_copies(cases, tmp_path / "jobs" / "b", sw)
    assert sw.calls == [("email", parity.COPIES, 3)]


def test_the_fixtures_are_three_synthetic_business_chunks():
    cases = sorted(p for p in parity.FIXTURES.iterdir() if p.is_dir())
    assert [p.name for p in cases] == ["email", "proposal", "quarterly-report"]
    for case in cases:
        text = (case / "chunk.txt").read_text(encoding="utf-8")
        paras = fuse.paragraphs(text)
        assert len(paras) >= 3
        assert all(len(p.split()) >= 8 for p in paras)  # every paragraph is one the worker humanizes
        assert sum(len(p.split()) for p in paras) <= 1000  # one StealthWriter input
        terms = fuse.load_terms(case / "terms.txt")
        assert terms and [t for t in terms if t.lower() not in text.lower()] == []
        copies = [p.name for p in sorted(case.glob("v*.json"))]
        assert copies == [f"v{k:02d}.json" for k in range(1, len(copies) + 1)][:parity.COPIES]
