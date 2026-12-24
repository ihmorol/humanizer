import json

import docx
import pytest

from worker import engines, practice, queue
from worker.tests.sample import make_docx
from worker.tests.test_queue import CFG, FakeDB, order


def practice_order(tmp_path, text=None):
    src = tmp_path / "in.docx"
    if text:
        d = docx.Document()
        for p in text:
            d.add_paragraph(p)
        d.save(str(src))
    else:
        make_docx(src)
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": src.read_bytes()})
    logs = []
    done = queue.run_orders(db, tmp_path / "jobs", practice.make_sw, practice.fuse_fn(), CFG, log=logs.append)
    return db, done, logs


def test_a_practice_order_reaches_review_through_the_real_gate(tmp_path):
    db, done, logs = practice_order(tmp_path)
    assert done == 1, logs
    assert db.rows["o1"]["status"] == "review"
    folder = tmp_path / "jobs" / "o1" / "chunk_01"
    assert json.loads((folder / "round-1.gate.json").read_text(encoding="utf-8"))["ok"] is True
    assert (folder / "round-2.txt").exists()  # the first score is low, so the revision round runs too


def test_the_report_says_it_is_simulated(tmp_path):
    db, _, _ = practice_order(tmp_path)
    assert "simulated" in db.rows["o1"]["report"]["chunks"][0]["checks"].lower()


def test_text_the_gate_would_refuse_stays_as_it_was(tmp_path):
    hard = ("However, the team at Northwind Traders – our oldest client; since 2019 – will utilize 45% of the "
            "budget in order to finish by 3 March.")
    easy = "The report shows that we will utilize the new process in order to reduce the cost of every delivery."
    db, done, logs = practice_order(tmp_path, [hard, easy])
    assert done == 1, logs
    (tmp_path / "out.docx").write_bytes(db.files["outputs/u1/o1.docx"])
    got = [p.text for p in docx.Document(str(tmp_path / "out.docx")).paragraphs]
    assert got[0] == hard
    assert got[1] != easy and "45%" not in got[1]


@pytest.mark.parametrize("url", ["https://abc.supabase.co", "http://localhost.example.com:54321", "", "http://192.168.1.5:54321"])
def test_practice_refuses_a_real_project(url):
    with pytest.raises(SystemExit, match="local"):
        practice.check_local({"supabase_url": url})


def test_practice_accepts_this_computer():
    practice.check_local({"supabase_url": "http://127.0.0.1:54321"})


def test_the_practice_engine_is_not_a_fusion_engine():
    """The real worker takes its engines from the registry (G9.1): this one must not be there."""
    assert practice.Engine.name not in engines.NAMES
    with pytest.raises(ValueError):
        engines.get(practice.Engine.name, {})
