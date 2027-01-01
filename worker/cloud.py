"""The calls that `python3 -m worker.golive` makes to put the site online: Supabase's Management
API, Vercel's REST API, and one question each to Google and Anthropic. Plain HTTPS with the
standard library, because this runs before any package is installed. A key travels in a header or
a body, and never in an address or an error text.
"""
import base64
import hashlib
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

KEYS = re.compile(r"(?:sb_secret_|sb_publishable_|sbp_|vcp_|GOCSPX-|sk-ant-|eyJ)[\w.\-]+")
AGENT = "humanizer-golive"
GOOGLE = "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token"
RECORD = """create schema if not exists supabase_migrations;
create table if not exists supabase_migrations.schema_migrations (version text not null primary key, statements text[], name text);"""


class CloudError(RuntimeError):
    """A call failed. Running the command again may be enough."""


class OwnerNeeded(RuntimeError):
    """Only the owner can do the next thing. The message says what."""


class _Api:
    name = field = base = tokens = ""

    def __init__(self, token, base=None, timeout=60, pause=3):
        self.token, self.base, self.timeout, self.pause = token, base or self.base, timeout, pause

    def _headers(self):
        return {"Authorization": f"Bearer {self.token}"}

    def call(self, method, path, body=None, headers=None, **query):
        """One JSON call, or one file when the body is bytes. A question or a change that gets no
        answer is asked 3 times. A POST makes something, so it is sent once. Only a file is the same
        file when it is sent again."""
        file = isinstance(body, bytes)
        query = urllib.parse.urlencode({k: v for k, v in query.items() if v is not None})
        for left in (range(2, -1, -1) if file or method != "POST" else (0,)):
            req = urllib.request.Request(
                f"{self.base}{path}{'?' + query if query else ''}", method=method,
                data=body if file or body is None else json.dumps(body).encode(),
                headers={**self._headers(), "Content-Type": "application/octet-stream" if file else "application/json",
                         "User-Agent": AGENT, **(headers or {})})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    out = resp.read()
                try:
                    return json.loads(out) if out else None
                except ValueError:
                    raise CloudError(f"{self.name}: {method} {path}: the answer is not JSON") from None
            except urllib.error.HTTPError as err:
                why = f"{method} {path}: {err.code} {self._said(err.read())}"
                if err.code in (401, 403):
                    raise OwnerNeeded(f"{self.name} refused the {self.field} in the form. Make a new one at {self.tokens}. ({why})") from None
                if err.code != 429 and err.code < 500 or not left:
                    raise CloudError(f"{self.name}: {why}") from None
            except (OSError, http.client.HTTPException) as err:  # URLError and timeouts are OSErrors
                if not left:
                    raise CloudError(f"{self.name} did not answer {method} {path}: {err}") from None
            time.sleep(self.pause)

    def _said(self, raw):
        """The service's own words, without anything that looks like a key."""
        text = raw.decode("utf-8", "replace")
        try:
            data = json.loads(text)
            data = data.get("error", data) if isinstance(data, dict) else data
            text = data.get("message") or text if isinstance(data, dict) else text
        except ValueError:
            pass
        return KEYS.sub("***", str(text).replace(self.token, "***"))[:400]


class Management(_Api):
    """Supabase: one project's keys, database and sign-in."""
    name, field, base = "Supabase", "supabase_token", "https://api.supabase.com"
    tokens = "https://supabase.com/dashboard/account/tokens"
    keys_page = "https://supabase.com/dashboard/project/{}/settings/api-keys"

    def project(self, ref=""):
        """The project from the form, or the only one there is. It must be running."""
        found = self.call("GET", "/v1/projects")
        if not found:
            raise OwnerNeeded("this Supabase account has no project. Make one at https://supabase.com/dashboard/new "
                              "(region: Singapore), then run this command again")
        match = [p for p in found if not ref or p["ref"] == ref]
        if len(match) != 1:
            names = ", ".join(f"{p['ref']} ({p['name']})" for p in found)
            raise OwnerNeeded(f"{'there is no project ' + ref if ref else 'there are several projects'}. "
                              f"Put one of these in supabase_project: {names}")
        [project] = match
        if project["status"] == "INACTIVE":
            self.call("POST", f"/v1/projects/{project['ref']}/restore")
            raise OwnerNeeded("the project was paused, and Supabase starts it again now. Run this command again in a few minutes")
        if project["status"] != "ACTIVE_HEALTHY":
            raise OwnerNeeded(f"the project is not ready ({project['status']}). Run this command again in a few minutes")
        return project

    def keys(self, ref, *names):
        """[the public key, then one secret key for each name]. A missing one is made. The names of
        the other secret keys go in self.unused."""
        path = f"/v1/projects/{ref}/api-keys"
        have = self.call("GET", path, reveal="true")
        self.unused = [k["name"] for k in have if k.get("type") == "secret" and k["name"] not in names]

        def key(kind, name=None):
            found = next((k for k in have if k.get("type") == kind and name in (None, k["name"])), None)
            found = found or self.call("POST", path, {"type": kind, "name": name or "humanizer_public"}, reveal="true")
            if not re.fullmatch(rf"sb_{kind}_[\w\-]{{16,}}", found.get("api_key") or ""):
                raise CloudError(f"Supabase did not show the key {found['name']}. Delete it at "
                                 f"{self.keys_page.format(ref)} and run this command again")
            return found["api_key"]
        return [key("publishable"), *(key("secret", name) for name in names)]

    def sql(self, ref, query, *values):
        body = {"query": query, "parameters": list(values)} if values else {"query": query}
        return self.call("POST", f"/v1/projects/{ref}/database/query", body) or []

    def migrate(self, ref, folder):
        """Run the files that this database does not have yet, oldest first, each one as a whole or
        not at all. Returns their versions."""
        files = {p.name[:14]: p for p in sorted(folder.glob("*.sql"))}
        applied = (folder.parent / "applied.sql").read_text(encoding="utf-8")

        def known():
            return {row["version"] for row in self.sql(ref, applied)}

        def note(versions):
            rows = ", ".join(f"('{v}', '{files[v].stem[15:]}')" for v in versions)
            return f"insert into supabase_migrations.schema_migrations (version, name) values {rows} on conflict do nothing;"

        self.sql(ref, RECORD)
        have = known()
        missing = [v for v in files if v not in have]
        if len(missing) < len(files):
            self.sql(ref, note([v for v in files if v in have]))
        for version in missing:
            text = files[version].read_text(encoding="utf-8")
            try:
                self.sql(ref, f"begin;\n{text}\n;\n{note([version])}\ncommit;")
            except CloudError as err:
                raise CloudError(f"the migration {files[version].name} did not run, and nothing of it is in the database. {err}") from None
            if version not in known():
                raise CloudError(f"the migration {files[version].name} left nothing in the database")
        return missing

    def sign_in(self, ref, site, client_id, client_secret):
        """Google is the only way in, and it leads back to our site only. Addresses that the owner
        allowed before stay."""
        path = f"/v1/projects/{ref}/config/auth"
        now = self.call("GET", path)
        allowed = [a.strip() for a in (now.get("uri_allow_list") or "").split(",") if a.strip()]
        others = [k for k, on in now.items() if on is True and re.fullmatch(r"external_\w+_enabled", k) and k != "external_google_enabled"]
        self.call("PATCH", path, {
            "site_url": site, "uri_allow_list": ",".join(dict.fromkeys([*allowed, f"{site}/**"])), "disable_signup": False,
            "external_google_enabled": True, "external_google_client_id": client_id, "external_google_secret": client_secret,
            **{k: False for k in others}})


class Vercel(_Api):
    """Vercel: one project, its keys and its deploys."""
    name, field, base = "Vercel", "vercel_token", "https://api.vercel.com"
    tokens = "https://vercel.com/account/settings/tokens"

    def _in(self, project, method, path, body=None, **query):
        """A call about a project, in the name of its team."""
        team = project["accountId"] if str(project.get("accountId")).startswith("team_") else None
        return self.call(method, path, body, teamId=team, **query)

    def _projects(self):
        """Every project this token can see, and the teams."""
        found, teams, refused = {}, [], None
        try:
            teams = [t["id"] for t in self.call("GET", "/v2/teams", limit=100)["teams"]]
        except OwnerNeeded:
            pass  # a token for one project or one team only: the next call tells
        for team in [None, *teams]:
            try:
                answer = self.call("GET", "/v10/projects", limit=100, teamId=team)
            except OwnerNeeded as err:
                refused = err
                continue
            for p in answer["projects"] if isinstance(answer, dict) else answer:
                found[p["id"]] = p
            refused = refused if found else None
        if refused and not found:
            raise refused
        return list(found.values()), teams

    def project(self, repo, wanted=""):
        """The project from the form, or the one that is linked to this GitHub repo, or the one that
        this command made before. Without one it is made. It builds the web folder."""
        found, teams = self._projects()
        name = repo.split("/")[1].lower()

        def linked(p):
            link = p.get("link") or {}
            return f"{link.get('org')}/{link.get('repo')}".lower() == repo.lower()

        match = [p for p in found if wanted in (p["id"], p["name"])] if wanted else [p for p in found if linked(p)]
        if not match and not wanted:
            same = [p for p in found if p["name"] == name]
            match = [p for p in same if not p.get("link") and self._made_here(p, repo)]
            if same and not match:
                raise OwnerNeeded(f"Vercel has a project {name} already, and this command did not make it. To use it for this site, "
                                  f"put {name} in vercel_project. Else give it another name in its Settings")
        if len(match) > 1 or (wanted and not match):
            names = ", ".join(p["name"] for p in (match or found))
            raise OwnerNeeded(f"{'there are several projects for this repo' if match else 'there is no project ' + wanted}. "
                              f"Put one of these in vercel_project: {names}")
        project = match[0] if match else self._create(name, teams)
        want = {"rootDirectory": "web", "framework": "nextjs"}
        if any(project.get(k) != v for k, v in want.items()):
            self._in(project, "PATCH", f"/v9/projects/{project['id']}", want)
        return project

    def _create(self, name, teams):
        """Without a link to GitHub, because only the repo's owner can make one. deploy() sends the files."""
        return self.call("POST", "/v11/projects", {"name": name, "framework": "nextjs", "rootDirectory": "web"},
                         teamId=teams[0] if len(teams) == 1 else None)

    def site(self, project, wanted=""):
        """The address of the site: the one in the form, else our own domain, else the one Vercel gave."""
        rows = self._in(project, "GET", f"/v9/projects/{project['id']}/domains", production="true", redirects="false", limit=100)["domains"]
        names = [d["name"] for d in rows if d["verified"]]
        wanted = re.sub(r"^https?://|/+$", "", wanted.strip())
        if not names or (wanted and wanted not in names):
            raise OwnerNeeded(f"the Vercel project {project['name']} does not have the domain {wanted or 'it needs'} yet (it has: "
                              f"{', '.join(names) or 'none'}). Add it at https://vercel.com, in the project's Settings, Domains")
        return "https://" + (wanted or sorted(names, key=lambda n: (n.endswith(".vercel.app"), len(n)))[0])

    def set_env(self, project, values, secret=()):
        """The keys of the live site only. A preview builds the code of a branch, also a new package
        from Dependabot, so it gets none, and one that was set by hand for all of them is taken back."""
        have = {e["key"]: e for e in self._in(project, "GET", f"/v10/projects/{project['id']}/env")["envs"]
                if "production" in (e.get("target") or [])}
        new = [k for k in values if k not in have]
        for key, old in have.items():
            if key not in values:
                continue
            change = {} if old["type"] == "plain" and old["value"] == values[key] else {"value": values[key]}
            if old["target"] not in ("production", ["production"]):
                change["target"] = ["production"]
            if change:
                self._in(project, "PATCH", f"/v9/projects/{project['id']}/env/{old['id']}", change)
        if new:
            answer = self._in(project, "POST", f"/v10/projects/{project['id']}/env", [
                {"key": k, "value": values[k], "type": "sensitive" if k in secret else "plain", "target": ["production"]} for k in new])
            if answer.get("failed"):
                raise CloudError(f"Vercel did not take the settings {', '.join(new)}: "
                                 f"{'; '.join(str((f.get('error') or {}).get('message')) for f in answer['failed'])}")

    def _live(self, project):
        rows = self._in(project, "GET", "/v7/deployments", projectId=project["id"], target="production", state="READY", limit=1)["deployments"]
        return rows[0] if rows else {}

    def _made_here(self, project, repo):
        """Is its site ours? One without a site is: a build may have failed."""
        live = self._live(project)
        return not live or (live.get("meta") or {}).get("humanizerRepo") == repo

    def live_commit(self, project):
        """The commit the live site was built from, or None. For a linked project Vercel keeps it in
        one of two places, and deploy() writes it down for the others."""
        live = self._live(project)
        meta = live.get("meta") or {}
        return (live.get("gitSource") or {}).get("sha") or meta.get("githubCommitSha") or meta.get("humanizerCommit")

    def _upload(self, project, files):
        """Send {path: bytes}. The answer is the list that a build asks for."""
        rows = []
        for path, data in files.items():
            sha = hashlib.sha1(data).hexdigest()
            self._in(project, "POST", "/v2/files", data, headers={"x-vercel-digest": sha})
            rows.append({"file": path, "sha": sha, "size": len(data)})
        return rows

    def deploy(self, project, repo, commit, files, wait=900):
        """Build this commit of the main branch, put it live and wait until it is. Vercel takes it from
        GitHub when the project is linked. Else files() gives {path: bytes}, and we send them."""
        link = project.get("link") or {}
        source = {"gitSource": {"type": "github", "repoId": link["repoId"], "ref": link.get("productionBranch") or "main"}} \
            if link.get("type") == "github" else {
                "files": self._upload(project, files()), "projectSettings": {"framework": "nextjs", "rootDirectory": "web"},
                "meta": {"humanizerRepo": repo, "humanizerCommit": commit}}
        d = self._in(project, "POST", "/v13/deployments", {
            "name": project["name"], "project": project["id"], "target": "production", **source,
        }, forceNew=1, skipAutoDetectionConfirmation=1)
        end = time.monotonic() + wait
        while d["readyState"] != "READY":
            if d["readyState"] in ("ERROR", "CANCELED", "BLOCKED"):
                raise CloudError(f"the site did not build ({d.get('errorMessage') or d['readyState']}). The log: {d.get('inspectorUrl')}")
            if time.monotonic() > end:
                raise CloudError(f"the site is still {d['readyState']} after {wait // 60} minutes. Look at {d.get('inspectorUrl')}, then run this command again")
            time.sleep(self.pause)
            d = self._in(project, "GET", f"/v13/deployments/{d['id']}")


class Anthropic(_Api):
    """Anthropic: is this key right for the model that fuses?"""
    name, field, base = "Anthropic", "anthropic_api_key", "https://api.anthropic.com"
    tokens = "https://platform.claude.com/settings/keys"

    def _headers(self):
        return {"x-api-key": self.token, "anthropic-version": "2023-06-01"}

    def model(self, name):
        """The key works and may use this model. It costs nothing."""
        self.call("GET", f"/v1/models/{name}")


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def google_client(client_id, client_secret, callback, pages=GOOGLE):
    """Would Google let a customer in with this client? Asked as a browser asks and then as
    Supabase asks, with a made-up code, so nobody is signed in."""
    sign_in, token = pages
    both = {"client_id": client_id, "redirect_uri": callback}

    def ask(address, data=None):
        """The answer's address to go to and its text. Google never says a plain yes here."""
        req = urllib.request.Request(address, data=data, headers={"User-Agent": AGENT})
        try:
            with urllib.request.build_opener(_Stay).open(req, timeout=30) as resp:
                return "", resp.read()
        except urllib.error.HTTPError as err:
            return err.headers.get("Location") or "", err.read()
        except (OSError, http.client.HTTPException) as err:
            raise CloudError(f"Google did not answer: {err}") from None

    goes_to, _ = ask(f"{sign_in}?{urllib.parse.urlencode({**both, 'response_type': 'code', 'scope': 'openid email'})}")
    error = urllib.parse.parse_qs(urllib.parse.urlsplit(goes_to).query).get("authError", [""])[0]
    if error:
        try:
            said = base64.urlsafe_b64decode(error + "=" * (-len(error) % 4)).decode("latin-1")
        except ValueError:
            said = ""
        if "redirect_uri_mismatch" in said:
            raise OwnerNeeded(f"Google does not know where to send your customers yet. Add this to the client's Authorized redirect URIs: {callback}")
        why = re.search(r"[a-z]+(?:_[a-z]+)+", said)
        raise OwnerNeeded(f"Google refused the google_client_id in the form ({why.group(0) if why else 'no reason given'})")
    _, answer = ask(token, urllib.parse.urlencode({**both, "client_secret": client_secret, "code": "go-live-check",
                                                   "grant_type": "authorization_code"}).encode())
    if b"invalid_client" in answer:
        raise OwnerNeeded("Google refused the google_client_secret in the form")
