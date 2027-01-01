"""Supabase's Management API and Vercel's REST API on this PC, with the state that go-live
changes. The paths, fields and answers follow the two published API descriptions. Also the
three pages of Google and Anthropic that go-live asks whether a key is right."""
import base64
import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlsplit

REF = "abcdefghijklmnopqrst"
REPO = "owner/humanizer"
TOKENS = {"sbp_token": "supabase", "vcp_token": "vercel"}
CLIENT, CALLBACK = "77-app.apps.googleusercontent.com", f"https://{REF}.supabase.co/auth/v1/callback"


def deployment(n, sha, state="READY"):
    return {"id": f"dpl_{n}", "url": f"humanizer-{n}.vercel.app", "readyState": state, "state": state, "target": "production",
            "meta": {"githubCommitSha": sha}, "inspectorUrl": f"https://vercel.com/x/humanizer/{n}"}


class FakeCloud:
    def __init__(self, versions=()):
        self.calls, self.trouble = [], {}   # trouble: "METHOD /path" -> [(status, body), ...], used up one by one
        # Supabase
        self.projects = [{"ref": REF, "id": REF, "name": "humanizer", "status": "ACTIVE_HEALTHY", "region": "ap-southeast-1"}]
        self.keys = [{"name": "anon", "type": "legacy", "api_key": "eyJ-old"},
                     {"name": "default", "type": "publishable", "api_key": "sb_publishable_" + "p" * 24, "id": "k1"}]
        self.auth = {"site_url": "http://localhost:3000", "uri_allow_list": "", "external_email_enabled": True,
                     "external_google_enabled": False, "external_phone_enabled": False, "external_github_enabled": True,
                     "disable_signup": False}
        self.versions, self.recorded, self.sql, self.break_at = set(versions), set(), [], None
        self.admins, self.settings = [], {"price_per_1000_bdt": 0, "bkash_number": "", "automatic": False}
        # Vercel
        self.vercel = [{"id": "prj_1", "name": "humanizer", "accountId": "team_1", "rootDirectory": "web", "framework": "nextjs",
                        "link": {"type": "github", "org": "owner", "repo": "humanizer", "repoId": 7, "productionBranch": "main"}},
                       {"id": "prj_2", "name": "blog", "accountId": "team_1", "rootDirectory": None, "framework": None, "link": None}]
        self.env, self.deployments, self.build = [], [deployment(1, "old")], ["BUILDING", "READY"]
        self.domains = [{"name": "humanizer.vercel.app", "verified": True}]
        self.files = {}  # sha1 -> what was uploaded
        self.callbacks = [CALLBACK]  # the addresses that the owner gave the Google client
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _any(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
                url = urlsplit(self.path)
                kind = self.headers.get("Content-Type") or ""
                body = (raw if "octet-stream" in kind else dict(parse_qsl(raw.decode())) if "urlencoded" in kind else
                        json.loads(raw) if raw else None)
                query = dict(parse_qsl(url.query))
                outer.calls.append((self.command, url.path, query, body))
                if url.path == "/o/oauth2/v2/auth":
                    self.send_response(302)
                    self.send_header("Location", outer.google_page(query))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                waiting = outer.trouble.get(f"{self.command} {url.path}")
                if waiting:
                    status, answer = waiting.pop(0)
                    if status is None:  # no answer at all
                        self.connection.close()
                        return
                elif url.path == "/token":
                    status, answer = ((400, {"error": "invalid_grant", "error_description": "Malformed auth code."})
                                      if body["client_secret"] == "GOCSPX-right" else
                                      (401, {"error": "invalid_client", "error_description": "Unauthorized"}))
                elif url.path.startswith("/v1/models/"):
                    status, answer = outer.model(self.headers, url.path.rsplit("/", 1)[1])
                elif (self.headers.get("Authorization") or "").removeprefix("Bearer ") not in TOKENS:
                    status, answer = 401, {"message": "Unauthorized"}
                elif url.path == "/v2/files":
                    status, answer = outer.upload(self.headers, body)
                else:
                    status, answer = outer.answer(self.command, url.path, query, body)
                out = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            do_GET = do_POST = do_PATCH = _any

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    def made(self, method, path=""):
        """The bodies of the calls to an address."""
        return [body for m, p, _, body in self.calls if m == method and path in p]

    def google_page(self, query):
        """Where Google sends a browser: to its sign-in, or to a page that says what is wrong."""
        why = ("invalid_client" if query["client_id"] != CLIENT else
               "redirect_uri_mismatch" if query["redirect_uri"] not in self.callbacks else None)
        if not why:
            return "https://accounts.google.com/v3/signin/identifier?opparams=x"
        error = base64.b64encode(bytes([10, len(why)]) + why.encode() + b"\x12\x05Sorry").decode().rstrip("=")
        return f"https://accounts.google.com/signin/oauth/error?authError={error}&client_id=x"

    def model(self, headers, name):
        if headers.get("x-api-key") != "sk-ant-right" or not headers.get("anthropic-version"):
            return 401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}
        if name != "claude-opus-5-6":
            return 404, {"type": "error", "error": {"type": "not_found_error", "message": f"model: {name}"}}
        return 200, {"type": "model", "id": name}

    def upload(self, headers, data):
        if headers.get("x-vercel-digest") != hashlib.sha1(data).hexdigest():
            return 400, {"error": {"code": "bad_request", "message": "Digest is not valid"}}
        self.files[headers["x-vercel-digest"]] = data
        return 200, None

    def answer(self, method, path, query, body):
        parts = path.strip("/").split("/")
        if path == "/v1/projects":
            return 200, self.projects
        if path.endswith("/restore"):
            return 200, None
        if path.endswith("/api-keys") and method == "GET":
            return 200, [k if query.get("reveal") == "true" else {**k, "api_key": k["api_key"][:15] + "····"} for k in self.keys]
        if path.endswith("/api-keys"):
            key = {**body, "id": f"k{len(self.keys)}", "api_key": f"sb_{body['type']}_{body['name']}_{'s' * 24}"}
            self.keys.append(key)
            return 201, key
        if path.endswith("/config/auth"):
            if method == "PATCH":
                self.auth.update(body)
            return 200, {**self.auth, "external_google_secret": "hash"}
        if path.endswith("/database/query"):
            return self.query(body)
        if path == "/v2/teams":
            return 200, {"teams": [{"id": "team_1", "slug": "owner"}], "pagination": {"count": 1, "next": None, "prev": None}}
        if path == "/v10/projects":
            mine = [p for p in self.vercel if query.get("teamId") in (None, p["accountId"])]
            return 200, {"projects": mine, "pagination": {"count": len(mine), "next": None, "prev": None}}
        if path == "/v11/projects":
            if body["name"] in [p["name"] for p in self.vercel]:
                return 409, {"error": {"code": "conflict", "message": "A project with the provided name already exists."}}
            self.vercel.append({"id": "prj_new", "name": body["name"], "accountId": query.get("teamId", "user_1"),
                                "rootDirectory": body["rootDirectory"], "framework": body["framework"]})
            self.deployments.clear()
            return 200, self.vercel[-1]
        if parts[:2] == ["v9", "projects"] and len(parts) == 3:
            project = next(p for p in self.vercel if p["id"] == parts[2])
            project.update(body or {})
            return 200, project
        if path.endswith("/domains"):
            return 200, {"domains": self.domains, "pagination": {"count": 1, "next": None, "prev": None}}
        if path.endswith("/env") and method == "GET":
            return 200, {"envs": [{**e, "value": e["value"] if e["type"] == "plain" else "encrypted"} for e in self.env]}
        if path.endswith("/env"):
            for e in body:
                self.env.append({**e, "id": f"env_{len(self.env)}"})
            return 201, {"created": body, "failed": []}
        if parts[:2] == ["v9", "projects"] and parts[3] == "env":
            next(e for e in self.env if e["id"] == parts[4]).update(body)
            return 200, {}
        if path == "/v7/deployments":
            return 200, {"deployments": [d for d in reversed(self.deployments) if d["readyState"] == "READY"][:1], "pagination": {}}
        if path == "/v13/deployments":
            lost = [f["file"] for f in body.get("files", []) if len(self.files.get(f["sha"], b"")) != f["size"]]
            if lost or ("files" in body) == ("gitSource" in body):
                return 400, {"error": {"code": "missing_files", "message": f"Missing files {lost}"}}
            self.deployments.append(deployment(len(self.deployments) + 1, "new", self.build[0]))
            if "files" in body:
                self.deployments[-1]["meta"] = body["meta"]
            return 200, self.deployments[-1]
        if parts[:2] == ["v13", "deployments"]:
            d = next(d for d in self.deployments if d["id"] == parts[2])
            d["readyState"] = d["state"] = self.build[min(len(self.made("GET", path)), len(self.build) - 1)]
            return 200, {**d, "errorMessage": "npm run build exited with 1" if d["readyState"] == "ERROR" else None}
        return 404, {"message": f"the fake does not know {method} {path}"}

    def query(self, body):
        sql, values = body["query"], body.get("parameters") or []
        self.sql.append(sql)
        if "insert into public.admins" in sql:
            self.admins += [v for v in values if v not in self.admins]
        elif "update public.settings" in sql and "key = 'automatic'" in sql:
            self.settings["automatic"] = json.loads(values[0])  # ::jsonb
        elif "update public.settings" in sql:
            for key, value in zip(values[::2], values[1::2]):
                if self.settings[key] in (0, ""):
                    self.settings[key] = json.loads(value)  # value::jsonb
        elif "select key, value from public.settings" in sql:
            return 201, [{"key": k, "value": v} for k, v in self.settings.items()]
        elif sql.lstrip().startswith("begin;"):
            version = re.search(r"values \('(\d{14})', '\w+'\)", sql).group(1)
            if version == self.break_at:
                return 400, {"message": f'Failed to run sql query: ERROR: 42P07: relation "x" already exists near sb_secret_{"s" * 24}'}
            self.versions.add(version)
            self.recorded.add(version)
        elif "insert into supabase_migrations" in sql:
            self.recorded |= set(re.findall(r"'(\d{14})'", sql))
        elif "-- applied.sql" in sql:
            return 201, [{"version": v} for v in sorted(self.versions | self.recorded)]
        return 201, []
