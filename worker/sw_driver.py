"""Drive StealthWriter in a real Chrome window with Playwright, reusing the
skill's in-page helper (sw_helper.js) and receiver (sw_receiver.py).

One account, its daily limits, the helper's pauses. On a login page, a
verification check or a limit message it stops with SWStop and the operator
takes over. It never solves a CAPTCHA and never types a password.

Log in once per machine (also set Level and model there; the profile keeps them):
    python -m worker.sw_driver --login
"""
import argparse
import threading
import time
from http.server import HTTPServer
from pathlib import Path

from worker import SKILL_DIR, load_config  # sets sys.path for the skill scripts
from playwright.sync_api import Error as PlaywrightError, sync_playwright  # noqa: E402
from sw_receiver import make_handler  # noqa: E402

URL = "https://stealthwriter.ai/dashboard/humanizer"
HELPER = (SKILL_DIR / "scripts" / "sw_helper.js").read_text(encoding="utf-8")
CAPTCHA = "iframe[src*='captcha'], iframe[src*='turnstile'], iframe[title*='challenge' i]"


class SWStop(RuntimeError):
    """The operator has to act: log in, complete a check, or wait for the daily reset.
    scan_used: the detector ran, but no score came back."""

    def __init__(self, message, scan_used=False):
        super().__init__(message)
        self.scan_used = scan_used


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
            raise SWStop(f"{name}: no score ({s.get('by')})", scan_used=s.get("by") == "timeout")
        return s["pct"]


def login(profile):
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(str(profile), channel="chrome", headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL)
        print("Log in to StealthWriter in the Chrome window, set Level 8 and the model, then close the window.")
        page.wait_for_event("close", timeout=0)
        ctx.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--login", action="store_true", required=True)
    ap.add_argument("--config", type=Path)
    args = ap.parse_args()
    cfg = load_config(args.config) if args.config else load_config()
    login(cfg["browser_profile"])
