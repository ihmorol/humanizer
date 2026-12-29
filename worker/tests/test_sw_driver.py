import contextlib
import shutil
import socket
import threading
import types
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from playwright.sync_api import Error as PlaywrightError, sync_playwright

from worker import SIGNED_IN, sw_driver
from worker.sw_driver import StealthWriter, outcome


@pytest.fixture(autouse=True)
def desktop(monkeypatch):
    """These tests are about Chrome on a desktop. CI has none."""
    monkeypatch.setenv("DISPLAY", ":0")


def test_outcome_reads_the_helper_status():
    assert outcome("chunk_01: done, 5 copies, V2 human % 95 90") == "done"
    assert outcome("chunk_01: stopped at copy 3: site says: Daily limit reached") == "stopped"
    assert outcome("chunk_01 copy 2: scanning") == "running"


class FakePW:
    def __init__(self, launch_error=None):
        self.chromium = self
        self.launch_error = launch_error
        self.stopped = False

    def start(self):
        return self

    def launch_persistent_context(self, *a, **k):
        raise self.launch_error

    def stop(self):
        self.stopped = True


def port_is_free(port):
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def test_failed_start_releases_playwright_and_port(tmp_path, monkeypatch):
    fake = FakePW(launch_error=RuntimeError("profile in use"))
    monkeypatch.setattr(sw_driver, "sync_playwright", lambda: fake)
    sw = StealthWriter(tmp_path / "job", tmp_path / "profile", port=0)
    with pytest.raises(RuntimeError, match="profile in use"):
        sw.__enter__()
    assert fake.stopped
    assert port_is_free(sw.server.server_address[1])


def test_a_busy_receiver_port_is_swstop(tmp_path, monkeypatch):
    monkeypatch.setattr(sw_driver, "sync_playwright", lambda: pytest.fail("started the browser"))
    with socket.socket() as held:
        held.bind(("127.0.0.1", 0))
        held.listen()
        sw = StealthWriter(tmp_path / "job", tmp_path / "profile", port=held.getsockname()[1])
        with pytest.raises(sw_driver.SWStop, match="port"):
            sw.__enter__()


def test_a_browser_that_will_not_start_is_swstop(tmp_path, monkeypatch):
    fake = FakePW(launch_error=PlaywrightError("Chrome not found"))
    monkeypatch.setattr(sw_driver, "sync_playwright", lambda: fake)
    sw = StealthWriter(tmp_path / "job", tmp_path / "profile", port=0)
    with pytest.raises(sw_driver.SWStop, match="Chrome not found"):
        sw.__enter__()
    assert fake.stopped
    assert port_is_free(sw.server.server_address[1])


def test_no_desktop_is_said_before_chrome_starts(tmp_path, monkeypatch):
    """After a power cut the timers run before anybody signed in, and Chrome can't open a window."""
    monkeypatch.setattr(sw_driver, "sync_playwright", lambda: pytest.fail("started the browser"))
    monkeypatch.setattr(sw_driver.sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    with pytest.raises(sw_driver.NoDesktop, match="sign in to the worker PC"):
        StealthWriter(tmp_path / "job", tmp_path / "profile", port=0).__enter__()
    with pytest.raises(SystemExit, match="sign in to the worker PC"):
        sw_driver.login(tmp_path / "profile")


@pytest.mark.parametrize("setting", ["DISPLAY", "WAYLAND_DISPLAY", "headless", "windows"])
def test_chrome_starts_with_any_desktop_or_none_needed(tmp_path, monkeypatch, setting):
    monkeypatch.setattr(sw_driver.sys, "platform", "win32" if setting == "windows" else "linux")
    monkeypatch.delenv("DISPLAY")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    if setting.endswith("DISPLAY"):
        monkeypatch.setenv(setting, "wayland-0")
    monkeypatch.setattr(sw_driver, "sync_playwright", lambda: FakePW(launch_error=RuntimeError("Chrome started")))
    with pytest.raises(RuntimeError, match="Chrome started"):
        StealthWriter(tmp_path / "job", tmp_path / "profile", port=0, headless=setting == "headless").__enter__()


class StandIn:
    """Playwright with the real Chrome and a made-up page at every web address, so the test asks no site (G5.1)."""

    def start(self):
        self.pw, self.chromium = sync_playwright().start(), self
        return self

    def launch_persistent_context(self, *a, **k):
        ctx = self.pw.chromium.launch_persistent_context(*a, **k)
        ctx.route("https://**/*", lambda route: route.fulfill(content_type="text/html", body="<main><textarea></textarea></main>"))
        return ctx

    def stop(self):
        self.pw.stop()


@pytest.mark.skipif(not shutil.which("google-chrome"), reason="needs Chrome")
def test_the_page_may_reach_the_receiver_and_no_other_site_may(tmp_path, monkeypatch):
    """Chrome refuses a call from a public page to this computer unless the page has a permission. It updates itself, so this
    test runs the real one."""
    monkeypatch.setattr(sw_driver, "sync_playwright", StandIn)
    (tmp_path / "chunks").mkdir()
    (tmp_path / "chunks" / "chunk_01.txt").write_text("Revenue grew.", encoding="utf-8")
    with StealthWriter(tmp_path, tmp_path / "profile", port=0, headless=True) as sw:
        got = sw.page.evaluate("""url => Promise.race([fetch(url).then(r => r.text(), e => "refused: " + e.message),
                                                       new Promise(r => setTimeout(r, 10000, "no answer"))])""",
                               f"http://127.0.0.1:{sw.server.server_port}/get?name=chunks/chunk_01.txt")
        assert got == "Revenue grew."
        sw.page.goto("https://example.com/")
        state = "() => navigator.permissions.query({name: 'local-network-access'}).then(p => p.state)"
        assert sw.page.evaluate(state) != "granted"


def test_exit_cleans_up_even_when_close_fails(tmp_path):
    class BadCtx:
        def close(self):
            raise RuntimeError("close failed")

    sw = StealthWriter(tmp_path / "job", tmp_path / "profile", port=0)
    sw.server = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    threading.Thread(target=sw.server.serve_forever, daemon=True).start()
    sw.pw, sw.ctx = FakePW(), BadCtx()
    with pytest.raises(RuntimeError, match="close failed"):
        sw.__exit__(None, None, None)
    assert sw.pw.stopped
    assert port_is_free(sw.server.server_address[1])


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
    """The login has run out, so go-live must ask for a new one."""
    marker = tmp_path / "profile" / SIGNED_IN
    marker.parent.mkdir()
    marker.touch()
    assert driver(tmp_path, Page()).check("chunk_01/round-1.txt") == 93 and marker.exists()
    with pytest.raises(sw_driver.SWStop, match="login"):
        driver(tmp_path, Page(url="https://stealthwriter.ai/sign-in")).check("chunk_01/round-1.txt")
    assert not marker.exists()


@pytest.mark.parametrize("last, signed_in", [
    ("https://stealthwriter.ai/dashboard/humanizer", True),
    ("https://stealthwriter.ai/sign-in?redirect_url=%2Fdashboard", False),
    ("https://accounts.google.com/dashboard", False),
    ("about:blank", False),
])
def test_a_login_is_remembered_only_when_it_worked(tmp_path, monkeypatch, last, signed_in):
    """The page that the owner closed the window on tells."""
    page = types.SimpleNamespace(goto=lambda url: None, wait_for_event=lambda *a, **k: None, url=last)
    chrome = types.SimpleNamespace(pages=[page], close=lambda: None)
    pw = types.SimpleNamespace(chromium=types.SimpleNamespace(launch_persistent_context=lambda *a, **k: chrome))
    monkeypatch.setattr(sw_driver, "sync_playwright", lambda: contextlib.nullcontext(pw))
    if signed_in:
        sw_driver.login(tmp_path)
    else:
        (tmp_path / SIGNED_IN).touch()
        with pytest.raises(SystemExit, match="not signed in"):
            sw_driver.login(tmp_path)
    assert (tmp_path / SIGNED_IN).exists() is signed_in


@pytest.mark.parametrize("status, order_only", [
    ("chunk_01: stopped at copy 3: site says: Daily limit reached", False),
    ("chunk_01: stopped at copy 1: site says: Too many requests", False),
    ("chunk_01: stopped at copy 1: site says: Text over the word limit. Upgrade for longer texts", True),
    ("chunk_01: stopped at copy 1: no Humanize button (disabled, empty input or over the word limit?)", True),
    ("chunk_01: stopped at copy 2: no output before timeout", True),
])
def test_a_stop_says_if_it_is_about_the_account_or_one_text(tmp_path, status, order_only):
    page = Page()
    page.evaluate = lambda script, arg=None: status if "sw.status" in script else True
    with pytest.raises(sw_driver.SWStop) as stop:
        driver(tmp_path, page).copies("chunk_01", 5)
    assert stop.value.order_only is order_only


@pytest.mark.parametrize("by, order_only, scan_used", [
    ("site says: Daily limit reached", False, False), ("timeout", True, True), ("Check for AI is disabled", True, False)])
def test_a_missing_score_says_so_too(tmp_path, by, order_only, scan_used):
    page = Page()
    page.evaluate = lambda script, arg=None: {"pct": None, "by": by} if "checkFile" in script else True
    with pytest.raises(sw_driver.SWStop) as stop:
        driver(tmp_path, page).check("chunk_01/round-1.txt")
    assert (stop.value.order_only, stop.value.scan_used) == (order_only, scan_used)


def test_the_browser_opens_only_when_it_is_needed(tmp_path):
    events = []

    class SW:
        def __enter__(self):
            events.append("open")
            return self

        def __exit__(self, *exc):
            events.append("close")

        def copies(self, *a):
            events.append(("copies", *a))

        def check(self, name):
            return 91

    with sw_driver.WhenNeeded(SW):
        pass
    assert events == []
    with sw_driver.WhenNeeded(SW) as sw:
        sw.copies("chunk_01", 5, 2)
        assert sw.check("chunk_01/round-1.txt") == 91
    assert events == ["open", ("copies", "chunk_01", 5, 2), "close"]


def test_a_broken_rest_file_means_no_rest(tmp_path):
    rest = sw_driver.Rest(tmp_path)
    for text in ("", "{", "[]", '{"until": 5}', '{"until": "soon"}'):
        rest.path.write_text(text, encoding="utf-8")
        assert rest.until(datetime(2026, 12, 27, tzinfo=timezone.utc)) is None


def test_a_login_ends_the_rest(tmp_path, monkeypatch):
    now = datetime(2026, 12, 27, 10, tzinfo=timezone.utc)
    rest = sw_driver.Rest(tmp_path / "jobs")
    assert rest.until(now) is None
    rest.start(now, 60, "StealthWriter needs a login")
    assert rest.until(now + timedelta(minutes=59)) == now + timedelta(minutes=60)
    assert rest.until(now + timedelta(minutes=61)) is None
    config = tmp_path / "c.toml"
    config.write_text(f'jobs_dir = "{(tmp_path / "jobs").as_posix()}"\n', encoding="utf-8")
    opened = []
    monkeypatch.setattr(sw_driver, "login", opened.append)
    sw_driver.main(["--login", "--config", str(config)])
    assert opened and rest.until(now) is None


def test_browser_errors_become_swstop(tmp_path):
    sw = driver(tmp_path, Page(fail=True))
    with pytest.raises(sw_driver.SWStop, match="browser failed"):
        sw.check("chunk_01/round-1.txt")
    with pytest.raises(sw_driver.SWStop, match="browser failed"):
        sw.copies("chunk_01", 5)
