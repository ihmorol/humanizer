import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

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
