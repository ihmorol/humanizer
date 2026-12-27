"""The Claude Code engine: its fence (C1 to C5), its usage report and its version."""
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from worker import ROOT, SKILL_DIR, engines, fuse
from worker.engines import claude
from worker.engines.base import EngineBlocked, EngineError, EngineLimit, EngineUnavailable, FuseError, Usage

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
                                 "claude-opus-5-6": {"outputTokens": 45}}}))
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


def flags(argv, name):
    """The values after a flag, up to the next one."""
    i = argv.index(name) + 1
    end = next((k for k in range(i, len(argv)) if argv[k].startswith("--")), len(argv))
    return argv[i:end]


def echoed(**kw):
    return json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30, **kw))


def test_the_engine_has_file_tools_only_and_no_shell():
    # A shell has side doors: with `cat < file` Claude Code 2.1.220 read any file on the disk,
    # allowed or not (worker/fence.py shows it). So the worker runs the skill's two scripts
    # itself, and the engine gets no command, no web, no sub-agent and no skill tool (C4).
    assert flags(echoed(), "--tools") == ["Read,Write,Edit,Glob,Grep"]


def test_no_tool_is_allowed_by_name():
    # A Read, Write or Bash allow rule would pre-approve that tool on every path of the disk:
    # other orders' job folders, the autostart folders. Without one, -p refuses every file call
    # outside the skill and the job folder, and acceptEdits still writes in the job (C2, C3).
    argv = echoed()
    assert not [a for a in argv if a in ("--allowedTools", "--allowed-tools", "--dangerously-skip-permissions")]
    assert not [a for a in argv if a.startswith("Bash")]


def test_nothing_personal_reaches_the_engine():
    # The owner's own CLAUDE.md, skills, plugins, hooks and tool servers would change a
    # customer's text (G6.6), and a saved session would keep it after 14 days (G2.3).
    argv = echoed()
    for flag in ("--setting-sources=", "--strict-mcp-config", "--safe-mode", "--disable-slash-commands",
                 "--no-session-persistence"):
        assert flag in argv, flag


def test_the_engine_works_from_the_skill_folder(tmp_path):
    # Its working folder is readable to it. The project folder can hold web/.env.local.
    where = "import os; print(os.getcwd())"
    assert Path(claude.run_claude("hi", fake(where), 30).strip()) == SKILL_DIR


def test_command_writes_only_through_accept_edits_in_the_job_folder(tmp_path):
    argv = echoed(add_dirs=[tmp_path])
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert flags(argv, "--add-dir") == [str(tmp_path)]


def test_command_denies_code_edits_and_secret_reads():
    assert flags(echoed(), "--disallowedTools") == claude.DENIED
    # The whole project folder: no planted tomllib.py, conftest.py or .git/hooks/*.
    for rule in (f"Edit({claude.rule_path(ROOT)}/**)", "Read(~/.humanizer/**)"):
        assert rule in claude.DENIED


def test_every_denied_rule_is_well_formed():
    for rule in claude.DENIED:
        assert re.fullmatch(r"(Edit|Read)\((//|~/)?[\w.\-/*]+\)", rule), rule


def _cfg(tmp_path):
    return {"secret_key_file": str(tmp_path / "keys" / "supabase_secret_key"),
            "smtp_password_file": str(tmp_path / "keys" / "smtp_password"),
            "anthropic_key_file": str(tmp_path / "keys" / "anthropic_api_key"),
            "browser_profile": str(tmp_path / "sw-profile")}


def test_denied_adds_the_worker_secrets_from_the_config(tmp_path):
    rules = claude.denied(_cfg(tmp_path))
    key = claude.rule_path(tmp_path / "keys" / "supabase_secret_key")
    assert rules[:len(claude.DENIED)] == claude.DENIED
    for tool in ("Read", "Edit"):
        assert f"{tool}({key})" in rules
        assert f"{tool}({claude.rule_path(tmp_path / 'keys' / 'smtp_password')})" in rules
        assert f"{tool}({claude.rule_path(tmp_path / 'keys' / 'anthropic_api_key')})" in rules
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
    assert (usage.engine, usage.model, usage.version) == ("claude", "claude-opus-5-6", "2.1.220")
    assert (usage.input_tokens, usage.output_tokens, usage.cost_usd) == (150, 50, 0.42)
    assert usage.seconds >= 0


def test_claude_usage_without_json_is_unknown_not_an_error(tmp_path):
    usage = claude.Claude(fake("import sys; sys.stdin.read(); print('plain text')")).run("hi", tmp_path, 60)
    assert (usage.input_tokens, usage.output_tokens, usage.cost_usd) == (None, None, None)


def test_claude_asks_for_json_output_and_the_set_model(tmp_path):
    argv = json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30, model="claude-opus-5-6"))
    i = argv.index("--output-format")
    assert argv[i + 1] == "json"
    assert argv[argv.index("--model") + 1] == "claude-opus-5-6"
    assert "--model" not in json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30))


def test_claude_never_passes_fallback_model():
    # G8.3: no silent switch to another model.
    for model in ("", "claude-opus-5-6"):
        argv = json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30, model=model))
        assert not [a for a in argv if "fallback" in a]
    assert "fallback" not in claude.Path(claude.__file__).read_text(encoding="utf-8").replace(
        "--fallback-model: a silent", "")


def test_claude_version_is_read():
    engine = claude.Claude(fake(FAKE_JSON_CLAUDE))
    assert engine.version() == "2.1.220"
    assert claude.Claude(["no-such-claude-binary-xyz"]).version() == "unknown"


def test_claude_keeps_the_deny_list(tmp_path):
    deny = claude.denied(_cfg(tmp_path))
    engine = claude.Claude(fake(ECHO_ARGV) + ["--"], deny=deny)
    job = tmp_path / "job"
    job.mkdir()
    argv = json.loads(claude.run_claude("hi", engine.cmd, 30, deny=engine.deny, add_dirs=[job]))
    assert flags(argv, "--disallowedTools") == deny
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


def api_error(status, result):
    """What Claude Code 2.1.220 prints for a failed API call (checked with worker/fence.py's stand-in)."""
    return json.dumps({"type": "result", "subtype": "success", "is_error": True, "terminal_reason": "api_error",
                       "api_error_status": status, "result": result})


@pytest.mark.parametrize("status, result", [
    (429, "You've hit your session limit · resets 3:45pm"),
    (429, "You've hit your weekly limit · resets Mon 12:00am"),
    (429, "You've hit your Opus limit · resets 3:45pm"),
    (429, "API Error: Request rejected (429) · This request would exceed your rate limit"),
    (529, "API Error: 529 Overloaded. This is a server-side issue, usually temporary"),
    (400, "Credit balance is too low"),
    (400, "Credit balance too low · Add funds: https://platform.claude.com/settings/billing"),
    (None, "You've hit your org's monthly spend limit · visit https://claude.ai/admin-settings/usage to raise it"),
    (None, "You've hit your team's shared budget · ask your admin to raise it"),
    (None, "Server is temporarily limiting requests"),
])
def test_every_limit_wording_is_a_limit(tmp_path, status, result):
    # Before: "You've hit your session limit" was not on the list, so it failed the paid order.
    with pytest.raises(EngineLimit):
        claude.Claude(failing(api_error(status, result))).run("hi", tmp_path, 60)


@pytest.mark.parametrize("status, result", [
    (None, "API Error: Unable to connect to API (ENOTFOUND)"),
    (None, "API Error: Unable to connect to API (ConnectionRefused)"),
    (None, "Can't reach the API server — check your internet or DNS (ENOTFOUND)"),
    (None, "No internet route — check your connection or VPN (EHOSTUNREACH)"),
    (None, "Connection dropped (ECONNRESET)"),
    (None, "Request timed out. Check your internet connection and proxy settings"),
    (None, "A wording from a later version"),
    (500, "API Error: 500 Internal server error."),
    (504, "API Error: 504 Gateway timeout"),
    (408, "API Error: 408 Request timeout"),
])
def test_no_internet_and_server_errors_are_unavailable(tmp_path, status, result):
    # The internet drops for an hour: the order waits, it must not fail.
    with pytest.raises(EngineUnavailable) as err:
        claude.Claude(failing(api_error(status, result))).run("hi", tmp_path, 60)
    assert not isinstance(err.value, EngineBlocked)


@pytest.mark.parametrize("status, result", [
    (None, "Not logged in · Please run /login"),
    (None, "Failed to authenticate: OAuth session expired and could not be refreshed"),
    (None, "Login expired · Please run /login"),
    (401, "Invalid API key · Fix external API key"),
    (403, "Failed to authenticate. API Error: 403 Your account does not have access"),
    (403, "This organization has been disabled"),
])
def test_an_expired_login_waits_for_the_operator(tmp_path, status, result):
    # One expired login failed every paid order, one after another.
    engine = claude.Claude(failing(api_error(status, result)))
    with pytest.raises(EngineBlocked, match="auth login") as err:
        engine.run("hi", tmp_path, 60)
    assert isinstance(err.value, EngineUnavailable)  # the order waits, like a lost connection


def test_a_model_the_account_cannot_use_names_the_model(tmp_path):
    out = api_error(404, "There's an issue with the selected model (claude-opus-5-6). It may not exist")
    with pytest.raises(EngineBlocked, match="claude-opus-5-6"):
        claude.Claude(failing(out), model="claude-opus-5-6").run("hi", tmp_path, 60)


def test_a_refused_key_names_the_key_file(tmp_path):
    key = tmp_path / "anthropic_api_key"
    key.write_text("sk-ant-test-not-real\n", encoding="utf-8")
    out = api_error(401, "Invalid API key · Fix external API key")
    with pytest.raises(EngineBlocked, match="anthropic_api_key") as err:
        claude.Claude(failing(out), key_file=key).run("hi", tmp_path, 60)
    assert "sk-ant" not in str(err.value)


def test_a_bad_request_is_still_the_orders_own_error(tmp_path):
    for result in ("API Error: 400 something is not valid", "Prompt is too long"):
        with pytest.raises(EngineError) as err:
            claude.Claude(failing(api_error(400, result))).run("hi", tmp_path, 60)
        assert not isinstance(err.value, (EngineLimit, EngineUnavailable)), result


# The API key: a file outside the project, handed over by a helper command.
def test_a_key_file_reaches_claude_through_a_helper(tmp_path):
    key = tmp_path / "it's a folder" / "anthropic_api_key"
    key.parent.mkdir()
    key.write_text("sk-ant-test-not-real\n", encoding="utf-8")
    argv = json.loads(claude.run_claude("hi", fake(ECHO_ARGV) + ["--"], 30, key_file=key))
    settings = json.loads(flags(argv, "--settings")[0])
    assert list(settings) == ["apiKeyHelper"]
    assert "sk-ant" not in " ".join(argv)  # a command line is visible to every program
    said = subprocess.run(settings["apiKeyHelper"], shell=True, capture_output=True, text=True).stdout
    assert said == "sk-ant-test-not-real"


def test_without_a_key_file_claude_uses_its_own_login(tmp_path):
    assert "--settings" not in echoed()
    assert "--settings" not in echoed(key_file=tmp_path / "no-such-file")


def test_the_owners_own_variables_do_not_reach_the_engine(tmp_path, monkeypatch):
    # Another key, another server or a nested session would change who reads the text, and how.
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDECODE"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))  # a folder, not a secret: where the login is
    env = claude.Claude(["claude"]).env(tmp_path / "job")
    assert not [k for k in env if k.startswith("ANTHROPIC_") or k in ("CLAUDECODE", "CLAUDE_CODE_USE_BEDROCK")]
    assert env["CLAUDE_CONFIG_DIR"] == str(tmp_path)
    assert env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] == "1"  # no reports, no telemetry
    assert env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"  # no notes from the owner's own sessions
    assert env["CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS"] == "1"  # no commit messages in the prompt


def test_a_key_file_inside_the_project_is_refused(tmp_path):
    cfg = {**_cfg(tmp_path), "claude_cmd": ["claude"], "claude_timeout_s": 9,
           "anthropic_key_file": str(ROOT / "worker" / "anthropic_api_key")}
    with pytest.raises(ValueError, match="inside the project folder"):
        engines.get("claude", cfg)
