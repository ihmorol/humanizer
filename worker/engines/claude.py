"""Claude Code as a fusion engine: `claude -p`, fenced in by allow and deny lists (C1 to C5).

It never passes --fallback-model: a silent switch to another model would lower quality
without a parity pass (G8.3).
"""
import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from worker import ROOT
from worker.engines.base import EngineError, EngineLimit, EngineUnavailable, Usage, run_cli

SCRIPTS = ".claude/skills/stealth-humanizer/scripts"
# Only the skill's two scripts. Fusion reads untrusted customer text, and the worker
# PC holds the Supabase secret key: Claude gets no other command (C4).
# No file tool is allowed by name. A bare Read, Write, Edit, Glob or Grep rule would
# pre-approve that tool on every path of the disk: other orders' job folders, the Windows
# Startup folder. Without one, Claude reads the project folder and the job folder, writes
# only where acceptEdits lets it (the working folders, and the project is denied below),
# and -p refuses every file call anywhere else (C2, C3).
ALLOWED = [f"Bash(python {SCRIPTS}/freeze_terms.py:*)",
           f"Bash(python {SCRIPTS}/align_versions.py:*)"]


def rule_path(path):
    """A path in Claude Code's absolute rule form: //c/Users/x on Windows, //home/x elsewhere."""
    p = Path(path).expanduser().resolve().as_posix()
    if re.match(r"[A-Za-z]:/", p):
        p = "/" + p[0].lower() + p[2:]
    return "/" + p


# Deny beats allow. Edit covers Write. Nothing in the project folder is writable: injected
# text could otherwise rewrite the skill's scripts (then run them), or plant tomllib.py,
# conftest.py or a .git hook that the next worker run imports with the key in reach (C2).
# Claude writes only in the job folder, which lives outside the project (--add-dir).
DENIED = [f"Edit({rule_path(ROOT)}/**)", "Read(~/.humanizer/**)"]


def denied(cfg):
    """DENIED plus this machine's secrets (C3): the Supabase key file, the mail password and
    the StealthWriter profile (from the config), the agents' logins (Claude, Codex, OpenCode)
    and SSH keys.
    They are outside the working folders, so -p refuses them anyway: these rules keep them
    refused if an allow rule is ever added."""
    paths = [rule_path(cfg["secret_key_file"]), rule_path(cfg["smtp_password_file"]),
             rule_path(cfg["browser_profile"]) + "/**",
             "~/.claude/**", "~/.codex/**", "~/.local/share/opencode/**", "~/.ssh/**"]
    return DENIED + [f"{tool}({p})" for p in paths for tool in ("Read", "Edit")]


# C7: what Claude Code says when a usage, rate or token limit stops it. One list: add a
# new wording here. They are looked for only in a failed run's stderr and in the result
# JSON's own result and error fields, never in the rest of stdout: that can quote the
# customer's text (a denied tool call carries its input).
LIMIT_MARKERS = ["usage limit", "rate limit", "rate_limit_error", "overloaded",
                 "credit balance is too low", "limit reached", "hit your limit"]
LIMIT_CODES = re.compile(r"API Error:\s*(429|529)\b", re.I)
RESET_AT = re.compile(r"limit reached\|(\d{9,11})", re.I)
# Not a limit: the API could not be reached. The order waits for a later pass.
UNAVAILABLE = re.compile(r"API Error:\s*(?:(500|502|503|504)\b|Connection error|Request timed out)", re.I)


def limit_marker(text):
    """The limit marker in a failed run's own error text, or None."""
    low = text.lower()
    for marker in LIMIT_MARKERS:
        if marker in low:
            return marker
    m = LIMIT_CODES.search(text)
    return f"API Error: {m.group(1)}" if m else None


def unavailable_marker(text):
    m = UNAVAILABLE.search(text)
    return " ".join(m.group(0).split()) if m else None


def _error_text(err, data):
    """A failed run's own words: stderr, and the result JSON's result and error fields."""
    fields = [data.get(k) for k in ("result", "error")]
    return "\n".join([err, *(f for f in fields if isinstance(f, str))])


def _reset_at(text):
    m = RESET_AT.search(text)
    return datetime.fromtimestamp(int(m.group(1)), timezone.utc) if m else None


def run_claude(prompt, cmd, timeout, env=None, deny=DENIED, add_dirs=(), model=""):
    """Claude Code headless in the project folder, so the skill's files are in reach.
    env: the whole environment for Claude (None: this process's). add_dirs: more folders
    where acceptEdits may write (it only covers the working directories). Returns stdout.
    A limit raises EngineLimit (C7); any other failure raises EngineError."""
    extra = ["--add-dir", *map(str, add_dirs)] if add_dirs else []
    if model:
        extra += ["--model", model]
    code, out, err = run_cli(
        "claude",
        [*cmd, "-p", "--output-format", "json", "--permission-mode", "acceptEdits", *extra,
         "--allowedTools", *ALLOWED, "--disallowedTools", *deny],
        prompt, timeout, cwd=ROOT, env=env)
    data = _result(out)
    if code == 0 and data.get("is_error") is not True:
        return out
    text = _error_text(err, data)
    marker = limit_marker(text)
    if marker:  # the marker only: the output may quote the customer's text
        raise EngineLimit(f"claude hit a usage, rate or token limit ({marker})", _reset_at(text))
    marker = unavailable_marker(text)
    if marker:
        raise EngineUnavailable(f"claude could not be reached ({marker})")
    if code != 0:
        raise EngineError(f"claude exited {code}: {err.strip()[-500:]}")
    raise EngineError(f"claude reported an error: {data.get('subtype') or 'is_error'}")


def _result(out):
    """The JSON result object that `--output-format json` prints last, or {}."""
    for line in reversed(out.strip().splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    try:
        data = json.loads(out)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


class Claude:
    name = "claude"

    def __init__(self, cmd, timeout=1800, deny=DENIED, model=""):
        self.cmd, self.timeout, self.deny, self.model = list(cmd), timeout, list(deny), model
        self._version = None

    def version(self):
        """The CLI version, e.g. 2.1.220, or "unknown" when `claude --version` fails."""
        if self._version is None:
            try:
                out = subprocess.run([*self.cmd, "--version"], capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=60).stdout
            except (OSError, subprocess.TimeoutExpired):
                out = ""
            m = re.search(r"\d+\.\d+\.\d+\S*", out)
            self._version = m.group(0) if m else (out.strip().splitlines() or ["unknown"])[0]
        return self._version

    def run(self, prompt, job, timeout):
        """One fusion run, its scripts jailed to the job folder (C4). Returns its Usage."""
        start = time.monotonic()
        # No self-update: a new CLI version has no parity pass, so it would stop every order (G9.2).
        env = {**os.environ, "STEALTH_JAIL": str(job), "DISABLE_AUTOUPDATER": "1"}
        out = run_claude(prompt, self.cmd, timeout, env=env, deny=self.deny, add_dirs=[job], model=self.model)
        return self.usage(out, time.monotonic() - start)

    def usage(self, out, seconds):
        data = _result(out)
        tokens = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        models = data.get("modelUsage") if isinstance(data.get("modelUsage"), dict) else {}
        # Claude Code uses a small model for side jobs: the fusion model wrote the most.
        main = max(models, key=lambda m: _int((models[m] or {}).get("outputTokens")), default="")
        cost = data.get("total_cost_usd")
        return Usage(
            engine=self.name, model=self.model or main or "default", version=self.version(),
            seconds=round(seconds, 1),
            input_tokens=(sum(_int(tokens.get(k)) for k in ("input_tokens", "cache_creation_input_tokens",
                                                            "cache_read_input_tokens")) if tokens else None),
            output_tokens=tokens.get("output_tokens") if tokens else None,
            cost_usd=cost if isinstance(cost, (int, float)) else None)
