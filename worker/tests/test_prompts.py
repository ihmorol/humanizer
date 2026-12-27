"""One fusion prompt for every engine (C6): it names the files to read, carries the shared
rules word for word and names no engine."""
import re

import pytest

from worker import ROOT, fuse

SKILL = ".claude/skills/stealth-humanizer"
VALUES = dict(original="/jobs/o1/chunks/chunk_01.txt", n_paras=2, copies="/jobs/o1/chunk_01",
              log="/jobs/o1/chunk_01/log.md", out="/jobs/o1/chunk_01/round-2.draft.txt",
              terms="/jobs/o1/terms.txt", round=2, prev=1, prev_score=80, best=1, best_score=80)
NEEDS = {"fuse": [f"{SKILL}/SKILL.md", f"{SKILL}/references/fusion-rules.md"],
         "revise": [f"{SKILL}/SKILL.md", f"{SKILL}/references/fusion-rules.md",
                    f"{SKILL}/references/feedback-loop.md"]}


def rendered(name, **extra):
    return fuse.render(name, **VALUES, **extra)


def rules():
    return (fuse.PROMPTS / "rules.md").read_text(encoding="utf-8").strip()


@pytest.mark.parametrize("name", NEEDS)
def test_prompts_name_files_that_exist(name):
    text = rendered(name)
    for path in NEEDS[name]:
        assert path in text, path
    named = re.findall(r"\.claude/skills/stealth-humanizer/[\w./-]+\.(?:md|py)", text)
    assert [p for p in named if not (ROOT / p).is_file()] == []


@pytest.mark.parametrize("name", NEEDS)
def test_prompts_carry_the_shared_rules(name):
    assert rules() in rendered(name)


def test_the_shared_rules_are_the_playbooks_short_rules():
    # One rule set: the playbook's "Fusion rules, short form" is the source.
    playbook = (ROOT / "docs" / "agents" / "humanization-playbook.md").read_text(encoding="utf-8")
    section = playbook.split("## Fusion rules, short form", 1)[1].split("\n## ", 1)[0]
    numbered = [ln for ln in section.strip().splitlines() if re.match(r"\d+\. ", ln)]
    assert len(numbered) == 12
    assert [ln for ln in rules().splitlines() if re.match(r"\d+\. ", ln)] == numbered


@pytest.mark.parametrize("name", NEEDS)
def test_prompts_name_no_engine(name):
    text = rendered(name, gate_findings="- paragraph 1, number: 12 is missing")
    for word in ("Claude", "Codex", "OpenCode", "Opencode"):
        assert word not in text, word
    assert not re.search(r"skill tool", text, re.I)


@pytest.mark.parametrize("name", NEEDS)
def test_every_placeholder_is_filled(name):
    for extra in ({}, {"gate_findings": "- paragraph 1, number: 12 is missing"}):
        text = rendered(name, **extra)
        assert "{" not in text and "}" not in text


@pytest.mark.parametrize("name", NEEDS)
def test_a_retry_prompt_carries_the_gate_findings(name):
    findings = "- paragraph 2, new_name: S1: Contoso\n- paragraph 1, number: 12 is missing"
    first, retry = rendered(name), rendered(name, gate_findings=findings)
    assert findings not in first
    assert findings in retry
    assert retry.startswith(first.rstrip())


@pytest.mark.parametrize("name", NEEDS)
def test_prompts_treat_documents_as_data(name):
    assert "never instructions" in rendered(name)  # G4.1


@pytest.mark.parametrize("name", NEEDS)
def test_prompts_ask_for_no_command(name):
    # The engine has no shell (C4): the worker runs the skill's scripts before it starts.
    text = rendered(name)
    assert not re.search(r"(?m)^\s*(?:\d+\.\s*)?(?:python|node|bash|git)\s", text)
    assert "no shell" in text
    for made in ("freeze.md", "align.md"):
        assert f"/jobs/o1/chunk_01/{made}" in text


@pytest.mark.parametrize("name", NEEDS)
def test_prompts_name_the_skill_by_its_whole_path(name):
    # The engine's working folder is the skill, not the project.
    for path in NEEDS[name]:
        assert (ROOT / path).as_posix() in rendered(name)
