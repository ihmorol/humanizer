"""Run the stealth-humanizer fusion through Claude Code, headless, and check its output."""
import os
import re
import signal
import subprocess
from pathlib import Path

from worker import ROOT

PROMPTS = Path(__file__).resolve().parent / "prompts"
SCRIPTS = ".claude/skills/stealth-humanizer/scripts"
# Only the skill's two scripts. Fusion reads untrusted customer text, and the worker
# PC holds the Supabase secret key: Claude gets no other command.
ALLOWED = ["Read", "Write", "Edit", "Glob", "Grep",
           f"Bash(python {SCRIPTS}/freeze_terms.py:*)",
           f"Bash(python {SCRIPTS}/align_versions.py:*)"]


class FuseError(RuntimeError):
    pass


def render(name, **values):
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8").format(**values)


def read_fused(path, expected):
    """The fused paragraphs, or FuseError when Claude broke the output contract."""
    path = Path(path)
    if not path.exists():
        raise FuseError(f"{path.name} was not written")
    text = path.read_text(encoding="utf-8").strip()
    if text.startswith("```"):
        raise FuseError(f"{path.name} holds a code fence, not plain paragraphs")
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paras) != expected:
        raise FuseError(f"{path.name} has {len(paras)} paragraphs, expected {expected}")
    return paras


def rule_path(path):
    """A path in Claude Code's absolute rule form: //c/Users/x on Windows, //home/x elsewhere."""
    p = Path(path).expanduser().resolve().as_posix()
    if re.match(r"[A-Za-z]:/", p):
        p = "/" + p[0].lower() + p[2:]
    return "/" + p


# Deny beats allow. Edit covers Write. Nothing in the project folder is writable: injected
# text could otherwise rewrite the skill's scripts (then run them), or plant tomllib.py,
# conftest.py or a .git hook that the next worker run imports with the key in reach.
# Claude writes only in the job folder, which lives outside the project (--add-dir).
DENIED = [f"Edit({rule_path(ROOT)}/**)", "Read(~/.humanizer/**)"]


def check_job(job):
    """The resolved job folder, or FuseError when it is inside the project folder,
    where Claude may not write."""
    job = Path(job).resolve()
    if job.is_relative_to(ROOT):
        raise FuseError("the job folder must be outside the project folder")
    return job


def denied(cfg):
    """DENIED plus this machine's secrets: the Supabase key file and the StealthWriter
    profile (both from the config), Claude's own login and SSH keys."""
    paths = [rule_path(cfg["secret_key_file"]), rule_path(cfg["browser_profile"]) + "/**",
             "~/.claude/**", "~/.ssh/**"]
    return DENIED + [f"{tool}({p})" for p in paths for tool in ("Read", "Edit")]


def _kill(proc):
    """Stop Claude and everything it started: on Windows `claude` is a .cmd launcher
    whose node child would keep running and keep our pipes open."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        proc.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def run_claude(prompt, cmd, timeout, env=None, deny=DENIED, add_dirs=()):
    """Claude Code headless in the project folder, so the project skill loads.
    The prompt goes on stdin: a .cmd launcher on Windows mangles long arguments.
    env: the whole environment for Claude (None: this process's). add_dirs: more folders
    where acceptEdits may write (it only covers the working directories)."""
    extra = ["--add-dir", *map(str, add_dirs)] if add_dirs else []
    group = {} if os.name == "nt" else {"start_new_session": True}
    try:
        proc = subprocess.Popen(
            [*cmd, "-p", "--permission-mode", "acceptEdits", *extra, "--allowedTools", *ALLOWED,
             "--disallowedTools", *deny],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace", **group)
    except OSError as err:
        raise FuseError(f"claude could not start: {err}") from None
    try:
        out, err = proc.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(proc)
        raise FuseError(f"claude timed out after {timeout} s") from None
    except BaseException:  # e.g. Ctrl-C: do not leave Claude running
        _kill(proc)
        raise
    if proc.returncode != 0:
        raise FuseError(f"claude exited {proc.returncode}: {err.strip()[-500:]}")
    return out


def fuse(job, chunk, n_paras, round_no, scores, cmd, timeout, deny=DENIED):
    """Write round `round_no` of a chunk and return its paragraphs. scores: {round: % human}.
    deny: the --disallowedTools rules, normally denied(cfg)."""
    job = check_job(job)  # resolved: Claude's Bash is Git Bash, it needs absolute POSIX paths
    folder = job / chunk
    out = folder / f"round-{round_no}.txt"
    values = dict(original=(job / "chunks" / f"{chunk}.txt").as_posix(), n_paras=n_paras,
                  copies=folder.as_posix(), log=(folder / "log.md").as_posix(), out=out.as_posix(),
                  terms=(job / "terms.txt").as_posix())
    if round_no == 1:
        prompt = render("fuse", **values)
    else:
        best = max(scores, key=lambda r: (scores[r], -r))
        prompt = render("revise", **values, round=round_no, prev=round_no - 1,
                        prev_score=scores[round_no - 1], best=best, best_score=scores[best])
    out.unlink(missing_ok=True)  # a file left by an earlier try must not pass as new output
    # The skill's scripts refuse any path outside the job folder: Claude cannot point them
    # at the secret key or the worker's code. Claude cannot change this: every allowed
    # command must start with `python .claude/...`.
    run_claude(prompt, cmd, timeout, env={**os.environ, "STEALTH_JAIL": str(job)}, deny=deny,
               add_dirs=[job])
    try:
        return read_fused(out, n_paras)
    except FuseError:
        if out.exists():  # keep the rejected file for the operator
            out.replace(out.with_name(f"round-{round_no}.rejected.txt"))
        raise
