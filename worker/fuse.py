"""The engine-neutral fusion driver: render one prompt, run the first available engine,
gate its output, retry once, move to the next engine, or pause (G8.1, G8.2, G8.8)."""
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path

from worker import ROOT, SKILL_DIR, engines as engine_registry, evals, gate
from worker.budget import Budget
from worker.engines.base import EngineBlocked, EngineError, EngineLimit, EnginesPaused, EngineUnavailable, FuseError

PROMPTS = Path(__file__).resolve().parent / "prompts"
SCRIPTS = SKILL_DIR / "scripts"


class GateError(FuseError):
    """The fused text failed the gate: it is kept as round-N.rejected.txt, never scored."""

    def __init__(self, round_no, report):
        self.report = report
        lines = gate.Report(errors=report.errors).text()  # tokens and sentence numbers only
        super().__init__(f"round {round_no} failed the gate:\n{lines}")


def _prompt(name):
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


def render(name, gate_findings=None, **values):
    """One prompt for every engine (C6): the round's template with the shared rules in it.
    gate_findings: the gate's report of a rejected try, for the one retry (G8.8)."""
    text = _prompt(name).format(rules=_prompt("rules").strip(), skill=SKILL_DIR.as_posix(), **values)
    if gate_findings:
        text = text.rstrip() + "\n" + _prompt("retry").format(gate_findings=gate_findings)
    return text


def paragraphs(text):
    return [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def read_fused(path, expected):
    """The fused paragraphs, or FuseError when the engine broke the output contract."""
    path = Path(path)
    if not path.exists():
        raise FuseError(f"{path.name} was not written")
    text = path.read_text(encoding="utf-8").strip()
    if text.startswith("```"):
        raise FuseError(f"{path.name} holds a code fence, not plain paragraphs")
    paras = paragraphs(text)
    if len(paras) != expected:
        raise FuseError(f"{path.name} has {len(paras)} paragraphs, expected {expected}")
    return paras


def check_job(job):
    """The resolved job folder, or FuseError when it is inside the project folder,
    where Claude may not write."""
    job = Path(job).resolve()
    if job.is_relative_to(ROOT):
        raise FuseError("the job folder must be outside the project folder")
    return job


def load_copies(folder):
    """The StealthWriter copies of a chunk (v*.json), {path: data}. An unreadable copy is left
    out: fewer sources only make the gate stricter."""
    found = {path: _load(path) for path in sorted(Path(folder).glob("v*.json"))}
    return {path: data for path, data in found.items() if data is not None}


def _script(job, name, *args):
    """One of the skill's scripts, inside the job folder and with a time limit: a customer's
    text must not hang the worker."""
    try:
        run = subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=300, env={**os.environ, "STEALTH_JAIL": str(job)})
    except subprocess.TimeoutExpired:
        raise FuseError(f"{name} took longer than 300 s") from None
    if run.returncode:
        raise FuseError(f"{name} failed: {run.stderr.strip()[-300:]}")


def aids(job, chunk):
    """The files an engine reads besides the copies: freeze.md (the terms to keep) and align.md
    (each sentence with the copies' versions of it), and this chunk's terms added to terms.txt.
    The worker makes them, so an engine needs no shell (C4)."""
    raw, folder, terms = job / "chunks" / f"{chunk}.txt", job / chunk, job / "terms.txt"
    _script(job, "freeze_terms.py", raw, "--project-terms", terms, "--out", folder / "freeze.md", "--save-project", terms)
    copies = load_copies(folder)
    if copies:
        _script(job, "align_versions.py", raw, *copies, "--terms", terms, "--out", folder / "align.md")


def load_terms(path):
    """The freeze terms, one per line; # starts a comment (the skill's terms.txt)."""
    path = Path(path)
    if not path.exists():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]


def lay_out(job, chunk):
    """The engine's desk: a fresh copy of what it needs, laid out like the job folder. A run may
    write there and nowhere else (C2). The worker trusts the files of the job folder itself
    without a second gate: a later round, another chunk, the scores, a finished result. So a
    document with hidden instructions must not be able to reach them. Returns the desk."""
    desk = job / "desk"
    shutil.rmtree(desk, ignore_errors=True)
    shutil.copytree(job / chunk, desk / chunk, dirs_exist_ok=True)
    (desk / "chunks").mkdir(exist_ok=True)
    shutil.copyfile(job / "chunks" / f"{chunk}.txt", desk / "chunks" / f"{chunk}.txt")
    terms = job / "terms.txt"  # none when no chunk has a term to keep
    (desk / "terms.txt").write_text(terms.read_text(encoding="utf-8") if terms.exists() else "", encoding="utf-8")
    for old in (desk / chunk).glob("*.draft.txt"):  # it must not pass as new output
        old.unlink()
    return desk


def take_back(job, chunk, desk, draft):
    """From the desk, only this: the draft for the gate, the log for the operator, and terms the
    run added. A term it removed stays."""
    for name in (draft, "log.md"):
        if (desk / chunk / name).is_file():
            shutil.copyfile(desk / chunk / name, job / chunk / name)
    known = load_terms(job / "terms.txt")
    added = _union(known, load_terms(desk / "terms.txt"))[len(_union(known)):]
    if added:
        with (job / "terms.txt").open("a", encoding="utf-8") as f:
            f.write("\n" + "\n".join(added) + "\n")


@dataclass
class Inputs:
    """What the gate checks against, read before the engine runs (G4.1)."""
    original: list
    copies: list
    terms: list


def _union(*lists):
    seen, out = set(), []
    for term in (t for ts in lists for t in ts):
        if term.lower() not in seen:
            seen.add(term.lower())
            out.append(term)
    return out


def snapshot(job, chunk):
    """The original paragraphs, the copies and the freeze terms, before the engine runs.
    The terms are the project list plus the terms freeze_terms.py marks for this chunk,
    worked out here, so an engine that never saves them cannot skip their check."""
    from freeze_terms import freeze_list  # the skill's script: the same list aids() saves
    raw = (job / "chunks" / f"{chunk}.txt").read_text(encoding="utf-8")
    project = load_terms(job / "terms.txt")
    own = [t for t, _, _, rec in freeze_list(raw, project) if rec]
    return Inputs(paragraphs(raw), list(load_copies(job / chunk).values()), _union(project, own))


def check_round(job, chunk, round_no, n_paras, inputs, try_no=1):
    """Gate the engine's draft of a round against `inputs`, the snapshot taken before the
    engine ran. Terms the run added to terms.txt count too; a term it removed still counts.
    A pass becomes round-N.txt; a fail is kept as round-N.rejected.txt (round-N.rejected-2.txt
    for a later try) and raises GateError. Either way round-N.gate.json holds the report.
    Only this function writes round-N.txt, so nothing unchecked is ever scored."""
    folder = job / chunk
    draft = folder / f"round-{round_no}.draft.txt"
    try:
        paras = read_fused(draft, n_paras)
    except FuseError as err:
        report = gate.Report(errors=[gate.Finding(-1, "contract", str(err))])
    else:
        terms = _union(inputs.terms, load_terms(job / "terms.txt"))
        report = gate.check(inputs.original, paras, inputs.copies, terms)
    (folder / f"round-{round_no}.gate.json").write_text(json.dumps(report.to_dict(), indent=1),
                                                        encoding="utf-8")
    if not report.ok:
        if draft.exists():  # kept for the operator, never scored or delivered (G7.2)
            suffix = "" if try_no == 1 else f"-{try_no}"
            draft.replace(folder / f"round-{round_no}.rejected{suffix}.txt")
        raise GateError(round_no, report)
    draft.replace(folder / f"round-{round_no}.txt")
    return paras, report


def _save(path, data):
    """Through a temporary file: a crash mid-write must not leave broken JSON behind."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


def _load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


class Cooldowns:
    """Which engines rest until when, kept in <jobs_dir>/engine_state.json (or in memory
    when path is None). A limited engine rests until its reset time, else for the cooldown."""

    def __init__(self, path):
        self.path = Path(path) if path else None
        self.data = (_load(self.path) if self.path else None) or {}

    def until(self, name):
        try:
            return datetime.fromisoformat(self.data[name]["until"])
        except (KeyError, TypeError, ValueError):
            return None

    def rest(self, name, until):
        self.data[name] = {"until": until.isoformat()}
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            _save(self.path, self.data)


MAX_TRIES = 2  # per engine and round: one try, then one retry with the gate's findings (G8.8)


def _spent(tries):
    """An engine is done with a round after two gate fails or one crash, timeout or bad exit."""
    results = [t.get("result") for t in tries]
    return results.count("gate_fail") >= MAX_TRIES or "error" in results


def _failure(round_no, tries):
    """Why every engine failed: per engine its last try, with the gate's findings (tokens only)."""
    lines = [f"round {round_no}: every fusion engine failed"]
    for name in dict.fromkeys(t["engine"] for t in tries):
        last = [t for t in tries if t["engine"] == name][-1]
        lines.append(f"{name}: {last.get('result')}")
        lines.append(last.get("findings") or last.get("detail") or "")
    return "\n".join(ln for ln in lines if ln)


def fuse(job, chunk, n_paras, round_no, scores, engines, state=None, cooldown_minutes=60, now=None, max_calls=6):
    """Write round `round_no` of a chunk and return its paragraphs. scores: {round: % human}.
    engines: the chain, in the order to try (fusion_engines). state: engine_state.json.

    Each engine gets the same prompt (C6) and its draft goes through the gate. A gate fail
    retries once on the same engine with the findings, then the next engine. A limit rests
    that engine and moves on; an unreachable engine is skipped until the next pass. When
    every engine left is resting or unreachable, EnginesPaused (the order waits); when
    every engine failed, FuseError with each engine's findings. max_calls: the chunk's budget
    of engine calls over all rounds; over it, BudgetPause (G8.5). The round's
    tries are kept in round-N.meta.json, so a paused round never spends an engine twice."""
    job = check_job(job)  # resolved: an engine's shell may be Git Bash, it needs absolute POSIX paths
    clock = (lambda: now) if now else (lambda: datetime.now(timezone.utc))
    folder, desk = job / chunk, job / "desk"  # the engine sees only the desk: lay_out()
    out = folder / f"round-{round_no}.txt"
    draft = folder / f"round-{round_no}.draft.txt"  # taken back from the desk; the gate decides
    values = dict(original=(desk / "chunks" / f"{chunk}.txt").as_posix(), n_paras=n_paras,
                  copies=(desk / chunk).as_posix(), log=(desk / chunk / "log.md").as_posix(),
                  out=(desk / chunk / draft.name).as_posix(), terms=(desk / "terms.txt").as_posix())
    if round_no == 1:
        name = "fuse"
    else:
        name = "revise"
        best = max(scores, key=lambda r: (scores[r], -r))
        values.update(round=round_no, prev=round_no - 1, prev_score=scores[round_no - 1],
                      best=best, best_score=scores[best])
    meta_path = folder / f"round-{round_no}.meta.json"
    meta = _load(meta_path) or {"round": round_no, "tries": []}
    inputs = snapshot(job, chunk)  # before any engine runs in this call
    cooldowns = Cooldowns(state)
    budget, calls = Budget(job), f"fusion calls of {chunk}"
    resting, last_limit = [], None
    for engine in engines:
        until = cooldowns.until(engine.name)
        if until and until > clock():
            resting.append(f"{engine.name} until {until:%Y-%m-%d %H:%M} UTC")
            continue
        mine = [t for t in meta["tries"] if t["engine"] == engine.name]
        while not _spent(mine):
            fails = [t for t in mine if t.get("result") == "gate_fail"]
            findings = fails[-1].get("findings") if fails else None  # for the one retry
            budget.spend(calls, max_calls)
            # Files left by an earlier try must not pass as new output.
            out.unlink(missing_ok=True)
            draft.unlink(missing_ok=True)
            aids(job, chunk)
            lay_out(job, chunk)
            tried = {"engine": engine.name, "at": clock().isoformat()}
            mine.append(tried)
            meta["tries"].append(tried)
            try:
                usage = engine.run(render(name, gate_findings=findings, **values), desk, engine.timeout)
            except EngineLimit as err:
                budget.give_back(calls)
                t = clock()
                until = err.retry_after if err.retry_after and err.retry_after > t else \
                    t + timedelta(minutes=cooldown_minutes)
                cooldowns.rest(engine.name, until)
                resting.append(f"{engine.name} until {until:%Y-%m-%d %H:%M} UTC")
                last_limit = err
                tried.update(result="limit", detail=str(err))
                _save(meta_path, meta)
                break
            except EngineUnavailable as err:  # not reached: no cooldown, a later pass tries again
                budget.give_back(calls)
                resting.append(str(err) if isinstance(err, EngineBlocked) else f"{engine.name} unreachable")
                tried.update(result="unavailable", detail=str(err))
                _save(meta_path, meta)
                break
            except EngineError as err:  # a crash or timeout: no retry, the next engine
                tried.update(result="error", detail=str(err))
                _save(meta_path, meta)
                continue
            tried["usage"] = asdict(usage)
            take_back(job, chunk, desk, draft.name)
            gate_fails = sum(t.get("result") == "gate_fail" for t in meta["tries"])
            try:
                paras, report = check_round(job, chunk, round_no, n_paras, inputs, try_no=gate_fails + 1)
            except GateError as err:
                tried.update(result="gate_fail", gate=err.report.to_dict(),
                             findings=gate.Report(errors=err.report.errors).text())
                _save(meta_path, meta)
                continue
            tried.update(result="pass", gate=report.to_dict())
            meta.update(engine=engine.name, model=usage.model, version=usage.version, usage=asdict(usage),
                        gate=report.to_dict())
            _save(meta_path, meta)
            return paras
    if resting:  # a later pass can try the resting engines (G8.1)
        raise EnginesPaused("no fusion engine can run now: " + ", ".join(resting)) from last_limit
    failed = _failure(round_no, meta["tries"])
    if meta_path.exists():  # an admin retry of the order starts this round afresh
        meta_path.replace(folder / f"round-{round_no}.failed.meta.json")
    raise FuseError(failed)


def cleared_engines(chain, record, log=print):
    """The engines of the chain that may fuse customer text: those with a passing parity entry
    for exactly this CLI version and model, made with today's prompts, gate and skill (G9.1,
    G9.2). Each one turned off gets a log line."""
    kept = []
    for engine in chain:
        version, model = engine.version(), engine.model
        again = f"run: python -m worker.evals.parity --engine {engine.name}"
        entry = evals.passing_entry(record, engine.name, version, model)
        if entry is None:
            log(f"{engine.name} is off: no parity pass for version {version or 'unknown'}, "
                f"model {model or 'not set'}. To clear it, {again}")
            continue
        if entry.get("fingerprint") != evals.fingerprint():
            log(f"{engine.name} is off: the prompts, the gate or the skill changed since its parity pass. "
                f"To clear it, {again}")
            continue
        kept.append(engine)
    return kept


def fuser(cfg, record=None, log=print):
    """fuse() with the engine chain, cooldowns and state file from the worker config. Only
    engines with a matching parity pass stay in the chain; with none left, FuseError.
    record: the parity record (default: worker/evals/parity.json)."""
    chain = [engine_registry.get(n, cfg) for n in cfg["fusion_engines"]]
    chain = cleared_engines(chain, evals.load_record() if record is None else record, log)
    if not chain:
        raise FuseError("no fusion engine has a parity pass (G9.1)")
    return partial(fuse, engines=chain, state=Path(cfg["jobs_dir"]) / "engine_state.json",
                   cooldown_minutes=cfg["engine_cooldown_minutes"], max_calls=cfg["max_fuse_calls_per_chunk"])
