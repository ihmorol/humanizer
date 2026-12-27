# Skills registry

**Rules live in this repo. Skills are helpers.** Every row below has a rule column. That column is what every agent must follow, whether or not it has the skill. A missing skill is never a reason to skip a step.

Checked on 2026-12-17: on the owner's machine the `superpowers`, `pr`, `impeccable` and `web-design-guidelines` skills were not installed, and Codex and OpenCode cannot load Claude Code plugins at all. So the rule text is what makes every agent work the same way.

## How each agent finds skills

| Agent | Project skills | User skills | When a skill is not found |
|---|---|---|---|
| Claude Code | `.claude/skills/` | `~/.claude/skills/`, plugins | Follow the rule column |
| Codex | `.agents/skills/` (our link to the vendored skill) | `~/.agents/skills/` | Read the skill's `SKILL.md` by path |
| OpenCode | `.claude/skills/` and `.agents/skills/` | `~/.claude/skills/`, `~/.agents/skills/` | Same |
| Any other | none assumed | none assumed | Same |

## Required: the skill that touches customer text

| Skill | Kind | Where | Use it for |
|---|---|---|---|
| `stealth-humanizer` | Custom. Vendored from github.com/Omlan14/stealth-humanizer @ 4acf558 | `.claude/skills/stealth-humanizer/`, linked from `.agents/skills/stealth-humanizer` | Every fusion and revision round, the freeze words and the alignment |

Its rules in this project, on top of its own `SKILL.md`:

- Plain-text mode is on (`STEALTH_PLAIN=1`), so `$` is money, not math (G1.2).
- It handles business prose only. Its notes about papers and institutions do not apply (G1.1, G1.2).
- In the worker, the engine never runs StealthWriter. The worker does (C1).
- An engine runs no script. The worker runs `freeze_terms.py` and `align_versions.py` before it, with `STEALTH_JAIL` set (C4).

What to read, and when:

| File | Read it when |
|---|---|
| `.claude/skills/stealth-humanizer/SKILL.md` | Before any fusion or revision work. The rounds, the order of the checks, the output. |
| `.claude/skills/stealth-humanizer/references/fusion-rules.md` | Before your first fusion in a session. How to judge a sentence, the failure catalogue, the allowed fixes, the edge cases. |
| `.claude/skills/stealth-humanizer/references/freeze-words.md` | Before choosing or changing freeze words. |
| `.claude/skills/stealth-humanizer/references/feedback-loop.md` | Round 2 and later: what to change from a score or a report. |
| `.claude/skills/stealth-humanizer/references/benchmark.md` | Before changing any fusion rule. It holds the measured evidence. |
| `.claude/skills/stealth-humanizer/references/stealthwriter.md` | Before touching the StealthWriter driver or its settings. |
| `.claude/skills/stealth-humanizer/references/hard-words.txt` | Used by the scripts to flag hard words. |

Its scripts:

| Script | Who runs it |
|---|---|
| `freeze_terms.py`, `align_versions.py` | The worker, before each engine run (C4) |
| `textparts.py` | Imported by the others: sentence splitting, plain mode |
| `sw_helper.js`, `sw_receiver.py`, `stealthwriter_run.py`, `stealthwriter.json` | The worker's StealthWriter driver only |
| `start_segment.py`, `prepare_chunks.py`, `split_copies.py`, `to_plain.py` | Manual rounds by a person, not the worker |

Its tests (`python -m unittest discover -s .claude/skills/stealth-humanizer/tests`) and its eval (`.claude/skills/stealth-humanizer/evals/`) must stay green after any change (G10.7).

## Engineering skills: helpers for code work

| Need | Claude Code skill (when installed) | The rule every agent follows |
|---|---|---|
| Test first | `superpowers:test-driven-development` | G10.1: failing test, watch it fail, smallest code, pass, commit |
| Write a plan | `superpowers:writing-plans` | The plan format below |
| Work a plan | `superpowers:subagent-driven-development`, `superpowers:executing-plans` | Task by task, tick each step in its commit (G11.1) |
| Say "done" | `superpowers:verification-before-completion` | G10.6: show the test output |
| Finish a branch | `superpowers:finishing-a-development-branch` | G10.2 to G10.4: green CI, PR, no merge without the user |
| PR body | `pr` | Summary, Evidence (before and after, with command output), Merge Danger (Door: one-way or two-way, Blast Radius) |
| Review | `code-review`, `superpowers:requesting-code-review`, `simplify` | Review against this repo's guardrails, cite rule IDs |
| Security | `security-review`, `backend-api-security:backend-security-coder` | G3 and G4, row-level security, signed URLs, the key stays on the worker |
| DOCX files | `anthropic-skills:docx` | python-docx. Edit body paragraphs in place so styles survive (G6.5) |
| PDF files | `anthropic-skills:pdf` | `worker/pdftext.py`: pypdf for the text and its place on the page, then a DOCX with headings, lists and tables |
| Web app | `nextjs-app-router-patterns`, `fullstack-dev`, `database-design:postgresql`, `developer-essentials:auth-implementation-patterns` | `web/AGENTS.md`: read the Next.js docs in `node_modules` first, this is Next.js 16 |
| App UI | `impeccable`, `web-design-guidelines` | `DESIGN.md` tokens and rules, `PRODUCT.md` |
| Landing page (later) | `design-taste-frontend`, `high-end-visual-design`, `threejs-*`, `emil-design-eng`, `animate` | A separate spec first (out of scope today) |
| Browsing and QA | `/browse` (gstack), the in-app browser | Never sign in or type secrets (G3.3) |

Public skills from `~/.agents/skills/` or `~/.claude/skills/` may help with code work (for example `markitdown` to read files cheaply, `security-reviewer`, `code-reviewer`) when they break no guardrail. None of them may touch customer text.

## Never use

| Skill or tool | Why |
|---|---|
| `humanizer`, `humanlike-writing` | They rewrite text in the model's own words. That brings the AI style back and breaks G6.2. |
| Any paraphraser, rewriter or "detector bypass" tool other than StealthWriter | Same, and G5.1 (one engine, one account) |
| The academic-research (ARS) plugin, `paper-writer`, `paper-polish`, `pre-submission-reviewer`, `rebuttal-guidance` and other paper skills | Academic work is out of scope (G1.1) |
| Turnitin or any academic-integrity checker | G1.1 |
| A detector other than StealthWriter V2 for scoring | Scores from different detectors do not compare (G5.3) |

## The plan format

Every plan in `docs/superpowers/plans/` has, in this order:

1. A title with the plan number, and one line on how to work it (task by task, tick the boxes).
2. **Goal**, **Architecture**, **Tech Stack**.
3. **Global Constraints**: the guardrail IDs that bind this plan, and the contracts with other parts.
4. **File Structure**: a table of every file created or changed and its job.
5. **Tasks**. Each has its files, its interfaces, and checkbox steps: write the failing test, run it and see it fail, implement, run the tests, commit.
6. **After the tasks**: what a person must do (live data, a machine, an account).

Example: `docs/superpowers/plans/2026-12-14-worker-order-queue.md`.

## Adding or changing a skill

- Add or change its row here in the same PR. `test_skills_registry_lists_every_repo_skill` fails when a skill folder under `.claude/skills/` is missing from this file.
- A skill that touches customer text also needs the engine contract (C1 to C7) and a new parity pass (G9.2).
