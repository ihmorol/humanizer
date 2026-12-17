import json
import re
import sys
import time
from functools import partial
from pathlib import Path

import pytest

from worker import fuse

FAKE_CLAUDE = r'''
import re, sys
prompt = sys.stdin.read()
out = re.search(r"Output file: (.+)", prompt).group(1).strip()
open(out, "w", encoding="utf-8").write("One.\n\nTwo.\n")
'''

FAKE_RECORDING_CLAUDE = r'''
import os, re, sys
prompt = sys.stdin.read()
out = re.search(r"Output file: (.+)", prompt).group(1).strip()
open(os.path.join(os.path.dirname(out), "seen.prompt"), "w", encoding="utf-8").write(prompt)
open(out, "w", encoding="utf-8").write("One.\n\nTwo.\n")
'''


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def make_job(job, original="One.\n\nTwo.\n", copies=()):
    """A job folder with chunk_01's original text and its StealthWriter copies."""
    write(job / "chunks" / "chunk_01.txt", original)
    (job / "chunk_01").mkdir(parents=True, exist_ok=True)
    for k, copy in enumerate(copies, 1):
        write(job / "chunk_01" / f"v{k:02d}.json", json.dumps(copy))
    return job


def test_read_fused_accepts_the_right_shape(tmp_path):
    assert fuse.read_fused(write(tmp_path / "r.txt", "A.\n\nB.\n"), 2) == ["A.", "B."]


@pytest.mark.parametrize("text", ["A.\n\nB.\n\nC.", "```\nA.\n\nB.\n```"])
def test_read_fused_rejects_a_broken_contract(tmp_path, text):
    with pytest.raises(fuse.FuseError):
        fuse.read_fused(write(tmp_path / "r.txt", text), 2)


def test_read_fused_rejects_a_missing_file(tmp_path):
    with pytest.raises(fuse.FuseError):
        fuse.read_fused(tmp_path / "missing.txt", 2)


def test_fuse_runs_claude_and_returns_paragraphs(tmp_path):
    make_job(tmp_path)
    paras = fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", FAKE_CLAUDE], timeout=60)
    assert paras == ["One.", "Two."]
    assert (tmp_path / "chunk_01" / "round-1.txt").exists()


def test_claude_failure_raises(tmp_path):
    with pytest.raises(fuse.FuseError, match="exited 3"):
        fuse.run_claude("hi", [sys.executable, "-c", "import sys; sys.exit(3)"], 60)


def test_revise_prompt_carries_the_scores():
    text = fuse.render("revise", original="o", n_paras=2, copies="c", log="l", out="x",
                       round=3, prev=2, prev_score=80, best=1, best_score=85)
    assert "Round 2 (c/round-2.txt) scored 80% human" in text
    assert "round 1 at 85%" in text


def test_a_stale_round_file_is_not_accepted(tmp_path):
    make_job(tmp_path)
    write(tmp_path / "chunk_01" / "round-1.txt", "Old.\n\nText.\n")
    with pytest.raises(fuse.FuseError, match="was not written"):
        fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", "pass"], timeout=60)


def test_claude_timeout_raises_fuse_error():
    with pytest.raises(fuse.FuseError, match="timed out"):
        fuse.run_claude("hi", [sys.executable, "-c", "import time; time.sleep(10)"], 1)


def test_missing_claude_binary_raises_fuse_error():
    with pytest.raises(fuse.FuseError, match="could not start"):
        fuse.run_claude("hi", ["no-such-claude-binary-xyz"], 10)


def test_round_two_prompt_carries_previous_and_best_scores(tmp_path):
    make_job(tmp_path)
    fuse.fuse(tmp_path, "chunk_01", 2, 2, {1: 80}, cmd=[sys.executable, "-c", FAKE_RECORDING_CLAUDE], timeout=60)
    prompt = (tmp_path / "chunk_01" / "seen.prompt").read_text(encoding="utf-8")
    assert "scored 80% human" in prompt
    assert "round 1 at 80%" in prompt


def test_a_rejected_round_file_is_moved_aside(tmp_path):
    make_job(tmp_path)
    three = "import re,sys\nout=re.search(r'Output file: (.+)', sys.stdin.read()).group(1).strip()\nopen(out,'w').write('A.\\n\\nB.\\n\\nC.')"
    with pytest.raises(fuse.FuseError):
        fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", three], timeout=60)
    assert (tmp_path / "chunk_01" / "round-1.rejected.txt").exists()
    assert not (tmp_path / "chunk_01" / "round-1.txt").exists()


def test_prompt_paths_are_absolute_posix_even_for_a_relative_job(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    make_job(tmp_path / "job")
    fuse.fuse(Path("job"), "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", FAKE_RECORDING_CLAUDE], timeout=60)
    prompt = (tmp_path / "job" / "chunk_01" / "seen.prompt").read_text(encoding="utf-8")
    assert "\\" not in prompt
    assert (tmp_path / "job" / "chunks" / "chunk_01.txt").resolve().as_posix() in prompt


def test_fuse_prompt_quotes_paths_so_spaces_survive():
    text = fuse.render("fuse", original="/a b/c.txt", n_paras=2, copies="/a b/ch",
                       log="/a b/ch/log.md", out="/a b/ch/round-1.txt", terms="/a b/terms.txt")
    assert '"/a b/c.txt"' in text
    assert '"/a b/ch"/v*.json' in text


LAUNCHER = r'''
import subprocess, sys, time
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
time.sleep(60)
'''


def test_timeout_kills_the_whole_process_tree():
    # On Windows `claude` is a .cmd launcher that starts node. If only the launcher
    # dies, node keeps the output pipes open and the worker hangs for good.
    start = time.monotonic()
    with pytest.raises(fuse.FuseError, match="timed out"):
        fuse.run_claude("hi", [sys.executable, "-c", LAUNCHER], 2)
    assert time.monotonic() - start < 20


def test_allowlist_has_no_open_python():
    assert "Bash(python:*)" not in fuse.ALLOWED
    bash = [a for a in fuse.ALLOWED if a.startswith("Bash(")]
    assert bash and all(".claude/skills/stealth-humanizer/scripts/" in a for a in bash)


def test_every_prompt_command_is_allowed():
    prefixes = [a[len("Bash("):-len(":*)")] for a in fuse.ALLOWED if a.startswith("Bash(")]
    for name in ("fuse", "revise"):
        text = (fuse.PROMPTS / f"{name}.md").read_text(encoding="utf-8")
        for line in text.splitlines():
            m = re.match(r"\s*(?:\d+\.\s*)?(python\s.+)", line)
            if m:
                assert any(m.group(1).startswith(p + " ") for p in prefixes), line


ECHO_ARGV = "import json, sys; print(json.dumps(sys.argv[1:]))"


def test_command_denies_code_edits_and_secret_reads():
    import json
    argv = json.loads(fuse.run_claude("hi", [sys.executable, "-c", ECHO_ARGV, "--"], 30))
    i = argv.index("--disallowedTools")
    assert argv[i + 1:i + 1 + len(fuse.DENIED)] == fuse.DENIED
    assert argv.index("--allowedTools") < i
    # The whole project folder: no planted tomllib.py, conftest.py or .git/hooks/*.
    from worker import ROOT
    for rule in (f"Edit({fuse.rule_path(ROOT)}/**)", "Read(~/.humanizer/**)"):
        assert rule in fuse.DENIED


def test_every_denied_rule_is_well_formed():
    for rule in fuse.DENIED:
        assert re.fullmatch(r"(Edit|Read)\((//|~/)?[\w.\-/*]+\)", rule), rule


FAKE_ENV_CLAUDE = r'''
import json, os, re, sys
prompt = sys.stdin.read()
out = re.search(r"Output file: (.+)", prompt).group(1).strip()
open(os.path.join(os.path.dirname(out), "seen.env"), "w", encoding="utf-8").write(json.dumps(dict(os.environ)))
open(out, "w", encoding="utf-8").write("One.\n\nTwo.\n")
'''


def test_claude_runs_with_the_scripts_jailed_to_the_job(tmp_path):
    import json
    make_job(tmp_path)
    fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", FAKE_ENV_CLAUDE], timeout=60)
    env = json.loads((tmp_path / "chunk_01" / "seen.env").read_text(encoding="utf-8"))
    assert env["STEALTH_JAIL"] == str(tmp_path.resolve())
    assert env.get("PATH")  # the rest of the environment is kept


def _cfg(tmp_path):
    return {"secret_key_file": str(tmp_path / "keys" / "supabase_secret_key"),
            "browser_profile": str(tmp_path / "sw-profile")}


def test_denied_adds_the_worker_secrets_from_the_config(tmp_path):
    rules = fuse.denied(_cfg(tmp_path))
    key = fuse.rule_path(tmp_path / "keys" / "supabase_secret_key")
    assert rules[:len(fuse.DENIED)] == fuse.DENIED
    for tool in ("Read", "Edit"):
        assert f"{tool}({key})" in rules
        assert f"{tool}({fuse.rule_path(tmp_path / 'sw-profile')}/**)" in rules
        assert f"{tool}(~/.claude/**)" in rules
        assert f"{tool}(~/.ssh/**)" in rules
    for rule in rules:
        assert re.fullmatch(r"(Edit|Read)\((//|~/)?[\w.\-/*]+\)", rule), rule


@pytest.mark.skipif(sys.platform != "win32", reason="drive letters")
def test_rule_path_uses_claude_codes_absolute_form_on_windows():
    assert fuse.rule_path(r"C:\Users\x") == "//c/Users/x"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX paths")
def test_rule_path_uses_claude_codes_absolute_form_on_posix():
    assert fuse.rule_path("/home/x") == "//home/x"


FAKE_ARGV_CLAUDE = r'''
import json, os, re, sys
prompt = sys.stdin.read()
out = re.search(r"Output file: (.+)", prompt).group(1).strip()
open(os.path.join(os.path.dirname(out), "seen.argv"), "w", encoding="utf-8").write(json.dumps(sys.argv[1:]))
open(out, "w", encoding="utf-8").write("One.\n\nTwo.\n")
'''


def _argv(job, deny):
    make_job(job)
    fuse.fuse(job, "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", FAKE_ARGV_CLAUDE], timeout=60, deny=deny)
    import json
    return json.loads((job / "chunk_01" / "seen.argv").read_text(encoding="utf-8"))


def test_fuse_passes_the_deny_rules_and_adds_a_job_folder_outside_the_project(tmp_path):
    deny = fuse.denied(_cfg(tmp_path))
    argv = _argv(tmp_path / "job", deny)
    i = argv.index("--disallowedTools")
    assert argv[i + 1:i + 1 + len(deny)] == deny
    j = argv.index("--add-dir")
    assert argv[j + 1] == str((tmp_path / "job").resolve())


def test_fuse_refuses_a_job_folder_inside_the_project():
    from worker import ROOT
    with pytest.raises(fuse.FuseError, match="outside the project folder"):
        fuse.fuse(ROOT / "jobs" / "x", "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", "pass"], timeout=60)


def test_denied_blocks_edits_anywhere_in_the_project(tmp_path):
    from worker import ROOT
    assert f"Edit({fuse.rule_path(ROOT)}/**)" in fuse.denied(_cfg(tmp_path))


# The gate (G5.4, G7.2). Synthetic business text (G2.2).
GATE_ORIGINAL = ("Revenue grew 12% to $5M in the third quarter.\n\n"
                 "The board approved the deal with Northwind for two years.\n")
GATE_COPY = {"text": "Revenue rose 12% to $5M in the third quarter.\n"
                     "The board signed off on the deal with Northwind for two years.", "sentences": []}
GOOD = ("Revenue rose 12% to $5M in the third quarter.\n\n"
        "The board signed off on the deal with Northwind for two years.\n")
BAD = GOOD.replace("Northwind", "Contoso")  # a name in neither the original nor a copy


def engine_writing(text):
    """A fake engine that writes `text` to the prompt's output file."""
    script = ("import re, sys\n"
              "out = re.search(r'Output file: (.+)', sys.stdin.read()).group(1).strip()\n"
              f"open(out, 'w', encoding='utf-8').write({text!r})\n")
    return [sys.executable, "-c", script]


def test_a_gate_failure_is_never_scored(tmp_path):
    from worker import pipeline
    from worker.tests.test_pipeline import FakeSW
    job = make_job(tmp_path, GATE_ORIGINAL, [GATE_COPY])
    sw = FakeSW(job, [95])
    fuse_fn = partial(fuse.fuse, cmd=engine_writing(BAD), timeout=60)
    with pytest.raises(fuse.GateError):
        pipeline._rounds(job, "chunk_01", 2, sw, fuse_fn, dict(max_rounds=3, target_human=90))
    assert [c for c in sw.calls if c[0] == "check"] == []
    folder = job / "chunk_01"
    assert (folder / "round-1.rejected.txt").read_text(encoding="utf-8") == BAD
    assert not (folder / "round-1.txt").exists()
    report = json.loads((folder / "round-1.gate.json").read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert [e["rule"] for e in report["errors"]] == ["new_name"]


def test_a_gate_error_is_a_fuse_error_and_names_no_sentence(tmp_path):
    job = make_job(tmp_path, GATE_ORIGINAL, [GATE_COPY])
    with pytest.raises(fuse.FuseError) as err:
        fuse.fuse(job, "chunk_01", 2, 1, {}, cmd=engine_writing(BAD), timeout=60)
    assert "new_name" in str(err.value)
    assert "signed off" not in str(err.value)


def test_a_passing_round_is_kept_with_its_gate_report(tmp_path):
    job = make_job(tmp_path, GATE_ORIGINAL, [GATE_COPY])
    paras = fuse.fuse(job, "chunk_01", 2, 1, {}, cmd=engine_writing(GOOD), timeout=60)
    assert paras == GOOD.strip().split("\n\n")
    folder = job / "chunk_01"
    assert fuse.read_fused(folder / "round-1.txt", 2) == paras
    assert not (folder / "round-1.draft.txt").exists()
    assert json.loads((folder / "round-1.gate.json").read_text(encoding="utf-8"))["ok"] is True


def test_only_gated_text_becomes_the_round_file(tmp_path):
    # The engine writes a draft. A crash before the gate leaves no round-N.txt, so the
    # pipeline fuses again instead of scanning unchecked text.
    job = make_job(tmp_path)
    fuse.fuse(job, "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", FAKE_RECORDING_CLAUDE], timeout=60)
    prompt = (job / "chunk_01" / "seen.prompt").read_text(encoding="utf-8")
    assert "Output file: " + (job / "chunk_01" / "round-1.draft.txt").resolve().as_posix() in prompt
