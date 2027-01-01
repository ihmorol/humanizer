"""Put the whole service online with one command. Run it on the worker PC, as often as you like:

    python3 -m worker.golive

The first run writes a form, ~/.humanizer/keys.toml, that says where to get each key. Fill in the
keys that you have, save it, and run the command again. An empty line makes only its own part
wait. Each step looks first at what is there already, so another run changes nothing that is
fine. At the end you see what is done, what waits for you and what went wrong.

It works in your own accounts: the Supabase project (database, sign-in), the Vercel project (keys,
build), this PC (packages, worker/config.toml, key files, schedule) and one variable of the GitHub
repo. No key is printed, and no key goes into the project folder. Ordering opens as the last step.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import NamedTuple

from worker import ROOT, SIGNED_IN, close_file, engines, fence, fuse, load_config, mail, private_folder, secret_path
from worker.cloud import AGENT, KEYS, Anthropic, Management, OwnerNeeded, Vercel, google_client
from worker.engines import claude as claude_code
from worker.engines.base import FuseError
from worker.evals import parity

HOME = Path.home() / ".humanizer"
CONFIG = ROOT / "worker" / "config.toml"
EXAMPLE = ROOT / "worker" / "config.example.toml"
MIGRATIONS = ROOT / "web" / "supabase" / "migrations"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
AGAIN = f"{'python' if os.name == 'nt' else 'python3'} -m worker.golive"

FORM = """\
# The keys of the live service. Only you can read this file. Never share it, and never put it in the project.
# Fill in what you have between the quotes, save, and run again: python3 -m worker.golive
# An empty line makes only its own part wait.

# --- You and your prices ---
# The price of 1,000 words in taka, a whole number. The site takes orders when this line and the next
# one are filled in and everything else is done. 0 keeps it closed.
price_per_1000_words_bdt = 0
# The bKash number that customers send the money to.
bkash_number = ""
# Your Google address. You open the admin pages with it, and the emails about orders go to it.
operator_email = ""
# The address that the site shows to everybody: on the Contact page, in the terms and the privacy page.
contact_email = ""

# --- Who humanizes the documents ---
# false: version 1. You do it by hand, and upload each finished document in /admin. It needs no Claude
#        and no StealthWriter.
# true:  version 2. The worker does it with StealthWriter and Claude, after a quality check, and you approve.
automatic = false

# --- Supabase: the database, the files and the sign-in ---
# Make a token: https://supabase.com/dashboard/account/tokens
supabase_token = ""
# Only when your account has several projects: the 20 letters in the project's address.
supabase_project = ""

# --- Google: how customers sign in ---
# 1. https://console.cloud.google.com/auth/clients/create  Application type: Web application.
# 2. Authorized redirect URIs: the command prints the address when it knows your Supabase project.
# 3. Audience: press "Publish app". Before that, only your test users can sign in.
google_client_id = ""
google_client_secret = ""

# --- Vercel: the website ---
# Make a token: https://vercel.com/account/settings/tokens (Scope: your team, All Projects)
# Any account will do. It does not have to own the repo on GitHub.
vercel_token = ""
# Only when several projects belong to this repo: the name of the right one.
vercel_project = ""
# Only for your own domain, such as https://humanizer.example. First add it to the project in Vercel.
site_url = ""

# --- Emails: sent from a Gmail address ---
# Turn on 2-Step Verification, then make an app password: https://myaccount.google.com/apppasswords
gmail_address = ""
gmail_app_password = ""

# --- Claude: the AI engine. Only for version 2, automatic = true ---
# Anthropic asks services to use an API key: https://platform.claude.com/settings/keys
# Empty: the worker uses the Claude login of this PC. Then first turn off that Anthropic may
# train on your chats: https://claude.ai/settings/data-privacy-controls
anthropic_api_key = ""
"""
EMPTY = tomllib.loads(FORM)
EMAIL = r"[^@\s]+@[^@\s]+\.[^@\s]+", "an email address"
TOKEN = r"[!-~]{8,}", "the whole key, as the page showed it"
SHAPES = {  # line of the form -> (what it must look like, in words)
    "price_per_1000_words_bdt": (r"[1-9]\d{0,5}", "a whole number of taka"),
    "bkash_number": (r"01[3-9]\d{8}", "a number of 11 digits, such as 01712345678"),
    "operator_email": EMAIL, "contact_email": EMAIL, "gmail_address": EMAIL,
    "supabase_token": TOKEN, "vercel_token": TOKEN, "google_client_secret": TOKEN, "anthropic_api_key": TOKEN,
    "supabase_project": (r"[a-z]{20}", "the 20 letters in the project's address"),
    "google_client_id": (r"[\w\-]+\.apps\.googleusercontent\.com", "the client ID that ends in .apps.googleusercontent.com"),
    "vercel_project": (r"[\w.\-]+", "the project's name"),
    "site_url": (r"https://[a-z0-9.\-]+/?", "https:// and your domain"),
    "gmail_app_password": (r"[a-z]{16}", "the 16 letters of an app password, not your Google password"),
    "automatic": ("true|false", "true or false"),
}
SECRET = ("supabase_token", "vercel_token", "google_client_secret", "gmail_app_password", "anthropic_api_key")

PRIVACY = "https://claude.ai/settings/data-privacy-controls"

DONE, YOU, FAILED, LATER = "done", "you", "failed", "later"
SAY = {DONE: "ok     ", YOU: "YOU    ", FAILED: "FAILED ", LATER: "later  "}


class Step(NamedTuple):
    name: str            # the method of GoLive that does it
    title: str
    after: tuple = ()    # the steps that come first
    lines: tuple = ()    # the lines of the form that it needs
    maybe: tuple = ()    # the lines that it also reads and that may stay empty
    automatic: bool = False  # only for version 2, where the worker does the orders


STEPS = (
    Step("packages", "The worker's packages"),
    Step("chrome", "Google Chrome", ("packages",), automatic=True),
    Step("claude", "Claude Code", maybe=("anthropic_api_key",), automatic=True),
    Step("fence", "The fence around Claude", ("claude",), automatic=True),
    Step("code", "The same code here and on GitHub"),
    Step("supabase", "The Supabase project", (), ("supabase_token",), ("supabase_project",)),
    Step("database", "The database", ("code", "supabase"), ("supabase_token", "operator_email")),
    Step("vercel", "The Vercel project", ("code", "supabase"), ("supabase_token", "vercel_token", "contact_email"),
         ("vercel_project",)),
    Step("site", "The website", ("database", "vercel"), ("vercel_token",), ("site_url",)),
    Step("google", "The sign-in with Google", ("site",), ("supabase_token", "google_client_id", "google_client_secret")),
    Step("emails", "Emails", (), ("gmail_address", "gmail_app_password", "operator_email")),
    Step("schedule", "The worker's schedule", ("packages", "site", "emails")),
    Step("watch", "The hourly look from outside", ("code", "site")),
    Step("stealthwriter", "The StealthWriter login", ("chrome",), automatic=True),
    Step("quality", "The quality baseline", ("fence", "stealthwriter"), automatic=True),
    Step("opening", "Open for orders", ("google", "schedule", "quality"),
         ("supabase_token", "price_per_1000_words_bdt", "bkash_number"), ("automatic",)),
)

CHROME = """from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    pw.chromium.launch(channel="chrome", headless=True).close()"""
ADMIN = "insert into public.admins (email) values ($1) on conflict do nothing"
# Only the first values are replaced: later the owner changes both in /admin/settings.
OPEN = """update public.settings s set value = v.value::jsonb
  from (values ($1, $2), ($3, $4)) as v (key, value)
 where s.key = v.key and s.value in ('0'::jsonb, '""'::jsonb)"""
WHO = "update public.settings set value = ($1::text)::jsonb where key = 'automatic'"


class FormError(ValueError):
    """The form can't be read, so nothing was started."""


class StepFailed(RuntimeError):
    """A step did not work. The message says why."""


def read_form(path):
    """The form: {line: text}, and for each line that looks wrong what it must be."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as err:  # TOMLDecodeError names the line, never its text
        raise FormError(f"{path} can't be read: {err}. Each value stands between two quotes") from None
    unknown = sorted(set(data) - set(EMPTY))
    if unknown:
        raise FormError(f"{path} has lines that this command does not know: {', '.join(unknown)}")
    form = {name: "".join(str(data.get(name, "")).split()) for name in EMPTY}  # Google shows an app password in 4 parts
    form["price_per_1000_words_bdt"] = form["price_per_1000_words_bdt"].lstrip("0")
    form["bkash_number"] = form["bkash_number"].replace("-", "")
    form["operator_email"] = form["operator_email"].lower()
    form["automatic"] = form["automatic"].lower()
    return form, {name: words for name, (shape, words) in SHAPES.items() if form[name] and not re.fullmatch(shape, form[name])}


def put(text, key, value, table=None):
    """TOML text with one setting changed. Every other line and comment stays. An example that is
    commented out makes room for the real line. table: such as engines.claude."""
    line = f"{key} = {json.dumps(value, ensure_ascii=False)}"
    lines = text.splitlines()
    heads = [i for i, x in enumerate(lines) if re.match(r"\s*\[", x)] + [len(lines)]
    if table is None:
        start, end = 0, heads[0]
    else:
        head = next((i for i in heads[:-1] if lines[i].split("#")[0].strip() == f"[{table}]"), None)
        if head is None:
            return "\n".join([*lines, "", f"[{table}]", line]).lstrip("\n") + "\n"
        start, end = head + 1, heads[heads.index(head) + 1]
    for mark in (r"\s*", r"\s*#\s*"):
        for i in range(start, end):
            if re.match(rf"{mark}{re.escape(key)}\s*=", lines[i]):
                lines[i] = line
                return "\n".join(lines) + "\n"
    lines.insert(start, line)
    return "\n".join(lines) + "\n"


def ask(question):
    """A yes of the owner. Without a terminal there is nobody to ask, so it is a no."""
    return sys.stdin.isatty() and input(f"\n{question} [y/N] ").strip().lower() in ("y", "yes")


def ask_health(site):
    """(status, answer) of the site's own check, /api/health."""
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{site}/api/health", headers={"User-Agent": AGENT}), timeout=60) as resp:
            status, text = resp.status, resp.read()
    except urllib.error.HTTPError as err:
        status, text = err.code, err.read()
    try:
        return status, json.loads(text)
    except ValueError:
        return status, None


def last_words(done):
    """The line of a failed program that says why."""
    lines = [x.strip() for x in f"{done.stdout}\n{done.stderr}".splitlines() if x.strip()]
    return next((x for x in lines if re.search(r"\berror\b", x, re.I)), lines[-1] if lines else "it said nothing")[:300]


class GoLive:
    def __init__(self, home=HOME, config=CONFIG, run=subprocess.run, ask=ask, out=print):
        self.home, self.config, self.run, self.ask, self.out = private_folder(home), Path(config), run, ask, out
        self.path = self.home / "keys.toml"
        if not self.path.exists():
            self.path.write_text(FORM, encoding="utf-8")
            self.out(f"I wrote a form for your keys: {self.path}\nWhat needs no key starts now.\n")
        close_file(self.path, "form")
        self.form, self.wrong = read_form(self.path)
        self.secrets = {self.form[name] for name in SECRET if self.form[name]}
        self.automatic = self.form["automatic"] == "true"
        self.steps = [step for step in STEPS if self.automatic or not step.automatic]
        self.memory = self.home / "golive.json"
        self.state = {"done": [], "built": None, "files": []}
        if self.memory.exists():
            self.state.update(json.loads(self.memory.read_text(encoding="utf-8")))
        self.results = {}
        self.tried = set()
        self.old_keys = []

    # --- Small things that every step uses ---

    def say(self, text):
        for secret in self.secrets:
            text = text.replace(secret, "***")
        self.out(KEYS.sub("***", text))

    def cfg(self):
        return load_config(self.config)

    def sh(self, *cmd, timeout=120, env=None):
        """Run a program and keep its words. One that is missing or hangs has failed."""
        cmd = [str(c) for c in cmd]
        try:
            return self.run(cmd, cwd=ROOT, env=env, timeout=timeout, capture_output=True, text=True, encoding="utf-8", errors="replace")
        except (OSError, subprocess.TimeoutExpired) as err:
            return subprocess.CompletedProcess(cmd, 127, "", str(err))

    def show(self, *cmd, env=None):
        """Run a program that talks to the owner. True when it worked."""
        return self.run([str(c) for c in cmd], cwd=ROOT, env=env).returncode == 0

    def keep(self, setting, what, value):
        """Write a key to its own file, where the worker reads it."""
        path = secret_path(self.cfg(), setting, what)
        private_folder(path.parent)
        if not path.exists() or path.read_text(encoding="utf-8").strip() != value:
            path.write_text(value + "\n", encoding="utf-8")
        close_file(path, what)

    def settings(self, table=None, **values):
        """Change worker/config.toml, or make it from the example."""
        text = old = (self.config if self.config.exists() else EXAMPLE).read_text(encoding="utf-8")
        for key, value in values.items():
            text = put(text, key, value, table)
        try:
            data = tomllib.loads(text)
            for name in table.split(".") if table else ():
                data = data[name]
            fine = all(data[key] == value for key, value in values.items())
        except (ValueError, KeyError):
            fine = False
        if not fine:
            raise StepFailed(f"{self.config} can't be changed by a program. Set these lines yourself: {', '.join(values)}")
        if text != old or not self.config.exists():
            self.config.write_text(text, encoding="utf-8")

    # --- This PC ---

    def packages(self):
        if self.sh(PYTHON, "-m", "pip", "--version").returncode:
            made = self.sh(sys.executable, "-m", "venv", ROOT / ".venv")
            if made.returncode:
                raise OwnerNeeded(f"Python can't make a folder for the packages. On Ubuntu run: sudo apt install python3-venv ({last_words(made)})")
        done = self.sh(PYTHON, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r",
                       ROOT / "worker" / "requirements.txt", timeout=1200)
        if done.returncode:
            raise StepFailed(last_words(done))

    def chrome(self):
        done = self.sh(PYTHON, "-c", CHROME)
        if done.returncode:
            raise OwnerNeeded(f"Chrome does not start. Install it from https://www.google.com/chrome ({last_words(done)})")

    def claude(self):
        own = self.cfg()["engines"].get("claude", {})
        if not own.get("cmd") or not shutil.which(own["cmd"][0]):
            self.settings("engines.claude", cmd=[self.copy_of_claude()])
        if not own.get("model"):
            self.settings("engines.claude", model=tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))["engines"]["claude"]["model"])
        engine, key = engines.get("claude", self.cfg()), self.form["anthropic_api_key"]
        if key:
            Anthropic(key).model(engine.model)
            self.keep("anthropic_key_file", "Anthropic API key", key)
        elif not engine.key_file.is_file():
            def signed_in():
                return self.sh(*engine.cmd, "auth", "status", env=engine.env(self.home)).returncode == 0
            login = [*engine.cmd, "auth", "login"]
            if not signed_in() and not (self.ask("Claude Code is not signed in on this PC. Open its sign-in now?")
                                        and self.show(*login, env=engine.env(self.home)) and signed_in()):
                raise OwnerNeeded(f"put an API key in anthropic_api_key, or sign in with: {shlex.join(login)}")
            # On a personal plan one setting lets Anthropic keep the texts for 5 years and train on them.
            if not self.state.get("no_training"):
                if not self.ask(f"The worker uses your own Claude account for customers' texts. Open {PRIVACY}. Is it turned off there "
                                "that Anthropic may use your chats to train its models?"):
                    raise OwnerNeeded("put an API key in anthropic_api_key, or turn off that Anthropic may train on your chats: "
                                      f"{PRIVACY}. Then run this command in a terminal, and it asks you once")
                self.state["no_training"] = True
        return f"version {engine.version()}, {engine.model}"

    def copy_of_claude(self):
        """The worker's own copy of Claude Code. The one on this PC updates itself, and a new version
        has no quality pass, so every order would stop (G9.2). To take a new version: delete the copy."""
        found = Path(shutil.which("claude") or Path.home() / ".local" / "bin" / "claude")
        if not found.is_file():
            raise OwnerNeeded("install Claude Code: https://code.claude.com/docs/en/setup")
        real = found.resolve()
        with real.open("rb") as program:
            if program.read(4)[:2] not in (b"\x7fE", b"MZ"):  # a script needs the files next to it
                return str(found)
        copy = self.home / "claude" / f"claude-{claude_code.Claude([str(real)]).version()}{'.exe' if os.name == 'nt' else ''}"
        copy.parent.mkdir(exist_ok=True)
        half = copy.with_name("half")
        shutil.copy(real, half)
        half.replace(copy)
        return str(copy)

    def fence(self):
        problems = fence.check(self.cfg())
        if problems:
            raise StepFailed("it does not hold with this version of Claude Code, so no order may run: " + "; ".join(problems))

    # --- The accounts ---

    def code(self):
        address = self.sh("git", "remote", "get-url", "origin").stdout.strip()
        found = re.search(r"github\.com[:/]([\w.\-]+/[\w.\-]+?)(?:\.git)?/?$", address)
        if not found:
            raise OwnerNeeded("this folder did not come from GitHub: clone the repo, and run the command there")
        self.repo = found.group(1)
        got = self.sh("git", "fetch", "--quiet", "origin", "main", env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        if got.returncode:
            raise StepFailed(f"GitHub did not answer: {last_words(got)}")
        self.commit = self.sh("git", "rev-parse", "FETCH_HEAD").stdout.strip()
        if self.sh("git", "diff", "--quiet", self.commit, "--", "web", "worker", ".claude/skills", ":!worker/evals").returncode:
            raise OwnerNeeded("this folder and the main branch on GitHub are different, and the site is built from main. "
                              "Merge the pull request, then run: git switch main && git pull")

    def supabase(self):
        self.manage = Management(self.form["supabase_token"])
        project = self.manage.project(self.form["supabase_project"])
        self.ref = project["ref"]
        self.address = f"https://{self.ref}.supabase.co"
        self.public, self.site_key, worker_key = self.manage.keys(self.ref, "humanizer_web", "humanizer_worker")
        self.secrets |= {self.site_key, worker_key}
        self.old_keys = self.manage.unused
        self.settings(supabase_url=self.address)
        self.keep("secret_key_file", "Supabase secret key", worker_key)
        client = "" if self.form["google_client_id"] else f". The redirect address for your Google client: {self.callback()}"
        return f"{project['name']}, {self.ref}{client}"

    def callback(self):
        return f"{self.address}/auth/v1/callback"

    def database(self):
        ran = self.manage.migrate(self.ref, MIGRATIONS)
        self.manage.sql(self.ref, ADMIN, self.form["operator_email"])
        self.state["files"] += self.new_files()
        return f"{len(ran)} files run, admin {self.form['operator_email']}"

    def new_files(self):
        """The files for the database that came with a later version."""
        return sorted({p.name for p in MIGRATIONS.glob("*.sql")} - {*self.state["files"]})

    def vercel(self):
        self.pages = Vercel(self.form["vercel_token"])
        self.project = self.pages.project(self.repo, self.form["vercel_project"])
        self.env = {"NEXT_PUBLIC_SUPABASE_URL": self.address, "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": self.public,
                    "SUPABASE_SECRET_KEY": self.site_key, "NEXT_PUBLIC_CONTACT_EMAIL": self.form["contact_email"]}
        self.pages.set_env(self.project, self.env, secret=["SUPABASE_SECRET_KEY"])
        return self.project["name"]

    def site_files(self):
        """{path: bytes} of the web folder in the commit on main. Not from the disk, where a key or an
        unfinished change can lie, and without the line endings that git changes on Windows."""
        got = self.run(["git", "-c", "core.autocrlf=false", "archive", "--format=tar", self.commit, "web"],
                       cwd=ROOT, capture_output=True, timeout=120)
        if got.returncode:
            raise StepFailed(f"git did not give the files of the site: {got.stderr.decode('utf-8', 'replace').strip()[:300]}")
        with tarfile.open(fileobj=io.BytesIO(got.stdout)) as tar:
            return {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}

    def site(self):
        now = {"commit": self.commit, "keys": hashlib.sha256(json.dumps(self.env, sort_keys=True).encode()).hexdigest()}
        if self.state["built"] != now or self.pages.live_commit(self.project) != self.commit:
            self.say("       Vercel builds the site. This takes a few minutes.")
            self.pages.deploy(self.project, self.repo, self.commit, self.site_files)
            self.state["built"] = now
        site = self.pages.site(self.project, self.form["site_url"])
        status, answer = ask_health(site)
        problem = answer.get("problem") if isinstance(answer, dict) else f"status {status}"
        if problem not in (None, "worker_silent"):  # the worker starts later
            raise StepFailed(f"{site}/api/health says: {problem}")
        self.settings(site_url=site)
        return site

    def google(self):
        client, secret = self.form["google_client_id"], self.form["google_client_secret"]
        google_client(client, secret, self.callback())
        self.manage.sign_in(self.ref, self.cfg()["site_url"], client, secret)

    def emails(self):
        address, password = self.form["gmail_address"], self.form["gmail_app_password"]
        try:
            with mail._connect({**self.cfg(), "smtp_user": address}, password):
                pass
        except mail.smtplib.SMTPAuthenticationError:
            raise OwnerNeeded(f"Gmail did not let us in. Check gmail_address, and make a new app password in the account {address}") from None
        self.keep("smtp_password_file", "mail password", password)
        self.settings(smtp_user=address, operator_email=self.form["operator_email"])
        return f"from {address} to {self.form['operator_email']}"

    def schedule(self):
        """One mail pass first: it uses the worker's own key, settings and packages."""
        for module, words in (("worker.mail", "the worker does not run"), ("worker.schedule", "the schedule is not on")):
            done = self.sh(PYTHON, "-m", module, timeout=600)
            if done.returncode:
                raise StepFailed(f"{words}: {last_words(done)}")
        work = "orders" if self.automatic else "deleting old files"
        return f"{work} every 15 minutes, emails every 5. This PC must be on, awake and signed in"

    def watch(self):
        site = self.cfg()["site_url"]
        if self.sh("gh", "variable", "set", "SITE_URL", "--body", site, "--repo", self.repo).returncode:
            raise OwnerNeeded(f"on https://github.com/{self.repo}/settings/variables/actions make the variable SITE_URL with the value "
                              f"{site}. GitHub then looks at the site once an hour, and emails you when the worker is silent")

    # --- What only the owner can do ---

    def stealthwriter(self):
        marker = Path(self.cfg()["browser_profile"]).expanduser() / SIGNED_IN
        if marker.is_file():
            return
        login = [PYTHON, "-m", "worker.sw_driver", "--login"]
        if self.ask("Now the StealthWriter login. Buy your plan there first. A Chrome window opens: log in, set Level 8 and the "
                    "model, and close the window when you see the dashboard. Open it now?"):
            self.show(*login)
        if not marker.is_file():
            raise OwnerNeeded(f"log in once, in a terminal: {shlex.join(map(str, login))}")

    def quality(self):
        """G9.1: no engine touches a customer's text before it passed the parity eval."""
        def passed():
            try:
                fuse.fuser(self.cfg(), log=lambda line: None)
                return True
            except FuseError:
                return False
        if passed():
            return
        later = OwnerNeeded(f"the worker runs no order before this check. Run {AGAIN} in a terminal when you have half an hour")
        if any(parity._have(case) < parity.COPIES for case in parity._cases(parity.FIXTURES)):
            if not self.ask("Now the quality check. First StealthWriter makes 5 copies of each of our 3 sample texts. This uses about "
                            "15 of your scans for today, and you must not touch the Chrome window. Start it now?"):
                raise later
            if not self.show(PYTHON, "-m", "worker.evals.parity", "--make-copies"):
                raise StepFailed("StealthWriter did not make all the copies. The ones it made are kept, so run the command again")
        if not self.ask(f"Read the copies next to each chunk.txt in {parity.FIXTURES}. Do they say the same? Then Claude "
                        "fuses them, on your Claude account. Start it now?"):
            raise later
        if not self.show(PYTHON, "-m", "worker.evals.parity", "--engine", "claude") or not passed():
            raise StepFailed("Claude did not pass the check. The table above says why. No order runs until it passes")

    def opening(self):
        """The worker gets the orders here and not earlier: in version 2 the quality check comes first."""
        self.manage.sql(self.ref, WHO, json.dumps(self.automatic))
        self.state["automatic"] = self.automatic
        self.manage.sql(self.ref, OPEN, "price_per_1000_bdt", self.form["price_per_1000_words_bdt"],
                        "bkash_number", json.dumps(self.form["bkash_number"]))
        now = {row["key"]: row["value"] for row in self.manage.sql(self.ref, "select key, value from public.settings")}
        paused = ". New orders are paused there" if now.get("orders_paused") else ""
        who = "" if self.automatic else ". You humanize each paid document by hand and upload it in /admin"
        return f"{now['price_per_1000_bdt']} taka for 1,000 words, bKash {now['bkash_number']}. You change both in /admin/settings{paused}{who}"

    # --- One run ---

    def one(self, step):
        waits = [s.title for s in self.steps if s.name in step.after and self.results[s.name][0] != DONE]
        if waits:
            return LATER, f"after: {', '.join(waits)}"
        empty = [name for name in step.lines if not self.form[name]]
        before = step.name in self.state["done"]
        why = ""  # a step that was done has something new to do
        if before and step.name == "database" and self.new_files():
            why = f" (this version has new files for the database: {', '.join(self.new_files())})"
        if before and step.name == "opening" and self.state.get("automatic") != self.automatic:
            why = " (you changed the line automatic)"
        if empty and before and not why:
            return DONE, f"as before. Not looked at again, because the form has no {' and no '.join(empty)}"
        wrong = [f"{name} must be {self.wrong[name]}" for name in step.lines + step.maybe if name in self.wrong]
        if empty or wrong:
            return YOU, "; ".join([*([f"fill in {', '.join(empty)}{why}"] if empty else []), *wrong])
        self.tried.add(step.name)
        try:
            return DONE, getattr(self, step.name)() or ""
        except OwnerNeeded as err:
            return YOU, str(err)
        except Exception as err:  # whatever broke in one step, the others go on
            return FAILED, str(err) if isinstance(err, RuntimeError) else f"{type(err).__name__}: {err}"

    def go(self):
        """Every step, then what is left. Returns the exit code."""
        for step in self.steps:
            state, text = self.results[step.name] = self.one(step)
            if step.name in self.tried:  # one that waits is still as it was
                done = {*self.state["done"]} - {step.name} | ({step.name} if state == DONE else set())
                self.state["done"] = [s.name for s in STEPS if s.name in done]
                self.memory.write_text(json.dumps(self.state), encoding="utf-8")
            self.say(f"{SAY[state]}{step.title}{': ' + text if text else ''}")
        left = [s for s in self.steps if self.results[s.name][0] in (YOU, FAILED)]
        if left:
            self.say("\nWhat is left:")
            for step in left:
                self.say(f"- {step.title}: {self.results[step.name][1]}")
        if self.results["opening"][0] == DONE:
            self.goodbye()
        if left:
            self.say(f"\nYour form: {self.path}\nThen run this again: {AGAIN}")
        return 1 if left else 0

    def goodbye(self):
        self.say(f"\nThe service is live: {self.cfg()['site_url']}")
        if not self.automatic:
            self.say("- Before the first customer: the privacy page must name every tool that sees a customer's text.")
        self.say("- Order something small from a second Google account, pay it with real bKash, and take it to the download.")
        if self.sh("git", "status", "--porcelain", "worker/evals").stdout.strip():
            self.say("- Keep the quality baseline in git: put worker/evals on a branch, commit it, and merge its pull request.")
        if self.form["supabase_token"] or self.form["vercel_token"]:
            self.say(f"- Delete the two tokens, because they can do anything in your accounts: {Management.tokens} and {Vercel.tokens}. "
                     "Then empty their lines in the form. The service does not need them.")
        if self.old_keys:
            self.say(f"- The service does not use these Supabase secret keys any more: {', '.join(self.old_keys)}. "
                     f"When nothing else of yours needs them, delete them: {self.manage.keys_page.format(self.ref)}")


def main(argv=None):
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    try:
        return GoLive().go()
    except FormError as err:
        print(err)
    except KeyboardInterrupt:
        print(f"\nStopped. Run it again and it goes on from there: {AGAIN}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
