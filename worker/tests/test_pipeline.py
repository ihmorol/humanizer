import json

import docx
import pytest

from worker import pipeline
from worker.fuse import FuseError
from worker.tests.sample import LONG, LONG2, make_docx

CFG = dict(copies=5, target_human=90, max_rounds=3, chunk_target=900, chunk_max=1000)


class FakeSW:
    def __init__(self, job, scores):
        self.job, self.scores, self.calls = job, list(scores), []

    def copies(self, chunk, n, start=1):
        self.calls.append(("copies", chunk, n, start))
        for v in range(start, n + 1):
            (self.job / chunk / f"v{v:02d}.json").write_text("{}", encoding="utf-8")

    def check(self, name):
        self.calls.append(("check", name))
        return self.scores.pop(0)


class NoCalls:
    def copies(self, *a):
        raise AssertionError("copies called again")

    def check(self, *a):
        raise AssertionError("check called again")


def fake_fuse(job, chunk, n_paras, round_no, scores):
    original = (job / "chunks" / f"{chunk}.txt").read_text(encoding="utf-8").strip().split("\n\n")
    text = "\n\n".join(p.replace("revenue", f"income r{round_no}") for p in original)
    (job / chunk / f"round-{round_no}.txt").write_text(text, encoding="utf-8")


def no_fuse(*a):
    raise AssertionError("fuse called again")


def test_docx_in_humanized_docx_out(tmp_path):
    job = tmp_path / "job"
    sw = FakeSW(job, [80, 92])
    report = pipeline.process(job, make_docx(tmp_path / "in.docx"), sw, fake_fuse, CFG)
    doc = docx.Document(str(job / "result.docx"))
    assert [p.text for p in doc.paragraphs] == [
        "Quarterly Review", LONG.replace("revenue", "income r2"), "Prepared by Ana", LONG2]
    assert doc.tables[0].cell(0, 0).text == LONG
    assert report["score"] == 92
    assert report["chunks"][0]["best_round"] == 2
    assert [c for c in sw.calls if c[0] == "copies"] == [("copies", "chunk_01", 5, 1)]


def test_a_second_run_resumes_without_redoing_work(tmp_path):
    job = tmp_path / "job"
    src = make_docx(tmp_path / "in.docx")
    first = pipeline.process(job, src, FakeSW(job, [95]), fake_fuse, CFG)
    assert pipeline.process(job, src, NoCalls(), no_fuse, CFG) == first


def test_keeps_the_best_round_when_the_target_is_missed(tmp_path):
    job = tmp_path / "job"
    report = pipeline.process(job, make_docx(tmp_path / "in.docx"), FakeSW(job, [70, 85, 80]), fake_fuse, CFG)
    chunk = report["chunks"][0]
    assert (chunk["best_round"], chunk["score"], chunk["below_target"]) == (2, 85, True)


def test_no_humanizable_text_is_an_error(tmp_path):
    src = tmp_path / "in.txt"
    src.write_text("Too short.", encoding="utf-8")
    with pytest.raises(ValueError, match="no paragraphs"):
        pipeline.process(tmp_path / "job", src, NoCalls(), no_fuse, CFG)


def test_a_bad_round_file_is_fused_again(tmp_path):
    job = tmp_path / "job"
    src = make_docx(tmp_path / "in.docx")

    def bad_fuse(job, chunk, n_paras, round_no, scores):
        (job / chunk / f"round-{round_no}.txt").write_text("only one paragraph", encoding="utf-8")
        raise FuseError("broken contract")

    with pytest.raises(FuseError):
        pipeline.process(job, src, FakeSW(job, []), bad_fuse, CFG)
    sw = FakeSW(job, [95])
    report = pipeline.process(job, src, sw, fake_fuse, CFG)
    assert report["chunks"][0]["score"] == 95
    assert sw.calls == [("check", "chunk_01/round-1.txt")]


def test_copies_resume_from_the_next_copy(tmp_path):
    job = tmp_path / "job"
    src = make_docx(tmp_path / "in.docx")

    class Limited(FakeSW):
        def copies(self, chunk, n, start=1):
            for v in range(1, 4):
                (self.job / chunk / f"v{v:02d}.json").write_text("{}", encoding="utf-8")
            raise RuntimeError("daily limit")

    with pytest.raises(RuntimeError, match="daily limit"):
        pipeline.process(job, src, Limited(job, []), fake_fuse, CFG)
    sw = FakeSW(job, [95])
    pipeline.process(job, src, sw, fake_fuse, CFG)
    assert sw.calls[0] == ("copies", "chunk_01", 5, 4)


def test_save_leaves_no_temp_file(tmp_path):
    pipeline._save(tmp_path / "a.json", {"x": 1})
    assert json.loads((tmp_path / "a.json").read_text(encoding="utf-8")) == {"x": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]


def test_source_words_count_a_typed_list_number_too(tmp_path):
    # The site counts "1." as a word, so the worker's own count must do the same.
    d = docx.Document()
    d.add_paragraph("1. " + LONG)
    d.save(str(tmp_path / "in.docx"))
    (tmp_path / "job").mkdir()
    pipeline.prepare(tmp_path / "job", tmp_path / "in.docx", CFG)
    assert pipeline.source_words(tmp_path / "job") == len(LONG.split()) + 1


def test_source_words_counts_every_paragraph(tmp_path):
    src = make_docx(tmp_path / "in.docx")
    job = tmp_path / "job"
    job.mkdir()
    pipeline.prepare(job, src, CFG)
    blocks = json.loads((job / "blocks.json").read_text(encoding="utf-8"))
    assert pipeline.source_words(job) == sum(len(b["text"].split()) for b in blocks)
    assert pipeline.source_words(job) >= len(LONG.split()) + len(LONG2.split())
