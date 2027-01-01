import csv
import json
import os
import socket
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest

from worker import queue
from worker.budget import BudgetPause
from worker.supa import RECORD, SupaError
from worker.engines.base import EngineLimit, EnginesPaused, EngineUnavailable
from worker.sw_driver import NoDesktop, Rest, SWStop
from worker.tests.sample import LONG, LONG2, make_docx, make_pdf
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
        self.notices, self.seen_at = [], []
        self.version_2 = True  # most tests here are about the automatic work

    def automatic(self):
        return self.version_2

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

    def recent_notices(self, kind, since_iso, order_id=None):
        return [n for n in self.notices if n["kind"] == kind and n["created_at"] > since_iso
                and order_id in (None, n["order_id"])]

    def add_notice(self, kind, detail, order_id=None):
        self.notices.append({"kind": kind, "detail": detail, "order_id": order_id,
                             "created_at": datetime.now(timezone.utc).isoformat()})

    def seen(self, when_iso):
        self.seen_at.append(when_iso)

    def records(self):
        return [{k: o.get(k) for k in RECORD} for o in self.rows.values()]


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


def test_an_order_from_a_pdf_tells_the_operator_to_compare_the_layout(tmp_path):
    pdf = make_pdf(tmp_path / "in.pdf", [[(72, 700, 11, False, LONG[:80]), (72, 686, 11, False, LONG[80:]), (72, 640, 11, False, LONG2)]])
    db = FakeDB([order(1, kind="pdf", input_path="u1/in1.pdf")], {"inputs/u1/in1.pdf": pdf.read_bytes()})
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None) == 1
    checks = db.rows["o1"]["report"]["chunks"][0]["checks"]
    assert checks.startswith("Made from a PDF: compare the headings, lists and tables with the customer's file.")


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


def test_swstop_keeps_the_order_and_ends_the_pass(tmp_path):
    """A login page or the daily limit is the operator's job, not the order's fault: the
    order stays processing and resumes next pass; the queue behind it is not touched."""
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1), order(2)], files)
    logs = []

    @contextmanager
    def stopped(job):
        raise SWStop("StealthWriter needs a login")
        yield

    assert queue.run_orders(db, tmp_path / "jobs", stopped, fake_fuse, CFG, log=logs.append) == 0
    assert db.rows["o1"]["status"] == "processing"
    assert not db.rows["o1"].get("fail_reason")
    assert db.rows["o2"]["status"] == "paid"
    assert any("needs a login" in m for m in logs)


T0 = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)


def stops_for(bad_id):
    """StealthWriter stops on one order only (e.g. over its word limit); the rest run."""
    @contextmanager
    def make(job):
        if job.name == bad_id:
            raise SWStop("no button (over the word limit?)")
        yield FakeSW(job, [95] * 10)
    return make


def test_the_first_stop_pauses_and_records_when(tmp_path):
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1), order(2)], files)
    queue.run_orders(db, tmp_path / "jobs", stops_for("o1"), fake_fuse, CFG, log=lambda m: None, now=T0)
    assert db.rows["o1"]["status"] == "processing"
    assert db.rows["o2"]["status"] == "paid"
    assert (tmp_path / "jobs" / "o1" / "stopped_since").read_text(encoding="utf-8") == T0.isoformat()
    # a later stop keeps the first time
    queue.run_orders(db, tmp_path / "jobs", stops_for("o1"), fake_fuse, CFG, log=lambda m: None,
                     now=T0 + timedelta(hours=5))
    assert (tmp_path / "jobs" / "o1" / "stopped_since").read_text(encoding="utf-8") == T0.isoformat()


def test_an_order_stopping_for_36_hours_fails_and_the_queue_goes_on(tmp_path):
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1, status="processing"), order(2)], files)
    job = tmp_path / "jobs" / "o1"
    job.mkdir(parents=True)
    (job / "stopped_since").write_text(T0.isoformat(), encoding="utf-8")
    done = queue.run_orders(db, tmp_path / "jobs", stops_for("o1"), fake_fuse, CFG, log=lambda m: None,
                            now=T0 + timedelta(hours=37))
    assert db.rows["o1"]["status"] == "failed"
    assert db.rows["o1"]["fail_reason"] == "StealthWriter kept stopping for 36 hours: no button (over the word limit?)"
    assert done == 1 and db.rows["o2"]["status"] == "review"


def test_reaching_review_clears_the_stop_time(tmp_path):
    db = FakeDB([order(1, status="processing")], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    job = tmp_path / "jobs" / "o1"
    job.mkdir(parents=True)
    (job / "stopped_since").write_text(T0.isoformat(), encoding="utf-8")
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None) == 1
    assert not (job / "stopped_since").exists()


# G8.1: an engine limit pauses the order, like a StealthWriter stop. It never fails it early.
def paused_fuse(job, chunk, n_paras, round_no, scores):
    raise EnginesPaused("claude hit a usage, rate or token limit (usage limit)")


def test_a_paused_order_stays_processing(tmp_path):
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1), order(2)], files)
    logs = []
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=logs.append, now=T0) == 0
    assert db.rows["o1"]["status"] == "processing"
    assert not db.rows["o1"].get("fail_reason")
    assert db.rows["o2"]["status"] == "paid"  # every engine is limited: the pass ends
    assert any("usage limit" in m for m in logs)
    assert (tmp_path / "jobs" / "o1" / "paused_since").exists()


def test_an_engine_limit_that_escapes_also_pauses(tmp_path):
    def limited(*a):
        raise EngineLimit("claude hit a usage, rate or token limit (429)")

    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), limited, CFG, log=lambda m: None, now=T0)
    assert db.rows["o1"]["status"] == "processing"


def test_an_unreachable_engine_that_escapes_also_pauses(tmp_path):
    def unreachable(*a):
        raise EngineUnavailable("claude could not be reached (API Error: Connection error)")

    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), unreachable, CFG, log=lambda m: None, now=T0)
    assert db.rows["o1"]["status"] == "processing"


def test_a_paused_order_fails_after_36_hours(tmp_path):
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path)}
    db = FakeDB([order(1)], files)
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=lambda m: None, now=T0)
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=lambda m: None,
                     now=T0 + timedelta(hours=35))
    assert db.rows["o1"]["status"] == "processing"
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=lambda m: None,
                     now=T0 + timedelta(hours=37))
    assert db.rows["o1"]["status"] == "failed"
    assert db.rows["o1"]["fail_reason"].startswith("every fusion engine stayed limited for 36 hours")
    assert not (tmp_path / "jobs" / "o1" / "paused_since").exists()  # an admin retry starts afresh


def test_a_paused_order_that_made_progress_keeps_waiting(tmp_path):
    # 36 hours without progress fail the order, not 36 hours of a long order that moves on.
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=lambda m: None, now=T0)
    folder = tmp_path / "jobs" / "o1" / "chunk_01"
    (folder / "round-1.txt").write_text("A round that passed the gate.", encoding="utf-8")
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=lambda m: None,
                     now=T0 + timedelta(hours=30))
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=lambda m: None,
                     now=T0 + timedelta(hours=40))
    assert db.rows["o1"]["status"] == "processing"


def test_a_pause_does_not_count_as_a_network_attempt(tmp_path):
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    for h in range(3):
        queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=lambda m: None,
                         now=T0 + timedelta(hours=h))
    assert not (tmp_path / "jobs" / "o1" / "attempts.txt").exists()
    assert db.rows["o1"]["status"] == "processing"


def test_reaching_review_clears_the_pause_time(tmp_path):
    db = FakeDB([order(1, status="processing")], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    job = tmp_path / "jobs" / "o1"
    job.mkdir(parents=True)
    (job / "paused_since").write_text(json.dumps({"since": T0.isoformat(), "rounds": 0}), encoding="utf-8")
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None) == 1
    assert not (job / "paused_since").exists()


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
    assert queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None) == 0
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
    assert queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None) == 0
    assert db.rows["o1"]["status"] == "processing"


class DownFor(FakeDB):
    """Storage answers 503 for one input only."""

    def download(self, bucket, path):
        if path == "u1/in1.docx":
            raise SupaError("GET /storage -> 503: down", status=503)
        return super().download(bucket, path)


def test_a_network_error_on_one_order_does_not_block_the_next(tmp_path):
    db = DownFor([order(1), order(2)], {"inputs/u1/in2.docx": docx_bytes(tmp_path)})
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None) == 1
    assert db.rows["o1"]["status"] == "processing"
    assert db.rows["o2"]["status"] == "review"


def test_the_fifth_network_failure_fails_the_order(tmp_path):
    db = DownFor([order(1)])
    for _ in range(4):
        queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None)
        assert db.rows["o1"]["status"] == "processing"
    queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None)
    assert db.rows["o1"]["status"] == "failed"
    assert db.rows["o1"]["fail_reason"].startswith("gave up after 5 attempts: ")
    assert "503" in db.rows["o1"]["fail_reason"]


def test_the_attempt_count_survives_a_failed_fail(tmp_path):
    """If marking the order failed hits the network too, the count must not reset to 0."""
    class DownEverywhere(DownFor):
        def update_order(self, oid, expect, values):
            if values.get("status") == "failed":
                raise SupaError("PATCH /orders -> 503: down", status=503)
            return super().update_order(oid, expect, values)

    db = DownEverywhere([order(1, status="processing")])  # a newly paid order starts at 0
    job = tmp_path / "jobs" / "o1"
    job.mkdir(parents=True)
    (job / "attempts.txt").write_text("4", encoding="utf-8")
    with pytest.raises(SupaError):
        queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None)
    assert db.rows["o1"]["status"] == "processing"
    assert (job / "attempts.txt").read_text(encoding="utf-8") == "5"


def test_a_download_cut_short_leaves_no_input_behind(tmp_path, monkeypatch):
    """A half-written input would pass as the real file on the next pass."""
    import pathlib

    def torn_write(self, data):
        with open(self, "wb") as f:
            f.write(data[:10])
        raise OSError("disk full")

    db = FakeDB([order(1, status="processing")], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    monkeypatch.setattr(pathlib.Path, "write_bytes", torn_write)
    with pytest.raises(OSError):
        queue.handle(db, db.rows["o1"], tmp_path / "jobs" / "o1", no_sw, fake_fuse, CFG)
    assert not (tmp_path / "jobs" / "o1" / "input.docx").exists()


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
    assert db.rows["o1"]["fail_reason"] == "KeyError: error.txt in the order's folder on the worker PC has the details"
    details = (tmp_path / "jobs" / "o1" / "error.txt").read_text(encoding="utf-8")
    assert "ACME" in details and "in bad_fuse" in details  # where it happened, not only what


NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)


class StoreDB(FakeDB):
    """FakeDB plus storage listing, removal and retention queries."""

    def __init__(self, orders, objects):
        super().__init__(orders)
        self.objects = dict(objects)  # "bucket/user/file" -> created_at
        self.deleted_at = {}

    def expired_orders(self, cutoff_iso):
        cutoff = datetime.fromisoformat(cutoff_iso)
        return [dict(o) for o in self.rows.values()
                if datetime.fromisoformat(o["created_at"]) < cutoff and not o.get("files_deleted_at")]

    def deletion_requests(self):
        return [dict(o) for o in self.rows.values() if o.get("delete_requested_at") and not o.get("files_deleted_at")]

    def set_files_deleted(self, oid, when):
        self.rows[oid]["files_deleted_at"] = when

    def input_paths(self):
        return {o["input_path"] for o in self.rows.values()}

    def list(self, bucket, prefix=""):
        names = [k[len(bucket) + 1:] for k in self.objects if k.startswith(bucket + "/")]
        if not prefix:
            return [{"name": u, "id": None, "created_at": None} for u in sorted({n.split("/")[0] for n in names})]
        return [{"name": n.split("/", 1)[1], "id": "x", "created_at": self.objects[f"{bucket}/{n}"]}
                for n in names if n.startswith(prefix + "/")]

    def remove(self, bucket, paths):
        for p in paths:
            self.objects.pop(f"{bucket}/{p}", None)


def test_sweep_deletes_old_orders_files_and_job_folders(tmp_path):
    old = order(1, status="delivered", created_at="2026-12-10T00:00:00+00:00", output_path="u1/o1.docx")
    new = order(2, status="review", created_at="2026-12-25T00:00:00+00:00", output_path="u1/o2.docx")
    db = StoreDB([old, new], {"inputs/u1/in1.docx": "2026-12-10T00:00:00Z", "outputs/u1/o1.docx": "2026-12-11T00:00:00Z",
                              "inputs/u1/in2.docx": "2026-12-25T00:00:00Z", "outputs/u1/o2.docx": "2026-12-25T00:00:00Z"})
    (tmp_path / "jobs" / "o1").mkdir(parents=True)
    (tmp_path / "jobs" / "o2").mkdir(parents=True)
    assert queue.sweep(db, tmp_path / "jobs", 14, now=NOW) == 1
    assert set(db.objects) == {"inputs/u1/in2.docx", "outputs/u1/o2.docx"}
    assert db.rows["o1"]["files_deleted_at"] == NOW.isoformat()
    assert db.rows["o2"]["files_deleted_at"] is None
    assert not (tmp_path / "jobs" / "o1").exists()
    assert (tmp_path / "jobs" / "o2").exists()


def test_sweep_keeps_the_mark_off_while_the_job_folder_survives(tmp_path, monkeypatch):
    """rmtree ignores errors (a file open in Word): mark the order only once the folder is gone."""
    old = order(1, status="delivered", created_at="2026-12-10T00:00:00+00:00")
    db = StoreDB([old], {"inputs/u1/in1.docx": "2026-12-10T00:00:00Z"})
    (tmp_path / "jobs" / "o1").mkdir(parents=True)
    real_rmtree = queue.shutil.rmtree
    monkeypatch.setattr(queue.shutil, "rmtree", lambda *a, **k: None)
    logs = []
    queue.sweep(db, tmp_path / "jobs", 14, now=NOW, log=logs.append)
    assert not db.rows["o1"]["files_deleted_at"]
    assert any("o1" in m for m in logs)
    monkeypatch.setattr(queue.shutil, "rmtree", real_rmtree)
    assert queue.sweep(db, tmp_path / "jobs", 14, now=NOW) == 1
    assert db.rows["o1"]["files_deleted_at"] == NOW.isoformat()


class Stuck(StoreDB):
    """The files of order o1 can't be removed."""

    def remove(self, bucket, paths):
        if paths == ["u1/in1.docx"]:
            raise SupaError("DELETE /storage/v1/object/inputs -> 400: broken", 400)
        super().remove(bucket, paths)


def test_one_order_that_cannot_be_cleaned_keeps_no_other_files_alive(tmp_path):
    rows = [order(i, status="delivered", created_at=f"2026-12-15T0{i}:00:00+00:00") for i in (1, 2)]
    db = Stuck(rows, {"inputs/u1/in2.docx": "2026-12-15T00:00:00Z", "inputs/u9/old.docx": "2026-12-01T00:00:00Z"})
    with pytest.raises(SupaError, match="broken"):  # the pass still says that something went wrong
        queue.sweep(db, tmp_path / "jobs", 14, now=NOW)
    assert db.objects == {} and db.rows["o2"]["files_deleted_at"] == NOW.isoformat()
    assert not db.rows["o1"]["files_deleted_at"]
    assert db.notices == []  # less than a day late: the next pass may do it


@pytest.mark.parametrize("asked", [False, True])
def test_the_operator_hears_of_files_that_are_a_day_late(tmp_path, asked):
    """We promise the 14 days (G2.3), and an early deletion on request."""
    row = order(1, status="delivered", created_at="2026-12-28T00:00:00+00:00", delete_requested_at="2026-12-28T10:00:00+00:00") \
        if asked else order(1, status="delivered", created_at="2026-12-14T10:00:00+00:00")
    db = Stuck([row], {})
    for _ in range(2):  # two passes, one email
        with pytest.raises(SupaError):
            queue.sweep(db, tmp_path / "jobs", 14, now=NOW)
    [notice] = db.notices
    assert notice["kind"] == "files_not_deleted" and "1 order" in notice["detail"] and "O1" in notice["detail"]


def test_a_folder_that_stays_open_is_late_too(tmp_path, monkeypatch):
    db = StoreDB([order(1, status="delivered", created_at="2026-12-10T00:00:00+00:00")], {})
    (tmp_path / "jobs" / "o1").mkdir(parents=True)
    monkeypatch.setattr(queue.shutil, "rmtree", lambda *a, **k: None)
    assert queue.sweep(db, tmp_path / "jobs", 14, now=NOW) == 0
    assert [n["kind"] for n in db.notices] == ["files_not_deleted"]


def test_a_result_that_no_order_has_goes_after_14_days_too(tmp_path):
    """A corrected file can arrive after the order's files were deleted."""
    db = StoreDB([order(2, status="delivered", created_at="2026-12-25T00:00:00+00:00", output_path="u1/o2.docx")],
                 {"outputs/u1/o1.docx": "2026-12-15T00:00:00Z", "outputs/u1/o2.docx": "2026-12-26T00:00:00Z"})
    queue.sweep(db, tmp_path / "jobs", 14, now=NOW)
    assert set(db.objects) == {"outputs/u1/o2.docx"}


def test_sweep_deletes_old_abandoned_uploads_only(tmp_path):
    db = StoreDB([], {"inputs/u9/old.docx": "2026-12-01T00:00:00Z", "inputs/u9/fresh.docx": "2026-12-29T23:00:00Z"})
    queue.sweep(db, tmp_path / "jobs", 14, now=NOW)
    assert set(db.objects) == {"inputs/u9/fresh.docx"}


def test_abandoned_uploads_are_looked_for_once_a_day(tmp_path):
    # It lists the folder of every customer: too many calls for each pass.
    db, listed = StoreDB([], {"inputs/u9/old.docx": "2026-12-01T00:00:00Z"}), []
    real = db.list
    db.list = lambda *a: listed.append(a) or real(*a)
    queue.sweep(db, tmp_path / "jobs", 14, now=NOW)
    assert set(db.objects) == set() and listed
    listed.clear()
    queue.sweep(db, tmp_path / "jobs", 14, now=NOW + timedelta(hours=20))
    assert listed == []
    queue.sweep(db, tmp_path / "jobs", 14, now=NOW + timedelta(hours=25))
    assert listed


def test_a_failed_look_for_uploads_is_done_again_next_pass(tmp_path):
    db = StoreDB([], {"inputs/u9/old.docx": "2026-12-01T00:00:00Z"})
    real, db.list = db.list, lambda *a: (_ for _ in ()).throw(SupaError("down", 503))
    with pytest.raises(SupaError):
        queue.sweep(db, tmp_path / "jobs", 14, now=NOW)
    db.list = real
    queue.sweep(db, tmp_path / "jobs", 14, now=NOW + timedelta(minutes=15))
    assert set(db.objects) == set()


def saved(folder):
    """The lists of orders on this PC: {file name: rows}."""
    out = {}
    for path in sorted(folder.iterdir()):
        with path.open(encoding="utf-8-sig", newline="") as f:
            out[path.name] = list(csv.DictReader(f))
    return out


def test_once_a_day_a_list_of_all_orders_is_saved_on_this_pc(tmp_path):
    # The free Supabase plan makes no backups, and who paid what stands nowhere else.
    db = FakeDB([order(1, status="delivered", email="a@example.com", price_bdt=1000, trx_id="9AB3CD45EF"),
                 order(2, status="refunded", email="b@example.com", price_bdt=500, trx_id="8AB3CD45EF", refund_bdt=500)])
    queue.save_records(db, tmp_path, NOW)
    lists = saved(tmp_path / "records")
    assert list(lists) == ["2026-12-30.csv"]
    first, second = lists["2026-12-30.csv"]
    assert (first["id"], first["email"], first["price_bdt"], first["trx_id"], first["refund_bdt"]) == \
        ("o1", "a@example.com", "1000", "9AB3CD45EF", "")
    assert (second["status"], second["refund_bdt"]) == ("refunded", "500")
    db.rows.clear()  # the database is lost: the next list is empty, and the earlier one is still there
    queue.save_records(db, tmp_path, NOW + timedelta(hours=1))
    assert len(saved(tmp_path / "records")["2026-12-30.csv"]) == 2
    queue.save_records(db, tmp_path, NOW + timedelta(days=1))
    assert {name: len(rows) for name, rows in saved(tmp_path / "records").items()} == {"2026-12-30.csv": 2, "2026-12-31.csv": 0}


def test_the_lists_of_the_last_30_days_stay(tmp_path):
    for day in range(33):
        queue.save_records(FakeDB([order(1)]), tmp_path, NOW + timedelta(days=day))
    names = list(saved(tmp_path / "records"))
    assert len(names) == 30 and names[0] == "2027-01-02.csv" and names[-1] == "2027-01-31.csv"


def test_a_spreadsheet_runs_nothing_from_the_list(tmp_path):
    queue.save_records(FakeDB([order(1, email="=1+1@example.com")]), tmp_path, NOW)
    [row] = saved(tmp_path / "records")["2026-12-30.csv"]
    assert row["email"] == "'=1+1@example.com"


def test_a_list_that_could_not_be_read_leaves_no_file(tmp_path):
    db = FakeDB([order(1)])
    db.records = lambda: (_ for _ in ()).throw(SupaError("down", 503))
    with pytest.raises(SupaError):
        queue.save_records(db, tmp_path, NOW)
    assert not list(tmp_path.rglob("*.csv"))


def test_sweep_after_a_crash_is_retried_and_idempotent(tmp_path):
    """Files removed but files_deleted_at not set: the next pass finishes the job."""
    old = order(1, status="delivered", created_at="2026-12-10T00:00:00+00:00")

    class Crashy(StoreDB):
        crash = True

        def set_files_deleted(self, oid, when):
            if self.crash:
                raise SupaError("down", status=503)
            super().set_files_deleted(oid, when)

    db = Crashy([old], {"inputs/u1/in1.docx": "2026-12-10T00:00:00Z"})
    with pytest.raises(SupaError):
        queue.sweep(db, tmp_path / "jobs", 14, now=NOW)
    assert not db.rows["o1"]["files_deleted_at"]
    db.crash = False
    assert queue.sweep(db, tmp_path / "jobs", 14, now=NOW) == 1
    assert db.rows["o1"]["files_deleted_at"] == NOW.isoformat()


def test_main_needs_a_supabase_url(tmp_path):
    cfg = tmp_path / "c.toml"
    cfg.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit, match="supabase_url"):
        queue.main(["--config", str(cfg)])


def test_a_sweep_failure_is_logged_and_orders_still_run(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "c.toml"
    cfg.write_text('supabase_url = "https://x.supabase.co"\n', encoding="utf-8")
    ran = []

    def broken_sweep(*a, **k):
        raise SupaError("DELETE /storage -> 500: boom", status=500)

    monkeypatch.setattr(queue, "LOCK_PORT", 0)
    monkeypatch.setattr(queue, "read_secret", lambda cfg: "key")
    monkeypatch.setattr(queue, "Supabase", lambda url, key: FakeDB([]))
    monkeypatch.setattr(queue, "sweep", broken_sweep)
    monkeypatch.setattr(queue, "fuser", lambda cfg: None)  # no real engine CLI in this test
    monkeypatch.setattr(queue, "run_orders", lambda *a, **k: ran.append(1) or 0)
    assert queue.main(["--config", str(cfg)]) == 0
    assert ran == [1]
    out = capsys.readouterr().out
    assert "Traceback" in out and "boom" in out

@pytest.mark.parametrize("records_work", [True, False])
def test_the_daily_list_never_stops_the_orders(tmp_path, monkeypatch, capsys, records_work):
    cfg, ran, db = tmp_path / "c.toml", [], FakeDB([order(1)])
    cfg.write_text(f'supabase_url = "https://x.supabase.co"\njobs_dir = "{(tmp_path / "jobs").as_posix()}"\n', encoding="utf-8")
    if not records_work:
        db.records = lambda: (_ for _ in ()).throw(SupaError("GET /rest/v1/orders -> 500: boom", status=500))
    monkeypatch.setattr(queue, "LOCK_PORT", 0)
    monkeypatch.setattr(queue, "read_secret", lambda cfg: "key")
    monkeypatch.setattr(queue, "Supabase", lambda url, key: db)
    monkeypatch.setattr(queue, "sweep", lambda *a, **k: 0)
    monkeypatch.setattr(queue, "fuser", lambda cfg: None)
    monkeypatch.setattr(queue, "run_orders", lambda *a, **k: ran.append(1) or 0)
    assert queue.main(["--config", str(cfg)]) == 0
    assert ran == [1]
    assert len(list((tmp_path / "jobs").glob("records/*.csv"))) == records_work
    assert ("list of orders was not saved" in capsys.readouterr().out) is not records_work


def test_main_runs_no_order_without_a_cleared_engine(tmp_path, monkeypatch, capsys):
    """No engine has a parity pass (G9.1): retention still runs, but no order is claimed."""
    cfg = tmp_path / "c.toml"
    cfg.write_text('supabase_url = "https://x.supabase.co"\n', encoding="utf-8")
    swept = []

    def no_engine(cfg):
        raise queue.FuseError("no fusion engine has a parity pass (G9.1)")

    monkeypatch.setattr(queue, "LOCK_PORT", 0)
    monkeypatch.setattr(queue, "read_secret", lambda cfg: "key")
    db = FakeDB([order(1)])
    monkeypatch.setattr(queue, "Supabase", lambda url, key: db)
    monkeypatch.setattr(queue, "sweep", lambda *a, **k: swept.append(1) or 0)
    monkeypatch.setattr(queue, "fuser", no_engine)
    monkeypatch.setattr(queue, "run_orders", lambda *a, **k: pytest.fail("ran orders"))
    assert queue.main(["--config", str(cfg)]) == 1
    assert swept == [1]
    assert "no fusion engine has a parity pass" in capsys.readouterr().out
    assert [n["kind"] for n in db.notices] == ["no_engine"]  # a paid order waits: tell the operator
    db.rows.clear()
    db.notices.clear()
    assert queue.main(["--config", str(cfg)]) == 1
    assert db.notices == []  # nobody waits: the log is enough


def test_by_hand_a_pass_cleans_up_and_leaves_the_orders_to_the_operator(tmp_path, monkeypatch, capsys):
    """Version 1: no AI engine and no StealthWriter are set up, and that is no problem to tell anybody."""
    cfg = tmp_path / "c.toml"
    cfg.write_text(f'supabase_url = "https://x.supabase.co"\njobs_dir = "{(tmp_path / "jobs").as_posix()}"\n', encoding="utf-8")
    swept, db = [], FakeDB([order(1), order(2, status="processing")])
    db.version_2 = False
    monkeypatch.setattr(queue, "LOCK_PORT", 0)
    monkeypatch.setattr(queue, "read_secret", lambda cfg: "key")
    monkeypatch.setattr(queue, "Supabase", lambda url, key: db)
    monkeypatch.setattr(queue, "sweep", lambda *a, **k: swept.append(1) or 3)
    monkeypatch.setattr(queue, "fuser", lambda cfg: pytest.fail("looked for an engine"))
    monkeypatch.setattr(queue, "StealthWriter", lambda *a, **k: pytest.fail("opened StealthWriter"))
    assert queue.main(["--config", str(cfg)]) == 0
    assert swept == [1] and len(db.seen_at) == 1
    assert len(list((tmp_path / "jobs").glob("records/*.csv"))) == 1
    assert [o["status"] for o in db.rows.values()] == ["paid", "processing"] and db.notices == []
    assert "3 order(s) cleaned; by hand" in capsys.readouterr().out
    # An order that version 2 had begun would wait for ever: the operator gets it, with the reason.
    assert "by hand" in db.rows["o2"]["pause_reason"] and "pause_reason" not in db.rows["o1"]
    db.rows["o2"]["pause_reason"] = "StealthWriter needs a login"
    assert queue.main(["--config", str(cfg)]) == 0
    assert db.rows["o2"]["pause_reason"] == "StealthWriter needs a login"


def test_main_refuses_a_jobs_dir_inside_the_project(tmp_path, monkeypatch):
    """Fusion could not write there (the project is Edit-denied): stop before any StealthWriter scan."""
    cfg = tmp_path / "c.toml"
    cfg.write_text('supabase_url = "https://x.supabase.co"\njobs_dir = "%s"\n'
                   % (queue.ROOT / "jobs").as_posix(), encoding="utf-8")
    monkeypatch.setattr(queue, "Supabase", lambda *a: pytest.fail("connected"))
    with pytest.raises(SystemExit, match="outside the project folder"):
        queue.main(["--config", str(cfg)])


def test_a_second_worker_exits_quietly(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "c.toml"
    cfg.write_text('supabase_url = "https://x.supabase.co"\n', encoding="utf-8")
    monkeypatch.setattr(queue, "Supabase", lambda *a: pytest.fail("connected while another worker runs"))
    held = socket.socket()
    held.bind(("127.0.0.1", 0))  # a free port: a worker running on this PC must not break the test
    monkeypatch.setattr(queue, "LOCK_PORT", held.getsockname()[1])
    try:
        assert queue.main(["--config", str(cfg)]) == 0
    finally:
        held.close()
    assert "another worker is running" in capsys.readouterr().out


def test_schedule_script_parses():
    import shutil
    import subprocess
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps:
        pytest.skip("no PowerShell here")
    script = (queue.ROOT / "worker" / "schedule.ps1").as_posix()
    cmd = ("$e=$null; [System.Management.Automation.Language.Parser]::ParseFile("
           f"'{script}', [ref]$null, [ref]$e) | Out-Null; if ($e) {{ $e; exit 1 }}")
    assert subprocess.run([ps, "-NoProfile", "-Command", cmd], capture_output=True).returncode == 0


def test_schedule_runs_python_in_utf8_mode():
    # stdout redirected to the log file is cp1252 on Windows without -X utf8
    script = (queue.ROOT / "worker" / "schedule.ps1").read_text(encoding="utf-8")
    assert "-X utf8 -m worker.queue" in script


# Plan 5, Task 5: the operator hears about a stop, and sees why an order waits.
def stopped_sw(job):
    raise SWStop("StealthWriter needs a login")


def test_a_stop_shows_its_reason_and_adds_one_notice(tmp_path):
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    for h in (0, 1, 2):
        queue.run_orders(db, tmp_path / "jobs", stopped_sw, fake_fuse, CFG, log=lambda m: None, now=T0 + timedelta(hours=h))
    assert db.rows["o1"]["pause_reason"] == "StealthWriter needs a login"
    assert [(n["kind"], n["detail"], n["order_id"]) for n in db.notices] == [
        ("stealthwriter_stopped", "StealthWriter needs a login", "o1")]


def test_a_limited_engine_shows_its_reason_too(tmp_path):
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=lambda m: None, now=T0)
    assert "usage limit" in db.rows["o1"]["pause_reason"]
    assert [n["kind"] for n in db.notices] == ["engines_paused"]


def test_the_same_stop_is_told_again_after_12_hours(tmp_path):
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    queue.run_orders(db, tmp_path / "jobs", stopped_sw, fake_fuse, CFG, log=lambda m: None)
    db.notices[0]["created_at"] = (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
    queue.run_orders(db, tmp_path / "jobs", stopped_sw, fake_fuse, CFG, log=lambda m: None,
                     now=datetime.now(timezone.utc) + timedelta(hours=1, minutes=1))  # the rest is over
    assert len(db.notices) == 2


def test_the_reason_goes_away_when_work_goes_on(tmp_path):
    db = FakeDB([order(1, status="processing", pause_reason="StealthWriter needs a login")],
                {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    seen = []

    def fuse(job, *a):
        seen.append(db.rows["o1"]["pause_reason"])  # the operator can't retry or refund a running order
        return fake_fuse(job, *a)

    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fuse, CFG, log=lambda m: None) == 1
    assert seen == [None]


def test_an_order_the_operator_took_back_is_left_alone(tmp_path):
    class Refunded(FakeDB):
        def update_order(self, oid, expect, values):
            return None  # refunded between the read and the resume

    db = Refunded([order(1, status="processing", pause_reason="x")])
    assert queue.run_orders(db, tmp_path / "jobs", no_sw, no_fuse_, CFG, log=lambda m: None) == 0


def no_fuse_(*a):
    raise AssertionError("fused")


def test_a_failed_alert_never_stops_the_queue(tmp_path):
    class NoNotices(FakeDB):
        def recent_notices(self, *a):
            raise SupaError("down", status=503)

    db = NoNotices([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    logs = []
    queue.run_orders(db, tmp_path / "jobs", stopped_sw, fake_fuse, CFG, log=logs.append)
    assert db.rows["o1"]["status"] == "processing"
    assert any("operator" in m for m in logs)


def test_two_orders_with_a_spent_budget_give_two_notices(tmp_path):
    # One order used to hide the other one's email for 12 hours.
    def spent(job, *a):
        raise BudgetPause("the budget is spent: 6 fusion calls of chunk_01")

    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1), order(2)], files)
    for _ in range(2):
        queue.run_orders(db, tmp_path / "jobs", fake_sw(), spent, CFG, log=lambda m: None)
    assert [(n["kind"], n["order_id"]) for n in db.notices] == [("budget_spent", "o1"), ("budget_spent", "o2")]


def test_after_an_account_stop_the_browser_stays_closed_for_a_while(tmp_path):
    # Every pass would open Chrome on the login page or on the spent daily limit.
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db, opened, logs = FakeDB([order(1), order(2)], files), [], []

    @contextmanager
    def needs_login(job):
        opened.append(job.name)
        raise SWStop("StealthWriter needs a login")
        yield

    def one_pass(minutes, make=needs_login):
        return queue.run_orders(db, tmp_path / "jobs", make, fake_fuse, CFG, log=logs.append, now=T0 + timedelta(minutes=minutes))

    one_pass(0)
    one_pass(15)
    one_pass(45)
    assert opened == ["o1"]
    assert db.rows["o1"]["pause_reason"] == "StealthWriter needs a login"  # still on the operator's page
    assert db.rows["o2"]["status"] == "paid"  # not taken: for the customer nothing started yet
    assert "2 order(s) wait" in logs[-1]
    one_pass(61)
    assert opened == ["o1", "o1"]
    # A login ends the rest at once.
    Rest(tmp_path / "jobs").end()
    assert one_pass(62, fake_sw()) == 2


def test_without_a_desktop_the_operator_is_told_and_no_rest_starts(tmp_path):
    # After a power cut nobody is signed in, so Chrome can't open. StealthWriter was not asked
    # for anything: a sign-in is enough, and the next pass goes on.
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db, opened = FakeDB([order(1), order(2)], files), []

    @contextmanager
    def no_desktop(job):
        opened.append(job.name)
        raise NoDesktop("sign in to the worker PC")
        yield

    def one_pass(minutes, make):
        return queue.run_orders(db, tmp_path / "jobs", make, fake_fuse, CFG, log=lambda m: None, now=T0 + timedelta(minutes=minutes))

    assert one_pass(0, no_desktop) == 0
    assert opened == ["o1"]  # the next order would need the window too
    assert db.rows["o1"]["pause_reason"] == "sign in to the worker PC"
    assert db.rows["o2"]["status"] == "paid"
    assert [n["kind"] for n in db.notices] == ["stealthwriter_stopped"]
    assert one_pass(15, fake_sw()) == 2


def test_a_finished_order_is_uploaded_while_stealthwriter_rests(tmp_path):
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None, now=T0)
    db.rows["o1"].update(status="processing")
    Rest(tmp_path / "jobs").start(T0, 60, "daily limit")
    assert queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None, now=T0) == 1


def test_an_order_that_waits_for_the_engine_opens_no_browser(tmp_path):
    # A usage limit lasts for hours: a Chrome window every 15 minutes helps nobody.
    db = FakeDB([order(1)], {"inputs/u1/in1.docx": docx_bytes(tmp_path)})
    queue.run_orders(db, tmp_path / "jobs", fake_sw(), paused_fuse, CFG, log=lambda m: None, now=T0)  # makes the copies
    queue.run_orders(db, tmp_path / "jobs", no_sw, paused_fuse, CFG, log=lambda m: None, now=T0)
    assert "usage limit" in db.rows["o1"]["pause_reason"]


def test_a_stop_of_one_order_lets_the_next_one_go_on(tmp_path):
    # A text over the word limit or without a score says nothing about the other orders.
    @contextmanager
    def make(job):
        if job.name == "o1":
            raise SWStop("chunk_01: no score (timeout)", order_only=True)
        yield FakeSW(job, [95] * 10)

    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1), order(2)], files)
    assert queue.run_orders(db, tmp_path / "jobs", make, fake_fuse, CFG, log=lambda m: None, now=T0) == 1
    assert (db.rows["o1"]["status"], db.rows["o2"]["status"]) == ("processing", "review")
    assert db.rows["o1"]["pause_reason"] == "chunk_01: no score (timeout)"
    assert Rest(tmp_path / "jobs").until(T0) is None
    assert [(n["kind"], n["order_id"]) for n in db.notices] == [("order_stuck", "o1")]
    # The order itself rests too, and a Retry by the operator ends that.
    queue.run_orders(db, tmp_path / "jobs", no_sw, fake_fuse, CFG, log=lambda m: None, now=T0 + timedelta(minutes=15))
    assert db.rows["o1"]["status"] == "processing"
    db.rows["o1"]["status"] = "paid"
    assert queue.run_orders(db, tmp_path / "jobs", fake_sw(), fake_fuse, CFG, log=lambda m: None,
                            now=T0 + timedelta(minutes=30)) == 1


def test_a_stuck_order_does_not_hide_a_login_stop(tmp_path):
    # The operator hears about the login at once, not 12 hours later.
    files = {"inputs/u1/in1.docx": docx_bytes(tmp_path), "inputs/u1/in2.docx": docx_bytes(tmp_path, "b.docx")}
    db = FakeDB([order(1), order(2)], files)

    @contextmanager
    def make(job):
        raise SWStop("no score (timeout)", order_only=True) if job.name == "o1" else SWStop("needs a login")
        yield

    queue.run_orders(db, tmp_path / "jobs", make, fake_fuse, CFG, log=lambda m: None, now=T0)
    assert [(n["kind"], n["order_id"]) for n in db.notices] == [("order_stuck", "o1"), ("stealthwriter_stopped", "o2")]


def test_two_orders_stopped_in_one_pass_mean_the_site_has_a_problem(tmp_path):
    seen = []

    @contextmanager
    def make(job):
        seen.append(job.name)
        raise SWStop("no output before timeout", order_only=True)
        yield

    files = {f"inputs/u1/in{i}.docx": docx_bytes(tmp_path, f"{i}.docx") for i in (1, 2, 3)}
    db = FakeDB([order(1), order(2), order(3)], files)
    queue.run_orders(db, tmp_path / "jobs", make, fake_fuse, CFG, log=lambda m: None, now=T0)
    assert seen == ["o1", "o2"]
    assert db.rows["o3"]["status"] == "paid"
    assert Rest(tmp_path / "jobs").until(T0) is not None


@pytest.mark.skipif(os.name != "posix", reason="Windows keeps a user's folders private by itself")
def test_customer_files_are_private_on_the_worker_pc(tmp_path, monkeypatch):
    jobs = tmp_path / "jobs"
    jobs.mkdir(mode=0o755)
    cfg = tmp_path / "c.toml"
    cfg.write_text(f'supabase_url = "https://x.supabase.co"\njobs_dir = "{jobs.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setattr(queue, "LOCK_PORT", 0)
    monkeypatch.setattr(queue, "read_secret", lambda cfg: "key")
    monkeypatch.setattr(queue, "Supabase", lambda url, key: FakeDB([]))
    monkeypatch.setattr(queue, "sweep", lambda *a, **k: 0)
    monkeypatch.setattr(queue, "fuser", lambda cfg: None)
    monkeypatch.setattr(queue, "run_orders", lambda *a, **k: (jobs / "new.txt").write_text("x") * 0)
    old = os.umask(0o022)
    try:
        queue.main(["--config", str(cfg)])
    finally:
        os.umask(old)
    assert jobs.stat().st_mode & 0o777 == 0o700
    assert (jobs / "new.txt").stat().st_mode & 0o777 == 0o600


def test_an_early_deletion_happens_on_the_next_pass(tmp_path):
    asked = order(1, status="delivered", created_at="2026-12-29T00:00:00+00:00", output_path="u1/o1.docx",
                  delete_requested_at="2026-12-29T12:00:00+00:00")
    db = StoreDB([asked], {"inputs/u1/in1.docx": "2026-12-29T00:00:00Z", "outputs/u1/o1.docx": "2026-12-29T02:00:00Z"})
    (tmp_path / "jobs" / "o1").mkdir(parents=True)
    assert queue.sweep(db, tmp_path / "jobs", 14, now=NOW) == 1
    assert db.objects == {}
    assert db.rows["o1"]["files_deleted_at"] == NOW.isoformat()
    assert not (tmp_path / "jobs" / "o1").exists()
    assert queue.sweep(db, tmp_path / "jobs", 14, now=NOW) == 0


def test_a_pass_records_that_the_worker_ran(tmp_path, monkeypatch):
    cfg = tmp_path / "c.toml"
    cfg.write_text(f'supabase_url = "https://x.supabase.co"\njobs_dir = "{(tmp_path / "jobs").as_posix()}"\n', encoding="utf-8")
    # Placed now: the pass runs with the real clock, and after 14 days it deletes an order's files.
    db = StoreDB([order(1, created_at=datetime.now(timezone.utc).isoformat())], {})
    db.files["inputs/u1/in1.docx"] = docx_bytes(tmp_path)
    monkeypatch.setattr(queue, "LOCK_PORT", 0)
    monkeypatch.setattr(queue, "read_secret", lambda cfg: "key")
    monkeypatch.setattr(queue, "Supabase", lambda url, key: db)
    monkeypatch.setattr(queue, "fuser", lambda cfg: fake_fuse)
    monkeypatch.setattr(queue, "StealthWriter", lambda job, *a, **k: fake_sw()(job))
    assert queue.main(["--config", str(cfg)]) == 0
    assert db.rows["o1"]["status"] == "review"
    assert len(db.seen_at) == 2  # at the start, and at each fusion of a long order
