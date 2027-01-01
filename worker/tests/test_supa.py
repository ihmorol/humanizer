import json
import ssl
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from worker.supa import SupaError, Supabase


@pytest.fixture
def server():
    calls, replies = [], []

    class Handler(BaseHTTPRequestHandler):
        def _any(self):
            n = int(self.headers.get("Content-Length") or 0)
            calls.append(SimpleNamespace(method=self.command, path=self.path,
                                         headers={k.lower(): v for k, v in self.headers.items()}, body=self.rfile.read(n)))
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


def test_a_secret_key_goes_in_the_apikey_header_only(server):
    """It is not a JWT, so Supabase says never to send it as a Bearer token. A browser's name in
    User-Agent would get it refused, so we send our own."""
    Supabase(server.url, "sb_secret_x").orders(status="paid")
    h = server.calls[0].headers
    assert h["apikey"] == "sb_secret_x" and "authorization" not in h
    assert h["user-agent"] == "humanizer-worker"


def test_the_older_service_role_key_is_the_bearer_token_too(server):
    Supabase(server.url, "eyJ.old.key").orders(status="paid")
    h = server.calls[0].headers
    assert h["apikey"] == "eyJ.old.key" and h["authorization"] == "Bearer eyJ.old.key"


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
    assert c.headers["prefer"] == "return=representation"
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
    assert c.headers["content-type"] == "application/octet-stream"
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


def test_http_errors_carry_the_status(server):
    server.replies.append((404, b"{}"))
    with pytest.raises(SupaError) as e:
        Supabase(server.url, "k").download("inputs", "x")
    assert e.value.status == 404


def test_an_unreachable_server_is_a_supaerror_without_status():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    with pytest.raises(SupaError) as e:
        Supabase(f"http://127.0.0.1:{port}", "k", timeout=2).orders(status="paid")
    assert e.value.status is None


def test_input_paths_pages_past_1000(server):
    server.replies.append((200, json.dumps([{"input_path": f"p{i}"} for i in range(1000)]).encode()))
    server.replies.append((200, json.dumps([{"input_path": "last"}]).encode()))
    paths = Supabase(server.url, "k").input_paths()
    assert len(paths) == 1001
    assert len(server.calls) == 2
    assert "offset=1000" in server.calls[1].path and "order=id.asc" in server.calls[1].path


def test_the_records_are_every_order_and_nothing_of_a_document(server):
    server.replies.append((200, json.dumps([{"id": f"o{i}"} for i in range(1000)]).encode()))
    server.replies.append((200, json.dumps([{"id": "last"}]).encode()))
    assert len(Supabase(server.url, "k").records()) == 1001
    asked = set(parse_qs(urlsplit(server.calls[0].path).query)["select"][0].split(","))
    assert asked >= {"id", "created_at", "email", "words", "price_bdt", "status", "trx_id", "paid_at", "refund_bdt"}
    assert not asked & {"*", "filename", "report", "fail_reason", "pause_reason", "input_path", "output_path"}


def test_notices_and_the_heartbeat(server):
    db = Supabase(server.url, "k")
    db.add_notice("stealthwriter_stopped", "needs a login", "o1")
    db.recent_notices("stealthwriter_stopped", "2026-12-24T00:00:00+00:00")
    db.recent_notices("budget_spent", "2026-12-24T00:00:00+00:00", "o1")
    db.open_notices()
    db.update_notice(7, {"result": "sent"})
    db.seen("2026-12-24T00:00:00+00:00")
    db.deletion_requests()
    sent = [(c.method, c.path) for c in server.calls]
    assert sent == [
        ("POST", "/rest/v1/notices"),
        ("GET", "/rest/v1/notices?kind=eq.stealthwriter_stopped&created_at=gt.2026-12-24T00%3A00%3A00%2B00%3A00&limit=1"),
        ("GET", "/rest/v1/notices?kind=eq.budget_spent&created_at=gt.2026-12-24T00%3A00%3A00%2B00%3A00&limit=1&order_id=eq.o1"),
        ("GET", "/rest/v1/notices?closed_at=is.null&order=id.asc&limit=100"),
        ("PATCH", "/rest/v1/notices?id=eq.7"),
        ("PATCH", "/rest/v1/worker_seen?id=is.true"),
        ("GET", "/rest/v1/orders?delete_requested_at=not.is.null&files_deleted_at=is.null"),
    ]
    assert json.loads(server.calls[0].body) == {"kind": "stealthwriter_stopped", "detail": "needs a login", "order_id": "o1"}


@pytest.mark.parametrize("rows, automatic", [
    ([{"value": True}], True), ([{"value": False}], False), ([], False), ([{"value": "true"}], False), ([{"value": 1}], False),
])
def test_only_a_plain_true_hands_the_orders_to_the_worker(server, rows, automatic):
    """The site reads it the same way: toSettings() in web/lib/settings.ts."""
    server.replies.append((200, json.dumps(rows).encode()))
    assert Supabase(server.url, "k").automatic() is automatic
    assert server.calls[0].path == "/rest/v1/settings?select=value&key=eq.automatic"


@pytest.mark.parametrize("err", [ssl.SSLError("bad record mac"), ConnectionResetError("reset"), OSError(113, "No route to host")])
def test_a_broken_connection_is_a_network_error(monkeypatch, err):
    """status None: the queue tries the order again (_transient). Any other error would fail a paid order at once."""
    def broken(*a, **k):
        raise err

    monkeypatch.setattr("urllib.request.urlopen", broken)
    with pytest.raises(SupaError) as got:
        Supabase("https://x.supabase.co", "k").orders()
    assert got.value.status is None


def test_an_error_whose_text_breaks_off_is_a_network_error(monkeypatch):
    class Cut:
        def read(self, *a):
            raise ConnectionResetError("reset")

        def close(self):
            pass

    def broken(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 502, "Bad Gateway", {}, Cut())

    monkeypatch.setattr("urllib.request.urlopen", broken)
    with pytest.raises(SupaError) as got:
        Supabase("https://x.supabase.co", "k").orders()
    assert got.value.status is None
