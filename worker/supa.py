"""The few Supabase calls the worker makes: PostgREST for orders, Storage for files.

Plain HTTPS with the secret key, which bypasses row-level security: it stays on
the worker PC, in a file outside the project folder (worker.read_secret).
"""
import http.client
import json
import urllib.error
import urllib.parse
import urllib.request


# An order without what names or quotes the document (G2.3): what we keep for our accounts.
RECORD = ("id", "created_at", "email", "words", "price_bdt", "status", "score", "trx_id", "paid_at", "delivered_at", "refund_bdt")


class SupaError(RuntimeError):
    """status: the HTTP code, or None for a transport error (unreachable, timeout)."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _q(path):
    return urllib.parse.quote(path)


class Supabase:
    def __init__(self, url, key, timeout=60):
        self.url, self.timeout = url.rstrip("/"), timeout
        self.headers = {"apikey": key, "User-Agent": "humanizer-worker"}
        if not key.startswith("sb_"):  # the older service_role key is a JWT and is read from here
            self.headers["Authorization"] = f"Bearer {key}"

    def _call(self, method, path, body=None, ctype="application/json", raw=False, headers=None):
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
        h = {**self.headers, **(headers or {})}
        if body is not None:
            h["Content-Type"] = ctype
        req = urllib.request.Request(self.url + path, data=body, method=method, headers=h)
        try:
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    out = resp.read()
            except urllib.error.HTTPError as err:
                detail = err.read()[:300].decode("utf-8", "replace")
                raise SupaError(f"{method} {path.split('?')[0]} -> {err.code}: {detail}", err.code) from None
        except (OSError, http.client.HTTPException) as err:  # OSError: no route, a reset, a timeout, a broken TLS record
            raise SupaError(f"{method} {path.split('?')[0]} failed: {err}") from None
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

    def deletion_requests(self):
        """Orders whose customer asked for an early deletion."""
        q = urllib.parse.urlencode({"delete_requested_at": "not.is.null", "files_deleted_at": "is.null"})
        return self._call("GET", f"/rest/v1/orders?{q}")

    def recent_notices(self, kind, since_iso, order_id=None):
        """The last notice of this kind, about any order or about this one."""
        q = {"kind": f"eq.{kind}", "created_at": f"gt.{since_iso}", "limit": 1}
        if order_id:
            q["order_id"] = f"eq.{order_id}"
        return self._call("GET", f"/rest/v1/notices?{urllib.parse.urlencode(q)}")

    def add_notice(self, kind, detail, order_id=None):
        self._call("POST", "/rest/v1/notices", {"kind": kind, "detail": detail, "order_id": order_id})

    def open_notices(self):
        q = urllib.parse.urlencode({"closed_at": "is.null", "order": "id.asc", "limit": 100})
        return self._call("GET", f"/rest/v1/notices?{q}")

    def update_notice(self, notice_id, values):
        self._call("PATCH", f"/rest/v1/notices?id=eq.{int(notice_id)}", values)

    def automatic(self):
        """Does the worker do the orders (version 2), or the operator by hand (version 1)? Only a plain
        true is a yes. python3 -m worker.golive writes it, and the site reads it the same way."""
        rows = self._call("GET", "/rest/v1/settings?select=value&key=eq.automatic")
        return bool(rows) and rows[0]["value"] is True

    def seen(self, when_iso):
        """The worker ran: the admin pages show when."""
        self._call("PATCH", "/rest/v1/worker_seen?id=is.true", {"seen_at": when_iso})

    def _every_order(self, *columns):
        out, offset = [], 0
        while True:
            q = urllib.parse.urlencode({"select": ",".join(columns), "order": "id.asc", "limit": 1000, "offset": offset})
            page = self._call("GET", f"/rest/v1/orders?{q}")
            out += page
            if len(page) < 1000:
                return out
            offset += 1000

    def input_paths(self):
        return {r["input_path"] for r in self._every_order("input_path")}

    def records(self):
        return self._every_order(*RECORD)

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
