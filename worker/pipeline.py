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
    return sum(word_count(b["text"]) for b in _load(Path(job) / "blocks.json"))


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


def _rounds(job, name, n_paras, sw, fuse, cfg):
    """Fuse, score, revise until the target or max_rounds. Returns (best round, score)."""
    folder = job / name
    scores = {int(r): s for r, s in (_load(folder / "scores.json") or {}).items()}
    for r in range(1, cfg["max_rounds"] + 1):
        if r not in scores:
            try:
                read_fused(folder / f"round-{r}.txt", n_paras)
            except FuseError:
                fuse(job, name, n_paras, r, scores)
            pct = sw.check(f"{name}/round-{r}.txt")
            if pct is None:
                raise RuntimeError(f"{name} round {r}: StealthWriter gave no score")
            scores[r] = pct
            _save(folder / "scores.json", scores)
        if scores[r] >= cfg["target_human"]:
            break
    best = max(scores, key=lambda r: (scores[r], -r))
    return best, scores[best]


def process(job, src, sw, fuse, cfg):
    job = Path(job)
    job.mkdir(parents=True, exist_ok=True)
    source, chunks = prepare(job, src, cfg)
    if not chunks:
        raise ValueError("no paragraphs long enough to humanize")
    fused, rows = [], []
    for k, chunk in enumerate(chunks, 1):
        name = f"chunk_{k:02d}"
        (job / name).mkdir(exist_ok=True)
        have = len(list((job / name).glob("v*.json")))
        if have < cfg["copies"]:
            sw.copies(name, cfg["copies"], have + 1)
        best, score = _rounds(job, name, len(chunk), sw, fuse, cfg)
        fused.append(read_fused(job / name / f"round-{best}.txt", len(chunk)))
        rows.append({"chunk": name, "words": sum(word_count(t) for _, t in chunk), "best_round": best,
                     "score": score, "below_target": score < cfg["target_human"]})
    docio.rebuild(source, chunker.assemble(chunks, fused), job / "result.docx")
    words = sum(r["words"] for r in rows)
    report = {"words": words, "score": round(sum(r["score"] * r["words"] for r in rows) / words, 1),
              "chunks": rows}
    _save(job / "report.json", report)
    return report
