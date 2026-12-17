"""Run the stealth-humanizer fusion through Claude Code, headless, and check its output."""
import re
import subprocess
from pathlib import Path

from worker import ROOT

PROMPTS = Path(__file__).resolve().parent / "prompts"
ALLOWED = ["Read", "Write", "Edit", "Glob", "Grep", "Bash(python:*)"]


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


def run_claude(prompt, cmd, timeout):
    """Claude Code headless in the project folder, so the project skill loads.
    The prompt goes on stdin: a .cmd launcher on Windows mangles long arguments."""
    try:
        done = subprocess.run(
            [*cmd, "-p", "--permission-mode", "acceptEdits", "--allowedTools", *ALLOWED],
            input=prompt, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise FuseError(f"claude timed out after {timeout} s") from None
    except OSError as err:
        raise FuseError(f"claude could not start: {err}") from None
    if done.returncode != 0:
        raise FuseError(f"claude exited {done.returncode}: {done.stderr.strip()[-500:]}")
    return done.stdout


def fuse(job, chunk, n_paras, round_no, scores, cmd, timeout):
    """Write round `round_no` of a chunk and return its paragraphs. scores: {round: % human}."""
    job = Path(job).resolve()  # Claude's Bash is Git Bash: it needs absolute POSIX paths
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
    run_claude(prompt, cmd, timeout)
    try:
        return read_fused(out, n_paras)
    except FuseError:
        if out.exists():  # keep the rejected file for the operator
            out.replace(out.with_name(f"round-{round_no}.rejected.txt"))
        raise
