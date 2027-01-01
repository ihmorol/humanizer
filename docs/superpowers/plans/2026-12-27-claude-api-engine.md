# Plan 7: A fusion engine that calls the Claude API

> **For any agent:** work it task by task and tick each step (`- [ ]`) in the same commit as the code (G11.1). Claude Code can use `superpowers:executing-plans`.

**Goal:** A second way to run Claude: the worker calls the Claude API itself, without the `claude` program. It answers the three points that Plan 6 left open. A new version of the `claude` program can't turn this engine off. There is almost nothing to fence in, because Claude gets no tools. And it uses an API key, as Anthropic asks services to do.

**Architecture:** The engine is called `claude-api`. `fuse()` gives it the same prompt and the same desk as every engine. It puts the files that the prompt names into one request: the skill's rules as system text, and the chunk, the copies, the terms and the aids as documents. Claude answers once, with structured output. The worker writes that answer on the desk as the draft, the log and new terms, so `take_back()` and the gate stay as they are. The call itself runs in a small Python program of its own, and the worker stops that program at the time limit.

**Tech Stack:** Python 3.11 or newer, the official `anthropic` package 2.23.0 with `httpx2` 2.18.1. The Claude Messages API with streaming and structured outputs. No other new dependency.

## Global Constraints

- G2.1, G2.2: only synthetic text in tests. G3.1, G3.3: the key comes from the file in `anthropic_key_file`. It is never in an env variable, on a command line, in a log or in an error. G4.1, G4.2: the engine meets C1 to C7. G8.1: a limit pauses. G8.3: no silent change of the model. G8.8: no endless tries. G9.1, G9.2: no customer text before a parity pass. G10.1: test first. G10.4: no merge. G12.1: no agent calls the real API without a yes of the owner, because it costs money.
- `worker/prompts/`, `worker/gate.py`, `worker/meaning.py` and the skill stay as they are. A change there turns every engine off until the parity eval runs again.
- All tests talk to a made-up server on this PC.
- The contract with the rest of the worker: `Engine` in `worker/engines/base.py`, the desk of `lay_out()`, and the errors `EngineLimit`, `EngineUnavailable`, `EngineBlocked` and `EngineError`.

## What the docs and a try showed

The docs are on platform.claude.com, read on 2026-12-27. The try was the real package against a made-up server.

1. While Claude thinks, the API sends a ping every few seconds. Each ping starts the package's time limit again, and our code does not see it. So the package alone can't keep a time limit (C5).
2. With `ANTHROPIC_LOG=debug` in the environment, the package prints the whole request, with the customer's text. `ANTHROPIC_CUSTOM_HEADERS` changes the request.
3. The package tries a failed call again by itself. After a limit it first sleeps as long as the server says, and that can be hours.
4. A refusal comes with status 200 and `stop_reason: "refusal"`. A cut-off answer has `max_tokens`. An answer that does not fit the schema has `schema_enforcement_failed`. A lost connection can leave a half answer with no stop reason at all.
5. An error can also come in the middle of the stream. Then the status is 200, and only the type of the error tells what it is.
6. When the spend limit that the owner set is used up, the API answers 400, with no code of its own. When the limit of the account's tier is used up, it answers 429 with the code `enforced_spend_limit_reached`.
7. `claude-opus-5-6` always thinks before it answers. Its default effort is `medium`.
8. Anthropic offers `fallbacks`: a refused text goes to another model by itself. That is what G8.3 forbids.

## Decisions made without the owner (change them here first)

| Decision | Default | Why |
|---|---|---|
| The old engine | `claude` stays, and `fusion_engines` stays `["claude"]`. Go-live asks once when there is an API key | The API costs money for each order, so the owner chooses. One setting goes back. |
| How the call runs | In a program of its own, `worker/engines/claude_call.py`, started like every engine | The worker can stop a program for sure (points 1 and 3). The owner's `ANTHROPIC_*` variables stay out (point 2). |
| The version of the package | `anthropic` 2.23.0 from 2026-12-18 and `httpx2` 2.18.1 from 2026-12-07 | Our rule in `.github/dependabot.yml`: a version is a week old before it comes in. |
| The version string | The version of the package and 8 letters, such as `2.23.0-1f0c9a2b`. The letters are a hash of the request for a fixed example | It changes with the package and with the shape of the request. Nobody has to remember it (G9.2). |
| Another version is installed | The order pauses, and the message holds the command that fixes it | So the version string always tells the truth. |
| Effort and length | `high`, and up to 64,000 tokens for thinking and answer | Quality first. Both are in the request, so a change needs a new parity pass. |
| Fallbacks to another model | Off, and an answer from another model is refused | G8.3. |
| Prompt caching | Off | The cache lives 5 minutes, and two calls are often further apart. First we need the numbers of real orders. |
| Quick second tries of a failed call | None. The next pass of the worker is the second try, 15 minutes later at most. An overloaded server (529) rests the engine 5 minutes, not 60 | Simple, and no waiting inside a call (point 3). An overload is over soon. |
| What only the owner can fix | A pause with the reason: a broken key or address, a refused key, no credit, a used-up spend limit, a model that the account can't use, a refused request (400) | Point 6. A failure would hit every paid order, one after another. After 36 hours the order fails, as today. |
| A refusal, a cut-off answer, a wrong shape, a character that is no text, another model | A failed try, as a crash of the program: no second try on this engine (G8.8) | The task says so. The operator sees the reason and can press Retry. |
| "Things to check" | A field of its own in the answer, and the worker writes the heading | The operator's page looks for that heading in the log (G7.4). |
| The first baseline | Either way to Claude may set it. An engine of another provider waits for it | It is the same model with the same prompt. |
| New versions of `anthropic` | Dependabot proposes none. Security updates still come | Each new version turns the engine off until the parity eval passes again. |
| The cost of a run | Not worked out. The tokens are kept for each round, as before | The API sends no price, and a price in our code gets old without a sign. |

## File Structure

| File | Job |
|---|---|
| `worker/engines/claude_call.py` | One call of the API with the official package: a request in, an answer or a plain error out |
| `worker/engines/claude_api.py` | The engine: the request, the answer on the desk, the key, the errors, the version |
| `worker/engines/__init__.py`, `worker/__init__.py` | Its name, its settings and its provider |
| `worker/engines/base.py` | Words only: an engine can be a program or an API |
| `worker/requirements.txt`, `.github/dependabot.yml` | The fixed versions, and no surprise update |
| `worker/evals/parity.py`, `worker/evals/__init__.py` | Either way to Claude may set the baseline |
| `worker/golive.py`, `worker/mail.py` | Go-live offers the engine, and the emails fit both engines |
| `worker/config.example.toml` | The settings, with a comment |
| `worker/tests/fakeclaude.py` | The Claude API on this PC, made up |
| `worker/tests/test_claude_call.py`, `worker/tests/test_engine_claude_api.py` | The call and the engine |
| `worker/tests/test_requirements.py` | Every package that gets installed has one exact version |
| `worker/tests/test_config.py`, `worker/tests/test_parity.py`, `worker/tests/test_golive.py` | The places that use it |
| `docs/agents/guardrails.md`, `docs/SPEC.md`, `docs/handoff.md`, `docs/go-live.md`, `AGENTS.md`, `CLAUDE.md` | The rules and the owner's steps |

---

### Task 1: The call

**Files:** create `worker/engines/claude_call.py`, `worker/tests/fakeclaude.py`, `worker/tests/test_claude_call.py`, `worker/tests/test_requirements.py`; modify `worker/requirements.txt`, `.github/dependabot.yml`.

**Interfaces:** `call(key, url, request)` returns `{"answer": {"model", "stop", "category", "text", "input_tokens", "output_tokens"}}` or `{"failed": {...}}`. A failure holds `status`, `type`, `code` and `retry_after`, or the class name of an exception under `lost` or `crash`, or `"key"` or `"url"` under `setup`: the one that can't be used, found before anything is sent. As a program it reads the three arguments as one JSON object from stdin and prints the result as one JSON object.

- [x] **Step 1: Write the failing tests:** a whole answer comes back with its tokens; each stop reason comes back as it is; a stream that ends in the middle or before its start is a lost connection; every error comes back with its status, type, code and `retry-after`, in the middle of a stream too; a redirect is not followed; one call is one request, also after an error; the request goes out as it came in; a broken key or address is a `setup` failure and nothing is sent, and spaces or line breaks around them do no harm; no sentence of an error and no key comes out; every package that gets installed has one exact version.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all worker tests, commit.** `feat(worker): one call of the Claude API in a program of its own`

### Task 2: The request, the desk and the version

**Files:** create `worker/engines/claude_api.py`, `worker/tests/test_engine_claude_api.py`.

**Interfaces:** `build(prompt, desk, model, skill)` returns the request. `put_down(answer, prompt, desk)` writes the draft, the log and the new terms. `version()` returns the version string and needs no installed package, because go-live runs without one.

- [x] **Step 1: Write the failing tests:** the prompt goes out word for word as the last text; the skill files that the prompt names are system text and the files of the desk are documents; no other file of the desk or the skill goes out, whatever a gate finding names; no tool, no fallback and no temperature is in the request; the draft, the log and new terms land on the desk and nothing else changes; a second round adds to the log; the list of things to check is found by `checks()` in `worker/queue.py`, also when a point starts like its heading; an answer with half an emoji or a control character is a failed try and writes nothing; the version changes with the package, the rules for Claude, the schema and the choice of files, and it is the same in every folder.
- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.**
- [x] **Step 4: Run all worker tests, commit.** `feat(worker): the request of the Claude API engine, and its answer on the desk`

### Task 3: The key, the limits and the errors

**Files:** modify `worker/engines/claude_api.py`; tests in `worker/tests/test_engine_claude_api.py`.

- [ ] **Step 1: Write the failing tests:** the key comes from its file and is in no variable and on no command line; a missing, empty or broken key pauses and the message does not show it; `setup` is `EngineBlocked`, and its message says what to do and does not show the value; 429 and 529 are limits, with the time that the server names; a used-up spend limit, 400, 401, 402, 403 and 404 pause and say what to do; 5xx and a lost connection are unavailable; a refusal, a cut-off answer, a wrong shape and another model are failed tries; the call ends at the time limit although the server keeps sending pings; the owner's `ANTHROPIC_*` variables change nothing and print nothing; another installed version of the package pauses with the command.
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run all worker tests, commit.** `feat(worker): limits, errors and the time limit of the Claude API engine`

### Task 4: The worker can use it

**Files:** modify `worker/engines/__init__.py`, `worker/__init__.py`, `worker/engines/base.py`, `worker/config.example.toml`, `worker/mail.py`; tests in `worker/tests/test_config.py`, `worker/tests/test_engine_claude_api.py`.

- [ ] **Step 1: Write the failing tests:** the config takes `claude-api` with `model` and `timeout_s` and refuses `cmd` for it; `get()` builds the engine without a key; a whole round through `fuse()` against the made-up server passes the gate; a rejected draft gets one more try with the findings; a limit pauses the round and a refusal fails it.
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run all worker tests, commit.** `feat(worker): claude-api is a fusion engine`

### Task 5: The parity eval

**Files:** modify `worker/evals/parity.py`, `worker/evals/__init__.py`; tests in `worker/tests/test_parity.py`.

- [ ] **Step 1: Write the failing tests:** a first pass of `claude-api` sets the baseline; the next engine is measured against it; an engine of another provider still waits; the eval of `claude-api` runs no check of the fence.
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run all worker tests, commit.** `feat(worker): the parity eval runs the Claude API engine`

### Task 6: Go-live offers it

**Files:** modify `worker/golive.py`; tests in `worker/tests/test_golive.py`.

- [ ] **Step 1: Write the failing tests:** with an API key go-live asks once if the worker shall call Claude directly; a yes sets the engine and its model, needs no Claude Code and no fence, and runs the quality check with it; a no keeps Claude Code; without a terminal nothing is asked and nothing is remembered; a chain that the owner wrote is left alone; the second run asks nothing and changes nothing; a wrong key is not kept.
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.** The old tests stay as they are and answer no to the new question.
- [ ] **Step 4: Run all worker tests, commit.** `feat(worker): go-live offers the Claude API engine`

### Task 7: Docs and the last check

- [ ] **Step 1:** Update `docs/agents/guardrails.md`, `docs/SPEC.md`, `docs/handoff.md`, `docs/go-live.md`, `AGENTS.md`, `CLAUDE.md`, `docs/agents/humanization-playbook.md` and `.github/dependabot.yml`.
- [ ] **Step 2:** Review the whole branch against the guardrails and fix what is found.
- [ ] **Step 3:** Run every suite, lint, types and build. Open a draft PR.

---

## After the tasks (a person, not an agent)

1. The owner makes an API key and a monthly spend limit on platform.claude.com. The key goes into the form of `python3 -m worker.golive`.
2. The owner runs the parity eval once with the real key: `python -m worker.evals.parity --engine claude-api`. Go-live asks for it and starts it. It costs money. The first pass becomes the baseline.
3. After the first real orders, compare the tokens in `round-N.meta.json` with the price of an order. If the cost is too high, prompt caching is the next step. It changes the request, so it needs a new parity pass.
