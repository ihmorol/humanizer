import sys

import pytest

from worker import fuse

FAKE_CLAUDE = r'''
import re, sys
prompt = sys.stdin.read()
out = re.search(r"Output file: (.+)", prompt).group(1).strip()
open(out, "w", encoding="utf-8").write("One.\n\nTwo.\n")
'''


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_read_fused_accepts_the_right_shape(tmp_path):
    assert fuse.read_fused(write(tmp_path / "r.txt", "A.\n\nB.\n"), 2) == ["A.", "B."]


@pytest.mark.parametrize("text", ["A.\n\nB.\n\nC.", "```\nA.\n\nB.\n```"])
def test_read_fused_rejects_a_broken_contract(tmp_path, text):
    with pytest.raises(fuse.FuseError):
        fuse.read_fused(write(tmp_path / "r.txt", text), 2)


def test_read_fused_rejects_a_missing_file(tmp_path):
    with pytest.raises(fuse.FuseError):
        fuse.read_fused(tmp_path / "missing.txt", 2)


def test_fuse_runs_claude_and_returns_paragraphs(tmp_path):
    (tmp_path / "chunk_01").mkdir()
    paras = fuse.fuse(tmp_path, "chunk_01", 2, 1, {}, cmd=[sys.executable, "-c", FAKE_CLAUDE], timeout=60)
    assert paras == ["One.", "Two."]
    assert (tmp_path / "chunk_01" / "round-1.txt").exists()


def test_claude_failure_raises(tmp_path):
    with pytest.raises(fuse.FuseError, match="exited 3"):
        fuse.run_claude("hi", [sys.executable, "-c", "import sys; sys.exit(3)"], 60)


def test_revise_prompt_carries_the_scores(tmp_path):
    text = fuse.render("revise", original="o", n_paras=2, copies="c", log="l", out="x",
                       round=3, prev=2, prev_score=80, best=1, best_score=85)
    assert "Round 2 (c/round-2.txt) scored 80% human" in text
    assert "round 1 at 85%" in text
