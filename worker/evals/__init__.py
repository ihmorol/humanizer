"""The parity record: which engine and model may fuse customer text (G9.1, G9.2).

worker/evals/parity.json is written by `python -m worker.evals.parity --engine <name>`
and committed. An engine fuses customer text only when the record has a passing entry
with the same engine name, CLI version, model and fingerprint (prompts, gate, skill). This module only reads the record, so
worker/fuse.py can import it. The eval itself is in parity.py.
"""
import hashlib
import json
from pathlib import Path

from worker import ROOT, SKILL_DIR

RECORD = Path(__file__).resolve().parent / "parity.json"


def load_record(path=RECORD):
    """The parity record. A missing file clears no engine; a broken one is an error, never a pass."""
    path = Path(path)
    if not path.exists():
        return {"baseline": None, "entries": []}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as err:
        raise ValueError(f"{path.name} is not valid JSON: {err}") from None
    if not isinstance(record, dict) or not isinstance(record.get("entries"), list):
        raise ValueError(f"{path.name} must be an object with an entries list")
    return record


def passing_entry(record, name, version, model):
    """The passing entry for exactly this engine, CLI version and model, or None. An unknown
    version or an unset model is never cleared: Claude Code's own default model can change
    under the same CLI version, a silent model change (G8.3)."""
    if not model or not version or version == "unknown":
        return None
    for entry in record.get("entries") or []:
        if entry.get("passed") is True and \
                (entry.get("engine"), entry.get("version"), entry.get("model")) == (name, version, model):
            return entry
    return None


def _sources():
    """What decides the fusion besides the engine (G9.2): the prompts, the gate and the skill."""
    files = [*sorted((ROOT / "worker" / "prompts").glob("*.md")), ROOT / "worker" / "gate.py",
             ROOT / "worker" / "meaning.py"]
    files += sorted(p for p in SKILL_DIR.rglob("*") if p.is_file()
                    and not {"tests", "__pycache__"} & set(p.relative_to(SKILL_DIR).parts)
                    and p.suffix != ".pyc")
    return files


def fingerprint():
    """A short hash of the prompts, the gate and the skill, the same on Windows and Linux
    (line endings are normalized). A parity entry records it, so a later change shows."""
    h = hashlib.sha256()
    for path in _sources():
        h.update(path.relative_to(ROOT).as_posix().encode("utf-8") + b"\0")
        h.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:16]
