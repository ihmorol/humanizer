import socket
import threading
import types
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from playwright.sync_api import Error as PlaywrightError

from worker import sw_driver
from worker.sw_driver import StealthWriter, outcome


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
    with pytest.raises(sw_driver.SWStop, match="login"):
        driver(tmp_path, Page(url="https://stealthwriter.ai/sign-in")).check("chunk_01/round-1.txt")


def test_browser_errors_become_swstop(tmp_path):
    sw = driver(tmp_path, Page(fail=True))
    with pytest.raises(sw_driver.SWStop, match="browser failed"):
        sw.check("chunk_01/round-1.txt")
    with pytest.raises(sw_driver.SWStop, match="browser failed"):
        sw.copies("chunk_01", 5)
