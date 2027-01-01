"""Take paid orders from Supabase, humanize them, and hand them back for review.

    python -m worker.queue            one pass: retention, then every waiting order

worker/schedule.py runs a pass every 15 minutes, on Linux and on Windows. One
worker at a time; an order stopped half way resumes on the next pass.

In version 1 the operator does the work by hand (the setting `automatic` is false). A pass then
only deletes old files and saves the list of orders.
"""
import argparse
import csv
import json
import re
import shutil
import socket
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

from worker import ROOT, load_config, pipeline, private_folder, read_secret
from worker.budget import Budget, BudgetPause
from worker.engines.base import EngineLimit, EnginesPaused, EngineUnavailable
from worker.fuse import FuseError, check_job, fuser
from worker.supa import RECORD, Supabase, SupaError
from worker.sw_driver import NoDesktop, Rest, StealthWriter, SWStop, WhenNeeded

EXT = {"docx": "docx", "pdf": "pdf", "text": "txt"}
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
WORD_SLACK = 1.10  # the web app counts with mammoth/unpdf, the worker with python-docx/pypdf


def checks(log):
    """The last "Things to check" list in a chunk's log.md, for the operator."""
    if not log.exists():
        return ""
    parts = re.split(r"(?im)^[#*\-\d.\s]*things to check[*:\s]*", log.read_text(encoding="utf-8"))
    if len(parts) < 2:
        return ""
    return re.split(r"(?m)^#", parts[-1], maxsplit=1)[0].strip()[:2000]


def gate_warnings(warnings):
    """The gate's warnings in plain words: text that no copy could replace faithfully (G6.2), and
    places where the meaning may have changed (G6.1)."""
    kept, compare = {}, {}
    for w in warnings:
        if w["rule"] == "not_humanized":
            found = re.match(r"S\d+", w["detail"])
            kept.setdefault(w["para"] + 1, []).append(found.group(0) if found else None)
        else:
            compare.setdefault(w["para"] + 1, []).append(w["detail"])
    lines = []
    for title, paras in (("Kept exactly as the customer wrote it", kept), ("Compare with the original", compare)):
        parts = [f"paragraph {n}" + (f" ({', '.join(d)})" if all(d) else "") for n, d in sorted(paras.items())]
        if parts:
            lines.append(f"{title}: {', '.join(parts)}")
    return "\n".join(lines)


FROM_PDF = "Made from a PDF: compare the headings, lists and tables with the customer's file."


def fresh(job):
    """A newly paid order, or one the operator sent back with Retry: every count starts again."""
    for name in ("budget.json", "stopped_since", "paused_since", "attempts.txt"):
        (Path(job) / name).unlink(missing_ok=True)
    Rest(job).end()


def _fail(db, order, reason, log=print):
    if db.update_order(order["id"], "processing", {"status": "failed", "fail_reason": reason[:300]}) is None:
        log(f"{order['id']}: could not mark failed, it left processing meanwhile")


def _transient(err):
    """Worth retrying next pass: transport errors, 408, 429, 5xx, a dropped connection."""
    if isinstance(err, SupaError):
        return err.status is None or err.status in (408, 429) or err.status >= 500
    return isinstance(err, (ConnectionError, TimeoutError))


MAX_ATTEMPTS = 5  # network failures of one order before it is failed


def _attempt(job):
    """Count one more network failure of this order in its job folder; returns the count."""
    f = Path(job) / "attempts.txt"
    try:
        n = int(f.read_text(encoding="utf-8")) + 1
    except (OSError, ValueError):
        n = 1
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(str(n), encoding="utf-8")
    return n


NOTICE_GAP = timedelta(hours=12)  # one email per kind of stop, not one per pass
ABOUT_ONE_ORDER = ("budget_spent", "order_stuck")  # the operator decides about each: one email per order


def _tell(db, kind, reason, order_id=None, log=print):
    """Queue an email for the operator (worker/mail.py sends it), once per kind in 12 hours.
    Best effort: a failed alert never stops the work."""
    about = order_id if kind in ABOUT_ONE_ORDER else None
    try:
        if not db.recent_notices(kind, (datetime.now(timezone.utc) - NOTICE_GAP).isoformat(), about):
            db.add_notice(kind, reason[:300], order_id)
    except SupaError as err:
        log(f"the operator was not told about {kind}: {err}")


def _pause(db, order, kind, reason, log=print):
    """The order waits in processing: show the operator why, and send one email."""
    try:
        db.update_order(order["id"], "processing", {"pause_reason": reason[:300]})
    except SupaError as err:
        log(f"{order['id']}: the pause reason was not saved: {err}")
    _tell(db, kind, reason, order["id"], log)


def _seen(db):
    """Best effort: the admin pages show when the worker last ran."""
    try:
        db.seen(datetime.now(timezone.utc).isoformat())
    except SupaError as err:
        print(f"the last run was not recorded: {err}")


STOP_LIMIT = timedelta(hours=36)  # longer than the daily-limit reset: the order itself is the problem


def _stopped_since(job, now):
    """When StealthWriter first stopped on this order; records `now` on the first stop."""
    f = Path(job) / "stopped_since"
    try:
        return datetime.fromisoformat(f.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(now.isoformat(), encoding="utf-8")
        return now


def _rounds_done(job):
    """Gated rounds on disk: the order's progress."""
    return sum(1 for p in Path(job).glob("chunk_*/round-*.txt") if re.fullmatch(r"round-\d+\.txt", p.name))


def _paused_since(job, now):
    """When the fusion engines last stopped this order with no progress since; records
    `now` on the first pause and again after any round that passed the gate."""
    f = Path(job) / "paused_since"
    done = _rounds_done(job)
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        since, rounds = datetime.fromisoformat(data["since"]), int(data["rounds"])
    except (OSError, ValueError, KeyError, TypeError):
        since, rounds = None, -1
    if since is None or done > rounds:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"since": now.isoformat(), "rounds": done}), encoding="utf-8")
        return now
    return since


def handle(db, order, job, make_sw, fuse, cfg):
    """One claimed order (status processing): humanize it and send it to review."""
    if order.get("files_deleted_at"):
        raise ValueError("the files were deleted after 14 days")
    job.mkdir(parents=True, exist_ok=True)
    Budget(job).check()  # before the browser opens
    src = job / f"input.{EXT[order['kind']]}"
    if not src.exists():  # via .tmp: a torn write must not pass as the input next pass
        tmp = src.with_name(src.name + ".tmp")
        tmp.write_bytes(db.download("inputs", order["input_path"]))
        tmp.replace(src)
    pipeline.prepare(job, src, cfg)
    words = pipeline.source_words(job)
    if words > order["words"] * WORD_SLACK + 20:
        raise ValueError(f"the file has {words} words but was priced for {order['words']}")
    if not (job / "report.json").exists():
        with WhenNeeded(lambda: make_sw(job)) as sw:
            pipeline.process(job, src, sw, fuse, cfg)
    report = json.loads((job / "report.json").read_text(encoding="utf-8"))
    for row in report["chunks"]:
        row["checks"] = "\n".join(filter(None, [checks(job / row["chunk"] / "log.md"), gate_warnings(row.pop("warnings", []))]))
    if order["kind"] == "pdf" and report["chunks"]:  # its layout was worked out from the page
        first = report["chunks"][0]
        first["checks"] = "\n".join(filter(None, [FROM_PDF, first["checks"]]))
    out = f"{order['user_id']}/{order['id']}.docx"
    db.upload("outputs", out, (job / "result.docx").read_bytes(), DOCX)
    if db.update_order(order["id"], "processing",
                       {"status": "review", "output_path": out, "score": report["score"], "report": report}) is None:
        raise RuntimeError("the order left processing meanwhile")


def run_orders(db, jobs_dir, make_sw, fuse, cfg, log=print, now=None):
    """Resume processing orders, then claim paid ones, oldest first. Returns how many
    reached review.
    SWStop about the account (a login, a check, the daily limit): the browser stays closed for
    sw_rest_minutes, and until then only an order with a finished result goes on. SWStop about
    one text: only that order rests and the next one goes on, but two of those in one pass
    mean that the site has a problem. An order that keeps stopping for STOP_LIMIT fails.
    NoDesktop (nobody is signed in on the worker PC) ends the pass, and the next one tries again.
    EnginesPaused (every fusion engine is limited or unreachable) ends the pass with the order
    still processing; it fails only after STOP_LIMIT without a new gated round (G8.1).
    now: the clock, for tests."""
    minutes, rest = cfg.get("sw_rest_minutes", 60), Rest(jobs_dir)
    done = waiting = stops = 0
    for order in db.orders(status="processing") + db.orders(status="paid"):
        job = Path(jobs_dir) / order["id"]
        if not (job / "report.json").exists():
            t = now or datetime.now(timezone.utc)
            if rest.until(t) or (order["status"] == "processing" and Rest(job).until(t)):
                waiting += 1  # a paid one is not claimed: for the customer nothing started yet
                continue
        if order["status"] == "paid":
            fresh(job)
            order = db.update_order(order["id"], "paid", {"status": "processing"})
        elif order.get("pause_reason"):  # it runs again: from here the operator can't retry or refund it
            order = db.update_order(order["id"], "processing", {"pause_reason": None})
        if order is None:  # an admin changed it meanwhile
            continue
        try:
            handle(db, order, job, make_sw, fuse, cfg)
        except SWStop as err:  # the order stays processing and goes on after the rest
            t = now or datetime.now(timezone.utc)
            if t - _stopped_since(job, t) < STOP_LIMIT:
                stops += 1
                alone = err.order_only and stops == 1
                if not isinstance(err, NoDesktop):
                    Rest(job if alone else jobs_dir).start(t, minutes, str(err))
                log(f"{order['id']}: StealthWriter stopped, {'this order rests' if alone else 'the operator must act'}: {err}")
                _pause(db, order, "order_stuck" if alone else "stealthwriter_stopped", str(err), log)
                if isinstance(err, NoDesktop):
                    break  # the next order needs the window too
                continue
            _fail(db, order, f"StealthWriter kept stopping for 36 hours: {err}", log)
            (job / "stopped_since").unlink(missing_ok=True)  # after _fail: an admin retry starts afresh
            log(f"{order['id']}: failed: StealthWriter kept stopping")
            continue
        except (EnginesPaused, EngineLimit, EngineUnavailable) as err:  # G8.1: pause, never fail early
            t = now or datetime.now(timezone.utc)
            if t - _paused_since(job, t) < STOP_LIMIT:
                log(f"{order['id']}: no fusion engine can run now, the order waits: {err}")
                _pause(db, order, "engines_paused", str(err), log)
                break
            _fail(db, order, f"every fusion engine stayed limited for 36 hours: {err}", log)
            (job / "paused_since").unlink(missing_ok=True)  # after _fail: an admin retry starts afresh
            log(f"{order['id']}: failed: the fusion engines stayed limited")
            continue
        except BudgetPause as err:  # G8.5: this order waits for the operator, the queue goes on
            t = now or datetime.now(timezone.utc)
            if t - _paused_since(job, t) < STOP_LIMIT:
                log(f"{order['id']}: {err}, the operator must decide")
                _pause(db, order, "budget_spent", str(err), log)
                continue
            _fail(db, order, f"nobody decided for 36 hours: {err}", log)
            log(f"{order['id']}: failed: {err}")
            continue
        except Exception as err:  # noqa: BLE001 - one bad order must not stop the queue
            if _transient(err):  # network: the order stays processing; the next one goes on
                n = _attempt(job)
                if n < MAX_ATTEMPTS:
                    log(f"{order['id']}: network error, try {n} of {MAX_ATTEMPTS}, again next pass: {err}")
                    continue
                reason = f"gave up after {MAX_ATTEMPTS} attempts: {(str(err) or type(err).__name__)[:200]}"
            elif isinstance(err, (ValueError, SupaError)):
                reason = str(err) or type(err).__name__
            else:  # may quote the customer's document: keep it out of the database
                reason = f"{type(err).__name__}: error.txt in the order's folder on the worker PC has the details"
                try:
                    (job / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
                except OSError:
                    pass
            _fail(db, order, reason, log)
            (job / "attempts.txt").unlink(missing_ok=True)  # after _fail: an admin retry starts afresh
            log(f"{order['id']}: failed: {type(err).__name__}")
            continue
        (job / "stopped_since").unlink(missing_ok=True)
        (job / "paused_since").unlink(missing_ok=True)
        done += 1
        log(f"{order['id']}: ready for review")
    if waiting:
        log(f"StealthWriter rests: {waiting} order(s) wait")
    return done


def _abandoned(db, jobs_dir, cutoff, now):
    """Delete uploads that never became an order, and results that outlived theirs. Once a day: this
    lists every customer's folder."""
    mark = Path(jobs_dir) / "uploads_checked"
    try:
        if now - datetime.fromisoformat(mark.read_text(encoding="utf-8").strip()) < timedelta(days=1):
            return
    except (OSError, ValueError, TypeError):
        pass
    # A result is younger than its order. So one that is older than the cutoff has none that still keeps files.
    for bucket, used in (("inputs", db.input_paths()), ("outputs", ())):
        for folder in db.list(bucket):
            for obj in db.list(bucket, folder["name"]):
                path = f"{folder['name']}/{obj['name']}"
                # no created_at: age unknown, so keep it (an upload may be in progress)
                if obj.get("id") and obj.get("created_at") and path not in used \
                        and datetime.fromisoformat(obj["created_at"]) < cutoff:
                    db.remove(bucket, [path])
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text(now.isoformat(), encoding="utf-8")


def _due(order, days):
    """When the files of an order must be gone: after the retention days, or earlier on request."""
    due = datetime.fromisoformat(order["created_at"]) + timedelta(days=days)
    asked = order.get("delete_requested_at")
    return min(due, datetime.fromisoformat(asked)) if asked else due


def sweep(db, jobs_dir, days, now=None, log=print):
    """Delete customer files `days` after the order, or on the next pass when the customer
    asked for it: storage objects, the local job folder, and uploads that never became an
    order. Returns how many orders were cleaned.
    Every step is idempotent and files_deleted_at is set last, so a crash just means the
    next pass repeats the removals. An order that can't be cleaned stops no other one: its error
    is raised at the end, and the operator gets an email when it is a day late (G2.3)."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    expired = {o["id"]: o for o in db.expired_orders(cutoff.isoformat()) + db.deletion_requests()}
    left, failed = [], None
    for o in expired.values():
        try:
            db.remove("inputs", [o["input_path"]])
            if o.get("output_path"):
                db.remove("outputs", [o["output_path"]])
            job = Path(jobs_dir) / o["id"]
            shutil.rmtree(job, ignore_errors=True)
            if job.exists():  # a file held open (Word, an editor): the next pass tries again
                log(f"{o['id']}: job folder not fully deleted, retried next pass")
                left.append(o)
                continue
            db.set_files_deleted(o["id"], now.isoformat())
        except (SupaError, OSError) as err:
            log(f"{o['id']}: files not deleted, retried next pass: {err}")
            left.append(o)
            failed = failed or err
    late = [o["id"][:8].upper() for o in left if _due(o, days) < now - timedelta(days=1)]
    if late:
        _tell(db, "files_not_deleted", f"{len(late)} order{'s' if len(late) > 1 else ''}: {', '.join(late[:20])}", log=log)
    _abandoned(db, jobs_dir, cutoff, now)
    if failed:
        raise failed
    return len(expired) - len(left)


RECORDS_KEPT = 30


def save_records(db, jobs_dir, now):
    """Once a day a list of all orders, for our accounts: the free Supabase plan makes no backups,
    and who paid what stands nowhere else. Nothing of a document is in it. An old list is never
    changed, so orders that are lost in the database are still in yesterday's list."""
    folder = Path(jobs_dir) / "records"
    today = folder / f"{now:%Y-%m-%d}.csv"
    if today.exists():
        return
    rows = db.records()
    folder.mkdir(parents=True, exist_ok=True)
    tmp = today.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.DictWriter(f, RECORD)
        out.writeheader()
        # A customer chose the email address: a spreadsheet must not read it as a formula.
        out.writerows({k: f"'{v}" if str(v)[:1] in "=+-@" and v else v for k, v in row.items()} for row in rows)
    tmp.replace(today)
    for old in sorted(folder.glob("*.csv"))[:-RECORDS_KEPT]:
        old.unlink()


LOCK_PORT = 8764  # holding this port is the lock: the OS frees it if the worker crashes


def one_pass(cfg, make_sw, make_fuse, port):
    """Retention, then every waiting order, by one worker at a time. make_fuse raises
    FuseError when no engine may run: then no order is claimed (G9.1). Returns the exit code."""
    try:
        check_job(cfg["jobs_dir"])
    except FuseError as err:
        sys.exit(f"jobs_dir: {err}")
    private_folder(cfg["jobs_dir"])
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", port))
    except OSError:
        print("another worker is running")
        return 0
    try:
        db = Supabase(cfg["supabase_url"], read_secret(cfg))
        _seen(db)
        try:
            cleaned = sweep(db, cfg["jobs_dir"], cfg["retention_days"])
        except Exception:  # noqa: BLE001 - retention retries next pass; orders must still run
            print(f"retention failed, retried next pass:\n{traceback.format_exc()}")
            cleaned = 0
        try:
            save_records(db, cfg["jobs_dir"], datetime.now(timezone.utc))
        except Exception as err:  # noqa: BLE001 - tried again next pass; orders must still run
            print(f"the list of orders was not saved, tried again next pass: {type(err).__name__}: {err}")
        if not db.automatic():
            for o in db.orders(status="processing"):  # begun before the owner went back to version 1
                if not o.get("pause_reason"):
                    db.update_order(o["id"], "processing", {"pause_reason": "the work is by hand now: upload the finished document, or refund it"})
            print(f"retention: {cleaned} order(s) cleaned; by hand: the operator does the orders")
            return 0
        try:
            fuse_fn = make_fuse()
        except FuseError as err:  # paid orders wait for a cleared engine
            print(f"retention: {cleaned} order(s) cleaned; no orders run: {err}")
            if db.orders(status="paid") or db.orders(status="processing"):
                _tell(db, "no_engine", str(err))
            return 1

        def fuse_and_beat(*args, **kwargs):
            _seen(db)  # a long order keeps a pass busy for hours
            return fuse_fn(*args, **kwargs)

        done = run_orders(db, cfg["jobs_dir"], make_sw, fuse_and_beat, cfg)
        print(f"retention: {cleaned} order(s) cleaned; {done} order(s) ready for review")
        return 0
    finally:
        lock.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path)
    args = ap.parse_args(argv)
    cfg = load_config(args.config) if args.config else load_config()
    if not cfg["supabase_url"]:
        sys.exit("set supabase_url in worker/config.toml")

    def make_sw(job):
        return StealthWriter(job, cfg["browser_profile"], headless=cfg["headless"])

    return one_pass(cfg, make_sw, lambda: fuser(cfg), LOCK_PORT)


if __name__ == "__main__":
    sys.exit(main())
