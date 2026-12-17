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

    def test_localhost_host_is_allowed(self):
        host = f"localhost:{self.server.server_port}"
        self.assertEqual(self.req("GET", "/get?name=chunks/chunk_01.txt", SW, host=host)[0], 200)

    def test_ping_still_answers(self):
        self.assertEqual(self.req("GET", "/ping"), (200, b"ok"))


if __name__ == "__main__":
    unittest.main()
