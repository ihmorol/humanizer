"""The agent package (AGENTS.md and docs/agents/) stays true to the repo.

Every coding agent (Claude Code, Codex, OpenCode, ...) starts from AGENTS.md. These
tests make sure the files it points to exist, every rule ID it cites is defined, the
shared skill link works, and the always-loaded file stays short.
"""
import re

import pytest

from worker import ROOT

AGENTS = ROOT / "AGENTS.md"
DOCS = ROOT / "docs" / "agents"
GUARDRAILS = DOCS / "guardrails.md"
SKILLS = DOCS / "skills.md"
PACKAGE = [AGENTS, DOCS / "README.md", GUARDRAILS, SKILLS, DOCS / "humanization-playbook.md"]
PLANS = ROOT / "docs" / "superpowers" / "plans"
TOP = {"worker", "web", "docs", ".claude", ".agents", ".github",
       "AGENTS.md", "CLAUDE.md", "PRODUCT.md", "DESIGN.md"}
RULE_ID = r"G\d+\.\d+|C\d\b"


def read(path):
    return path.read_text(encoding="utf-8")


def code_spans(text):
    return [s for s in re.findall(r"`([^`\n]+)`", text) if not re.search(r"\s", s)]


def test_package_files_exist():
    missing = [p.relative_to(ROOT).as_posix() for p in PACKAGE if not p.is_file()]
    assert missing == []


def test_claude_md_loads_agents_md_first():
    first = read(ROOT / "CLAUDE.md").lstrip().splitlines()[0]
    assert first.strip() == "@AGENTS.md"


def test_agents_md_stays_short():
    # Every agent loads it in every session, so each line costs tokens every time.
    assert len(read(AGENTS).splitlines()) <= 200


def test_rule_ids_are_unique():
    ids = re.findall(rf"^\| ({RULE_ID}) \|", read(GUARDRAILS), re.M)
    assert ids, "guardrails.md defines no rules"
    assert len(ids) == len(set(ids)), sorted(i for i in ids if ids.count(i) > 1)


def test_every_cited_rule_is_defined():
    defined = set(re.findall(rf"^\| ({RULE_ID}) \|", read(GUARDRAILS), re.M))
    sources = PACKAGE + sorted(PLANS.glob("*.md"))
    cited = {i for p in sources if p.is_file() for i in re.findall(rf"\b({RULE_ID})", read(p))}
    assert sorted(cited - defined) == []


def planned_paths():
    """Paths a plan names: they may be cited before the code exists."""
    return {s for p in PLANS.glob("*.md") for s in code_spans(read(p))}


@pytest.mark.parametrize("doc", PACKAGE, ids=lambda p: p.name)
def test_paths_in_the_package_exist_or_are_planned(doc):
    planned = planned_paths()
    missing = [s for s in code_spans(read(doc))
               if s.split("/")[0] in TOP and not re.search(r"[*<>{}]", s)
               and not (ROOT / s).exists() and s not in planned]
    assert missing == []


def test_skills_registry_lists_every_repo_skill():
    registry = read(SKILLS)
    skills = [d.name for d in (ROOT / ".claude" / "skills").iterdir() if (d / "SKILL.md").is_file()]
    assert skills
    assert [s for s in skills if f"`{s}`" not in registry] == []


def test_shared_skill_link_points_at_the_vendored_skill():
    link = ROOT / ".agents" / "skills" / "stealth-humanizer"
    if link.is_file():
        pytest.skip("this checkout stores symlinks as files (Windows without core.symlinks)")
    assert (link / "SKILL.md").is_file()
    assert link.resolve() == (ROOT / ".claude" / "skills" / "stealth-humanizer").resolve()


def test_the_worker_runs_scripts_that_exist_and_no_prompt_names_one():
    # The engine has no shell (C4): the worker runs the skill's scripts before it starts.
    named = re.findall(r'_script\(job, "(\w+\.py)"', read(ROOT / "worker" / "fuse.py"))
    assert sorted(named) == ["align_versions.py", "freeze_terms.py"]
    scripts = ROOT / ".claude" / "skills" / "stealth-humanizer" / "scripts"
    assert [s for s in named if not (scripts / s).is_file()] == []
    assert [p.name for p in (ROOT / "worker" / "prompts").glob("*.md") if ".py" in read(p)] == []


@pytest.mark.parametrize("doc", PACKAGE, ids=lambda p: p.name)
def test_package_prose_keeps_the_house_style(doc):
    text = read(doc)
    assert "—" not in text and "–" not in text  # no em or en dashes
    banned = [w for w in ("however", "therefore", "thus", "moreover", "furthermore",
                          "in addition", "in contrast") if re.search(rf"\b{w}\b", text, re.I)]
    assert banned == []
