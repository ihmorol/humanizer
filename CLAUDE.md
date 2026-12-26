@AGENTS.md

# Claude Code notes

`AGENTS.md` above holds every rule for this project, for every agent. This file only adds what is special to Claude Code. Don't put project rules here: put them in `AGENTS.md` or `docs/agents/`, so Codex, OpenCode and other agents follow them too.

- The skill names in `docs/agents/skills.md` are Claude Code names (for example `superpowers:test-driven-development`). Use them when they are installed. When one is not, follow the rule text in that file. Never skip the step.
- `/ship` (review, push, watch the PR) and `/steward` (watch an open PR) are typed by the user, never started by Claude (G10.4).
- The fusion engine today is Claude Code itself: `claude -p` in `worker/engines/claude.py`. Its fence there is the reference for the engine contract (C1 to C7 in `docs/agents/guardrails.md`), and `python -m worker.fence` tries to break it.
- Not for this project: `humanizer` and `humanlike-writing` (they rewrite in the model's own words, G6.6), and the academic-research (ARS) plugin (G1.1).
