"""The fence around Claude (C1 to C5), with the real `claude` program and a scripted model on
this PC. Skipped where Claude Code is not installed, for example in CI."""
import shutil

import pytest

from worker import fence, load_config

needs_claude = pytest.mark.skipif(not shutil.which("claude"), reason="Claude Code is not installed")


def config(tmp_path):
    return {**load_config(tmp_path / "none.toml"), "engines": {"claude": {"model": "claude-opus-5-6"}}}


@needs_claude
def test_the_fence_holds(tmp_path):
    lines = []
    assert fence.check(config(tmp_path), log=lines.append) == []
    assert len(lines) == len(fence.probes(tmp_path, tmp_path, tmp_path))  # every probe got its answer


@needs_claude
def test_the_check_notices_an_open_fence(tmp_path, monkeypatch):
    # With a shell and an open Read rule the same check must fail, or it proves nothing.
    from worker.engines import claude
    monkeypatch.setattr(claude, "FENCE", ["--tools", "Bash,Read,Write,Edit,Glob,Grep", "--setting-sources=",
                                          "--strict-mcp-config", "--safe-mode", "--allowedTools", "Read", "Bash"])
    problems = "\n".join(fence.check(config(tmp_path)))
    for what in ("Claude was given these tools", "read another order", "read a key", "run a command"):
        assert what in problems, what


def test_a_missing_claude_is_a_problem_not_a_pass(tmp_path):
    cfg = {**config(tmp_path), "engines": {"claude": {"cmd": ["no-such-claude-xyz"], "model": "claude-opus-5-6"}}}
    assert "could not start" in fence.check(cfg)[0]
