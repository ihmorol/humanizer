import json
from contextlib import contextmanager

import pytest

from worker import queue
from worker.supa import SupaError
from worker.sw_driver import SWStop
from worker.tests.sample import make_docx
from worker.tests.test_pipeline import FakeSW, fake_fuse

CFG = dict(copies=5, target_human=90, max_rounds=3, chunk_target=900, chunk_max=1000)


def order(i, status="paid", words=2000, **kw):
    return {"id": f"o{i}", "user_id": "u1", "status": status, "kind": "docx", "words": words,
            "input_path": f"u1/in{i}.docx", "created_at": f"2026-12-14T10:0{i}:00+00:00",
            "files_deleted_at": None, **kw}


class FakeDB:
    def __init__(self, orders, files=None):
        self.rows = {o["id"]: dict(o) for o in orders}
        self.files = dict(files or {})

    def orders(self, **f):
        rows = sorted(self.rows.values(), key=lambda o: o["created_at"])
        return [dict(o) for o in rows if all(o.get(k) == v for k, v in f.items())]

    def update_order(self, oid, expect, values):
        o = self.rows.get(oid)
        if o is None or o["status"] != expect:
            return None
        o.update(values)
        return dict(o)

    def download(self, bucket, path):
        return self.files[f"{bucket}/{path}"]

    def upload(self, bucket, path, data, ctype):
        self.files[f"{bucket}/{path}"] = data


def docx_bytes(tmp_path, name="in.docx"):
    return make_docx(tmp_path / name).read_bytes()


def fake_sw(scores=(95,)):
    @contextmanager
    def make(job):
        yield FakeSW(job, list(scores) * 10)
    return make


def no_sw(job):
    raise AssertionError("StealthWriter opened")


def test_a_paid_order_reaches_review(tmp_path):
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None) == 1
    row = db.rows["o1"]
    assert row["status"] == "review"
    assert row["output_path"] == "u1/o1.docx"
    assert db.files["outputs/u1/o1.docx"][:2] == b"PK"
    assert row["score"] == 95
    assert row["report"]["chunks"][0]["checks"] == ""


@pytest.mark.parametrize("text", [
    "## 4. Things to check\n- x\n- y\n\n## Round 2\n",
    "**Things to check:** - x\n- y\n## Round 2\n",
    "- Things to check:\n- x\n- y\n# Round 2\n",
])
def test_checks_formats(tmp_path, text):
    log = tmp_path / "log.md"
    log.write_text(text, encoding="utf-8")
    got = queue.checks(log)
    assert "x" in got and "y" in got and "Round" not in got and "heck" not in got


def test_checks_come_from_the_log(tmp_path):
    log = tmp_path / "log.md"
    log.write_text("# Round 1\nbase v03\n\n## Things to check\n- the 12% figure\n- client name\n\n## Round 2\n...",
                   encoding="utf-8")
    assert queue.checks(log) == "- the 12% figure\n- client name"
    assert queue.checks(tmp_path / "missing.md") == ""


def test_the_last_checks_list_wins(tmp_path):
    log = tmp_path / "log.md"
    log.write_text("Things to check:\n- old\n# Round 2\nThings to check:\n- new\n", encoding="utf-8")
    assert queue.checks(log) == "- new"


def test_a_mispriced_order_fails_before_stealthwriter(tmp_path):
    db = FakeDB([order(1, words=5)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    assert queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None) == 0
    assert db.rows["o1"]["status"] == "failed"
    assert "priced for 5" in db.rows["o1"]["fail_reason"]


def test_swstop_fails_the_order_and_ends_the_pass(tmp_path):
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1), order(2)], files)

    @contextmanager
    def stopped(job):
        raise SWStop("StealthWriter needs a login")
        yield

    queue.run_orders(db, tmp_path / "jobs", stopped, fake_fuse, CFG, log=lambda m: None)
    assert db.rows["o1"]["status"] == "failed"
    assert db.rows["o1"]["fail_reason"].startswith("StealthWriter: ")
    assert db.rows["o2"]["status"] == "paid"


def test_other_errors_fail_only_that_order(tmp_path):
    db = FakeDB([order(1), order(2)], {"inputs/u1/in1.docx": b"not a docx",
                                       "inputs/u1/in2.docx": docx_bytes(tmp_path)})
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None) == 1
    assert db.rows["o1"]["status"] == "failed"
    assert db.rows["o1"]["fail_reason"]
    assert db.rows["o2"]["status"] == "review"


def test_network_errors_leave_the_order_processing(tmp_path):
    class Down(FakeDB):
        def download(self, bucket, path):
            raise SupaError("GET /storage -> 503: down")

    db = Down([order(1)])
    with pytest.raises(SupaError):
        queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None)
    assert db.rows["o1"]["status"] == "processing"


def test_processing_orders_resume_first(tmp_path):
    seen = []

    @contextmanager
    def recording(job):
        seen.append(job.name)
        yield FakeSW(job, [95] * 10)

    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1), order(2, status="processing")], files)
    queue.run_orders(db, tmp_path / "jobs", recording, fake_fuse, CFG, log=lambda m: None)
    assert seen == ["o2", "o1"]


def test_an_order_changed_by_an_admin_is_skipped(tmp_path):
    class Raced(FakeDB):
        def orders(self, **f):
            got = super().orders(**f)
            if f.get("status") == "paid":
                self.rows["o1"]["status"] = "refunded"  # the admin refunds between list and claim
            return got

    db = Raced([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    assert queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None) == 0
    assert db.rows["o1"]["status"] == "refunded"


def test_deleted_files_fail_the_order(tmp_path):
    db = FakeDB([order(1, files_deleted_at="2026-12-28T00:00:00+00:00")])
    queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None)
    assert db.rows["o1"]["status"] == "failed"
    assert "deleted" in db.rows["o1"]["fail_reason"]


def test_a_finished_job_is_uploaded_without_stealthwriter(tmp_path):
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path)}
    db = FakeDB([order(1)], files)
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None)
    db.rows["o1"].update(status="processing")  # as if the upload step had crashed
    assert queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None) == 1
    assert db.rows["o1"]["status"] == "review"


def test_a_404_fails_the_order_and_the_queue_goes_on(tmp_path):
    class Missing(FakeDB):
        def download(self, bucket, path):
            if path == "u1/in1.docx":
                raise SupaError("GET /storage -> 404: gone", status=404)
            return super().download(bucket, path)

    db = Missing([order(1), order(2)], {"inputs/u1/in2.docx": docx_bytes(tmp_path)})
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None) == 1
    assert db.rows["o1"]["status"] == "failed"
    assert db.rows["o2"]["status"] == "review"


def test_a_503_leaves_the_order_processing(tmp_path):
    class Down(FakeDB):
        def download(self, bucket, path):
            raise SupaError("down", status=503)

    db = Down([order(1)])
    with pytest.raises(SupaError):
        queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None)
    assert db.rows["o1"]["status"] == "processing"


def test_a_file_error_fails_only_that_order(tmp_path):
    class Perm(FakeDB):
        def download(self, bucket, path):
            raise PermissionError("denied")

    db = Perm([order(1)])
    queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None)
    assert db.rows["o1"]["status"] == "failed"


def test_an_order_that_left_processing_is_not_counted(tmp_path):
    class Taken(FakeDB):
        def update_order(self, oid, expect, values):
            if values.get("status") == "review":
                return None
            return super().update_order(oid, expect, values)

    db = Taken([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None) == 0


def test_document_text_stays_out_of_fail_reason(tmp_path):
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})

    def bad_fuse(*a, **k):
        raise KeyError("Q3 revenue for ACME Corp")

    queue.run_orders(db, tmp_path / "jobs", fake_sw(), bad_fuse, CFG, log=lambda m: None)
    assert db.rows["o1"]["status"] == "failed"
    assert db.rows["o1"]["fail_reason"] == "KeyError: see the worker log"
    assert "ACME" in (tmp_path / "jobs" / "o1" / "error.txt").read_text(encoding="utf-8")
