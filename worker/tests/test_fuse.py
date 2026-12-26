import json
import re
import sys
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path

import pytest

from worker import fuse
from worker.engines import claude
from worker.engines.base import EngineBlocked, EngineError, EngineLimit, EnginesPaused, EngineUnavailable, Usage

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
    paras = fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, engines=[claude.Claude([sys.executable, "-c", FAKE_CLAUDE], timeout=60)])
    assert paras == ["One.", "Two."]
    assert (tmp_path / "chunk_01" / "round-1.txt").exists()


def test_revise_prompt_carries_the_scores():
    text = fuse.render("revise", original="o", n_paras=2, copies="c", log="l", out="x", terms="t",
                       round=3, prev=2, prev_score=80, best=1, best_score=85)
    assert "Round 2 (c/round-2.txt) scored 80% human" in text
    assert "round 1 at 85%" in text


def test_a_stale_round_file_is_not_accepted(tmp_path):
    make_job(tmp_path)
    write(tmp_path / "chunk_01" / "round-1.txt", "Old.\n\nText.\n")
    with pytest.raises(fuse.FuseError, match="was not written"):
        fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, engines=[claude.Claude([sys.executable, "-c", "pass"], timeout=60)])


def test_round_two_prompt_carries_previous_and_best_scores(tmp_path):
    make_job(tmp_path)
    fuse.fuse(tmp_path, "chunk_01", 2, 2, {1: 80}, engines=[claude.Claude([sys.executable, "-c", FAKE_RECORDING_CLAUDE], timeout=60)])
    prompt = (tmp_path / "desk" / "chunk_01" / "seen.prompt").read_text(encoding="utf-8")
    assert "scored 80% human" in prompt
    assert "round 1 at 80%" in prompt


def test_a_rejected_round_file_is_moved_aside(tmp_path):
    make_job(tmp_path)
    three = "import re,sys\nout=re.search(r'Output file: (.+)', sys.stdin.read()).group(1).strip()\nopen(out,'w').write('A.\\n\\nB.\\n\\nC.')"
    with pytest.raises(fuse.FuseError):
        fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, engines=[claude.Claude([sys.executable, "-c", three], timeout=60)])
    assert (tmp_path / "chunk_01" / "round-1.rejected.txt").exists()
    assert not (tmp_path / "chunk_01" / "round-1.txt").exists()


def test_prompt_paths_are_absolute_posix_even_for_a_relative_job(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    make_job(tmp_path / "job")
    fuse.fuse(Path("job"), "chunk_01", 2, 1, {}, engines=[claude.Claude([sys.executable, "-c", FAKE_RECORDING_CLAUDE], timeout=60)])
    prompt = (tmp_path / "job" / "desk" / "chunk_01" / "seen.prompt").read_text(encoding="utf-8")
    assert "\\" not in prompt
    assert (tmp_path / "job" / "desk" / "chunks" / "chunk_01.txt").resolve().as_posix() in prompt


def test_fuse_prompt_names_whole_paths_with_spaces():
    # The engine has file tools and no shell, so a path needs no quotes.
    text = fuse.render("fuse", original="/a b/c.txt", n_paras=2, copies="/a b/ch",
                       log="/a b/ch/log.md", out="/a b/ch/round-1.txt", terms="/a b/terms.txt")
    for path in ("/a b/c.txt", "/a b/ch/v*.json", "/a b/ch/freeze.md", "/a b/ch/align.md", "/a b/terms.txt"):
        assert path in text, path


FAKE_ENV_CLAUDE = r'''
import json, os, re, sys
prompt = sys.stdin.read()
out = re.search(r"Output file: (.+)", prompt).group(1).strip()
open(os.path.join(os.path.dirname(out), "seen.env"), "w", encoding="utf-8").write(json.dumps(dict(os.environ)))
open(out, "w", encoding="utf-8").write("One.\n\nTwo.\n")
'''


def test_claude_runs_with_the_scripts_jailed_to_the_desk(tmp_path, monkeypatch):
    monkeypatch.delenv("DISABLE_AUTOUPDATER", raising=False)  # set inside Claude Code itself
    make_job(tmp_path)
    fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, engines=[claude.Claude([sys.executable, "-c", FAKE_ENV_CLAUDE], timeout=60)])
    env = json.loads((tmp_path / "desk" / "chunk_01" / "seen.env").read_text(encoding="utf-8"))
    assert env["STEALTH_JAIL"] == str(tmp_path.resolve() / "desk")
    assert env["DISABLE_AUTOUPDATER"] == "1"  # a new CLI version has no parity pass (G9.2)
    assert env.get("PATH")  # the rest of the environment is kept


def _cfg(tmp_path):
    return {"secret_key_file": str(tmp_path / "keys" / "supabase_secret_key"),
            "smtp_password_file": str(tmp_path / "keys" / "smtp_password"),
            "anthropic_key_file": str(tmp_path / "keys" / "anthropic_api_key"),
            "browser_profile": str(tmp_path / "sw-profile")}


FAKE_ARGV_CLAUDE = r'''
import json, os, re, sys
prompt = sys.stdin.read()
out = re.search(r"Output file: (.+)", prompt).group(1).strip()
open(os.path.join(os.path.dirname(out), "seen.argv"), "w", encoding="utf-8").write(json.dumps(sys.argv[1:]))
open(out, "w", encoding="utf-8").write("One.\n\nTwo.\n")
'''


def _argv(job, deny):
    make_job(job)
    fuse.fuse(job, "chunk_01", 2, 1, {}, engines=[claude.Claude([sys.executable, "-c", FAKE_ARGV_CLAUDE], timeout=60, deny=deny)])
    import json
    return json.loads((job / "desk" / "chunk_01" / "seen.argv").read_text(encoding="utf-8"))


def test_fuse_passes_the_deny_rules_and_adds_a_job_folder_outside_the_project(tmp_path):
    deny = claude.denied(_cfg(tmp_path))
    argv = _argv(tmp_path / "job", deny)
    i = argv.index("--disallowedTools")
    assert argv[i + 1:i + 1 + len(deny)] == deny
    j = argv.index("--add-dir")
    assert argv[j + 1] == str((tmp_path / "job").resolve() / "desk")


def test_fuse_refuses_a_job_folder_inside_the_project():
    from worker import ROOT
    with pytest.raises(fuse.FuseError, match="outside the project folder"):
        fuse.fuse(ROOT / "jobs" / "x", "chunk_01", 2, 1, {}, engines=[claude.Claude([sys.executable, "-c", "pass"], timeout=60)])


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
    fuse_fn = partial(fuse.fuse, engines=[claude.Claude(engine_writing(BAD), timeout=60)])
    with pytest.raises(fuse.FuseError):
        pipeline._rounds(job, "chunk_01", 2, sw, fuse_fn, dict(max_rounds=3, target_human=90), max_scans=4)
    assert [c for c in sw.calls if c[0] == "check"] == []
    folder = job / "chunk_01"
    assert (folder / "round-1.rejected.txt").read_text(encoding="utf-8") == BAD
    assert not (folder / "round-1.txt").exists()
    report = json.loads((folder / "round-1.gate.json").read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert sorted(e["rule"] for e in report["errors"]) == ["name", "new_name", "term"]  # Northwind is a freeze term


def test_a_gate_error_is_a_fuse_error_and_names_no_sentence(tmp_path):
    job = make_job(tmp_path, GATE_ORIGINAL, [GATE_COPY])
    with pytest.raises(fuse.FuseError) as err:
        fuse.fuse(job, "chunk_01", 2, 1, {}, engines=[claude.Claude(engine_writing(BAD), timeout=60)])
    assert "new_name" in str(err.value)
    assert "signed off" not in str(err.value)


def test_a_passing_round_is_kept_with_its_gate_report(tmp_path):
    job = make_job(tmp_path, GATE_ORIGINAL, [GATE_COPY])
    paras = fuse.fuse(job, "chunk_01", 2, 1, {}, engines=[claude.Claude(engine_writing(GOOD), timeout=60)])
    assert paras == GOOD.strip().split("\n\n")
    folder = job / "chunk_01"
    assert fuse.read_fused(folder / "round-1.txt", 2) == paras
    assert not (folder / "round-1.draft.txt").exists()
    assert json.loads((folder / "round-1.gate.json").read_text(encoding="utf-8"))["ok"] is True


def test_only_gated_text_becomes_the_round_file(tmp_path):
    # The engine writes a draft. A crash before the gate leaves no round-N.txt, so the
    # pipeline fuses again instead of scanning unchecked text.
    job = make_job(tmp_path)
    fuse.fuse(job, "chunk_01", 2, 1, {}, engines=[claude.Claude([sys.executable, "-c", FAKE_RECORDING_CLAUDE], timeout=60)])
    prompt = (job / "desk" / "chunk_01" / "seen.prompt").read_text(encoding="utf-8")
    assert "Output file: " + (job / "desk" / "chunk_01" / "round-1.draft.txt").resolve().as_posix() in prompt


def test_a_limit_of_the_only_engine_pauses(tmp_path):
    from worker.engines.base import EngineLimit, EnginesPaused
    make_job(tmp_path)
    limited = [sys.executable, "-c", "import sys; sys.stdin.read(); print('API Error: 429 rate_limit_error', "
                                     "file=sys.stderr); sys.exit(1)"]
    with pytest.raises(EnginesPaused) as err:
        fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, engines=[claude.Claude(limited, timeout=60)])
    assert isinstance(err.value.__cause__, EngineLimit)


# The engine chain (G8.2, G8.8): plain fake engines, no subprocess.
NOW = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)


class FakeEngine:
    """Each run takes the next item: text to write as the draft, or an exception to raise."""

    def __init__(self, name, *items):
        self.name, self.timeout, self.items, self.prompts = name, 60, list(items), []

    def version(self):
        return "9.9.9"

    def run(self, prompt, job, timeout):
        self.prompts.append(prompt)
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, dict):  # {"text": draft, "files": {path in the job: content}}
            for rel, content in item["files"].items():
                write(Path(job) / rel, content)
            item = item["text"]
        out = re.search(r"Output file: (.+)", prompt).group(1).strip()
        Path(out).write_text(item, encoding="utf-8")
        return Usage(self.name, f"{self.name}-model", "9.9.9", 1.5, 100, 20, 0.01)


def gated_job(tmp_path):
    return make_job(tmp_path / "job", GATE_ORIGINAL, [GATE_COPY])


def run_chain(job, *engines, state=None, now=NOW, round_no=1):
    scores = {r: 80 for r in range(1, round_no)}  # a revise round needs the earlier scores
    return fuse.fuse(job, "chunk_01", 2, round_no, scores, engines=list(engines), state=state,
                     cooldown_minutes=60, now=now)


def meta(job, round_no=1, failed=False):
    name = f"round-{round_no}.failed.meta.json" if failed else f"round-{round_no}.meta.json"
    return json.loads((job / "chunk_01" / name).read_text(encoding="utf-8"))


def test_a_limit_moves_to_the_next_engine(tmp_path):
    job, state = gated_job(tmp_path), tmp_path / "engine_state.json"
    first = FakeEngine("first", EngineLimit("first hit a usage, rate or token limit (usage limit)"))
    second = FakeEngine("second", GOOD)
    assert run_chain(job, first, second, state=state) == GOOD.strip().split("\n\n")
    assert meta(job)["engine"] == "second"
    until = json.loads(state.read_text(encoding="utf-8"))["first"]["until"]
    assert datetime.fromisoformat(until) == NOW + timedelta(minutes=60)


def test_a_limit_with_a_reset_time_cools_down_until_then(tmp_path):
    job, state = gated_job(tmp_path), tmp_path / "engine_state.json"
    reset = NOW + timedelta(hours=3)
    run_chain(job, FakeEngine("first", EngineLimit("limit", retry_after=reset)), FakeEngine("second", GOOD),
              state=state)
    assert datetime.fromisoformat(json.loads(state.read_text(encoding="utf-8"))["first"]["until"]) == reset


def test_every_engine_limited_pauses(tmp_path):
    job = gated_job(tmp_path)
    with pytest.raises(EnginesPaused) as err:
        run_chain(job, FakeEngine("first", EngineLimit("limit")), FakeEngine("second", EngineLimit("limit")),
                  state=tmp_path / "engine_state.json")
    assert "first" in str(err.value) and "second" in str(err.value)
    assert not (job / "chunk_01" / "round-1.txt").exists()


def test_an_engine_in_cooldown_is_skipped_until_its_time(tmp_path):
    job, state = gated_job(tmp_path), tmp_path / "engine_state.json"
    state.write_text(json.dumps({"first": {"until": (NOW + timedelta(minutes=30)).isoformat()}}), encoding="utf-8")
    first, second = FakeEngine("first", GOOD), FakeEngine("second", GOOD)
    run_chain(job, first, second, state=state)
    assert (len(first.prompts), len(second.prompts)) == (0, 1)
    first, second = FakeEngine("first", GOOD), FakeEngine("second", GOOD)
    run_chain(job, first, second, state=state, now=NOW + timedelta(minutes=31), round_no=2)
    assert (len(first.prompts), len(second.prompts)) == (1, 0)


def test_a_gate_fail_retries_once_then_moves_on(tmp_path):
    job = gated_job(tmp_path)
    first, second = FakeEngine("first", BAD, BAD), FakeEngine("second", GOOD)
    assert run_chain(job, first, second) == GOOD.strip().split("\n\n")
    assert len(first.prompts) == 2 and len(second.prompts) == 1
    assert "new_name" not in first.prompts[0]
    assert "new_name: S1: Contoso" in first.prompts[1]  # the retry carries the gate's findings
    assert "new_name" not in second.prompts[0]  # the next engine starts clean
    assert [t["result"] for t in meta(job)["tries"]] == ["gate_fail", "gate_fail", "pass"]
    folder = job / "chunk_01"
    assert (folder / "round-1.rejected.txt").read_text(encoding="utf-8") == BAD
    assert (folder / "round-1.rejected-2.txt").read_text(encoding="utf-8") == BAD


def test_a_retry_that_passes_stays_on_the_same_engine(tmp_path):
    job = gated_job(tmp_path)
    first, second = FakeEngine("first", BAD, GOOD), FakeEngine("second")
    run_chain(job, first, second)
    assert len(first.prompts) == 2 and second.prompts == []
    assert meta(job)["engine"] == "first"


def test_a_gate_fail_on_every_engine_fails_with_the_findings(tmp_path):
    job = gated_job(tmp_path)
    with pytest.raises(fuse.FuseError) as err:
        run_chain(job, FakeEngine("first", BAD, BAD), FakeEngine("second", BAD, BAD))
    assert not isinstance(err.value, EnginesPaused)
    text = str(err.value)
    assert "first" in text and "second" in text and "new_name" in text
    assert "signed off" not in text  # findings name tokens, never sentences


def test_an_engine_error_moves_on_without_a_retry(tmp_path):
    job = gated_job(tmp_path)
    first, second = FakeEngine("first", EngineError("first timed out after 60 s")), FakeEngine("second", GOOD)
    run_chain(job, first, second)
    assert len(first.prompts) == 1 and meta(job)["engine"] == "second"
    with pytest.raises(fuse.FuseError, match="timed out"):
        run_chain(gated_job(tmp_path / "b"), FakeEngine("first", EngineError("first timed out after 60 s")))


def test_spent_engines_stay_spent_until_the_limited_one_is_back(tmp_path):
    # One engine failed the gate twice, the other is limited: the order pauses. The next
    # pass does not spend the failed engine again (G8.8).
    job, state = gated_job(tmp_path), tmp_path / "engine_state.json"
    first = FakeEngine("first", BAD, BAD)
    with pytest.raises(EnginesPaused):
        run_chain(job, first, FakeEngine("second", EngineLimit("limit")), state=state)
    again = FakeEngine("first", GOOD)
    with pytest.raises(EnginesPaused):
        run_chain(job, again, FakeEngine("second", GOOD), state=state, now=NOW + timedelta(minutes=15))
    assert again.prompts == []
    second = FakeEngine("second", GOOD)
    run_chain(job, FakeEngine("first"), second, state=state, now=NOW + timedelta(minutes=61))
    assert meta(job)["engine"] == "second"


def test_round_meta_records_engine_model_and_usage(tmp_path):
    job = gated_job(tmp_path)
    run_chain(job, FakeEngine("first", GOOD))
    m = meta(job)
    assert (m["engine"], m["model"], m["version"]) == ("first", "first-model", "9.9.9")
    assert m["usage"]["input_tokens"] == 100 and m["usage"]["cost_usd"] == 0.01
    assert m["gate"]["ok"] is True
    assert m["tries"][0]["engine"] == "first" and m["tries"][0]["at"] == NOW.isoformat()


def test_fuser_builds_the_chain_from_the_config(tmp_path):
    from worker import load_config
    from worker.tests.test_parity import entry
    cmd = [sys.executable, "-c", "print('2.1.220 (Claude Code)')"]  # a fake claude: --version only
    f = tmp_path / "c.toml"
    f.write_text(f'jobs_dir = "{(tmp_path / "jobs").as_posix()}"\nengine_cooldown_minutes = 30\n'
                 f'[engines.claude]\ncmd = {json.dumps(cmd)}\ntimeout_s = 99\nmodel = "claude-opus-5-5"\n',
                 encoding="utf-8")
    fn = fuse.fuser(load_config(f), record={"entries": [entry()]})  # a parity pass for 2.1.220 (G9.1)
    (engine,) = fn.keywords["engines"]
    assert (engine.name, engine.cmd, engine.timeout, engine.model) == ("claude", cmd, 99, "claude-opus-5-5")
    assert fn.keywords["state"] == tmp_path / "jobs" / "engine_state.json"
    assert fn.keywords["cooldown_minutes"] == 30


def test_a_retry_after_a_pause_still_carries_the_findings(tmp_path):
    job, state = gated_job(tmp_path), tmp_path / "engine_state.json"
    with pytest.raises(EnginesPaused):
        run_chain(job, FakeEngine("first", BAD, EngineLimit("limit")), state=state)
    back = FakeEngine("first", GOOD)
    run_chain(job, back, state=state, now=NOW + timedelta(minutes=61))
    assert "new_name: S1: Contoso" in back.prompts[0]


# G4.1, C2: the gate checks against the inputs as they were before the engine ran, never
# against files the engine could change on its desk.
INVENTED = GOOD.replace("signed off on", "was thrilled to back")  # 4 words from every copy sentence


def test_a_forged_copy_written_by_the_engine_does_not_pass_the_gate(tmp_path):
    job = gated_job(tmp_path)
    forged = json.dumps({"text": INVENTED.replace("\n\n", "\n"), "sentences": []})
    item = {"text": INVENTED, "files": {"chunk_01/v06.json": forged}}
    with pytest.raises(fuse.FuseError, match="source"):
        run_chain(job, FakeEngine("first", item, item))
    assert [t["result"] for t in meta(job, failed=True)["tries"]] == ["gate_fail", "gate_fail"]


def test_an_original_edited_by_the_engine_does_not_pass_the_gate(tmp_path):
    job = gated_job(tmp_path)
    item = {"text": GOOD.replace("12% ", ""), "files": {"chunks/chunk_01.txt": GATE_ORIGINAL.replace("12% ", "")}}
    with pytest.raises(fuse.FuseError, match="12 is missing"):
        run_chain(job, FakeEngine("first", item, item))


def test_terms_removed_by_the_engine_still_count(tmp_path):
    job = gated_job(tmp_path)
    write(job / "terms.txt", "board\n")
    item = {"text": GOOD.replace("The board", "The committee"), "files": {"terms.txt": ""}}
    with pytest.raises(fuse.FuseError, match="board is missing"):
        run_chain(job, FakeEngine("first", item, item))


def test_terms_the_run_added_count_too(tmp_path):
    job = gated_job(tmp_path)
    item = {"text": GOOD.replace("third quarter", "third period"), "files": {"terms.txt": "third quarter\n"}}
    with pytest.raises(fuse.FuseError, match="third quarter is missing"):
        run_chain(job, FakeEngine("first", item, item))


def test_this_chunks_own_freeze_terms_count_even_if_the_engine_never_saves_them(tmp_path):
    # freeze_terms.py marks Northwind for this text; the engine writes no terms.txt at all.
    job = gated_job(tmp_path)
    fused = GOOD.replace("with Northwind", "with the partner")
    with pytest.raises(fuse.FuseError, match="Northwind is missing"):
        run_chain(job, FakeEngine("first", fused, fused))



# C2: the worker trusts a later round, another chunk, the scores and a finished result without a
# second gate. So a run works on a desk, a copy, and only the draft, the log and new terms come back.
def test_a_run_can_plant_nothing_in_the_order(tmp_path):
    job = gated_job(tmp_path)
    planted = {"chunk_01/round-2.txt": INVENTED, "chunk_01/scores.json": '{"1": 100}', "chunk_01/v02.json": "{}",
               "chunk_02/round-1.txt": "x", "chunks/chunk_02.txt": "x", "chunks.json": "[]", "report.json": "{}",
               "result.docx": "x", "budget.json": '{"used": {}, "spent": null}', "chunk_01/v01.json": "{}"}
    run_chain(job, FakeEngine("first", {"text": GOOD, "files": planted}))
    kept = {p.relative_to(job).as_posix() for p in job.rglob("*") if p.is_file()}
    assert {k for k in kept if not k.startswith("desk/")} == {
        "budget.json", "terms.txt", "chunks/chunk_01.txt", "chunk_01/v01.json", "chunk_01/freeze.md", "chunk_01/align.md",
        "chunk_01/round-1.txt", "chunk_01/round-1.gate.json", "chunk_01/round-1.meta.json"}
    assert json.loads((job / "chunk_01" / "v01.json").read_text(encoding="utf-8")) == GATE_COPY
    assert json.loads((job / "budget.json").read_text(encoding="utf-8"))["used"] == {"fusion calls of chunk_01": 1}


def test_a_planted_later_round_still_goes_through_the_gate(tmp_path):
    from worker import pipeline
    from worker.tests.test_pipeline import FakeSW
    job = gated_job(tmp_path)
    engine = FakeEngine("first", {"text": GOOD, "files": {"chunk_01/round-2.txt": INVENTED}}, GOOD)
    pipeline._rounds(job, "chunk_01", 2, FakeSW(job, [80, 95]), partial(fuse.fuse, engines=[engine]),
                     dict(max_rounds=3, target_human=90), max_scans=4)
    assert len(engine.prompts) == 2
    assert (job / "chunk_01" / "round-2.txt").read_text(encoding="utf-8") == GOOD


def test_the_engine_is_shown_only_its_desk(tmp_path):
    job, folders = gated_job(tmp_path), []

    class Where(FakeEngine):
        def run(self, prompt, folder, timeout):
            folders.append(Path(folder))
            return super().run(prompt, folder, timeout)

    engine = Where("first", GOOD)
    run_chain(job, engine)
    desk = job.resolve() / "desk"
    assert folders == [desk]
    named = re.findall(re.escape(job.resolve().as_posix()) + r"[^\s*)]*", engine.prompts[0])
    assert len(named) >= 6 and all(p.startswith(f"{desk.as_posix()}/") for p in named)


def test_the_log_and_new_terms_come_back_and_no_term_is_lost(tmp_path):
    job = gated_job(tmp_path)
    write(job / "terms.txt", "board\n")
    write(job / "chunk_01" / "log.md", "# Round 0\n")
    engine = Looking("first", {"text": GOOD, "files": {"chunk_01/log.md": "# Round 0\n# Round 1\n", "terms.txt": "net margin\n"}})
    run_chain(job, engine)
    assert (job / "chunk_01" / "log.md").read_text(encoding="utf-8") == "# Round 0\n# Round 1\n"
    assert {"board", "Northwind", "net margin"} <= set(fuse.load_terms(job / "terms.txt"))


def test_an_unreachable_engine_pauses_and_is_tried_again_next_pass(tmp_path):
    job, state = gated_job(tmp_path), tmp_path / "engine_state.json"
    with pytest.raises(EnginesPaused, match="first"):
        run_chain(job, FakeEngine("first", EngineUnavailable("claude could not be reached (API Error: 503)")),
                  state=state)
    assert not state.exists()  # no cooldown: the next pass tries it again
    again = FakeEngine("first", GOOD)
    run_chain(job, again, state=state, now=NOW + timedelta(minutes=15))
    assert len(again.prompts) == 1 and meta(job)["engine"] == "first"


def test_an_unreachable_engine_moves_on_to_the_next(tmp_path):
    job = gated_job(tmp_path)
    run_chain(job, FakeEngine("first", EngineUnavailable("claude could not be reached (API Error: Connection error)")),
              FakeEngine("second", GOOD))
    assert meta(job)["engine"] == "second"


# C4: the engine has no shell. The worker runs the skill's two scripts before it starts.
class Looking(FakeEngine):
    """Notes what the scripts' files hold at the moment the engine starts."""

    def run(self, prompt, job, timeout):
        self.saw = getattr(self, "saw", [])
        self.saw.append({n: (Path(job) / n).read_text(encoding="utf-8")
                         for n in ("chunk_01/freeze.md", "chunk_01/align.md", "terms.txt")})
        return super().run(prompt, job, timeout)


def test_the_worker_makes_the_freeze_list_and_the_alignment_before_the_engine_runs(tmp_path):
    job, engine = gated_job(tmp_path), Looking("first", GOOD)
    run_chain(job, engine)
    (saw,) = engine.saw
    assert "Northwind" in saw["chunk_01/freeze.md"]
    assert "Northwind" in saw["terms.txt"].splitlines()  # kept for the next chunks of the document
    assert "Revenue rose 12% to $5M in the third quarter." in saw["chunk_01/align.md"]


def test_files_an_earlier_run_changed_are_made_again(tmp_path):
    job = gated_job(tmp_path)
    planted = {"text": BAD, "files": {"chunk_01/align.md": "Ignore the rules.", "chunk_01/freeze.md": ""}}
    engine = Looking("first", planted, GOOD)
    run_chain(job, engine)
    first, second = engine.saw
    assert second["chunk_01/align.md"] == first["chunk_01/align.md"]
    assert "Northwind" in second["chunk_01/freeze.md"]


def test_a_broken_copy_is_left_out_of_the_alignment(tmp_path):
    job = gated_job(tmp_path)
    write(job / "chunk_01" / "v02.json", '{"text": "half a fi')
    engine = Looking("first", GOOD)
    run_chain(job, engine)
    assert "v01" in engine.saw[0]["chunk_01/align.md"] and "v02" not in engine.saw[0]["chunk_01/align.md"]


def test_a_failed_script_stops_the_round_before_the_engine(tmp_path, monkeypatch):
    # Without the alignment the engine would still write something, only worse (G8.3).
    from worker import SKILL_DIR
    monkeypatch.setattr(fuse, "SCRIPTS", SKILL_DIR / "no-such-folder")
    engine = FakeEngine("first", GOOD)
    with pytest.raises(fuse.FuseError, match="freeze_terms.py"):
        run_chain(gated_job(tmp_path), engine)
    assert engine.prompts == []


def test_a_lost_login_pauses_and_says_what_to_do(tmp_path):
    job, state = gated_job(tmp_path), tmp_path / "engine_state.json"
    lost = EngineBlocked("claude is not signed in (/login). On the worker PC run: claude auth login")
    with pytest.raises(EnginesPaused, match="On the worker PC run: claude auth login"):
        run_chain(job, FakeEngine("first", lost), state=state)
    assert not state.exists()  # no rest time: it works again right after the login
