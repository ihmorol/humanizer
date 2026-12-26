"""What every fusion engine shares: the interface, the errors and a fenced process runner.

An engine is an agent CLI plus a model. It reads the prompt, works only in the job
folder and writes the round's output file. It meets the engine contract C1 to C7 in
docs/agents/guardrails.md, or it is not used (G4.2).
"""
import os
import signal
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol


class FuseError(RuntimeError):
    pass


class EngineError(FuseError):
    """The engine crashed, exited non-zero or timed out."""


class EngineLimit(EngineError):
    """A usage, rate or token limit (C7): the work pauses or moves on, it never fails (G8.1).
    retry_after: when the engine may be tried again, if the engine said so."""

    def __init__(self, message, retry_after: datetime | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class EngineUnavailable(EngineError):
    """The engine could not be reached: a dropped connection or a server error (not a
    limit). Like a Supabase network error, the order waits for a later pass, it does
    not fail."""


class EngineBlocked(EngineUnavailable):
    """The engine can't work before the operator acts: an expired login, a refused key, a
    model the account can't use. The order waits, and the message says what to do."""


class EnginesPaused(FuseError):
    """Every engine is limited or unreachable: the order pauses in processing (G8.1)."""


@dataclass
class Usage:
    engine: str
    model: str
    version: str
    seconds: float
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


class Engine(Protocol):
    name: str
    timeout: int
    model: str  # the model asked for; "" means the CLI's own default (never cleared, G9.2)

    def version(self) -> str: ...

    def run(self, prompt: str, job: Path, timeout: int) -> Usage: ...


def kill_tree(proc):
    """Stop the engine and everything it started (C5): on Windows an agent CLI is often a
    .cmd launcher whose node child would keep running and keep our pipes open."""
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


def run_cli(name, argv, prompt, timeout, cwd, env=None):
    """Run an engine CLI with the prompt on stdin (a .cmd launcher on Windows mangles long
    arguments). Returns (exit code, stdout, stderr). A timeout kills the whole process
    tree and raises EngineError (C5)."""
    group = {} if os.name == "nt" else {"start_new_session": True}
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, cwd=cwd, env=env, text=True,
                                encoding="utf-8", errors="replace", **group)
    except OSError as err:
        raise EngineError(f"{name} could not start: {err}") from None
    try:
        out, err = proc.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        raise EngineError(f"{name} timed out after {timeout} s") from None
    except BaseException:  # e.g. Ctrl-C: do not leave the engine running
        kill_tree(proc)
        raise
    return proc.returncode, out, err
