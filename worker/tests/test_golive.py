import contextlib
import copy
import io
import json
import os
import shutil
import smtplib
import stat
import subprocess
import tarfile
import tomllib
from pathlib import Path

import pytest

import worker
from worker import ROOT, SIGNED_IN, golive
from worker.cloud import Anthropic, Management, Vercel, google_client
from worker.engines.base import FuseError
from worker.tests.fakecloud import CALLBACK, CLIENT, REF, FakeCloud

FILLED = {
    "automatic": True,  # version 2: most tests here are about the steps that only it has
    "price_per_1000_words_bdt": 300, "bkash_number": "01712-345678", "operator_email": "Owner@Gmail.com",
    "contact_email": "help@humanizer.example", "supabase_token": "sbp_token", "supabase_project": "",
    "google_client_id": CLIENT, "google_client_secret": "GOCSPX-right", "vercel_token": "vcp_token",
    "vercel_project": "", "site_url": "", "gmail_address": "owner@gmail.com",
    "gmail_app_password": "qwer tyui opas dfgh", "anthropic_api_key": "sk-ant-right"}
SECRETS = ["sbp_token", "vcp_token", "GOCSPX-right", "qwer tyui opas dfgh", "qwertyuiopasdfgh", "sk-ant-right", "s" * 24]
SITE = "https://humanizer.vercel.app"
ALL = [step.name for step in golive.STEPS]


def tar(**files):
    """What `git archive` prints."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as t:
        folder = tarfile.TarInfo("web/app")  # git also lists the folders
        folder.type = tarfile.DIRTYPE
        t.addfile(folder)
        for name, data in files.items():
            info = tarfile.TarInfo(f"web/{name}")
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return out.getvalue()


ONLY_AUTOMATIC = {"chrome", "claude", "fence", "stealthwriter", "quality"}
BY_HAND = [name for name in ALL if name not in ONLY_AUTOMATIC]


def here(api, url):
    """The same client, but it asks the fake servers."""
    return type(api.__name__, (api,), {"base": url, "__init__": lambda self, token: api.__init__(self, token, pause=0)})


class Place:
    """A worker PC with its programs, its accounts and its owner. All made up."""

    def __init__(self, tmp, monkeypatch, cloud):
        self.home, self.config, self.cloud, self.patch = tmp / "home", tmp / "config.toml", cloud, monkeypatch
        self.ran, self.programs, self.printed, self.asked, self.answer = [], {}, [], [], True
        self.cleared, self.leaks, self.logins, self.refuse_mail = False, [], [], False
        self.health = 503, {"ok": False, "problem": "worker_silent"}
        for setting, name in (("secret_key_file", "supabase_secret_key"), ("anthropic_key_file", "anthropic_api_key"),
                              ("smtp_password_file", "smtp_password"), ("browser_profile", "sw-profile")):
            monkeypatch.setitem(worker.DEFAULTS, setting, str(self.home / name))
        monkeypatch.setitem(worker.DEFAULTS, "jobs_dir", str(tmp / "jobs"))
        self.claude = tmp / "bin" / "claude"
        self.claude.parent.mkdir()
        self.claude.write_bytes(b"\x7fELF the program")
        self.claude.chmod(0o755)
        self.samples = tmp / "samples"
        for name in ("email", "proposal"):
            (self.samples / name).mkdir(parents=True)
            (self.samples / name / "chunk.txt").write_text("x")
        which = golive.shutil.which
        monkeypatch.setattr(golive.shutil, "which", lambda cmd: str(self.claude) if cmd == "claude" else which(cmd))
        monkeypatch.setattr(golive.claude_code.Claude, "version", lambda engine: "2.1.220")
        monkeypatch.setattr(golive.parity, "FIXTURES", self.samples)
        monkeypatch.setattr(golive.fence, "check", lambda cfg: self.leaks)
        monkeypatch.setattr(golive.fuse, "fuser", self.fuser)
        monkeypatch.setattr(golive.mail, "_connect", self.connect)
        for api in (Management, Vercel, Anthropic):
            monkeypatch.setattr(golive, api.__name__, here(api, cloud.url))
        monkeypatch.setattr(golive, "google_client", lambda *a: google_client(
            *a, (f"{cloud.url}/o/oauth2/v2/auth", f"{cloud.url}/token")))
        monkeypatch.setattr(golive, "ask_health", lambda site: self.health)

    def fuser(self, cfg, log=None):
        if not self.cleared:
            raise FuseError("no fusion engine has a parity pass (G9.1)")

    def connect(self, cfg, password):
        self.logins.append((cfg["smtp_user"], password))
        if self.refuse_mail:
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")
        return contextlib.nullcontext()

    def run(self, cmd, **kw):
        line = " ".join(map(str, cmd))
        self.ran.append(line)
        for part, (code, text) in self.programs.items():
            if part in line:
                return subprocess.CompletedProcess(cmd, code, text, "")
        if "sw_driver --login" in line:
            (self.home / "sw-profile").mkdir(exist_ok=True)
            (self.home / "sw-profile" / SIGNED_IN).touch()
        if "--make-copies" in line:
            for case in self.samples.iterdir():
                for n in range(1, 6):
                    (case / f"v0{n}.json").write_text("{}")
        if "--engine claude" in line:
            self.cleared = True
        if " archive " in line:
            return subprocess.CompletedProcess(cmd, 0, tar(page=b"made up\r\n\xff"), b"")
        text = {"git remote get-url origin": "https://github.com/owner/humanizer.git\n", "git rev-parse FETCH_HEAD": "new\n"}
        return subprocess.CompletedProcess(cmd, 0, text.get(line, ""), "")

    def ask(self, question):
        self.asked.append(question)
        return self.answer

    def fill(self, **changes):
        self.home.mkdir(exist_ok=True)
        lines = [f"{k} = {json.dumps(v)}" for k, v in {**FILLED, **changes}.items()]
        (self.home / "keys.toml").write_text("\n".join(lines), encoding="utf-8")
        return self

    def go(self):
        """One run of the command: {step: state}. The texts are in self.said."""
        go = golive.GoLive(self.home, self.config, run=self.run, ask=self.ask, out=self.printed.append)
        self.code = go.go()
        self.said = {name: text for name, (_, text) in go.results.items()}
        return {name: state for name, (state, _) in go.results.items()}

    def snapshot(self):
        """Everything that a run could have changed."""
        c = self.cloud
        files = {p.relative_to(self.home).as_posix(): p.read_bytes() for p in self.home.rglob("*") if p.is_file()}
        return copy.deepcopy([c.projects, c.keys, c.auth, c.versions, c.recorded, c.admins, c.settings, c.vercel, c.env,
                              c.deployments, files, self.config.read_text(encoding="utf-8")])


@pytest.fixture
def place(tmp_path, monkeypatch):
    with FakeCloud() as cloud:
        place = Place(tmp_path, monkeypatch, cloud)
        yield place
        text = "\n".join(place.printed)
        assert [s for s in SECRETS if s in text] == [], "a key was printed"


def others(states, *names):
    """The states of the steps that are not named."""
    return {state for name, state in states.items() if name not in names}


# --- The form ---

def test_the_first_run_writes_a_form_and_asks_for_the_keys(place):
    states = place.go()
    form = place.home / "keys.toml"
    assert tomllib.loads(form.read_text(encoding="utf-8")).keys() == FILLED.keys()
    if os.name == "posix":
        assert stat.S_IMODE(form.stat().st_mode) == 0o600
    assert states["packages"] == states["code"] == "done"  # these need no key
    assert list(states) == BY_HAND  # version 1 is what a new form asks for
    assert states["supabase"] == states["emails"] == "you" and "supabase_token" in place.said["supabase"]
    assert states["database"] == states["site"] == states["opening"] == "later"
    assert place.cloud.calls == [] and place.code == 1
    assert place.said["emails"] == "fill in gmail_address, gmail_app_password, operator_email"
    assert str(form) in place.printed[0] and str(form) in place.printed[-1]


def test_the_form_is_never_written_over(place):
    place.fill(supabase_token="")
    before = (place.home / "keys.toml").read_bytes()
    place.go()
    assert (place.home / "keys.toml").read_bytes() == before


@pytest.mark.parametrize("text, why", [
    ('supabase_token = sbp_token\n', "line 1"),
    ('price_per_1000_words_bdt = 300\nbkash_number = 01712345678\n', "line 2"),
    ('supabase_tokn = "sbp_token"\n', "supabase_tokn"),
])
def test_a_form_that_cant_be_read_stops_before_anything_else(place, text, why):
    place.home.mkdir()
    (place.home / "keys.toml").write_text(text)
    with pytest.raises(golive.FormError, match=why) as err:
        place.go()
    assert "sbp_token" not in str(err.value)
    assert place.ran == [] and place.cloud.calls == []


def test_a_wrong_line_makes_only_its_own_step_wait(place):
    states = place.fill(gmail_app_password="My-Passw0rd", contact_email="x").go()
    assert states["emails"] == states["vercel"] == "you" and place.logins == []
    assert "16 letters" in place.said["emails"] and "contact_email" in place.said["vercel"]
    assert states["supabase"] == states["database"] == "done"
    assert "My-Passw0rd" not in "\n".join(place.printed)
    states = place.fill(google_client_id="me@gmail.com").go()
    assert states["google"] == "you" and "apps.googleusercontent.com" in place.said["google"]
    states = place.fill(bkash_number="1234").go()
    assert states["opening"] == "you" and "11 digits" in place.said["opening"]


@pytest.mark.parametrize("line, value, step, words", [
    ("supabase_project", "Humanizer", "supabase", "20 letters"),
    ("vercel_project", "my site!", "vercel", "the project's name"),
    ("site_url", "http://humanizer.example/home", "site", "https:// and your domain"),
    ("anthropic_api_key", "sk ant …", "claude", "the whole key"),
])
def test_a_line_that_may_stay_empty_must_still_be_right(place, line, value, step, words):
    states = place.fill(**{line: value}).go()
    assert states[step] == "you" and line in place.said[step] and words in place.said[step]
    assert value not in "\n".join(place.printed) and states["emails"] == "done"


def test_every_line_of_the_form_belongs_to_a_step():
    used = [line for step in golive.STEPS for line in (*step.lines, *step.maybe)]
    assert set(used) == set(golive.EMPTY) == set(golive.SHAPES)


# --- A whole run ---

def test_a_filled_form_brings_the_service_up(place):
    assert place.fill().go() == dict.fromkeys(ALL, "done")
    assert place.code == 0 and SITE in place.printed[-1] + "\n".join(place.printed)
    c = place.cloud
    assert c.versions == c.recorded == {p.name[:14] for p in golive.MIGRATIONS.glob("*.sql")}
    assert c.admins == ["owner@gmail.com"]
    assert c.settings == {"price_per_1000_bdt": 300, "bkash_number": "01712345678", "automatic": True}
    assert c.auth["external_google_client_id"] == CLIENT and c.auth["site_url"] == SITE
    env = {e["key"]: e["value"] for e in c.env}
    assert env["NEXT_PUBLIC_SUPABASE_URL"] == f"https://{REF}.supabase.co"
    assert env["NEXT_PUBLIC_CONTACT_EMAIL"] == "help@humanizer.example"
    assert env["NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"].startswith("sb_publishable_")
    assert c.deployments[-1]["meta"]["githubCommitSha"] == "new"
    # The worker has its own key, not the site's.
    key = (place.home / "supabase_secret_key").read_text().strip()
    assert key.startswith("sb_secret_humanizer_worker") and env["SUPABASE_SECRET_KEY"].startswith("sb_secret_humanizer_web")
    for name in ("supabase_secret_key", "smtp_password", "anthropic_api_key"):
        if os.name == "posix":
            assert stat.S_IMODE((place.home / name).stat().st_mode) == 0o600
    assert place.logins == [("owner@gmail.com", "qwertyuiopasdfgh")]
    cfg = worker.load_config(place.config)
    assert (cfg["supabase_url"], cfg["site_url"]) == (f"https://{REF}.supabase.co", SITE)
    assert (cfg["smtp_user"], cfg["operator_email"]) == ("owner@gmail.com", "owner@gmail.com")
    assert cfg["engines"]["claude"]["model"] == "claude-opus-5-6"
    # Every program was started with the packages' own Python, and the pages of the PC in the right order.
    mine = [line for line in place.ran if "-m worker." in line]
    assert all(line.startswith(str(golive.PYTHON)) for line in mine)
    assert [line.split("-m worker.")[1] for line in mine] == [
        "mail", "schedule", "sw_driver --login", "evals.parity --make-copies", "evals.parity --engine claude"]
    assert f"gh variable set SITE_URL --body {SITE} --repo owner/humanizer" in place.ran


def test_a_second_run_changes_nothing(place):
    place.fill().go()
    before, asked = place.snapshot(), len(place.asked)
    place.ran.clear()
    assert place.go() == dict.fromkeys(ALL, "done")
    assert place.snapshot() == before and len(place.asked) == asked
    assert not [line for line in place.ran if "--login" in line or "parity" in line]


def test_the_tokens_can_go_after_the_service_is_up(place):
    """The two tokens can do anything in the owner's accounts, so go-live says to delete them."""
    place.fill().go()
    assert "supabase.com/dashboard/account/tokens" in "\n".join(place.printed)
    place.fill(supabase_token="", vercel_token="", google_client_secret="", gmail_app_password="", anthropic_api_key="")
    before = place.snapshot()
    place.cloud.calls.clear()
    assert place.go() == dict.fromkeys(ALL, "done")
    assert place.cloud.calls == [] and place.snapshot() == before


def test_an_old_secret_key_is_named_when_the_service_is_up(place):
    """A site that was set up by hand had a key of its own, and every preview build could read it."""
    assert "secret keys any more" not in "\n".join(place.fill().printed)
    place.cloud.keys.append({"name": "default", "type": "secret", "api_key": "sb_secret_default_" + "s" * 24})
    place.go()
    said = "\n".join(place.printed)
    assert f"does not use these Supabase secret keys any more: default. " in said
    assert f"https://supabase.com/dashboard/project/{REF}/settings/api-keys" in said


def test_a_later_version_with_a_new_database_file_asks_for_the_token_again(place, tmp_path):
    place.fill().go()
    place.fill(supabase_token="", vercel_token="")
    assert place.go()["database"] == "done"
    later = tmp_path / "migrations"
    shutil.copytree(golive.MIGRATIONS, later)
    shutil.copy(golive.MIGRATIONS.parent / "applied.sql", tmp_path)
    (later / "20270101000000_more.sql").write_text("select 1;")
    place.patch.setattr(golive, "MIGRATIONS", later)
    states = place.go()
    assert states["database"] == "you" and states["site"] == states["opening"] == "later"
    assert "supabase_token" in place.said["database"] and "20270101000000_more.sql" in place.said["database"]
    assert place.fill().go() == dict.fromkeys(ALL, "done")
    assert "20270101000000" in place.cloud.recorded
    place.fill(supabase_token="", vercel_token="")
    assert place.go()["database"] == "done"


def test_a_step_that_broke_later_is_not_fine_because_it_was(place):
    place.fill().go()
    place.refuse_mail = True
    assert place.go()["emails"] == "you"
    place.fill(gmail_app_password="")
    assert place.go()["emails"] == "you"


def test_an_account_that_does_not_own_the_repo_gets_the_site_too(place):
    place.cloud.vercel.clear()
    assert place.fill().go() == dict.fromkeys(ALL, "done")
    c = place.cloud
    assert list(c.files.values()) == [b"made up\r\n\xff"] and c.deployments[-1]["meta"]["humanizerCommit"] == "new"
    n = len(c.deployments)
    assert place.go() == dict.fromkeys(ALL, "done") and len(c.deployments) == n  # the same version is not built twice
    place.programs["git rev-parse FETCH_HEAD"] = 0, "newer\n"
    place.go()
    assert len(c.deployments) == n + 1 and c.deployments[-1]["meta"]["humanizerCommit"] == "newer"


def test_the_files_come_from_the_commit_and_not_from_this_folder(tmp_path, monkeypatch):
    """A key or an unfinished change that lies in the folder never goes online. With the real git."""
    def git(*args):
        return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("config", "core.autocrlf", "true")
    (tmp_path / "web" / "app").mkdir(parents=True)
    (tmp_path / "web" / "app" / "page.tsx").write_bytes(b"one\ntwo\n")
    (tmp_path / "web" / "logo.png").write_bytes(b"\x89PNG\r\n\x00")
    (tmp_path / "other.txt").write_bytes(b"not the site")
    git("add", ".")
    git("commit", "-qm", "x")
    commit = git("rev-parse", "HEAD")
    (tmp_path / "web" / ".env.local").write_text("KEY=secret")
    (tmp_path / "web" / "app" / "page.tsx").write_bytes(b"not finished")
    monkeypatch.setattr(golive, "ROOT", tmp_path)
    go = golive.GoLive(tmp_path / "home", tmp_path / "config.toml", out=lambda line: None)
    go.commit = commit
    assert go.site_files() == {"web/app/page.tsx": b"one\ntwo\n", "web/logo.png": b"\x89PNG\r\n\x00"}
    go.commit = "0" * 40
    with pytest.raises(golive.StepFailed, match="git"):
        go.site_files()


def test_a_new_version_is_built_and_the_same_one_is_not(place):
    place.fill().go()
    n = len(place.cloud.deployments)
    place.fill(contact_email="new@humanizer.example").go()
    assert len(place.cloud.deployments) == n + 1  # the address is in the build
    place.programs["git rev-parse FETCH_HEAD"] = 0, "newer\n"
    place.go()
    assert len(place.cloud.deployments) == n + 2


def test_what_the_owner_set_on_the_site_stays(place):
    place.cloud.settings.update(price_per_1000_bdt=450, bkash_number="01899999999")
    place.fill().go()
    assert place.cloud.settings == {"price_per_1000_bdt": 450, "bkash_number": "01899999999", "automatic": True}
    assert "450" in place.said["opening"]


# --- Version 1: the operator does the work by hand ---

@pytest.mark.parametrize("line", [False, "false", "", None])
def test_by_hand_the_service_opens_without_claude_and_stealthwriter(place, line):
    """None: a form from before the line existed."""
    place.claude.unlink()  # this PC has no Claude Code, no StealthWriter login and no quality pass
    place.answer = False
    place.fill(automatic=line, anthropic_api_key="")
    if line is None:
        form = place.home / "keys.toml"
        form.write_text(form.read_text(encoding="utf-8").replace("automatic = null\n", ""), encoding="utf-8")
    assert place.go() == dict.fromkeys(BY_HAND, "done") and place.code == 0
    assert place.cloud.settings == {"price_per_1000_bdt": 300, "bkash_number": "01712345678", "automatic": False}
    assert place.asked == [] and not [x for x in place.ran if "sync_playwright" in x or "sw_driver" in x or "parity" in x]
    said = "\n".join(place.printed)
    assert "by hand" in place.said["opening"] and "privacy page" in said and f"live: {SITE}" in said


def test_the_owner_can_change_to_the_automatic_work_and_back(place):
    place.fill(automatic=False).go()
    assert place.fill(automatic=True).go() == dict.fromkeys(ALL, "done")
    assert place.cloud.settings["automatic"] is True and "by hand" not in place.said["opening"]
    assert place.fill(automatic=False).go() == dict.fromkeys(BY_HAND, "done")
    assert place.cloud.settings["automatic"] is False


def test_the_worker_gets_the_orders_only_after_the_quality_check(place):
    place.fill(automatic=False).go()
    place.programs["--engine claude"] = 1, ""
    states = place.fill(automatic=True).go()
    assert states["quality"] == "failed" and states["opening"] == "later"
    assert place.cloud.settings["automatic"] is False  # the operator goes on by hand


def test_a_change_of_the_line_needs_the_token_again(place):
    """The tokens are deleted when the service is up. Without one the change would be lost in silence."""
    place.fill(automatic=False).go()
    place.fill(automatic=True, supabase_token="", vercel_token="")
    states = place.go()
    assert states["opening"] == "you" and "supabase_token" in place.said["opening"] and "automatic" in place.said["opening"]
    place.fill(automatic=False, supabase_token="", vercel_token="")
    assert place.go() == dict.fromkeys(BY_HAND, "done")


def test_a_wrong_answer_in_the_line_opens_nothing(place):
    states = place.fill(automatic="yes").go()
    assert states["opening"] == "you" and "true or false" in place.said["opening"]
    assert list(states) == BY_HAND and place.cloud.settings["automatic"] is False


# --- Parts that wait ---

def test_one_empty_line_leaves_the_rest_going(place):
    states = place.fill(vercel_token="").go()
    assert states["vercel"] == "you" and "vercel_token" in place.said["vercel"]
    assert states["site"] == states["google"] == states["schedule"] == states["opening"] == "later"
    assert others(states, "vercel", "site", "google", "schedule", "watch", "opening") == {"done"}
    assert place.cloud.settings["bkash_number"] == "" and place.cloud.deployments[-1]["meta"]["githubCommitSha"] == "old"


def test_without_a_price_the_site_is_up_but_takes_no_orders(place):
    states = place.fill(price_per_1000_words_bdt=0).go()
    assert states["opening"] == "you" and others(states, "opening") == {"done"}
    assert place.cloud.settings["price_per_1000_bdt"] == 0


def test_a_wrong_token_is_named(place):
    states = place.fill(supabase_token="sbp_another").go()
    assert states["supabase"] == "you" and "supabase_token" in place.said["supabase"]
    assert states["emails"] == "done" and states["database"] == "later"
    assert "sbp_another" not in "\n".join(place.printed)


def test_an_error_that_quotes_a_key_is_cleaned(place):
    place.programs["-m worker.schedule"] = 1, "could not write qwertyuiopasdfgh and sb_secret_" + "s" * 24
    assert place.fill().go()["schedule"] == "failed"
    assert "could not write ***" in "\n".join(place.printed)


def test_the_google_address_is_said_before_the_client_exists(place):
    place.fill(google_client_id="", google_client_secret="").go()
    assert CALLBACK in "\n".join(place.printed)


def test_a_google_client_without_our_address_waits(place):
    place.cloud.callbacks.clear()
    states = place.fill().go()
    assert states["google"] == "you" and CALLBACK in place.said["google"]
    assert states["opening"] == "later" and place.cloud.auth["external_google_enabled"] is False


def test_code_that_is_not_on_main_goes_nowhere(place):
    """The site is built from GitHub's main, and the database from this folder: they must be the same."""
    place.programs["git diff"] = 1, ""
    states = place.fill().go()
    assert states["code"] == "you" and "git pull" in place.said["code"]
    assert states["database"] == states["vercel"] == "later"
    assert place.cloud.sql == [] and not place.cloud.made("POST", "/v13/deployments")


def test_a_failed_program_is_told_with_its_last_words(place):
    place.programs["-m pip install"] = 1, "noise\nERROR: No matching distribution found for playwright\n"
    states = place.fill().go()
    assert states["packages"] == "failed" and "No matching distribution" in place.said["packages"]
    assert states["chrome"] == states["stealthwriter"] == states["quality"] == states["opening"] == "later"
    assert states["site"] == "done"


def test_a_missing_part_of_python_names_the_command(place):
    place.programs["-m pip --version"] = 1, "No module named pip"
    place.programs["-m venv"] = 1, "ensurepip is not available"
    assert place.fill().go()["packages"] == "you" and "apt install" in place.said["packages"]


def test_no_chrome_says_where_to_get_it(place):
    place.programs["sync_playwright"] = 1, "Error: BrowserType.launch: Chromium distribution 'chrome' is not found\nLook at x"
    assert place.fill().go()["chrome"] == "you" and "google.com/chrome" in place.said["chrome"]


def test_an_unexpected_answer_stops_one_step_only(place):
    place.cloud.trouble["GET /v1/projects"] = [(200, [{"name": "no ref here"}])]
    states = place.fill().go()
    assert states["supabase"] == "failed" and states["emails"] == "done"


@pytest.mark.parametrize("health", [(503, {"ok": False, "problem": "database"}), (503, {"ok": False, "problem": "not_configured"}),
                                    (404, None), (401, None)])
def test_a_site_that_is_not_well_is_not_opened(place, health):
    place.health = health
    states = place.fill().go()
    assert states["site"] == "failed" and states["opening"] == "later"


def test_a_worker_that_cant_reach_the_database_is_not_opened(place):
    place.programs["-m worker.mail"] = 1, "no email sent, tried again next pass: SupaError: 401"
    states = place.fill().go()
    assert states["schedule"] == "failed" and "SupaError" in place.said["schedule"] and states["opening"] == "later"


def test_the_hourly_check_is_not_needed_to_open(place):
    place.programs["gh variable"] = 1, "gh: not logged in"
    states = place.fill().go()
    assert states["watch"] == "you" and SITE in place.said["watch"] and "owner/humanizer" in place.said["watch"]
    assert states["opening"] == "done" and place.code == 1


def test_emails_are_kept_only_after_gmail_let_us_in(place):
    place.refuse_mail = True
    assert place.fill().go()["emails"] == "you" and "app password" in place.said["emails"]
    assert not (place.home / "smtp_password").exists() and worker.load_config(place.config)["smtp_user"] == ""


# --- Claude Code ---

def test_the_worker_gets_its_own_copy_of_claude_code(place):
    """Claude Code updates itself, and a new version has no quality pass: every order would stop."""
    place.fill().go()
    [cmd] = worker.load_config(place.config)["engines"]["claude"]["cmd"]
    assert Path(cmd).is_relative_to(place.home) and "2.1.220" in cmd
    assert Path(cmd).read_bytes() == place.claude.read_bytes() and os.access(cmd, os.X_OK)
    place.claude.write_bytes(b"\x7fELF a new version")
    place.go()
    assert Path(cmd).read_bytes() == b"\x7fELF the program"
    Path(cmd).unlink()  # how the owner takes a new version
    place.go()
    assert Path(cmd).read_bytes() == b"\x7fELF a new version"


def test_a_claude_that_is_a_script_is_used_where_it_is(place):
    place.claude.write_text("#!/usr/bin/env node\n")
    place.fill().go()
    assert worker.load_config(place.config)["engines"]["claude"]["cmd"] == [str(place.claude)]


def test_no_claude_code_says_where_to_get_it(place):
    place.claude.unlink()
    place.patch.setattr(golive.shutil, "which", lambda cmd: None)
    place.patch.setattr(golive.Path, "home", lambda: place.home)
    assert place.fill().go()["claude"] == "you" and "code.claude.com" in place.said["claude"]


def test_without_a_key_claudes_own_login_is_used(place):
    place.programs["auth status"] = 1, ""
    place.answer = False
    states = place.fill(anthropic_api_key="").go()
    assert states["claude"] == "you" and "auth login" in place.said["claude"]
    assert not (place.home / "anthropic_api_key").exists()
    # In a terminal the login opens after a yes.
    place.answer = True
    place.go()
    assert [line for line in place.ran if line.endswith("auth login")]
    place.programs.clear()
    assert place.go()["claude"] == "done"


def test_a_personal_claude_account_must_not_train_on_customers_texts(place):
    """On a personal plan one setting lets Anthropic keep the texts for 5 years and train on them.
    No program can read that setting, so the owner has to say that it is off."""
    place.answer = False
    states = place.fill(anthropic_api_key="").go()
    assert states["claude"] == "you" and "claude.ai/settings/data-privacy-controls" in place.said["claude"]
    assert states["fence"] == states["quality"] == states["opening"] == "later"
    place.answer = True
    assert place.go()["claude"] == "done"
    place.answer = False
    assert place.go()["claude"] == "done"  # asked once


def test_an_api_key_needs_no_question_about_training(place):
    place.fill().go()
    assert not [q for q in place.asked if "train" in q]


def test_a_wrong_anthropic_key_is_not_kept(place):
    assert place.fill(anthropic_api_key="sk-ant-wrong").go()["claude"] == "you"
    assert not (place.home / "anthropic_api_key").exists()


def test_a_fence_with_a_hole_stops_the_quality_check_and_the_opening(place):
    place.leaks = ["read a key: it must be refused"]
    states = place.fill().go()
    assert states["fence"] == "failed" and "read a key" in place.said["fence"]
    assert states["quality"] == states["opening"] == "later"
    assert not [line for line in place.ran if "parity" in line]


# --- What only the owner can do on this PC ---

def test_nothing_that_costs_scans_starts_without_a_yes(place):
    place.answer = False
    states = place.fill().go()
    assert states["stealthwriter"] == "you" and "-m worker.sw_driver --login" in place.said["stealthwriter"]
    assert states["quality"] == states["opening"] == "later"
    (place.home / "sw-profile").mkdir()
    (place.home / "sw-profile" / SIGNED_IN).touch()
    assert place.go()["quality"] == "you"
    assert not [line for line in place.ran if "--login" in line or "parity" in line]
    assert "scans" in place.asked[-1]


def test_copies_that_are_there_are_not_made_again(place):
    for case in place.samples.iterdir():
        for n in range(1, 6):
            (case / f"v0{n}.json").write_text("{}")
    assert place.fill().go()["quality"] == "done"
    assert not [line for line in place.ran if "--make-copies" in line]


def test_a_quality_check_that_did_not_pass_opens_nothing(place):
    place.programs["--engine claude"] = 1, ""
    states = place.fill().go()
    assert states["quality"] == "failed" and states["opening"] == "later"


def test_ask_is_a_no_without_a_terminal(monkeypatch):
    monkeypatch.setattr(golive.sys.stdin, "isatty", lambda: False, raising=False)
    assert golive.ask("Start?") is False


# --- The settings file ---

EXAMPLE = (ROOT / "worker" / "config.example.toml").read_text(encoding="utf-8")


def test_a_setting_is_changed_in_its_place_and_comments_stay():
    text = golive.put(EXAMPLE, "supabase_url", "https://x.supabase.co")
    text = golive.put(text, "smtp_user", 'a"b\\c@gmail.com')
    text = golive.put(text, "cmd", ["C:\\Users\\x\\claude.exe"], "engines.claude")
    text = golive.put(text, "copies", 4)
    data = tomllib.loads(text)
    assert data["supabase_url"] == "https://x.supabase.co" and data["smtp_user"] == 'a"b\\c@gmail.com' and data["copies"] == 4
    assert data["engines"]["claude"] == {"cmd": ["C:\\Users\\x\\claude.exe"], "model": "claude-opus-5-6"}
    assert text.count("supabase_url =") == 1 and "# Plan 5: emails to you" in text
    assert golive.put(text, "copies", 4) == text


def test_a_setting_that_is_nowhere_yet_is_added():
    text = golive.put('copies = 3\n\n[engines.claude]\nmodel = "m"\n', "site_url", "https://x.example")
    text = golive.put(text, "cmd", ["c"], "engines.other")
    assert tomllib.loads(text) == {"copies": 3, "site_url": "https://x.example",
                                   "engines": {"claude": {"model": "m"}, "other": {"cmd": ["c"]}}}
    assert tomllib.loads(golive.put("", "copies", 5)) == {"copies": 5}


def test_the_owners_own_settings_stay(place):
    place.config.write_text('retention_days = 7\n\n[engines.claude]\nmodel = "claude-opus-5-5"\n', encoding="utf-8")
    place.fill().go()
    cfg = worker.load_config(place.config)
    assert cfg["retention_days"] == 7 and cfg["engines"]["claude"]["model"] == "claude-opus-5-5"


def test_a_settings_file_that_cant_be_changed_is_left_alone(place):
    broken = 'supabase_url = [\n "a",\n]\n'
    place.config.write_text(broken, encoding="utf-8")
    states = place.fill().go()
    assert states["supabase"] == "failed" and "supabase_url" in place.said["supabase"]
    assert 'supabase_url = [\n "a",\n]' in place.config.read_text(encoding="utf-8")
