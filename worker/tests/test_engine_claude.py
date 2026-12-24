"""The Claude Code engine: its fence (C1 to C5), its usage report and its version."""
import json
import re
import sys
import time
from datetime import datetime, timezone

import pytest

from worker import ROOT, engines, fuse
from worker.engines import claude
from worker.engines.base import EngineError, EngineLimit, EngineUnavailable, FuseError, Usage

ECHO_ARGV = "import json, sys; print(json.dumps(sys.argv[1:]))"

FAKE_JSON_CLAUDE = r'''
import json, sys
if "--version" in sys.argv:
    print("2.1.220 (Claude Code)")
    sys.exit(0)
sys.stdin.read()
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "done",
                  "total_cost_usd": 0.42,
                  "usage": {"input_tokens": 100, "cache_creation_input_tokens": 20,
                            "cache_read_input_tokens": 30, "output_tokens": 50},
                  "modelUsage": {"claude-haiku-5-5": {"outputTokens": 5},
                                 "claude-opus-5-5": {"outputTokens": 45}}}))
'''


def fake(script):
    return [sys.executable, "-c", script]


def test_claude_failure_raises():
    with pytest.raises(EngineError, match="exited 3"):
        claude.run_claude("hi", fake("import sys; sys.exit(3)"), 60)


def test_engine_errors_are_fuse_errors():
    # The pipeline and the queue still catch FuseError.
    assert issubclass(EngineError, FuseError)
    assert fuse.FuseError is FuseError


def test_claude_timeout_raises_an_engine_error():
    with pytest.raises(EngineError, match="timed out"):
        claude.run_claude("hi", fake("import time; time.sleep(10)"), 1)


def test_missing_claude_binary_raises_an_engine_error():
    with pytest.raises(EngineError, match="could not start"):
        claude.run_claude("hi", ["no-such-claude-binary-xyz"], 10)


LAUNCHER = r'''
import subprocess, sys, time
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
time.sleep(60)
'''


def test_timeout_kills_the_whole_process_tree():
    # On Windows `claude` is a .cmd launcher that starts node. If only the launcher
    # dies, node keeps the output pipes open and the worker hangs for good.
    start = time.monotonic()
    with pytest.raises(EngineError, match="timed out"):
        claude.run_claude("hi", fake(LAUNCHER), 2)
    assert time.monotonic() - start < 20


def test_allowlist_has_no_open_python():
    assert "Bash(python:*)" not in claude.ALLOWED
    bash = [a for a in claude.ALLOWED if a.startswith("Bash(")]
    assert bash and all(".claude/skills/stealth-humanizer/scripts/" in a for a in bash)


def test_allowlist_opens_no_file_tool_beyond_the_working_folders():
    # A bare Read, Write, Edit, Glob or Grep allow rule pre-approves that tool on every path
    # of the disk: other orders' job folders, the Windows Startup folder. Without one, -p
    # refuses every file call outside the project folder and the job folder (--add-dir),
    # and acceptEdits still lets Claude write in the job folder (C2, C3).
    for tool in ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Glob", "Grep"):
        assert not any(a == tool or a.startswith(f"{tool}(") for a in claude.ALLOWED), tool
    assert all(a.startswith("Bash(") for a in claude.ALLOWED)


def test_command_writes_only_through_accept_edits_in_the_job_folder(tmp_path):
    argv = json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30, add_dirs=[tmp_path]))
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert argv[argv.index("--add-dir") + 1] == str(tmp_path)


def test_every_prompt_command_is_allowed():
    prefixes = [a[len("Bash("):-len(":*)")] for a in claude.ALLOWED if a.startswith("Bash(")]
    for name in ("fuse", "revise", "rules", "retry"):
        text = (fuse.PROMPTS / f"{name}.md").read_text(encoding="utf-8")
        for line in text.splitlines():
            m = re.match(r"\s*(?:\d+\.\s*)?(python\s.+)", line)
            if m:
                assert any(m.group(1).startswith(p + " ") for p in prefixes), line


def test_command_denies_code_edits_and_secret_reads():
    argv = json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30))
    i = argv.index("--disallowedTools")
    assert argv[i + 1:i + 1 + len(claude.DENIED)] == claude.DENIED
    assert argv.index("--allowedTools") < i
    # The whole project folder: no planted tomllib.py, conftest.py or .git/hooks/*.
    for rule in (f"Edit({claude.rule_path(ROOT)}/**)", "Read(~/.humanizer/**)"):
        assert rule in claude.DENIED


def test_every_denied_rule_is_well_formed():
    for rule in claude.DENIED:
        assert re.fullmatch(r"(Edit|Read)\((//|~/)?[\w.\-/*]+\)", rule), rule


def _cfg(tmp_path):
    return {"secret_key_file": str(tmp_path / "keys" / "supabase_secret_key"),
            "smtp_password_file": str(tmp_path / "keys" / "smtp_password"),
            "browser_profile": str(tmp_path / "sw-profile")}


def test_denied_adds_the_worker_secrets_from_the_config(tmp_path):
    rules = claude.denied(_cfg(tmp_path))
    key = claude.rule_path(tmp_path / "keys" / "supabase_secret_key")
    assert rules[:len(claude.DENIED)] == claude.DENIED
    for tool in ("Read", "Edit"):
        assert f"{tool}({key})" in rules
        assert f"{tool}({claude.rule_path(tmp_path / 'keys' / 'smtp_password')})" in rules
        assert f"{tool}({claude.rule_path(tmp_path / 'sw-profile')}/**)" in rules
        assert f"{tool}(~/.claude/**)" in rules
        assert f"{tool}(~/.ssh/**)" in rules
        assert f"{tool}(~/.codex/**)" in rules  # Codex's login (C3)
        assert f"{tool}(~/.local/share/opencode/**)" in rules  # OpenCode's auth.json (C3)
    for rule in rules:
        assert re.fullmatch(r"(Edit|Read)\((//|~/)?[\w.\-/*]+\)", rule), rule


def test_denied_blocks_edits_anywhere_in_the_project(tmp_path):
    assert f"Edit({claude.rule_path(ROOT)}/**)" in claude.denied(_cfg(tmp_path))


@pytest.mark.skipif(sys.platform != "win32", reason="drive letters")
def test_rule_path_uses_claude_codes_absolute_form_on_windows():
    assert claude.rule_path(r"C:\Users\x") == "//c/Users/x"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX paths")
def test_rule_path_uses_claude_codes_absolute_form_on_posix():
    assert claude.rule_path("/home/x") == "//home/x"


def test_claude_reports_usage_from_json(tmp_path):
    usage = claude.Claude(fake(FAKE_JSON_CLAUDE)).run("hi", tmp_path, 60)
    assert isinstance(usage, Usage)
    assert (usage.engine, usage.model, usage.version) == ("claude", "claude-opus-5-5", "2.1.220")
    assert (usage.input_tokens, usage.output_tokens, usage.cost_usd) == (150, 50, 0.42)
    assert usage.seconds >= 0


def test_claude_usage_without_json_is_unknown_not_an_error(tmp_path):
    usage = claude.Claude(fake("import sys; sys.stdin.read(); print('plain text')")).run("hi", tmp_path, 60)
    assert (usage.input_tokens, usage.output_tokens, usage.cost_usd) == (None, None, None)


def test_claude_asks_for_json_output_and_the_set_model(tmp_path):
    argv = json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30, model="claude-opus-5-5"))
    i = argv.index("--output-format")
    assert argv[i + 1] == "json"
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5"
    assert "--model" not in json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30))


def test_claude_never_passes_fallback_model():
    # G8.3: no silent switch to another model.
    for model in ("", "claude-opus-5-5"):
        argv = json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30, model=model))
        assert not [a for a in argv if "fallback" in a]
    assert "fallback" not in claude.Path(claude.__file__).read_text(encoding="utf-8").replace(
        "--fallback-model: a silent", "")


def test_claude_version_is_read():
    engine = claude.Claude(fake(FAKE_JSON_CLAUDE))
    assert engine.version() == "2.1.220"
    assert claude.Claude(["no-such-claude-binary-xyz"]).version() == "unknown"


def test_claude_keeps_the_allow_and_deny_lists(tmp_path):
    deny = claude.denied(_cfg(tmp_path))
    engine = claude.Claude(fake(ECHO_ARGV) + ["--"], deny=deny)
    job = tmp_path / "job"
    job.mkdir()
    argv = json.loads(claude.run_claude("hi", engine.cmd, 30, deny=engine.deny, add_dirs=[job]))
    a, d = argv.index("--allowedTools"), argv.index("--disallowedTools")
    assert argv[a + 1:d] == claude.ALLOWED
    assert argv[d + 1:d + 1 + len(deny)] == deny
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert "-p" in argv


def test_get_builds_claude_from_the_config(tmp_path):
    cfg = {**_cfg(tmp_path), "claude_cmd": ["claude"], "claude_timeout_s": 99}
    engine = engines.get("claude", cfg)
    assert engine.name == "claude" and engine.timeout == 99 and engine.cmd == ["claude"]
    assert engine.deny == claude.denied(cfg)
    with pytest.raises(ValueError, match="unknown fusion engine"):
        engines.get("gpt-free", cfg)


# C7: a usage, rate or token limit is told apart from other errors.
def failing(stdout="", stderr="", code=1):
    return fake(f"import sys; sys.stdin.read(); print({stdout!r}); "
                f"print({stderr!r}, file=sys.stderr); sys.exit({code})")


@pytest.mark.parametrize("stdout, stderr", [
    (json.dumps({"type": "result", "is_error": True, "result": "Claude AI usage limit reached|1767225600"}), ""),
    ("", 'API Error: 429 {"type":"error","error":{"type":"rate_limit_error","message":"slow down"}}'),
    ("", 'API Error: 529 {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}'),
    (json.dumps({"type": "result", "is_error": True, "result": "Credit balance is too low"}), ""),
    (json.dumps({"type": "result", "is_error": True, "result": "5-hour limit reached ∙ resets 3pm"}), ""),
    ("", "You've hit your limit"),
    ("", "API Error: 429 Too Many Requests"),
])
def test_claude_usage_limit_raises_engine_limit(tmp_path, stdout, stderr):
    with pytest.raises(EngineLimit) as err:
        claude.Claude(failing(stdout, stderr)).run("hi", tmp_path, 60)
    assert "limit" in str(err.value)
    assert "slow down" not in str(err.value)  # the marker only, never the engine's words


def test_a_limit_with_a_reset_time_carries_it(tmp_path):
    out = json.dumps({"type": "result", "is_error": True, "result": "Claude AI usage limit reached|1767225600"})
    with pytest.raises(EngineLimit) as err:
        claude.Claude(failing(out)).run("hi", tmp_path, 60)
    assert err.value.retry_after == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_claude_other_errors_stay_engine_errors(tmp_path):
    for stdout, stderr in [("", "boom"), ("", "Invalid API key"),
                           (json.dumps({"type": "result", "is_error": True, "result": "something broke"}), "")]:
        with pytest.raises(EngineError) as err:
            claude.Claude(failing(stdout, stderr)).run("hi", tmp_path, 60)
        assert not isinstance(err.value, EngineLimit), (stdout, stderr)


def test_a_reported_error_fails_even_with_exit_zero(tmp_path):
    out = json.dumps({"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "x"})
    with pytest.raises(EngineError, match="error_during_execution"):
        claude.Claude(failing(out, code=0)).run("hi", tmp_path, 60)


def test_limit_words_in_a_successful_run_are_not_a_limit(tmp_path):
    out = json.dumps({"type": "result", "is_error": False, "result": "the rate limit clause is kept"})
    assert claude.Claude(failing(out, code=0)).run("hi", tmp_path, 60).engine == "claude"



# Review fixes. Only the CLI's own words count: a failed run's stdout can quote the
# customer's text, for example in a denied tool call (G2.2, C7).
def test_limit_words_quoted_from_the_document_are_not_a_limit(tmp_path):
    out = json.dumps({"type": "result", "is_error": True, "result": "something broke",
                      "permission_denials": [{"tool_name": "Write", "tool_input": {
                          "content": "Our error rate of 429 per day hit the usage limit. The team is overloaded."}}]})
    with pytest.raises(EngineError) as err:
        claude.Claude(failing(out)).run("hi", tmp_path, 60)
    assert not isinstance(err.value, (EngineLimit, EngineUnavailable))


def test_plain_stdout_of_a_failed_run_is_not_scanned(tmp_path):
    with pytest.raises(EngineError) as err:
        claude.Claude(failing("rate limit clause, usage limit, overloaded")).run("hi", tmp_path, 60)
    assert not isinstance(err.value, EngineLimit)


@pytest.mark.parametrize("stderr", ["the error rate of 429 orders", "status 429", "HTTP 529 pages"])
def test_status_codes_count_only_in_the_clis_own_wording(tmp_path, stderr):
    with pytest.raises(EngineError) as err:
        claude.Claude(failing(stderr=stderr)).run("hi", tmp_path, 60)
    assert not isinstance(err.value, (EngineLimit, EngineUnavailable))


@pytest.mark.parametrize("stderr", ["API Error: Connection error.", "API Error: 503 Service Unavailable",
                                    "API Error: 500 Internal server error", "API Error: Request timed out."])
def test_a_dropped_connection_or_a_server_error_is_unavailable(tmp_path, stderr):
    # Like a Supabase network error: the order waits for a later pass, it does not fail.
    with pytest.raises(EngineUnavailable) as err:
        claude.Claude(failing(stderr=stderr)).run("hi", tmp_path, 60)
    assert not isinstance(err.value, EngineLimit)


def test_overloaded_529_stays_a_limit_and_a_400_stays_an_error(tmp_path):
    with pytest.raises(EngineLimit):
        claude.Claude(failing(stderr="API Error: 529 Overloaded")).run("hi", tmp_path, 60)
    with pytest.raises(EngineError) as err:
        claude.Claude(failing(stderr="API Error: 400 invalid request")).run("hi", tmp_path, 60)
    assert not isinstance(err.value, (EngineLimit, EngineUnavailable))
