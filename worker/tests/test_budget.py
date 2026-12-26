"""Order budgets (G8.5) and the engine details of the report (G7.4)."""
import json
from datetime import timedelta

import pytest

from worker import budget, fuse, pipeline, queue
from worker.engines.base import EngineLimit, EnginesPaused, EngineUnavailable, Usage
from worker.sw_driver import SWStop
from worker.tests.sample import make_docx
from worker.tests.test_pipeline import FakeSW, NoCalls, fake_fuse
from worker.tests.test_queue import CFG, FakeDB, T0, docx_bytes, fake_sw, no_sw, order


class Engine:
    """Writes the original back (the gate accepts kept text), or does what `script` says first."""
    name, model, timeout = "claude", "model-x", 60

    def __init__(self, *script):
        self.script, self.runs = list(script), 0

    def version(self):
        return "9.9"

    def run(self, prompt, job, timeout):
        self.runs += 1
        todo = self.script.pop(0) if self.script else None
        if todo is not None:
            raise todo
        chunk = next(ln for ln in prompt.splitlines() if ln.startswith("Output file: "))[13:].split("/")[-2]
        text = (job / "chunks" / f"{chunk}.txt").read_text(encoding="utf-8")
        (job / chunk / f"round-{prompt_round(prompt)}.draft.txt").write_text(text, encoding="utf-8")
        return Usage("claude", "model-x", "9.9", 12.0, 1000, 200, 0.5)


def prompt_round(prompt):
    return next(ln for ln in prompt.splitlines() if ln.startswith("Output file: ")).split("round-")[1].split(".")[0]


def chain(engine, **kw):
    def run(job, chunk, n, r, scores):
        return fuse.fuse(job, chunk, n, r, scores, engines=[engine], **kw)
    return run


def used(job):
    return json.loads((job / "budget.json").read_text(encoding="utf-8"))


def test_a_spent_budget_pauses_the_order(tmp_path):
    """The order waits for the operator, with the reason. The next order goes on."""
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1), order(2)], files)
    engine = Engine()
    job = tmp_path / "jobs" / "o1"

    def spend_all(j, *a):
        if j.name == "o1":
            for _ in range(6):
                budget.Budget(j).spend("fusion calls of chunk_01", 6)
        return chain(engine)(j, *a)

    logs = []
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), spend_all, CFG, log=logs.append, now=T0) == 1
    assert db.rows["o1"]["status"] == "processing"
    assert db.rows["o1"]["pause_reason"] == "the budget is spent: 6 fusion calls of chunk_01"
    assert [n["kind"] for n in db.notices] == ["budget_spent"]
    assert db.rows["o2"]["status"] == "review"
    # The next passes spend nothing: no browser, no engine.
    runs = engine.runs
    queue.run_orders(db, tmp_path / "jobs", no_sw, chain(engine), CFG, log=logs.append, now=T0 + timedelta(hours=1))
    assert engine.runs == runs and db.rows["o1"]["status"] == "processing"
    queue.run_orders(db, tmp_path / "jobs", no_sw, chain(engine), CFG, log=logs.append, now=T0 + timedelta(hours=37))
    assert db.rows["o1"]["status"] == "failed"
    assert "the budget is spent" in db.rows["o1"]["fail_reason"]
    assert job.exists()


def test_retry_gives_a_fresh_budget(tmp_path):
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    job = tmp_path / "jobs" / "o1"
    with pytest.raises(budget.BudgetPause):
        budget.Budget(job).spend("scans", 0)
    for name in ("stopped_since", "paused_since", "attempts.txt"):
        (job / name).write_text("x", encoding="utf-8")
    # paid again: the operator pressed Retry
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), chain(Engine()), CFG, log=lambda m: None) == 1
    assert used(job)["used"] == {"fusion calls of chunk_01": 1, "scans": 1}


def test_a_limit_does_not_use_the_budget(tmp_path):
    job = tmp_path / "job"
    src = make_docx(tmp_path / "in.docx")
    engine = Engine(EngineLimit("limit"), EngineUnavailable("503"))
    for _ in range(2):
        with pytest.raises(EnginesPaused):
            pipeline.process(job, src, FakeSW(job, []), chain(engine), CFG)
    assert used(job)["used"]["fusion calls of chunk_01"] == 0


def test_a_crash_during_a_call_counts(tmp_path):
    """The worker dies in the middle of a call (power, a kill): each new pass would pay again."""
    job = tmp_path / "job"
    src = make_docx(tmp_path / "in.docx")
    for _ in range(3):
        with pytest.raises(KeyboardInterrupt):
            pipeline.process(job, src, FakeSW(job, []), chain(Engine(KeyboardInterrupt()), max_calls=3), CFG)
    engine = Engine()
    with pytest.raises(budget.BudgetPause, match="3 fusion calls of chunk_01"):
        pipeline.process(job, src, FakeSW(job, []), chain(engine, max_calls=3), CFG)
    assert engine.runs == 0


class StoppingSW(FakeSW):
    def __init__(self, job, err):
        super().__init__(job, [])
        self.err = err

    def check(self, name):
        raise self.err


def test_only_a_scan_that_was_used_counts(tmp_path):
    job = tmp_path / "job"
    src = make_docx(tmp_path / "in.docx")
    limit = SWStop("site says: daily limit")
    with pytest.raises(SWStop):
        pipeline.process(job, src, StoppingSW(job, limit), fake_fuse, CFG)
    assert used(job)["used"]["scans"] == 0
    for _ in range(2):
        with pytest.raises(SWStop):
            pipeline.process(job, src, StoppingSW(job, SWStop("no score (timeout)", scan_used=True)), fake_fuse, CFG | {"max_scans_per_order": 2})
    with pytest.raises(budget.BudgetPause, match="2 scans"):
        pipeline.process(job, src, NoCalls(), fake_fuse, CFG | {"max_scans_per_order": 2})


def test_a_normal_order_fits_its_budget(tmp_path):
    """Three rounds that miss the target use three scans; the default leaves one spare per chunk."""
    job = tmp_path / "job"
    pipeline.process(job, make_docx(tmp_path / "in.docx"), FakeSW(job, [70, 80, 85]), chain(Engine()), CFG)
    assert used(job)["used"] == {"fusion calls of chunk_01": 3, "scans": 3}


def test_the_report_carries_engine_model_and_usage(tmp_path):
    job = tmp_path / "job"
    report = pipeline.process(job, make_docx(tmp_path / "in.docx"), FakeSW(job, [80, 95]), chain(Engine()), CFG)
    row = report["chunks"][0]
    assert (row["engine"], row["model"], row["version"]) == ("claude", "model-x", "9.9")
    assert (row["tokens"], row["cost_usd"]) == (2400, 1.0)  # both rounds


def test_a_report_without_engine_details_still_works(tmp_path):
    job = tmp_path / "job"
    row = pipeline.process(job, make_docx(tmp_path / "in.docx"), FakeSW(job, [95]), fake_fuse, CFG)["chunks"][0]
    assert (row["engine"], row["model"], row["tokens"], row["cost_usd"]) == (None, None, 0, 0)


def test_gate_warnings_reach_things_to_check(tmp_path):
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), chain(Engine()), CFG, log=lambda m: None)
    checks = db.rows["o1"]["report"]["chunks"][0]["checks"]
    assert "Kept exactly as the customer wrote it: paragraph 1, paragraph 2" in checks


def test_the_gates_warnings_reach_the_operator_in_plain_words():
    text = queue.gate_warnings([
        {"para": 0, "rule": "not_humanized", "detail": "S2 is the original sentence"},
        {"para": 1, "rule": "negation", "detail": 'a "not" was lost'},
        {"para": 1, "rule": "direction", "detail": "up and down may have changed places"},
        {"para": 2, "rule": "not_humanized", "detail": "the paragraph is the original"}])
    assert text.splitlines() == [
        "Kept exactly as the customer wrote it: paragraph 1 (S2), paragraph 3",
        'Compare with the original: paragraph 2 (a "not" was lost, up and down may have changed places)']
    assert queue.gate_warnings([]) == ""


def test_a_local_run_says_how_to_go_on(tmp_path, monkeypatch, capsys):
    from worker import run_local
    job = tmp_path / "job"
    with pytest.raises(budget.BudgetPause):
        budget.Budget(job).spend("scans", 0)
    cfg = tmp_path / "c.toml"
    cfg.write_text("", encoding="utf-8")
    monkeypatch.setattr(run_local, "fuser", lambda cfg: fake_fuse)
    monkeypatch.setattr(run_local, "StealthWriter", lambda *a, **k: pytest.fail("opened StealthWriter"))
    monkeypatch.setattr("sys.argv", ["run_local", str(make_docx(tmp_path / "in.docx")), "--job", str(job), "--config", str(cfg)])
    with pytest.raises(SystemExit) as stop:
        run_local.main()
    assert stop.value.code == 1
    err = capsys.readouterr().err
    assert "the budget is spent: 0 scans" in err and "budget.json" in err
