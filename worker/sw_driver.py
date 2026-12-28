"""Drive StealthWriter in a real Chrome window with Playwright, reusing the
skill's in-page helper (sw_helper.js) and receiver (sw_receiver.py).

One account, its daily limits, the helper's pauses. On a login page, a
verification check or a limit message it stops with SWStop and the operator
takes over. It never solves a CAPTCHA and never types a password.

Log in once per machine (also set Level and model there; the profile keeps them):
    python -m worker.sw_driver --login
"""
import argparse
import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timedelta
from http.server import HTTPServer
from pathlib import Path

from worker import SIGNED_IN, SKILL_DIR, load_config, private_folder  # sets sys.path for the skill scripts
from playwright.sync_api import Error as PlaywrightError, sync_playwright  # noqa: E402
from sw_receiver import make_handler  # noqa: E402

URL = "https://stealthwriter.ai/dashboard/humanizer"
HELPER = (SKILL_DIR / "scripts" / "sw_helper.js").read_text(encoding="utf-8")
CAPTCHA = "iframe[src*='captcha'], iframe[src*='turnstile'], iframe[title*='challenge' i]"


# What the site says about the whole account. Any other message may be about one text.
ACCOUNT = re.compile(r"daily|too many", re.I)


class SWStop(RuntimeError):
    """The operator has to act: log in, complete a check, or wait for the daily reset.
    scan_used: the detector ran, but no score came back.
    order_only: it may be about this text (its length, no score), so another order can go on."""

    def __init__(self, message, scan_used=False, order_only=False):
        super().__init__(message)
        self.scan_used, self.order_only = scan_used, order_only


class NoDesktop(SWStop):
    """Nobody is signed in to the desktop, so Chrome can't open a window. StealthWriter was not
    asked for anything, so nothing has to rest: a sign-in is enough."""


def need_desktop():
    """On Linux the worker may run before anybody signed in: from a timer after a restart, or over SSH."""
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise NoDesktop("nobody is signed in to the desktop, so Chrome can't open: sign in to the worker PC")


class Rest:
    """No browser until a time, kept in a folder: the jobs folder after a stop of the account,
    an order's own folder after a stop of that order. Without it every pass would open Chrome
    on the same page again (G5.1)."""

    def __init__(self, folder):
        self.path = Path(folder) / "stealthwriter_rest.json"

    def start(self, now, minutes, reason):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"until": (now + timedelta(minutes=minutes)).isoformat(), "reason": reason}),
                             encoding="utf-8")

    def until(self, now):
        """When the rest ends, or None."""
        try:
            until = datetime.fromisoformat(json.loads(self.path.read_text(encoding="utf-8"))["until"])
            return until if now < until else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def end(self):
        self.path.unlink(missing_ok=True)


class WhenNeeded:
    """StealthWriter, opened at the first copy or scan. An order that waits for the engine, or
    that has all its copies and scores on disk, opens no browser. make() returns the context
    manager that opens it."""

    def __init__(self, make):
        self.make, self.opened, self.sw = make, None, None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return self.opened.__exit__(*exc) if self.opened else None

    def _open(self):
        if self.opened is None:
            manager = self.make()
            self.sw = manager.__enter__()  # when it raises there is nothing to close
            self.opened = manager
        return self.sw

    def copies(self, *args):
        return self._open().copies(*args)

    def check(self, name):
        return self._open().check(name)


def outcome(status):
    if ": done" in status:
        return "done"
    if ": stopped" in status:
        return "stopped"
    return "running"


class StealthWriter:
    def __init__(self, job, profile, port=8765, headless=False, poll_s=15, timeout_s=3600):
        self.job, self.profile, self.port = Path(job), Path(profile), port
        self.headless, self.poll_s, self.timeout_s = headless, poll_s, timeout_s

    def __enter__(self):
        if not self.headless:
            need_desktop()
        self.job.mkdir(parents=True, exist_ok=True)
        try:
            self.server = HTTPServer(("127.0.0.1", self.port), make_handler(self.job.resolve()))
        except OSError as err:  # another receiver holds the port: the operator must look
            raise SWStop(f"the receiver could not use port {self.port} ({err})") from None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.pw = self.ctx = None
        try:
            self.pw = sync_playwright().start()
            self.ctx = self.pw.chromium.launch_persistent_context(
                str(self.profile), channel="chrome", headless=self.headless, bypass_csp=True,
                viewport={"width": 1366, "height": 900})
            # The helper in the page calls the receiver on this PC. Chrome refuses that to a public page without this.
            self.ctx.grant_permissions(["local-network-access"], origin=URL.removesuffix("/dashboard/humanizer"))
            self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
            self.page.goto(URL, wait_until="domcontentloaded")
            self.page.wait_for_timeout(3000)
            self._guard()
        except BaseException as err:
            self.__exit__(None, None, None)  # __exit__ does not run when __enter__ raises
            if isinstance(err, PlaywrightError):  # no Chrome, profile in use, page timeout
                raise SWStop(f"the browser did not start ({err})") from None
            raise
        return self

    def __exit__(self, *exc):
        try:
            if self.ctx:
                self.ctx.close()
        finally:
            try:
                if self.pw:
                    self.pw.stop()
            finally:
                self.server.shutdown()
                self.server.server_close()

    def _guard(self):
        if "sign-in" in self.page.url or "login" in self.page.url:
            (self.profile / SIGNED_IN).unlink(missing_ok=True)
            raise SWStop("StealthWriter needs a login: run python -m worker.sw_driver --login")
        if self.page.locator(CAPTCHA).count():
            raise SWStop("StealthWriter shows a verification check: the operator must complete it")

    def _helper(self):
        if not self.page.evaluate("() => !!window.sw"):
            self.page.evaluate(HELPER)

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
                    raise SWStop(status, order_only=not ACCOUNT.search(status))
        except PlaywrightError as err:
            raise SWStop(f"{chunk}: the browser failed ({err})", order_only=True) from None
        raise SWStop(f"{chunk}: no result after {self.timeout_s} s", order_only=True)

    def check(self, name):
        try:
            self._guard()
            self._helper()
            s = self.page.evaluate("(n) => sw.checkFile(n)", name)
        except PlaywrightError as err:
            raise SWStop(f"{name}: the browser failed ({err})", order_only=True) from None
        if s.get("pct") is None:  # daily scan limit, timeout, or a disabled button
            raise SWStop(f"{name}: no score ({s.get('by')})", scan_used=s.get("by") == "timeout",
                         order_only=not ACCOUNT.search(str(s.get("by"))))
        return s["pct"]


def login(profile):
    try:
        need_desktop()
    except NoDesktop as err:
        sys.exit(str(err))
    private_folder(profile)  # it holds the login cookies
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(str(profile), channel="chrome", headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL)
        print("Log in to StealthWriter in the Chrome window, set Level 8 and the model, then close the window.")
        page.wait_for_event("close", timeout=0)
        last = page.url  # still known after the window is gone
        ctx.close()
    marker = Path(profile) / SIGNED_IN
    if not last.startswith(URL.rsplit("/", 1)[0]):
        marker.unlink(missing_ok=True)
        sys.exit("not signed in: the last page was not the StealthWriter dashboard. Run this again, log in, and close the "
                 "window when you see the dashboard")
    marker.touch()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--login", action="store_true", required=True)
    ap.add_argument("--config", type=Path)
    args = ap.parse_args(argv)
    cfg = load_config(args.config) if args.config else load_config()
    login(cfg["browser_profile"])
    Rest(cfg["jobs_dir"]).end()  # the next pass goes on at once


if __name__ == "__main__":
    main()
