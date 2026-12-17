# Worker Order Queue Implementation Plan (Plan 3)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The worker PC takes paid orders from Supabase, humanizes them with the Plan 1 pipeline, uploads the result for operator review, deletes customer files after 14 days, and runs every 15 minutes from Windows Task Scheduler.

**Architecture:** `worker/supa.py` is a tiny HTTPS client (stdlib `urllib`) for the PostgREST and Storage calls, authenticated with the Supabase secret key read from a file outside the project folder. `worker/queue.py` holds the order loop (`run_orders`), the retention sweep (`sweep`) and the CLI (`python -m worker.queue`). Plan 1's pipeline, fusion and StealthWriter driver get the hardening the Plan 1 final review deferred. One database migration tightens two function grants the Supabase security advisor flagged.

**Tech Stack:** Python 3.13 stdlib (`urllib`, `socket`, `json`), pytest; existing python-docx, pypdf, Playwright; PowerShell `ScheduledTasks` module; Postgres migration tested with PGlite (vitest) in `web/`.

## Global Constraints

- Business professionals only: never add student, academic or Turnitin features or copy (CLAUDE.md).
- StealthWriter: one account, within its daily limits; on a login page, a CAPTCHA or a limit the worker stops and the operator takes over. Never solve a CAPTCHA, never type a password.
- Customer text never goes in git: job folders live outside the project (`jobs_dir`, default `~/humanizer-jobs`), and `jobs/` stays git-ignored for old local runs. During fusion Claude may not write anywhere in the project folder.
- The Supabase secret key lives only on the worker PC, in a file **outside** the project folder (default `~/.humanizer/supabase_secret_key`), and never in an environment variable: Claude Code runs in the project folder during fusion and inherits the environment.
- Worker settings live in `worker/config.toml`; no machine paths in code.
- Worker contract with the web app (from `docs/superpowers/plans/2026-12-14-web-orders-app.md`, "Interfaces for Plan 3"):
  - Claim: `update orders set status = 'processing' where id = $1 and status = 'paid'`.
  - Input: `orders.input_path` in bucket `inputs`, `<user_id>/<uuid>.docx|.pdf|.txt` (`orders.kind` is `docx`, `pdf` or `text`).
  - Success: upload `result.docx` to bucket `outputs` at `<user_id>/<order_id>.docx`, then set `status = 'review'`, `output_path`, `score`, `report` = `report.json` with each chunk also carrying `checks` (the "Things to check" text from that chunk's `log.md`).
  - Failure: `status = 'failed'`, `fail_reason` (fusion error, a bad or mispriced file, deleted files ...). A login page, the daily limit or a CAPTCHA does not fail the order: it pauses in `processing` and the pass ends, with the reason in the worker log. It fails only after 36 hours of StealthWriter stops (`StealthWriter kept stopping for 36 hours: ...`) or 5 network failures (`gave up after 5 attempts: ...`).
  - Retention: delete both files 14 days after `created_at`, set `files_deleted_at`; also delete `inputs/` objects older than 14 days that no order points to.
  - Stuck orders: on start the worker resumes its own `processing` orders.
  - The worker fails an order whose own word count is materially higher than `orders.words`.
- Order states (web migration): `awaiting_payment -> paid -> processing -> review -> delivered`; `processing -> failed -> paid` (admin retry); refunds from `paid | review | failed`.
- Tests: pytest with `tmp_path` and plain fakes, no mocking libraries. `python -m pytest worker/tests -q` and `python -m unittest discover -s .claude/skills/stealth-humanizer/tests` must stay green; in `web/`, `npm test` must stay green.
- Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

---

## File Structure

| File | Responsibility |
|---|---|
| `worker/__init__.py` (modify) | New settings, unknown-setting check, `read_secret(cfg)` |
| `worker/fuse.py` (modify) | Kill Claude's whole process tree on timeout; narrow the tool allowlist to the skill's two scripts |
| `worker/pipeline.py` (modify) | Atomic JSON writes; public `prepare()`; `source_words()` |
| `worker/sw_driver.py` (modify) | `check()` runs the login/CAPTCHA guard; Playwright errors become `SWStop` |
| `.claude/skills/stealth-humanizer/scripts/sw_receiver.py` (modify) | Only the StealthWriter page may read or save files (Origin + Host check) |
| `worker/supa.py` (create) | Supabase REST + Storage client |
| `worker/queue.py` (create) | `checks()`, `handle()`, `run_orders()`, `sweep()`, `main()` |
| `worker/schedule.ps1` (create) | Registers the Task Scheduler job |
| `web/supabase/migrations/20261214150000_function_grants.sql` (create) | Revoke the two flagged grants |
| Tests | `worker/tests/test_config.py`, `test_fuse.py`, `test_pipeline.py`, `test_sw_driver.py`, `test_supa.py`, `test_queue.py`; `.claude/skills/stealth-humanizer/tests/test_receiver.py`; `web/tests/db.test.ts` |
| Docs | `worker/config.example.toml`, `CLAUDE.md` (commands), `docs/SPEC.md` (accepted-risk note) |

---

### Task 1: Settings and the secret key

**Files:**
- Modify: `worker/__init__.py`
- Modify: `worker/config.example.toml`
- Test: `worker/tests/test_config.py`

**Interfaces:**
- Produces: `DEFAULTS` gains `supabase_url: str = ""`, `secret_key_file: str` (default `~/.humanizer/supabase_secret_key`), `jobs_dir: str` (default `<ROOT>/jobs`), `retention_days: int = 14`. `load_config(path)` raises `ValueError` naming unknown keys. `read_secret(cfg) -> str`.

- [ ] **Step 1: Write the failing tests** (append to `worker/tests/test_config.py`; change its import line to `from worker import ROOT, load_config, read_secret` and add `import pytest`)

```python
def test_unknown_setting_is_an_error(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('supabase_ulr = "https://x.supabase.co"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="supabase_ulr"):
        load_config(f)


def test_new_settings_have_defaults(tmp_path):
    cfg = load_config(tmp_path / "none.toml")
    assert cfg["supabase_url"] == ""
    assert cfg["retention_days"] == 14
    assert cfg["jobs_dir"] == str(ROOT / "jobs")
    assert cfg["secret_key_file"].endswith("supabase_secret_key")


def test_secret_is_read_and_stripped(tmp_path):
    f = tmp_path / "key"
    f.write_text("sb_secret_abc\n", encoding="utf-8")
    assert read_secret({"secret_key_file": str(f)}) == "sb_secret_abc"


def test_secret_inside_the_project_is_refused():
    with pytest.raises(ValueError, match="inside the project folder"):
        read_secret({"secret_key_file": str(ROOT / "worker" / "key.txt")})


def test_missing_or_empty_secret(tmp_path):
    with pytest.raises(ValueError, match="no Supabase secret key"):
        read_secret({"secret_key_file": str(tmp_path / "nope")})
    (tmp_path / "empty").write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError, match="is empty"):
        read_secret({"secret_key_file": str(tmp_path / "empty")})
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_config.py -q`
Expected: FAIL with `ImportError: cannot import name 'read_secret'`.

- [ ] **Step 3: Implement** (in `worker/__init__.py`, extend `DEFAULTS`, replace `load_config`, add `read_secret`)

```python
DEFAULTS = {
    "copies": 5,
    "target_human": 90,
    "max_rounds": 3,
    "chunk_target": 900,
    "chunk_max": 1000,
    "browser_profile": str(Path.home() / ".humanizer" / "sw-profile"),
    "headless": False,
    "claude_cmd": [shutil.which("claude") or "claude"],
    "claude_timeout_s": 1800,
    "supabase_url": "",
    "secret_key_file": str(Path.home() / ".humanizer" / "supabase_secret_key"),
    "jobs_dir": str(ROOT / "jobs"),
    "retention_days": 14,
}


def load_config(path=ROOT / "worker" / "config.toml"):
    cfg = dict(DEFAULTS)
    path = Path(path)
    if path.exists():
        extra = tomllib.loads(path.read_text(encoding="utf-8"))
        unknown = sorted(set(extra) - set(DEFAULTS))
        if unknown:
            raise ValueError(f"{path.name}: unknown settings: {', '.join(unknown)}")
        cfg.update(extra)
    return cfg


def read_secret(cfg):
    """The Supabase secret key, from a file outside the project folder. Never from the
    environment: Claude Code runs in this folder during fusion and inherits it."""
    path = Path(cfg["secret_key_file"]).expanduser().resolve()
    if path.is_relative_to(ROOT):
        raise ValueError(f"{path} is inside the project folder: keep the secret key outside it")
    if not path.is_file():
        raise ValueError(f"no Supabase secret key at {path}")
    key = path.read_text(encoding="utf-8").strip()
    if not key:
        raise ValueError(f"{path} is empty")
    return key
```

Append to `worker/config.example.toml`:

```toml

# Plan 3: the order queue (python -m worker.queue)
supabase_url = "https://YOUR-PROJECT-REF.supabase.co"
# The Supabase secret key goes in a file OUTSIDE this project folder (never in git, never in an env var).
# secret_key_file = "C:/Users/YOU/.humanizer/supabase_secret_key"
# jobs_dir = "E:/humanizer-jobs"      # where order folders go; default: jobs/ in this project
retention_days = 14
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add worker/__init__.py worker/config.example.toml worker/tests/test_config.py
git commit -m "feat: worker settings for the order queue and a secret key read from outside the project"
```

---

### Task 2: Fusion: kill the whole tree on timeout, narrow the tool allowlist

**Files:**
- Modify: `worker/fuse.py`
- Modify: `docs/SPEC.md` (the "Accepted risk" note)
- Test: `worker/tests/test_fuse.py`

**Interfaces:**
- Produces: `ALLOWED` has no bare `Bash(python:*)`; `run_claude(prompt, cmd, timeout) -> str` unchanged in signature, now kills Claude's process tree on timeout.

- [ ] **Step 1: Write the failing tests** (append to `worker/tests/test_fuse.py`; add `import re` and `import time` at the top)

```python
LAUNCHER = r'''
import subprocess, sys, time
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
time.sleep(60)
'''


def test_timeout_kills_the_whole_process_tree():
    # On Windows `claude` is a .cmd launcher that starts node. If only the launcher
    # dies, node keeps the output pipes open and the worker hangs for good.
    start = time.monotonic()
    with pytest.raises(fuse.FuseError, match="timed out"):
        fuse.run_claude("hi", [sys.executable, "-c", LAUNCHER], 2)
    assert time.monotonic() - start < 20


def test_allowlist_has_no_open_python():
    assert "Bash(python:*)" not in fuse.ALLOWED
    bash = [a for a in fuse.ALLOWED if a.startswith("Bash(")]
    assert bash and all(".claude/skills/stealth-humanizer/scripts/" in a for a in bash)


def test_every_prompt_command_is_allowed():
    prefixes = [a[len("Bash("):-len(":*)")] for a in fuse.ALLOWED if a.startswith("Bash(")]
    for name in ("fuse", "revise"):
        text = (fuse.PROMPTS / f"{name}.md").read_text(encoding="utf-8")
        for line in text.splitlines():
            m = re.match(r"\s*(?:\d+\.\s*)?(python\s.+)", line)
            if m:
                assert any(m.group(1).startswith(p + " ") for p in prefixes), line
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_fuse.py -q`
Expected: `test_timeout_kills_the_whole_process_tree` FAILS (takes ~60 s or asserts the elapsed time) and `test_allowlist_has_no_open_python` FAILS.

- [ ] **Step 3: Implement** (in `worker/fuse.py`: add `import os` and `import signal`; replace `ALLOWED` and `run_claude`; add `_kill`)

```python
SCRIPTS = ".claude/skills/stealth-humanizer/scripts"
# Only the skill's two scripts. Fusion reads untrusted customer text, and the worker
# PC holds the Supabase secret key: Claude gets no other command.
ALLOWED = ["Read", "Write", "Edit", "Glob", "Grep",
           f"Bash(python {SCRIPTS}/freeze_terms.py:*)",
           f"Bash(python {SCRIPTS}/align_versions.py:*)"]


def _kill(proc):
    """Stop Claude and everything it started: on Windows `claude` is a .cmd launcher
    whose node child would keep running and keep our pipes open."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        os.killpg(proc.pid, signal.SIGKILL)
    proc.communicate()


def run_claude(prompt, cmd, timeout):
    """Claude Code headless in the project folder, so the project skill loads.
    The prompt goes on stdin: a .cmd launcher on Windows mangles long arguments."""
    group = {} if os.name == "nt" else {"start_new_session": True}
    try:
        proc = subprocess.Popen(
            [*cmd, "-p", "--permission-mode", "acceptEdits", "--allowedTools", *ALLOWED],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=ROOT, text=True, encoding="utf-8", **group)
    except OSError as err:
        raise FuseError(f"claude could not start: {err}") from None
    try:
        out, err = proc.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(proc)
        raise FuseError(f"claude timed out after {timeout} s") from None
    if proc.returncode != 0:
        raise FuseError(f"claude exited {proc.returncode}: {err.strip()[-500:]}")
    return out
```

In `docs/SPEC.md`, at the end of the "Accepted risk (owner's decision, 2026-12-14)" paragraph, add:

```markdown
Plan 3 narrowed this once the worker PC started holding the Supabase secret key: Claude's Bash may run only the skill's `freeze_terms.py` and `align_versions.py`, and the key is read from a file outside the project folder, never from the environment.
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests/test_fuse.py -q`
Expected: all pass, the timeout test in a few seconds.

- [ ] **Step 5: Commit**

```bash
git add worker/fuse.py worker/tests/test_fuse.py docs/SPEC.md
git commit -m "fix: kill Claude's whole process tree on timeout and allow only the skill's scripts"
```

---

### Task 3: Pipeline and StealthWriter driver robustness

**Files:**
- Modify: `worker/pipeline.py`
- Modify: `worker/sw_driver.py`
- Test: `worker/tests/test_pipeline.py`, `worker/tests/test_sw_driver.py`

**Interfaces:**
- Produces: `pipeline.prepare(job, src, cfg) -> (source_path, chunks)` (renamed from `_prepare`; `process` calls it); `pipeline.source_words(job) -> int` (every word in `blocks.json`); `_save` writes atomically. `StealthWriter.check()` raises `SWStop` on a login page or CAPTCHA; any Playwright `Error` inside `copies()` or `check()` becomes `SWStop`.

- [ ] **Step 1: Write the failing tests**

Append to `worker/tests/test_pipeline.py` (add `import json` at the top if missing):

```python
def test_save_leaves_no_temp_file(tmp_path):
    pipeline._save(tmp_path / "a.json", {"x": 1})
    assert json.loads((tmp_path / "a.json").read_text(encoding="utf-8")) == {"x": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]


def test_source_words_counts_every_paragraph(tmp_path):
    src = make_docx(tmp_path / "in.docx")
    job = tmp_path / "job"
    job.mkdir()
    pipeline.prepare(job, src, CFG)
    blocks = json.loads((job / "blocks.json").read_text(encoding="utf-8"))
    assert pipeline.source_words(job) == sum(len(b["text"].split()) for b in blocks)
    assert pipeline.source_words(job) >= len(LONG.split()) + len(LONG2.split())
```

Append to `worker/tests/test_sw_driver.py` (add `import types` and `from playwright.sync_api import Error as PlaywrightError` at the top if missing):

```python
class Page:
    def __init__(self, url="https://stealthwriter.ai/dashboard/humanizer", fail=False):
        self.url, self.fail = url, fail

    def locator(self, sel):
        return types.SimpleNamespace(count=lambda: 0)

    def evaluate(self, script, arg=None):
        if self.fail:
            raise PlaywrightError("Target page, context or browser has been closed")
        return True if "!!window.sw" in script else {"pct": 93}

    def wait_for_timeout(self, ms):
        pass


def driver(tmp_path, page):
    sw = sw_driver.StealthWriter(tmp_path, tmp_path / "profile")
    sw.page = page
    return sw


def test_check_returns_the_score(tmp_path):
    assert driver(tmp_path, Page()).check("chunk_01/round-1.txt") == 93


def test_check_stops_on_a_login_page(tmp_path):
    with pytest.raises(sw_driver.SWStop, match="login"):
        driver(tmp_path, Page(url="https://stealthwriter.ai/sign-in")).check("chunk_01/round-1.txt")


def test_browser_errors_become_swstop(tmp_path):
    sw = driver(tmp_path, Page(fail=True))
    with pytest.raises(sw_driver.SWStop, match="browser failed"):
        sw.check("chunk_01/round-1.txt")
    with pytest.raises(sw_driver.SWStop, match="browser failed"):
        sw.copies("chunk_01", 5)
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_pipeline.py worker/tests/test_sw_driver.py -q`
Expected: FAIL: `AttributeError: module 'worker.pipeline' has no attribute 'prepare'`, the login test does not raise, the Playwright error escapes as `Error`.

- [ ] **Step 3: Implement**

In `worker/pipeline.py`, replace `_save`, rename `_prepare` to `prepare` (update the call in `process`), and add `source_words`:

```python
def _save(path, data):
    """Through a temporary file: a crash mid-write must not leave broken JSON behind."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


def source_words(job):
    """Every word in the prepared document, kept paragraphs included."""
    return sum(word_count(b["text"]) for b in _load(Path(job) / "blocks.json"))
```

In `process`, the line becomes `source, chunks = prepare(job, src, cfg)`.

In `worker/sw_driver.py`, change the Playwright import and wrap `copies` and `check`:

```python
from playwright.sync_api import Error as PlaywrightError, sync_playwright  # noqa: E402
```

```python
    def copies(self, chunk, n, start=1):
        try:
            self._helper()
            self.page.evaluate("([c, n, s]) => { sw.runChunk(c, {copies: n, startCopy: s}); return 'started'; }",
                               [chunk, n, start])
            deadline = time.time() + self.timeout_s
            while time.time() < deadline:
                self.page.wait_for_timeout(self.poll_s * 1000)
                self._guard()
                status = self.page.evaluate("() => sw.status")
                state = outcome(status)
                if state == "done":
                    return status
                if state == "stopped":
                    raise SWStop(status)
        except PlaywrightError as err:
            raise SWStop(f"{chunk}: the browser failed ({err})") from None
        raise SWStop(f"{chunk}: no result after {self.timeout_s} s")

    def check(self, name):
        try:
            self._guard()
            self._helper()
            s = self.page.evaluate("(n) => sw.checkFile(n)", name)
        except PlaywrightError as err:
            raise SWStop(f"{name}: the browser failed ({err})") from None
        if s.get("pct") is None:  # daily scan limit, timeout, or a disabled button
            raise SWStop(f"{name}: no score ({s.get('by')})")
        return s["pct"]
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add worker/pipeline.py worker/sw_driver.py worker/tests/test_pipeline.py worker/tests/test_sw_driver.py
git commit -m "fix: atomic job files, word count for the queue, and StealthWriter stops on browser errors"
```

---

### Task 4: Receiver: only the StealthWriter page may read or save

**Files:**
- Modify: `.claude/skills/stealth-humanizer/scripts/sw_receiver.py`
- Test: `.claude/skills/stealth-humanizer/tests/test_receiver.py` (create)

**Interfaces:**
- Produces: `GET /get` and `POST /save` answer 403 unless `Origin` is `https://stealthwriter.ai` and `Host` is `127.0.0.1:<port>` or `localhost:<port>`. `/ping`, `/helper.js` and `OPTIONS` are unchanged.

Why: any website open in the same browser can send a simple `POST` to `127.0.0.1:8765/save` (no preflight for `text/plain`) and plant a `round-N.txt` that would go into a customer's document; DNS rebinding could read chunk text. Browsers always send `Origin` on cross-origin requests and cannot forge it.

- [ ] **Step 1: Write the failing test**

```python
"""The receiver serves and saves files only for the StealthWriter page."""
import http.client
import sys
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from sw_receiver import make_handler  # noqa: E402

SW = "https://stealthwriter.ai"


class ReceiverTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "chunks").mkdir()
        (self.dir / "chunks" / "chunk_01.txt").write_text("customer text", encoding="utf-8")
        self.server = HTTPServer(("127.0.0.1", 0), make_handler(self.dir))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def req(self, method, path, origin=None, host=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        headers = {}
        if origin:
            headers["Origin"] = origin
        if host:
            headers["Host"] = host
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, data

    def test_the_stealthwriter_page_can_read_and_save(self):
        self.assertEqual(self.req("GET", "/get?name=chunks/chunk_01.txt", SW), (200, b"customer text"))
        self.assertEqual(self.req("POST", "/save?name=chunk_01/v01.json", SW, body=b"{}")[0], 200)
        self.assertTrue((self.dir / "chunk_01" / "v01.json").exists())

    def test_other_sites_cannot_save_or_read(self):
        self.assertEqual(self.req("POST", "/save?name=chunk_01/round-1.txt", "https://evil.example", body=b"x")[0], 403)
        self.assertFalse((self.dir / "chunk_01" / "round-1.txt").exists())
        self.assertEqual(self.req("GET", "/get?name=chunks/chunk_01.txt", "https://evil.example")[0], 403)
        self.assertEqual(self.req("POST", "/save?name=a.json", None, body=b"x")[0], 403)

    def test_a_rebound_host_is_refused(self):
        self.assertEqual(self.req("GET", "/get?name=chunks/chunk_01.txt", SW, host="evil.example:80")[0], 403)

    def test_ping_still_answers(self):
        self.assertEqual(self.req("GET", "/ping"), (200, b"ok"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run it to see it fail**

Run: `python -m unittest discover -s .claude/skills/stealth-humanizer/tests -p "test_receiver.py"`
Expected: FAIL: `test_other_sites_cannot_save_or_read` gets 200 and the file is written; `test_a_rebound_host_is_refused` gets 200.

- [ ] **Step 3: Implement** (in `sw_receiver.py`)

Add below `SAFE_NAME`:

```python
ORIGIN = "https://stealthwriter.ai"
```

Add inside `Handler`, after `_cors`:

```python
        def _allowed(self):
            """Only the StealthWriter page: browsers always send Origin on cross-site
            requests, and the Host check stops DNS rebinding."""
            port = self.server.server_port
            return (self.headers.get("Origin") == ORIGIN
                    and self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}"))

        def _refuse(self):
            self.send_response(403)
            self._cors()
            self.end_headers()
            self.wfile.write(b"forbidden")
```

In `do_GET`, before the `if url.path == "/ping"` chain:

```python
            if url.path == "/get" and not self._allowed():
                return self._refuse()
```

In `do_POST`, right after `name = ...`:

```python
            if not self._allowed():
                return self._refuse()
```

Add one line to the module docstring under the endpoint list:

```text
/get and /save answer only the StealthWriter page (Origin https://stealthwriter.ai, Host 127.0.0.1 or localhost).
```

- [ ] **Step 4: Run the skill tests**

Run: `python -m unittest discover -s .claude/skills/stealth-humanizer/tests`
Expected: OK (if an older test posts without an Origin header, give it `Origin: https://stealthwriter.ai`; never weaken the check).

- [ ] **Step 5: Commit**

```bash
git add .claude/skills/stealth-humanizer/scripts/sw_receiver.py .claude/skills/stealth-humanizer/tests/test_receiver.py
git commit -m "fix: the StealthWriter receiver answers only the StealthWriter page"
```

---

### Task 5: Supabase client

**Files:**
- Create: `worker/supa.py`
- Test: `worker/tests/test_supa.py` (create)

**Interfaces:**
- Produces: `SupaError(RuntimeError)`; `Supabase(url, key, timeout=60)` with:
  - `orders(**filters) -> list[dict]` (equality filters, oldest first)
  - `update_order(order_id, expect_status, values) -> dict | None` (only if still in `expect_status`)
  - `expired_orders(cutoff_iso) -> list[dict]` (`created_at < cutoff`, `files_deleted_at is null`)
  - `set_files_deleted(order_id, when_iso) -> None`
  - `input_paths() -> set[str]`
  - `download(bucket, path) -> bytes`, `upload(bucket, path, data, ctype) -> None` (upsert), `remove(bucket, paths) -> None`
  - `list(bucket, prefix="") -> list[dict]` (`name`, `id` (None for folders), `created_at`)

- [ ] **Step 1: Write the failing tests**

```python
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from worker.supa import SupaError, Supabase


@pytest.fixture
def server():
    calls, replies = [], []

    class Handler(BaseHTTPRequestHandler):
        def _any(self):
            n = int(self.headers.get("Content-Length") or 0)
            calls.append(SimpleNamespace(method=self.command, path=self.path,
                                         headers=dict(self.headers), body=self.rfile.read(n)))
            status, body = replies.pop(0) if replies else (200, b"[]")
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_PATCH = do_DELETE = _any

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield SimpleNamespace(url=f"http://127.0.0.1:{srv.server_port}", calls=calls, replies=replies)
    srv.shutdown()
    srv.server_close()


def test_every_call_carries_the_key(server):
    Supabase(server.url, "sb_secret_x").orders(status="paid")
    h = server.calls[0].headers
    assert h["apikey"] == "sb_secret_x"
    assert h["Authorization"] == "Bearer sb_secret_x"


def test_orders_filters_and_sorts(server):
    server.replies.append((200, json.dumps([{"id": "o1"}]).encode()))
    assert Supabase(server.url, "k").orders(status="paid") == [{"id": "o1"}]
    assert server.calls[0].method == "GET"
    assert server.calls[0].path == "/rest/v1/orders?status=eq.paid&order=created_at.asc"


def test_update_order_is_conditional(server):
    server.replies.append((200, b"[]"))
    assert Supabase(server.url, "k").update_order("o1", "paid", {"status": "processing"}) is None
    c = server.calls[0]
    assert c.method == "PATCH"
    assert c.path == "/rest/v1/orders?id=eq.o1&status=eq.paid"
    assert c.headers["Prefer"] == "return=representation"
    assert json.loads(c.body) == {"status": "processing"}


def test_update_order_returns_the_row(server):
    server.replies.append((200, json.dumps([{"id": "o1", "status": "processing"}]).encode()))
    assert Supabase(server.url, "k").update_order("o1", "paid", {"status": "processing"})["status"] == "processing"


def test_upload_upserts_bytes(server):
    server.replies.append((200, b'{"Key":"outputs/u/o.docx"}'))
    Supabase(server.url, "k").upload("outputs", "u/o.docx", b"PK..", "application/octet-stream")
    c = server.calls[0]
    assert (c.method, c.path) == ("POST", "/storage/v1/object/outputs/u/o.docx")
    assert c.headers["x-upsert"] == "true"
    assert c.headers["Content-Type"] == "application/octet-stream"
    assert c.body == b"PK.."


def test_download_returns_bytes(server):
    server.replies.append((200, b"\x00\x01"))
    assert Supabase(server.url, "k").download("inputs", "u/a.docx") == b"\x00\x01"
    assert server.calls[0].path == "/storage/v1/object/inputs/u/a.docx"


def test_remove_sends_prefixes(server):
    Supabase(server.url, "k").remove("inputs", ["u/a.docx"])
    c = server.calls[0]
    assert (c.method, c.path) == ("DELETE", "/storage/v1/object/inputs")
    assert json.loads(c.body) == {"prefixes": ["u/a.docx"]}


def test_remove_nothing_makes_no_call(server):
    Supabase(server.url, "k").remove("inputs", [])
    assert server.calls == []


def test_expired_orders_query(server):
    Supabase(server.url, "k").expired_orders("2026-12-01T00:00:00+00:00")
    assert server.calls[0].path == ("/rest/v1/orders?created_at=lt.2026-12-01T00%3A00%3A00%2B00%3A00"
                                    "&files_deleted_at=is.null&order=created_at.asc")


def test_http_errors_raise_supaerror(server):
    server.replies.append((500, b'{"message":"boom"}'))
    with pytest.raises(SupaError, match="500"):
        Supabase(server.url, "k").orders(status="paid")
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_supa.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'worker.supa'`.

- [ ] **Step 3: Implement** (`worker/supa.py`)

```python
"""The few Supabase calls the worker makes: PostgREST for orders, Storage for files.

Plain HTTPS with the secret key, which bypasses row-level security: it stays on
the worker PC, in a file outside the project folder (worker.read_secret).
"""
import json
import urllib.error
import urllib.parse
import urllib.request


class SupaError(RuntimeError):
    pass


def _q(path):
    return urllib.parse.quote(path)


class Supabase:
    def __init__(self, url, key, timeout=60):
        self.url, self.timeout = url.rstrip("/"), timeout
        self.headers = {"apikey": key, "Authorization": f"Bearer {key}"}

    def _call(self, method, path, body=None, ctype="application/json", raw=False, headers=None):
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
        h = {**self.headers, **(headers or {})}
        if body is not None:
            h["Content-Type"] = ctype
        req = urllib.request.Request(self.url + path, data=body, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                out = resp.read()
        except urllib.error.HTTPError as err:
            detail = err.read()[:300].decode("utf-8", "replace")
            raise SupaError(f"{method} {path.split('?')[0]} -> {err.code}: {detail}") from None
        return out if raw else (json.loads(out) if out else None)

    def orders(self, **filters):
        """Orders matching column=value filters, oldest first."""
        q = urllib.parse.urlencode({**{k: f"eq.{v}" for k, v in filters.items()}, "order": "created_at.asc"})
        return self._call("GET", f"/rest/v1/orders?{q}")

    def update_order(self, order_id, expect_status, values):
        """Change an order only while it is still in expect_status. Returns the row, or None."""
        q = urllib.parse.urlencode({"id": f"eq.{order_id}", "status": f"eq.{expect_status}"})
        rows = self._call("PATCH", f"/rest/v1/orders?{q}", values, headers={"Prefer": "return=representation"})
        return rows[0] if rows else None

    def expired_orders(self, cutoff_iso):
        q = urllib.parse.urlencode({"created_at": f"lt.{cutoff_iso}", "files_deleted_at": "is.null",
                                    "order": "created_at.asc"})
        return self._call("GET", f"/rest/v1/orders?{q}")

    def set_files_deleted(self, order_id, when_iso):
        q = urllib.parse.urlencode({"id": f"eq.{order_id}"})
        self._call("PATCH", f"/rest/v1/orders?{q}", {"files_deleted_at": when_iso})

    def input_paths(self):
        # ponytail: one request, capped by PostgREST's max rows (1000 by default); page it past that.
        return {r["input_path"] for r in self._call("GET", "/rest/v1/orders?select=input_path")}

    def download(self, bucket, path):
        return self._call("GET", f"/storage/v1/object/{bucket}/{_q(path)}", raw=True)

    def upload(self, bucket, path, data, ctype):
        self._call("POST", f"/storage/v1/object/{bucket}/{_q(path)}", data, ctype=ctype, raw=True,
                   headers={"x-upsert": "true"})

    def remove(self, bucket, paths):
        if paths:
            self._call("DELETE", f"/storage/v1/object/{bucket}", {"prefixes": list(paths)})

    def list(self, bucket, prefix=""):
        """Objects and folders directly under prefix: name, id (None for a folder), created_at."""
        out, offset = [], 0
        while True:
            page = self._call("POST", f"/storage/v1/object/list/{bucket}",
                              {"prefix": prefix, "limit": 1000, "offset": offset})
            out += page
            if len(page) < 1000:
                return out
            offset += 1000
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests/test_supa.py -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add worker/supa.py worker/tests/test_supa.py
git commit -m "feat: Supabase client for the worker (orders and storage)"
```

---

### Task 6: The order loop

**Files:**
- Create: `worker/queue.py`
- Test: `worker/tests/test_queue.py` (create)

**Interfaces:**
- Consumes: `pipeline.prepare`, `pipeline.source_words`, `pipeline.process(job, src, sw, fuse, cfg)` (Task 3); `SWStop` from `worker.sw_driver`; `FuseError` from `worker.fuse`; `SupaError` from `worker.supa`; a `db` object with the `Supabase` methods of Task 5.
- Produces: `checks(log_path) -> str`; `handle(db, order, job, make_sw, fuse, cfg) -> None`; `run_orders(db, jobs_dir, make_sw, fuse, cfg, log=print) -> int` (orders sent to review). `make_sw(job)` returns a context manager yielding an object with `copies()` and `check()`.

Rules:
- Processing orders first (resume after a crash), then paid ones, oldest first. A paid order is claimed with `update_order(id, "paid", {"status": "processing"})`; `None` means an admin changed it meanwhile: skip it.
- An order whose `files_deleted_at` is set fails with "the files were deleted after 14 days".
- The word check runs before StealthWriter opens, so a mispriced order costs no scans: fail when `source_words > words * 1.10 + 20`.
- A finished job (`report.json` exists) is uploaded again without opening StealthWriter.
- `SWStop`: fail the order with `"StealthWriter: <reason>"` and stop the pass (the operator must act; other paid orders stay paid).
- `SupaError` and `OSError` (network): re-raise; the order stays `processing` and resumes next pass.
- Any other error: fail that order with its message (at most 300 characters) and go on.

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_queue.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'worker.queue'`.

- [ ] **Step 3: Implement** (`worker/queue.py`)

```python
"""Take paid orders from Supabase, humanize them, and hand them back for review.

    python -m worker.queue            one pass: retention, then every waiting order

Windows Task Scheduler runs a pass every 15 minutes (worker/schedule.ps1). One
worker at a time; an order stopped half way resumes on the next pass.
"""
import json
import re
from pathlib import Path

from worker import pipeline
from worker.supa import SupaError
from worker.sw_driver import SWStop

EXT = {"docx": "docx", "pdf": "pdf", "text": "txt"}
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
WORD_SLACK = 1.10  # the web app counts with mammoth/unpdf, the worker with python-docx/pypdf


def checks(log):
    """The last "Things to check" list in a chunk's log.md, for the operator."""
    if not log.exists():
        return ""
    parts = re.split(r"(?im)^[#*\s]*things to check[*:\s]*$", log.read_text(encoding="utf-8"))
    if len(parts) < 2:
        return ""
    return re.split(r"(?m)^#", parts[-1], maxsplit=1)[0].strip()[:2000]


def _fail(db, order, reason):
    db.update_order(order["id"], "processing", {"status": "failed", "fail_reason": reason[:300]})


def handle(db, order, job, make_sw, fuse, cfg):
    """One claimed order (status processing): humanize it and send it to review."""
    if order.get("files_deleted_at"):
        raise ValueError("the files were deleted after 14 days")
    job.mkdir(parents=True, exist_ok=True)
    src = job / f"input.{EXT[order['kind']]}"
    if not src.exists():
        src.write_bytes(db.download("inputs", order["input_path"]))
    pipeline.prepare(job, src, cfg)
    words = pipeline.source_words(job)
    if words > order["words"] * WORD_SLACK + 20:
        raise ValueError(f"the file has {words} words but was priced for {order['words']}")
    if not (job / "report.json").exists():
        with make_sw(job) as sw:
            pipeline.process(job, src, sw, fuse, cfg)
    report = json.loads((job / "report.json").read_text(encoding="utf-8"))
    for row in report["chunks"]:
        row["checks"] = checks(job / row["chunk"] / "log.md")
    out = f"{order['user_id']}/{order['id']}.docx"
    db.upload("outputs", out, (job / "result.docx").read_bytes(), DOCX)
    db.update_order(order["id"], "processing",
                    {"status": "review", "output_path": out, "score": report["score"], "report": report})


def run_orders(db, jobs_dir, make_sw, fuse, cfg, log=print):
    """Resume processing orders, then claim paid ones, oldest first. Returns how many
    reached review. Stops at the first SWStop: StealthWriter needs the operator."""
    done = 0
    for order in db.orders(status="processing") + db.orders(status="paid"):
        if order["status"] == "paid":
            order = db.update_order(order["id"], "paid", {"status": "processing"})
            if order is None:  # an admin changed it meanwhile
                continue
        try:
            handle(db, order, Path(jobs_dir) / order["id"], make_sw, fuse, cfg)
        except SWStop as err:
            _fail(db, order, f"StealthWriter: {err}")
            log(f"{order['id']}: stopped, the operator must act: {err}")
            break
        except (SupaError, OSError):
            raise  # network or disk: the order stays processing and resumes next pass
        except Exception as err:  # noqa: BLE001 - one bad file must not stop the queue
            _fail(db, order, str(err) or type(err).__name__)
            log(f"{order['id']}: failed: {err}")
            continue
        done += 1
        log(f"{order['id']}: ready for review")
    return done
```

Note: a broken DOCX raises `docx.opc.exceptions.PackageNotFoundError`, which is not an `OSError`, so it fails just that order. If the implementer finds a parse error that *is* an `OSError` subclass (e.g. `zipfile.BadZipFile` is not; `FileNotFoundError` is), wrap it in `ValueError` at the call site rather than widening the re-raise.

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add worker/queue.py worker/tests/test_queue.py
git commit -m "feat: worker order loop: claim paid orders, humanize, upload for review"
```

---

### Task 7: Retention

**Files:**
- Modify: `worker/queue.py`
- Test: `worker/tests/test_queue.py`

**Interfaces:**
- Consumes: `db.expired_orders`, `db.set_files_deleted`, `db.input_paths`, `db.list`, `db.remove` (Task 5).
- Produces: `sweep(db, jobs_dir, days, now=None) -> int` (orders cleaned).

Rules: for each order with `created_at` older than `days` and `files_deleted_at` null: remove its input, its output (if any), its local job folder, then set `files_deleted_at`. Then remove every `inputs/<user>/<file>` object older than `days` that no order's `input_path` names. Never touch a newer object (an upload may be in progress).

- [ ] **Step 1: Write the failing tests** (append to `worker/tests/test_queue.py`; add `from datetime import datetime, timezone` at the top)

```python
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


def test_sweep_deletes_old_abandoned_uploads_only(tmp_path):
    db = StoreDB([], {"inputs/u9/old.docx": "2026-12-01T00:00:00Z", "inputs/u9/fresh.docx": "2026-12-29T23:00:00Z"})
    queue.sweep(db, tmp_path / "jobs", 14, now=NOW)
    assert set(db.objects) == {"inputs/u9/fresh.docx"}
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_queue.py -q -k sweep`
Expected: FAIL with `AttributeError: module 'worker.queue' has no attribute 'sweep'`.

- [ ] **Step 3: Implement** (append to `worker/queue.py`; add `import shutil` and `from datetime import datetime, timedelta, timezone` to its imports)

```python
def sweep(db, jobs_dir, days, now=None):
    """Delete customer files `days` after the order: storage objects, the local job
    folder, and uploads that never became an order. Returns how many orders were cleaned."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    expired = db.expired_orders(cutoff.isoformat())
    for o in expired:
        db.remove("inputs", [o["input_path"]])
        if o.get("output_path"):
            db.remove("outputs", [o["output_path"]])
        shutil.rmtree(Path(jobs_dir) / o["id"], ignore_errors=True)
        db.set_files_deleted(o["id"], now.isoformat())
    used = db.input_paths()
    for folder in db.list("inputs"):
        for obj in db.list("inputs", folder["name"]):
            path = f"{folder['name']}/{obj['name']}"
            if obj.get("id") and datetime.fromisoformat(obj["created_at"]) < cutoff and path not in used:
                db.remove("inputs", [path])
    return len(expired)
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add worker/queue.py worker/tests/test_queue.py
git commit -m "feat: delete customer files and job folders 14 days after the order"
```

---

### Task 8: The command, a single-worker lock, and the schedule

**Files:**
- Modify: `worker/queue.py`
- Create: `worker/schedule.ps1`
- Modify: `CLAUDE.md` (Commands block)
- Test: `worker/tests/test_queue.py`

**Interfaces:**
- Consumes: `load_config`, `read_secret` (Task 1); `Supabase` (Task 5); `run_orders`, `sweep` (Tasks 6-7); `fuse` and `StealthWriter` (Plan 1).
- Produces: `main(argv=None) -> int`; `LOCK_PORT = 8764`.

- [ ] **Step 1: Write the failing tests** (append to `worker/tests/test_queue.py`; add `import socket` at the top)

```python
def test_main_needs_a_supabase_url(tmp_path):
    cfg = tmp_path / "c.toml"
    cfg.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit, match="supabase_url"):
        queue.main(["--config", str(cfg)])


def test_a_second_worker_exits_quietly(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "c.toml"
    cfg.write_text('supabase_url = "https://x.supabase.co"\n', encoding="utf-8")
    monkeypatch.setattr(queue, "Supabase", lambda *a: pytest.fail("connected while another worker runs"))
    held = socket.socket()
    held.bind(("127.0.0.1", queue.LOCK_PORT))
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
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest worker/tests/test_queue.py -q -k "main or schedule"`
Expected: FAIL with `AttributeError: module 'worker.queue' has no attribute 'main'` (the schedule test fails or skips: the script does not exist yet).

- [ ] **Step 3: Implement**

Add to the imports of `worker/queue.py`:

```python
import argparse
import socket
import sys
from functools import partial

from worker import ROOT, load_config, read_secret
from worker.fuse import fuse
from worker.supa import Supabase
from worker.sw_driver import StealthWriter
```

(`SupaError` and `SWStop` imports stay.) Append:

```python
LOCK_PORT = 8764  # holding this port is the lock: the OS frees it if the worker crashes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path)
    args = ap.parse_args(argv)
    cfg = load_config(args.config) if args.config else load_config()
    if not cfg["supabase_url"]:
        sys.exit("set supabase_url in worker/config.toml")
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        print("another worker is running")
        return 0
    try:
        db = Supabase(cfg["supabase_url"], read_secret(cfg))
        cleaned = sweep(db, cfg["jobs_dir"], cfg["retention_days"])
        fuse_fn = partial(fuse, cmd=cfg["claude_cmd"], timeout=cfg["claude_timeout_s"])

        def make_sw(job):
            return StealthWriter(job, cfg["browser_profile"], headless=cfg["headless"])

        done = run_orders(db, cfg["jobs_dir"], make_sw, fuse_fn, cfg)
        print(f"retention: {cleaned} order(s) cleaned; {done} order(s) ready for review")
        return 0
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
```

Create `worker/schedule.ps1`:

```powershell
# Run the humanizer worker every 15 minutes while you are signed in to Windows.
# StealthWriter needs a visible Chrome window, so the task runs only when you are logged on.
#
# Register (once, from the project folder):  powershell -ExecutionPolicy Bypass -File worker\schedule.ps1
# Check:     Get-ScheduledTaskInfo -TaskName HumanizerWorker
# Remove:    Unregister-ScheduledTask -TaskName HumanizerWorker -Confirm:$false
# Log:       %USERPROFILE%\.humanizer\worker.log

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = (Get-Command python -ErrorAction Stop).Source
$log = Join-Path $HOME ".humanizer\worker.log"
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null

$run = "`"$python`" -m worker.queue >> `"$log`" 2>&1"
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$run`"" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 12) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "HumanizerWorker" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Output "HumanizerWorker registered: every 15 minutes, log at $log"
```

In `CLAUDE.md`, extend the Commands block with:

```bash
python -m worker.queue                                                  # one pass: retention, then every paid order
powershell -ExecutionPolicy Bypass -File worker\schedule.ps1            # run that pass every 15 minutes (Task Scheduler)
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest worker/tests -q`
Expected: all pass (the schedule test skips on a machine without PowerShell, e.g. CI on Linux when pwsh is absent).

- [ ] **Step 5: Commit**

```bash
git add worker/queue.py worker/schedule.ps1 worker/tests/test_queue.py CLAUDE.md
git commit -m "feat: python -m worker.queue with a single-worker lock, and a Task Scheduler script"
```

---

### Task 9: Database: tighten two function grants

**Files:**
- Create: `web/supabase/migrations/20261214150000_function_grants.sql`
- Test: `web/tests/db.test.ts`

**Interfaces:**
- Produces: `anon` cannot execute `public.is_admin()`; `authenticated` cannot execute `public.require_admin()` directly. RLS and the admin functions keep working (they run `is_admin` as the signed-in user and `require_admin` as the function owner).

The live Supabase security advisor flagged both: Supabase's default privileges grant EXECUTE on every new function to `anon` and `authenticated`.

- [ ] **Step 1: Write the failing test** (append to `web/tests/db.test.ts`)

```ts
describe("function grants", () => {
  test("signed-out visitors cannot call is_admin", async () => {
    await expect(asUser(db, null, "select public.is_admin()")).rejects.toThrow(/permission denied/);
  });

  test("customers cannot call require_admin directly", async () => {
    await expect(asUser(db, A, "select public.require_admin()")).rejects.toThrow(/permission denied/);
  });

  test("admins still see every order through is_admin", async () => {
    const a = await addOrder(db, A);
    const seen = (await asUser<{ id: string }>(db, OWNER, "select id from public.orders")).map((r) => r.id);
    expect(seen).toContain(a);
  });
});
```

- [ ] **Step 2: Run it**

Run (in `web/`): `npm test -- tests/db.test.ts`
Expected: the `is_admin` test FAILS (PGlite grants EXECUTE to PUBLIC by default). The `require_admin` test may already pass in PGlite because the first migration revoked it from PUBLIC; on the live project it is granted to `authenticated` by Supabase's default privileges, which is what Step 3 removes.

- [ ] **Step 3: Implement** (`web/supabase/migrations/20261214150000_function_grants.sql`)

```sql
-- Supabase grants EXECUTE on new functions to anon and authenticated by default.
-- is_admin is for the RLS policies of signed-in users; require_admin runs only
-- inside the admin functions, as their owner.
revoke execute on function public.is_admin() from public, anon;
revoke execute on function public.require_admin() from public, authenticated;
```

- [ ] **Step 4: Run the web tests**

Run (in `web/`): `npm test`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add web/supabase/migrations/20261214150000_function_grants.sql web/tests/db.test.ts
git commit -m "fix: signed-out visitors cannot call is_admin; require_admin only inside admin functions"
```

---

## After the tasks (controller, not an implementer)

1. Apply `20261214150000_function_grants.sql` to the live project with the Supabase connector and re-run its security advisor: the `is_admin` (anon) and `require_admin` findings should be gone.
2. On the worker PC: copy `config.example.toml` to `worker/config.toml` with `supabase_url = "https://yatrbknugcirybqcugpd.supabase.co"`; the owner saves the secret key to `~/.humanizer/supabase_secret_key`.
3. End-to-end on the live project: one small order from the website, marked paid by the admin, one `python -m worker.queue` pass, review, deliver, download.
