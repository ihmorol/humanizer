"""Claude Code as a fusion engine: `claude -p`, fenced in (C1 to C5).

It never passes --fallback-model: a silent switch to another model would lower quality
without a parity pass (G8.3).
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from worker import ROOT, SKILL_DIR
from worker.engines.base import (EngineBlocked, EngineError, EngineLimit, EngineUnavailable, Usage,
                                 run_cli)

# Fusion reads untrusted customer text, and the worker PC holds the Supabase secret key.
# File tools only (C4). There is no shell: a shell has side doors that the permission rules
# miss (`cat < file` read any file on the disk in Claude Code 2.1.220). The worker runs the
# skill's two scripts itself before the engine starts (fuse.aids()).
TOOLS = "Read,Write,Edit,Glob,Grep"
FENCE = ["--tools", TOOLS,
         # Nothing personal of this PC: no settings files, CLAUDE.md, skills, plugins, hooks or
         # tool servers. The owner's own writing rules would change a customer's text (G6.6, C6).
         "--setting-sources=", "--strict-mcp-config", "--safe-mode", "--disable-slash-commands",
         # No saved session: it would keep the customer's text after 14 days (G2.3).
         "--no-session-persistence"]
# No tool is allowed by name either. A bare Read, Write or Edit allow rule would pre-approve
# that tool on every path of the disk: other orders' job folders, the autostart folders.
# Without one, Claude reads the skill (its working folder) and its desk in the order's folder
# (--add-dir, fuse.lay_out), writes only where acceptEdits lets it (the same two, and the project is denied below), and
# -p refuses every file call anywhere else (C2, C3). worker/fence.py checks all of this with
# the real program.


def rule_path(path):
    """A path in Claude Code's absolute rule form: //c/Users/x on Windows, //home/x elsewhere."""
    p = Path(path).expanduser().resolve().as_posix()
    if re.match(r"[A-Za-z]:/", p):
        p = "/" + p[0].lower() + p[2:]
    return "/" + p


# Deny beats allow. Edit covers Write. Nothing in the project folder is writable: injected
# text could otherwise rewrite the skill's scripts (then run them), or plant tomllib.py,
# conftest.py or a .git hook that the next worker run imports with the key in reach (C2).
# Claude writes only on its desk, which lives outside the project (--add-dir).
DENIED = [f"Edit({rule_path(ROOT)}/**)", "Read(~/.humanizer/**)"]


def denied(cfg):
    """DENIED plus this machine's secrets (C3): the Supabase key file, the mail password, the
    Anthropic key and the StealthWriter profile (from the config), the agents' logins (Claude,
    Codex, OpenCode) and SSH keys.
    They are outside the working folders, so -p refuses them anyway: these rules keep them
    refused if an allow rule is ever added."""
    paths = [rule_path(cfg["secret_key_file"]), rule_path(cfg["smtp_password_file"]),
             rule_path(cfg["anthropic_key_file"]), rule_path(cfg["browser_profile"]) + "/**",
             "~/.claude/**", "~/.codex/**", "~/.local/share/opencode/**", "~/.ssh/**"]
    return DENIED + [f"{tool}({p})" for p in paths for tool in ("Read", "Edit")]


def key_helper(path):
    """The command that prints the API key. Claude Code runs it itself (apiKeyHelper), so the
    key is never in the environment or on a command line (G3.1)."""
    args = [sys.executable, "-c", "import sys; sys.stdout.write(open(sys.argv[1], encoding='utf-8').read().strip())",
            str(path)]
    return subprocess.list2cmdline(args) if os.name == "nt" else shlex.join(args)


# C7: what stopped a failed run. The result JSON holds the HTTP status of the last API call
# (api_error_status) and the CLI's own words (result, error). Only those and stderr are
# read, never the rest of stdout: that can quote the customer's text (a denied tool call
# carries its input). Wordings: code.claude.com/docs/en/errors. Add a new one here.
LIMIT = re.compile(
    r"usage limit|rate limit|rate_limit_error|overloaded|limit reached|credit balance|usage credits"
    r"|\bhit your\b[^\n]{0,40}?\b(?:limit|budget)\b|exceeds your group's budget"
    r"|temporarily limiting requests|experiencing high load|API Error:\s*(?:429|529)\b|\(429\)", re.I)
RESET_AT = re.compile(r"limit reached\|(\d{9,11})", re.I)
# The operator must act: an expired login, a refused key, a model this account can't use.
BLOCKED = re.compile(
    r"/login\b|not logged in|login expired|login (?:has )?ended|failed to authenticate|invalid api key"
    r"|invalid auth|authentication|oauth (?:token|session)|apiKeyHelper|account is on hold"
    r"|organization has (?:been )?disabled|issue with the selected model", re.I)
# Not a limit and not the order's fault: the API could not be reached, or it had a fault.
UNAVAILABLE = re.compile(r"API Error:\s*(?:(?:408|500|502|503|504)\b|Connection error|Request timed out"
                         r"|Unable to connect)", re.I)


def _error_text(err, data):
    """A failed run's own words: stderr, and the result JSON's result and error fields."""
    fields = [data.get(k) for k in ("result", "error")]
    return "\n".join([err, *(f for f in fields if isinstance(f, str))])


def _reset_at(text):
    m = RESET_AT.search(text)
    return datetime.fromtimestamp(int(m.group(1)), timezone.utc) if m else None


def _stopped(err, data, cmd, model, key_file):
    """The error of a failed run that is not the order's own fault, or None. Its message holds
    our words and the marker found, never the engine's sentence."""
    text, status = _error_text(err, data), data.get("api_error_status")
    api = data.get("terminal_reason") == "api_error"

    def found(pattern):
        m = pattern.search(text)
        return " ".join(m.group(0).split()) if m else None

    marker = found(LIMIT)
    if marker or status in (429, 529):
        return EngineLimit(f"claude hit a usage, rate or token limit ({marker or status})", _reset_at(text))
    marker = found(BLOCKED)
    if marker or status in (401, 403, 404):
        why = marker or f"status {status}"
        if status == 404 or "model" in why:
            return EngineBlocked(f"this Claude account can't use the model {model or 'set for it'} ({why}). Set another "
                                 "one in [engines.claude], then run the parity eval again")
        if key_file:
            return EngineBlocked(f"Claude refused the API key ({why}). Put a working key in {key_file}")
        return EngineBlocked(f"claude is not signed in ({why}). On the worker PC run: {shlex.join([*cmd, 'auth', 'login'])}")
    marker = found(UNAVAILABLE)
    if marker or (api and status is None) or (isinstance(status, int) and (status == 408 or status >= 500)):
        return EngineUnavailable(f"claude could not be reached ({marker or status or 'no answer'})")
    return None


def run_claude(prompt, cmd, timeout, env=None, deny=DENIED, add_dirs=(), model="", key_file=None):
    """Claude Code headless, inside the fence. Its working folder is the skill, so it can read
    the rules and nothing else of the project. env: the whole environment for Claude (None:
    this process's). add_dirs: the folders where acceptEdits may write. key_file: the API key;
    without that file Claude uses the login of this PC. Returns stdout. A limit raises
    EngineLimit (C7), a lost login EngineBlocked; any other failure of the run raises
    EngineError."""
    extra = ["--add-dir", *map(str, add_dirs)] if add_dirs else []
    if model:
        extra += ["--model", model]
    key_file = Path(key_file).expanduser() if key_file else None
    key_file = key_file if key_file and key_file.is_file() else None
    if key_file:
        extra += ["--settings", json.dumps({"apiKeyHelper": key_helper(key_file)})]
    code, out, err = run_cli(
        "claude",
        [*cmd, "-p", "--output-format", "json", "--permission-mode", "acceptEdits", *FENCE, *extra,
         "--disallowedTools", *deny],
        prompt, timeout, cwd=SKILL_DIR, env=env)
    data = _result(out)
    if code == 0 and data.get("is_error") is not True:
        return out
    stopped = _stopped(err, data, cmd, model, key_file)
    if stopped:
        raise stopped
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

    def __init__(self, cmd, timeout=1800, deny=DENIED, model="", key_file=None):
        self.cmd, self.timeout, self.deny, self.model = list(cmd), timeout, list(deny), model
        self.key_file = key_file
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

    def env(self, job):
        """What Claude sees of this PC's environment. The owner's own ANTHROPIC_* and CLAUDE*
        variables stay out: another key, server or model, or a session it was started from.
        No self-update: a new CLI version has no parity pass, so it would stop every order
        (G9.2). No reports to anyone, no notes from the owner's own sessions, and no git log of
        this project in the prompt."""
        env = {k: v for k, v in os.environ.items()
               if k == "CLAUDE_CONFIG_DIR" or not k.startswith(("ANTHROPIC_", "CLAUDE"))}
        return {**env, "STEALTH_JAIL": str(job), "DISABLE_AUTOUPDATER": "1",
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                "CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS": "1"}

    def run(self, prompt, job, timeout):
        """One fusion run, fenced in to the skill and the folder `job`: the desk that
        fuse.lay_out() made for it. Returns its Usage."""
        start = time.monotonic()
        out = run_claude(prompt, self.cmd, timeout, env=self.env(job), deny=self.deny, add_dirs=[job],
                         model=self.model, key_file=self.key_file)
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
