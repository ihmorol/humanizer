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
from worker.engines.base import EngineError, EngineLimit, Usage, run_cli

SCRIPTS = ".claude/skills/stealth-humanizer/scripts"
# Only the skill's two scripts. Fusion reads untrusted customer text, and the worker
# PC holds the Supabase secret key: Claude gets no other command (C4).
ALLOWED = ["Read", "Write", "Edit", "Glob", "Grep",
           f"Bash(python {SCRIPTS}/freeze_terms.py:*)",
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
    """DENIED plus this machine's secrets (C3): the Supabase key file and the StealthWriter
    profile (both from the config), Claude's own login and SSH keys."""
    paths = [rule_path(cfg["secret_key_file"]), rule_path(cfg["browser_profile"]) + "/**",
             "~/.claude/**", "~/.ssh/**"]
    return DENIED + [f"{tool}({p})" for p in paths for tool in ("Read", "Edit")]


# C7: what Claude Code says when a usage, rate or token limit stops it. One list: add a
# new wording here. They count only when the run failed, never in a successful run's text.
LIMIT_MARKERS = ["usage limit", "rate limit", "rate_limit_error", "overloaded",
                 "credit balance is too low", "limit reached", "hit your limit"]
LIMIT_CODES = re.compile(r"(?:error|status|http)[^0-9\n]{0,12}\b(429|529)\b", re.I)
RESET_AT = re.compile(r"limit reached\|(\d{9,11})", re.I)


def limit_marker(text):
    """The limit marker in a failed run's output, or None."""
    low = text.lower()
    for marker in LIMIT_MARKERS:
        if marker in low:
            return marker
    m = LIMIT_CODES.search(text)
    return f"HTTP {m.group(1)}" if m else None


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
    text = f"{err}\n{out}"
    marker = limit_marker(text)
    if marker:  # the marker only: the output may quote the customer's text
        raise EngineLimit(f"claude hit a usage, rate or token limit ({marker})", _reset_at(text))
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
        out = run_claude(prompt, self.cmd, timeout, env={**os.environ, "STEALTH_JAIL": str(job)},
                         deny=self.deny, add_dirs=[job], model=self.model)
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
