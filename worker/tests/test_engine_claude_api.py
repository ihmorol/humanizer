"""The engine that calls the Claude API: its request, its answer on the desk and its version.
All text is made up (G2.2), and no test calls the real API."""
import json
import re
import subprocess
import sys

import pytest

from worker import ROOT, SKILL_DIR, fuse, queue
from worker.engines import claude_api
from worker.engines.base import EngineError, Usage
from worker.tests.fakeclaude import MODEL
from worker.tests.test_fuse import GOOD, FakeEngine, gated_job, meta, run_chain, write

ANSWER = {"paragraphs": GOOD.strip().split("\n\n"), "log": "Base copy v01. S1 v01, S2 v01.",
          "things_to_check": ["The 12% figure", "The name\nNorthwind"], "new_terms": []}


def lay_out(tmp_path, name="fuse", files=(), **extra):
    """The desk and the prompt of a round, made by the worker's own functions."""
    job = gated_job(tmp_path).resolve()
    for path, text in dict(files).items():
        write(job / path, text)
    fuse.aids(job, "chunk_01")
    desk = fuse.lay_out(job, "chunk_01")
    folder, number = desk / "chunk_01", 1 if name == "fuse" else 2
    if name == "revise":
        extra = dict(round=2, prev=1, prev_score=80, best=1, best_score=80) | extra
    prompt = fuse.render(name, original=(desk / "chunks" / "chunk_01.txt").as_posix(), n_paras=2, copies=folder.as_posix(),
                         log=(folder / "log.md").as_posix(), out=(folder / f"round-{number}.draft.txt").as_posix(),
                         terms=(desk / "terms.txt").as_posix(), **extra)
    return desk, prompt


def documents(request):
    """{file name: text} of the documents, in their order."""
    [message] = request["messages"]
    return {d["title"].rsplit("/", 1)[1]: d["source"]["data"] for d in message["content"] if d["type"] == "document"}


# --- The request ---

def test_the_prompt_goes_out_word_for_word_as_the_last_text(tmp_path):
    desk, prompt = lay_out(tmp_path)
    [message] = claude_api.build(prompt, desk, MODEL)["messages"]
    assert message["role"] == "user" and message["content"][-1] == {"type": "text", "text": prompt}  # C6


@pytest.mark.parametrize("name, rules, files", [
    ("fuse", ["SKILL.md", "references/fusion-rules.md"], ["chunk_01.txt", "v01.json", "freeze.md", "terms.txt", "align.md"]),
    ("revise", ["SKILL.md", "references/fusion-rules.md", "references/feedback-loop.md"],
     ["chunk_01.txt", "v01.json", "align.md", "log.md", "freeze.md", "terms.txt", "round-1.txt"])])
def test_every_file_that_the_prompt_names_goes_in_whole(tmp_path, name, rules, files):
    desk, prompt = lay_out(tmp_path, name, {"chunk_01/round-1.txt": GOOD, "chunk_01/log.md": "# round-1\n"})
    if name == "fuse":  # the first round has no log yet
        (desk / "chunk_01" / "log.md").unlink()
    request = claude_api.build(prompt, desk, MODEL)
    note, *skill = [block["text"] for block in request["system"]]
    assert note == claude_api.NOTE
    assert skill == [f"{(SKILL_DIR / r).as_posix()}\n\n{(SKILL_DIR / r).read_text(encoding='utf-8')}" for r in rules]
    sent = documents(request)
    assert list(sent) == files
    for path in desk.rglob("*"):
        if path.name in sent:
            assert sent[path.name] == path.read_text(encoding="utf-8")


def test_no_other_file_goes_out_whatever_a_finding_names(tmp_path):
    """C3. A finding quotes the customer's words, and these can look like a path."""
    secret = write(tmp_path / "home" / "supabase_secret_key", "sb_secret_x")
    desk, prompt = lay_out(tmp_path, files={"chunk_01/round-1.rejected.txt": "A rejected try", "chunk_01/round-1.gate.json": "{}"},
                           gate_findings=f"- paragraph 1, new_name: S1: {secret.as_posix()} {tmp_path.as_posix()}/job/terms.txt")
    request = claude_api.build(prompt, desk, MODEL)
    assert list(documents(request)) == ["chunk_01.txt", "v01.json", "freeze.md", "terms.txt", "align.md"]
    assert "sb_secret_x" not in json.dumps(request) and "A rejected try" not in json.dumps(request)


def test_an_empty_file_is_not_sent(tmp_path):
    desk, prompt = lay_out(tmp_path)
    (desk / "terms.txt").write_text("\n", encoding="utf-8")
    assert "terms.txt" not in documents(claude_api.build(prompt, desk, MODEL))
    assert "is empty" in claude_api.NOTE


def test_a_copy_that_is_not_text_stops_nothing(tmp_path):
    desk, prompt = lay_out(tmp_path)  # the gate leaves such a copy out (load_copies)
    (desk / "chunk_01" / "v02.json").write_bytes(b'{"text": "\xff')
    assert "v02.json" in documents(claude_api.build(prompt, desk, MODEL))


def test_claude_gets_no_tool_and_no_second_model(tmp_path):
    desk, prompt = lay_out(tmp_path)
    request = claude_api.build(prompt, desk, MODEL)
    assert set(request) == {"model", "max_tokens", "system", "messages", "output_config"}  # C2 to C4, G8.3
    assert request["model"] == MODEL and request["output_config"]["effort"] == "high"
    schema = request["output_config"]["format"]["schema"]
    assert schema["required"] == list(schema["properties"]) == list(ANSWER) and schema["additionalProperties"] is False


# --- The answer on the desk ---

def files_of(folder):
    return {p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8") for p in folder.rglob("*") if p.is_file()}


def test_the_answer_becomes_the_draft_and_the_log(tmp_path):
    desk, prompt = lay_out(tmp_path)
    before = files_of(tmp_path)
    claude_api.put_down(ANSWER, prompt, desk)
    new = {name: text for name, text in files_of(tmp_path).items() if before.get(name) != text}
    assert set(new) == {"job/desk/chunk_01/round-1.draft.txt", "job/desk/chunk_01/log.md"}  # C2
    assert new["job/desk/chunk_01/round-1.draft.txt"] == GOOD
    assert ANSWER["log"] in new["job/desk/chunk_01/log.md"]


def test_the_operator_finds_the_things_to_check(tmp_path):
    desk, prompt = lay_out(tmp_path)
    log = desk / "chunk_01" / "log.md"
    claude_api.put_down({**ANSWER, "log": "S1 v01\n\n## Things to check\n- a list of its own"}, prompt, desk)
    assert queue.checks(log) == "- The 12% figure\n- The name Northwind"
    claude_api.put_down({**ANSWER, "things_to_check": [" "]}, prompt, desk)  # not the old list again
    assert queue.checks(log) == "- nothing"


@pytest.mark.parametrize("points, shown", [
    (["Things to check in paragraph 2: the name Northwind"], "\n- in paragraph 2: the name Northwind"),
    (["Things to check"], ""),
    (["**Things to check:** Things to check: Northwind"], "\n- Northwind"),
    (["2. things to check - Northwind"], "\n- - Northwind"),
    (["Also things to check: Northwind"], "\n- Also things to check: Northwind"),
    (["-5% in paragraph 2"], "\n- -5% in paragraph 2")])
def test_a_point_that_looks_like_the_heading_hides_no_other_point(tmp_path, points, shown):
    """G7.4. The operator sees what stands after the last heading."""
    desk, prompt = lay_out(tmp_path)
    claude_api.put_down({**ANSWER, "things_to_check": ["The 12% figure changed", *points]}, prompt, desk)
    assert queue.checks(desk / "chunk_01" / "log.md") == "- The 12% figure changed" + shown


def test_a_list_with_nothing_but_the_heading_says_nothing(tmp_path):
    desk, prompt = lay_out(tmp_path)
    claude_api.put_down({**ANSWER, "things_to_check": ["## Things to check:"]}, prompt, desk)
    assert queue.checks(desk / "chunk_01" / "log.md") == "- nothing"


def test_a_later_try_adds_to_the_log(tmp_path):
    desk, prompt = lay_out(tmp_path, "revise", {"chunk_01/log.md": "# round-1\n", "chunk_01/round-1.txt": GOOD})
    claude_api.put_down(ANSWER, prompt, desk)
    log = (desk / "chunk_01" / "log.md").read_text(encoding="utf-8")
    assert log.startswith("# round-1\n") and re.findall(r"(?m)^# (.+)", log) == ["round-1", "round-2"]
    assert (desk / "chunk_01" / "round-2.draft.txt").is_file()


def test_new_terms_are_added_one_in_a_line(tmp_path):
    desk, prompt = lay_out(tmp_path, files={"terms.txt": "board"})
    old = fuse.load_terms(desk / "terms.txt")
    claude_api.put_down({**ANSWER, "new_terms": ["net\nmargin", "# not a term", " ", "third quarter"]}, prompt, desk)
    assert fuse.load_terms(desk / "terms.txt") == [*old, "net margin", "third quarter"]


def test_nothing_is_written_outside_the_desk(tmp_path):
    desk, prompt = lay_out(tmp_path)
    outside = prompt.replace("/desk/chunk_01/round-1.draft.txt", "/chunk_01/round-1.txt")
    assert outside != prompt
    before = files_of(tmp_path)
    with pytest.raises(EngineError, match="desk"):
        claude_api.put_down(ANSWER, outside, desk)
    assert files_of(tmp_path) == before


@pytest.mark.parametrize("field", list(ANSWER))
@pytest.mark.parametrize("bad", ["\ud83d", "\b", "\f", "\r", "\0", "\x1b", "\x0b", "\x7f", "\uffff"], ids=ascii)
def test_a_character_that_is_no_text_stops_the_answer(tmp_path, field, bad):
    """JSON can hold half an emoji and control characters. A \\r without a \\n is what is left of C:\\reports."""
    desk, prompt = lay_out(tmp_path)
    before = files_of(tmp_path)
    text = f"The folder C:{bad}udget of Northwind"
    with pytest.raises(EngineError, match=field) as err:
        claude_api.put_down({**ANSWER, field: text if field == "log" else ["A good one", text]}, prompt, desk)
    assert files_of(tmp_path) == before  # no empty draft either
    assert "udget" not in str(err.value) and bad not in str(err.value)  # G2.2


@pytest.mark.parametrize("text, kept", [
    ("Fee:\t5M", "Fee:\t5M"), ("Fee:\n5M", "Fee:\n5M"), ("Fee:\r\n5M", "Fee:\n5M"),
    ("Fee \U0001f600 5M", "Fee \U0001f600 5M"), ("Fee ৳5M", "Fee ৳5M")], ids=ascii)
def test_tabs_line_breaks_emoji_and_other_scripts_go_into_the_files(tmp_path, text, kept):
    desk, prompt = lay_out(tmp_path)
    claude_api.put_down({"paragraphs": [text, "Two."], "log": text, "things_to_check": [text], "new_terms": [text]}, prompt, desk)
    assert fuse.read_fused(desk / "chunk_01" / "round-1.draft.txt", 2) == [kept, "Two."]
    line = " ".join(text.split())  # a point and a term are one line each
    assert queue.checks(desk / "chunk_01" / "log.md") == f"- {line}"
    assert line in fuse.load_terms(desk / "terms.txt")


class AnswerEngine(FakeEngine):
    """A fake engine whose answers go through put_down(), as Claude's do."""

    def run(self, prompt, job, timeout):
        claude_api.put_down(self.items.pop(0), prompt, job)
        return Usage(self.name, MODEL, "9.9.9", 1.5)


def test_half_an_emoji_moves_the_round_to_the_next_engine(tmp_path):
    job = gated_job(tmp_path)
    half = {**ANSWER, "paragraphs": [ANSWER["paragraphs"][0] + " \ud83d", ANSWER["paragraphs"][1]]}
    assert run_chain(job, AnswerEngine("first", half), AnswerEngine("second", ANSWER)) == ANSWER["paragraphs"]
    assert [(t["engine"], t["result"]) for t in meta(job)["tries"]] == [("first", "error"), ("second", "pass")]
    assert meta(job)["engine"] == "second"


# --- The version (G9.2) ---

def version(model=MODEL):
    return claude_api.ClaudeAPI(model=model).version()


def test_the_version_names_the_package_and_the_shape_of_the_request():
    package = re.search(r"(?m)^anthropic==(.+)$", (ROOT / "worker" / "requirements.txt").read_text(encoding="utf-8")).group(1)
    assert re.fullmatch(rf"{re.escape(package)}-[0-9a-f]{{8}}", version())
    assert version() == version("another-model")  # the parity record keeps the model by itself


@pytest.mark.parametrize("name, value", [
    ("NOTE", "Something else"), ("SCHEMA", {"type": "object"}), ("EFFORT", "medium"), ("MAX_TOKENS", 32000),
    ("named", lambda prompt, folder: [])])
def test_a_change_of_the_request_changes_the_version(monkeypatch, name, value):
    before = version()
    monkeypatch.setattr(claude_api, name, value)
    assert version() != before


def test_a_new_package_changes_the_version(monkeypatch, tmp_path):
    before = version()
    monkeypatch.setattr(claude_api, "REQUIREMENTS", write(tmp_path / "r.txt", "pytest==1\nanthropic==9.8.7\n"))
    assert version() == "9.8.7-" + before.split("-")[-1]
    write(tmp_path / "r.txt", "pytest==1\n")
    assert version() == "unknown"  # such an engine never gets a parity pass


def test_the_version_is_the_same_on_every_pc(monkeypatch, tmp_path):
    before = version()
    for folder in ("a b", "ঢাকা"):
        (tmp_path / folder).mkdir()
        monkeypatch.setattr(claude_api.tempfile, "tempdir", str(tmp_path / folder))
        assert version() == before
        assert list((tmp_path / folder).iterdir()) == []


def test_go_live_can_ask_for_the_version_without_the_package():
    """Go-live runs with the Python of the PC, before and without the worker's packages."""
    code = ("import sys; sys.modules['anthropic'] = sys.modules['httpx2'] = None\n"
            "from worker.engines import claude_api; print(claude_api.ClaudeAPI(model='m').version())")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == version(), done.stderr
