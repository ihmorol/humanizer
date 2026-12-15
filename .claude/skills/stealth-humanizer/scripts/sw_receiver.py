"""Receive StealthWriter results from the browser and save them as files.

The in-page helper (sw_helper.js) posts each copy here, because the browser
tool can only return short results. Listens on 127.0.0.1 only, so nothing
leaves this computer.

Usage:
    python sw_receiver.py --out work/copies [--port 8765]

POST /save?name=chunk_01/v01.json   body: any text or JSON -> written to out/name
GET  /get?name=chunks/chunk_01.txt   -> the file's text (so the page can load a chunk)
GET  /helper.js                      -> sw_helper.js from this folder
GET  /ping                          -> "ok"
/get and /save answer only the StealthWriter page (Origin https://stealthwriter.ai, Host 127.0.0.1 or localhost).
Local processes are out of scope: they can forge headers.
"""
import argparse
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SAFE_NAME = re.compile(r"^[A-Za-z0-9_\-]+(/[A-Za-z0-9_\-]+)*\.(json|txt|md)$")
ORIGIN = "https://stealthwriter.ai"


def make_handler(out_dir):
    class Handler(BaseHTTPRequestHandler):
        def _cors(self):
            self.send_header("Access-Control-Allow-Origin", "https://stealthwriter.ai")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")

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

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self):
            url = urlparse(self.path)
            name = parse_qs(url.query).get("name", [""])[0]
            if url.path == "/get" and not self._allowed():
                return self._refuse()
            if url.path == "/ping":
                status, body = 200, b"ok"
            elif url.path == "/helper.js":
                status, body = 200, (Path(__file__).parent / "sw_helper.js").read_bytes()
            elif url.path == "/get" and SAFE_NAME.match(name) and (out_dir / name).is_file():
                status, body = 200, (out_dir / name).read_bytes()
            else:
                status, body = 404, b"not found"
            self.send_response(status)
            self._cors()
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            url = urlparse(self.path)
            name = parse_qs(url.query).get("name", [""])[0]
            if not self._allowed():
                return self._refuse()
            if url.path != "/save" or not SAFE_NAME.match(name) or ".." in name:
                self.send_response(400)
                self._cors()
                self.end_headers()
                self.wfile.write(b"bad name")
                return
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            target = out_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            print(f"saved {target} ({len(body)} bytes)", flush=True)
            self.send_response(200)
            self._cors()
            self.end_headers()
            self.wfile.write(b"saved")

        def log_message(self, *args):
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    server = HTTPServer(("127.0.0.1", args.port), make_handler(args.out.resolve()))
    print(f"listening on http://127.0.0.1:{args.port}, saving to {args.out.resolve()}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
