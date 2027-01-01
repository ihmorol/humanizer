"""The Claude API on this PC, made up. It streams an answer as the real one does. The events and the
error bodies follow the docs on platform.claude.com (streaming, errors), read on 2026-12-27."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "claude-opus-5-6"
KEY = "sk-ant-made-up"
SENTENCE = "Northwind's report can't be used"  # an error can quote the request: this must never come out


def event(kind, **data):
    return f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n".encode()


def start(model=MODEL):
    usage = {"input_tokens": 10, "cache_creation_input_tokens": 1, "cache_read_input_tokens": 2, "output_tokens": 1}
    return event("message_start", message={"id": "msg_1", "type": "message", "role": "assistant", "model": model, "content": [],
                                           "stop_reason": None, "stop_sequence": None, "usage": usage})


class FakeClaude:
    """One answer for each call, in the order of say(), fail(), error_inside() and hold().
    calls: (path, headers, body) of each request."""

    def __init__(self):
        self.calls, self.line, self.closed = [], [], threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.calls.append((self.path, dict(self.headers), body))
                self.close_connection = True
                try:
                    outer.line.pop(0)(self)
                except OSError:  # the other side went away
                    pass

            def plain(self, status, kind, body, headers=()):
                self.send_response(status)
                for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))), *headers):
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def stream(self, parts, whole=True):
                """whole: with the mark that ends a stream. Without it the connection was lost."""
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                for part in parts:
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(part), part))
                    self.wfile.flush()
                if whole:
                    self.wfile.write(b"0\r\n\r\n")

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.closed.set()
        self.server.shutdown()
        self.server.server_close()

    def say(self, text="{}", stop="end_turn", model=MODEL, category=None, cut=None):
        """An answer. cut: "half" (it ends in the middle), "lost" (the connection breaks there) or
        "empty" (it ends before it starts)."""
        if not isinstance(text, str):
            text = json.dumps(text)
        half = max(1, len(text) // 2)
        parts = [start(model), event("ping"),
                 event("content_block_start", index=0, content_block={"type": "thinking", "thinking": "", "signature": ""}),
                 event("content_block_delta", index=0, delta={"type": "signature_delta", "signature": "c2ln"}),
                 event("content_block_stop", index=0),
                 event("content_block_start", index=1, content_block={"type": "text", "text": ""}),
                 event("content_block_delta", index=1, delta={"type": "text_delta", "text": text[:half]}),
                 event("content_block_delta", index=1, delta={"type": "text_delta", "text": text[half:]}),
                 event("content_block_stop", index=1)]
        details = {"stop_details": {"type": "refusal", "category": category, "explanation": SENTENCE}} if stop == "refusal" else {}
        end = [event("message_delta", delta={"stop_reason": stop, "stop_sequence": None, **details}, usage={"output_tokens": 25}),
               event("message_stop")]
        parts = [] if cut == "empty" else parts[:7] if cut else parts + end
        self.line.append(lambda call: call.stream(parts, whole=cut != "lost"))

    def fail(self, status, kind, code=None, retry_after=None):
        """An error before the answer starts."""
        error = {"type": kind, "message": SENTENCE, **({"details": {"error_code": code}} if code else {})}
        body = json.dumps({"type": "error", "error": error, "request_id": "req_1"}).encode()
        headers = [("retry-after", retry_after)] if retry_after else []
        self.line.append(lambda call: call.plain(status, "application/json", body, headers))

    def error_inside(self, kind):
        """An error after the answer started: the status was 200 already."""
        parts = [start(), event("error", error={"type": kind, "message": SENTENCE})]
        self.line.append(lambda call: call.stream(parts))

    def page(self, status, headers=()):
        """An answer of something in between, such as a proxy."""
        self.line.append(lambda call: call.plain(status, "text/html", b"<html>" + SENTENCE.encode() + b"</html>", headers))

    def hold(self, pings):
        """An answer that starts and never ends, with a ping again and again or in silence."""
        def parts():
            yield start()
            while not self.closed.wait(0.05):
                if pings:
                    yield event("ping")
        self.line.append(lambda call: call.stream(parts()))
