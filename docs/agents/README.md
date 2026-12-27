# Agent docs

These files let any coding agent (Claude Code, Codex, OpenCode or another) work on this repo with the same rules, the same checks and the same quality. Start from `AGENTS.md` at the repo root.

| File | What it holds | Read it |
|---|---|---|
| `AGENTS.md` | The project rules in short form, the layout, the commands, the workflow | Every session (most agents load it by themselves) |
| `docs/agents/guardrails.md` | Every required rule with its ID, its reason and what checks it | Before any task |
| `docs/agents/skills.md` | Every skill the project uses, where it lives, and the rule to follow without it. The plan format. | Before picking a skill or writing a plan |
| `docs/agents/humanization-playbook.md` | The best-case settings and steps for humanizing, the gate, the review | Before touching fusion, prompts, the pipeline or quality |
| `docs/handoff.md` | Where the project stands, what was tested, the next steps | When you continue the work |
| `docs/go-live.md` | The owner's guide: the go-live command, what to do each day, the worker PC, a later version | When the owner asks what is left, or when something stopped |
| `docs/superpowers/plans/` | One plan per feature, with checkbox steps | Before working on that feature |

## How it stays true

`worker/tests/test_agent_package.py` runs with the worker tests in CI. It fails when:

- a file this package names does not exist and no plan names it,
- a rule ID is cited but not defined in `docs/agents/guardrails.md`, or defined twice,
- a skill folder under `.claude/skills/` is missing from `docs/agents/skills.md`,
- the `.agents/skills/stealth-humanizer` link does not reach the vendored skill,
- a worker prompt names a skill script that does not exist,
- `AGENTS.md` grows past 200 lines,
- these files use em or en dashes or the connectors the house style avoids.

## Changing the rules

- Change a rule in `docs/agents/guardrails.md` and keep its ID. Add a new ID for a new rule. Never reuse an old ID.
- Put project rules in `AGENTS.md` or here, never only in `CLAUDE.md`, so every agent sees them.
- A rule change goes through a PR like code (G10.3), and the owner merges it (G10.4).
