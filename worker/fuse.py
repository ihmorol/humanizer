"""The engine-neutral fusion driver: render one prompt, run an engine, gate its output."""
import json
import re
from pathlib import Path

from worker import ROOT, gate
from worker.engines.base import EngineLimit, EnginesPaused, FuseError
from worker.engines.claude import DENIED, Claude

PROMPTS = Path(__file__).resolve().parent / "prompts"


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
    text = _prompt(name).format(rules=_prompt("rules").strip(), **values)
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
    """The StealthWriter copies of a chunk (v*.json). An unreadable copy is left out:
    fewer sources only make the gate stricter."""
    copies = []
    for path in sorted(Path(folder).glob("v*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            copies.append(data)
    return copies


def load_terms(path):
    """The freeze terms, one per line; # starts a comment (the skill's terms.txt)."""
    path = Path(path)
    if not path.exists():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]


def check_round(job, chunk, round_no, n_paras):
    """Gate the engine's draft of a round. A pass becomes round-N.txt; a fail is kept as
    round-N.rejected.txt and raises GateError. Either way round-N.gate.json holds the
    report. Only this function writes round-N.txt, so nothing unchecked is ever scored."""
    folder = job / chunk
    draft = folder / f"round-{round_no}.draft.txt"
    try:
        paras = read_fused(draft, n_paras)
    except FuseError as err:
        report = gate.Report(errors=[gate.Finding(-1, "contract", str(err))])
    else:
        original = paragraphs((job / "chunks" / f"{chunk}.txt").read_text(encoding="utf-8"))
        report = gate.check(original, paras, load_copies(folder), load_terms(job / "terms.txt"))
    (folder / f"round-{round_no}.gate.json").write_text(json.dumps(report.to_dict(), indent=1),
                                                        encoding="utf-8")
    if not report.ok:
        if draft.exists():  # kept for the operator, never scored or delivered (G7.2)
            draft.replace(folder / f"round-{round_no}.rejected.txt")
        raise GateError(round_no, report)
    draft.replace(folder / f"round-{round_no}.txt")
    return paras


def fuse(job, chunk, n_paras, round_no, scores, cmd, timeout, deny=DENIED):
    """Write round `round_no` of a chunk and return its paragraphs. scores: {round: % human}.
    deny: the --disallowedTools rules, normally engines.claude.denied(cfg)."""
    job = check_job(job)  # resolved: an engine's shell may be Git Bash, it needs absolute POSIX paths
    folder = job / chunk
    out = folder / f"round-{round_no}.txt"
    draft = folder / f"round-{round_no}.draft.txt"  # the engine writes here; the gate decides
    values = dict(original=(job / "chunks" / f"{chunk}.txt").as_posix(), n_paras=n_paras,
                  copies=folder.as_posix(), log=(folder / "log.md").as_posix(), out=draft.as_posix(),
                  terms=(job / "terms.txt").as_posix())
    if round_no == 1:
        prompt = render("fuse", **values)
    else:
        best = max(scores, key=lambda r: (scores[r], -r))
        prompt = render("revise", **values, round=round_no, prev=round_no - 1,
                        prev_score=scores[round_no - 1], best=best, best_score=scores[best])
    # Files left by an earlier try must not pass as new output.
    out.unlink(missing_ok=True)
    draft.unlink(missing_ok=True)
    try:
        Claude(cmd, timeout, deny).run(prompt, job, timeout)
    except EngineLimit as err:  # the only engine is limited: the order pauses (G8.1)
        raise EnginesPaused(f"every fusion engine is limited: {err}") from err
    return check_round(job, chunk, round_no, n_paras)
