# Humanizer service

A paid, done-for-you humanizing service for **business professionals** (reports, proposals, emails). Spec: `docs/SPEC.md`. Plans: `docs/superpowers/plans/`.

**Never** build features, copy or marketing aimed at students or graded academic work, and never add Turnitin as a check. The product is non-academic by decision (see SPEC, Out of Scope).

## Layout

| Path | What |
|---|---|
| `.claude/skills/stealth-humanizer/` | Vendored copy of github.com/Omlan14/stealth-humanizer @ 4acf558. The fusion rules. Changes here are upstream candidates. |
| `worker/` | Python worker: file in → chunks → StealthWriter copies → Claude fusion → scored DOCX out (plan 1) |
| `web/` | Next.js 16.5 + Supabase app: Google login, upload → price → bKash TrxID, order history, admin payment check and review (plan 2). Read `web/AGENTS.md` before writing Next code. |
| `~/humanizer-jobs/` | Per-order work folders (`jobs_dir`), outside the project: during fusion Claude may not write in the project. Customer text never goes in git. |

## Commands

```bash
python -m pytest worker/tests -q                                        # worker tests
python -m unittest discover -s .claude/skills/stealth-humanizer/tests   # skill tests
python -m worker.sw_driver --login                                      # log in to StealthWriter once per machine
python -m worker.run_local input.docx --job ~/humanizer-jobs/test-1     # one document end to end (job folder outside the project)
python -m worker.queue                                                  # one pass: retention, then every paid order
powershell -ExecutionPolicy Bypass -File worker\schedule.ps1            # run that pass every 15 minutes (Task Scheduler)
cd web && npm test                                                      # web tests (Vitest; PGlite runs the migration)
cd web && npm run dev                                                   # web app on localhost:3000 (needs web/.env.local)
```

## GitHub

- Repo: https://github.com/ihmorol/humanizer (public). `main` is protected: changes land only through a pull request with the **CI / test** and **CI / web** checks green (`.github/workflows/ci.yml`: skill + worker tests on Python 3.13; web lint, tests and build on Node 24). Squash-merge.
- One branch and one PR per plan. Open the PR as a draft early so CI runs on every push. Write PR bodies with the `pr` skill.
- `/ship` (review, push, watch the PR) and `/steward` (watch an open PR) are typed by the user, never started by Claude. Claude never merges.
- Dependabot opens monthly PRs for GitHub Actions and the worker's pip packages and the web app's npm packages.

## How we work

- **Test-driven.** Every task: failing test → watch it fail → minimal code → pass → commit. Use `superpowers:test-driven-development`.
- **Execute plans** with `superpowers:subagent-driven-development` (or `superpowers:executing-plans` inline). Finish with `superpowers:verification-before-completion` and `superpowers:finishing-a-development-branch`.
- Branch names follow the global rule: `<type>/<kebab-description>`, e.g. `feat/worker-docx-pipeline`.
- StealthWriter automation: one account, within its daily limits, slow pace. No multi-account rotation, no CAPTCHA solving: on a CAPTCHA or login page the worker stops and asks the operator.
- Worker settings live in `worker/config.toml` (copy `worker/config.example.toml`). No machine paths in code: the worker PC can change.

## Skills for this project

| Phase | Skill |
|---|---|
| Plan / spec | `superpowers:writing-plans` (spec uses the `to-spec` template; `/to-spec` + `/implement-spec` need a GitHub issue tracker first: run `/setup-matt-pocock-skills`) |
| Build | `superpowers:test-driven-development`, `superpowers:subagent-driven-development` |
| Worker files | `anthropic-skills:docx` (python-docx), `anthropic-skills:pdf` (pypdf) |
| Fusion | `stealth-humanizer` (project skill) |
| Web app | `nextjs-app-router-patterns`, `fullstack-dev`, `database-design:postgresql`, `developer-essentials:auth-implementation-patterns` |
| Security | `security-review`, `backend-api-security:backend-security-coder` (RLS, signed URLs, service key stays on the worker) |
| App UI | `impeccable`, `web-design-guidelines` |
| Landing page (later) | `design-taste-frontend`, `high-end-visual-design`, `threejs-*`, `emil-design-eng`, `animate` |
| Review / finish | `code-review`, `superpowers:requesting-code-review`, `simplify`, `superpowers:verification-before-completion` |
| Browsing / QA | `/browse` (gstack) per the global rule; the in-app browser pane for previews |

Not for this project: `humanizer` and `humanlike-writing` (writing-quality skills, not the engine), the academic-research (ARS) plugin.
