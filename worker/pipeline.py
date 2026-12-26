"""One order, start to finish, in its own folder. Every step skips work already
on disk, so a stopped run continues where it left off.

job/
  source.docx               the customer's file as a DOCX
  blocks.json               paragraphs, and which ones get humanized
  chunks.json, chunks/chunk_01.txt ...
  chunk_01/v01.json ...     StealthWriter copies
  chunk_01/round-1.txt, scores.json, log.md
  result.docx, report.json
"""
import json
from pathlib import Path

from textparts import word_count
from worker import chunker, docio
from worker.budget import Budget
from worker.fuse import FuseError, read_fused


def _load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _save(path, data):
    """Through a temporary file: a crash mid-write must not leave broken JSON behind."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


def source_words(job):
    """Every word in the prepared document, kept paragraphs included."""
    return sum(word_count(b.get("lead", "") + b["text"]) for b in _load(Path(job) / "blocks.json"))


def prepare(job, src, cfg):
    source = job / "source.docx"
    if not source.exists():
        docio.to_docx(src, source)
    blocks = _load(job / "blocks.json")
    if blocks is None:
        blocks = docio.extract(source)
        _save(job / "blocks.json", blocks)
    chunks = _load(job / "chunks.json")
    if chunks is None:
        chunks = chunker.make_chunks(blocks, cfg["chunk_target"], cfg["chunk_max"])
        (job / "chunks").mkdir(exist_ok=True)
        for k, chunk in enumerate(chunks, 1):
            (job / "chunks" / f"chunk_{k:02d}.txt").write_text(chunker.chunk_text(chunk) + "\n", encoding="utf-8")
        _save(job / "chunks.json", chunks)
    return source, chunks


def _scan(job, path, sw, max_scans):
    """One detector scan, inside the order's budget (G8.5)."""
    budget = Budget(job)
    budget.spend("scans", max_scans)
    try:
        return sw.check(path)
    except Exception as err:  # a login page or the daily limit uses no scan
        if not getattr(err, "scan_used", False):
            budget.give_back("scans")
        raise


def _rounds(job, name, n_paras, sw, fuse, cfg, max_scans):
    """Fuse, score, revise until the target or max_rounds. Returns (best round, score)."""
    folder = job / name
    scores = {int(r): s for r, s in (_load(folder / "scores.json") or {}).items()}
    for r in range(1, cfg["max_rounds"] + 1):
        if r not in scores:
            try:
                read_fused(folder / f"round-{r}.txt", n_paras)
            except FuseError:
                fuse(job, name, n_paras, r, scores)
            pct = _scan(job, f"{name}/round-{r}.txt", sw, max_scans)
            if pct is None:
                raise RuntimeError(f"{name} round {r}: StealthWriter gave no score")
            scores[r] = pct
            _save(folder / "scores.json", scores)
        if scores[r] >= cfg["target_human"]:
            break
    best = max(scores, key=lambda r: (scores[r], -r))
    return best, scores[best]


def _engine_details(folder, best):
    """Who fused the round we kept, what every round used, and the text the gate let through
    unchanged (G7.4). Empty for a job from before the meta files."""
    metas = {int(p.name.split("-")[1].split(".")[0]): _load(p) for p in folder.glob("round-*.meta.json") if ".failed." not in p.name}
    usages = [t["usage"] for m in metas.values() for t in m.get("tries", []) if t.get("usage")]
    kept = metas.get(best) or {}
    return {"engine": kept.get("engine"), "model": kept.get("model"), "version": kept.get("version"),
            "tokens": sum((u.get("input_tokens") or 0) + (u.get("output_tokens") or 0) for u in usages),
            "cost_usd": round(sum(u.get("cost_usd") or 0 for u in usages), 4),
            "warnings": (kept.get("gate") or {}).get("warnings", [])}


def process(job, src, sw, fuse, cfg):
    job = Path(job)
    job.mkdir(parents=True, exist_ok=True)
    source, chunks = prepare(job, src, cfg)
    if not chunks:
        raise ValueError("no paragraphs long enough to humanize")
    max_scans = cfg.get("max_scans_per_order") or len(chunks) * (cfg["max_rounds"] + 1)
    fused, rows = [], []
    for k, chunk in enumerate(chunks, 1):
        name = f"chunk_{k:02d}"
        (job / name).mkdir(exist_ok=True)
        have = len(list((job / name).glob("v*.json")))
        if have < cfg["copies"]:
            sw.copies(name, cfg["copies"], have + 1)
        best, score = _rounds(job, name, len(chunk), sw, fuse, cfg, max_scans)
        fused.append(read_fused(job / name / f"round-{best}.txt", len(chunk)))
        rows.append({"chunk": name, "words": sum(word_count(t) for _, t in chunk), "best_round": best,
                     "score": score, "below_target": score < cfg["target_human"], **_engine_details(job / name, best)})
    docio.rebuild(source, chunker.assemble(chunks, fused), job / "result.docx")
    words = sum(r["words"] for r in rows)
    report = {"words": words, "score": round(sum(r["score"] * r["words"] for r in rows) / words, 1),
              "chunks": rows}
    _save(job / "report.json", report)
    return report
