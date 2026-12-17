import pytest

from worker import chunker


def para(i, words):
    return {"i": i, "kind": "para", "text": " ".join(["word"] * (words - 1) + ["end."])}


def indices(chunks):
    return [[i for i, _ in c] for c in chunks]


def test_groups_paragraphs_up_to_target():
    assert indices(chunker.make_chunks([para(0, 400), para(1, 400), para(2, 400)])) == [[0, 1], [2]]


def test_keep_blocks_are_left_out():
    blocks = [para(0, 50), {"i": 1, "kind": "keep", "text": "Heading"}, para(2, 50)]
    assert indices(chunker.make_chunks(blocks)) == [[0, 2]]


def test_long_paragraph_splits_at_sentences_and_rejoins():
    text = " ".join(f"This is sentence number {k} of many." for k in range(300))  # 2,100 words
    chunks = chunker.make_chunks([{"i": 5, "kind": "para", "text": text}])
    assert len(chunks) == 3
    assert all(i == 5 for c in chunks for i, _ in c)
    assert all(len(chunker.chunk_text(c).split()) <= 1000 for c in chunks)
    fused = [[t for _, t in c] for c in chunks]
    assert chunker.assemble(chunks, fused) == {5: text}


def test_assemble_rejects_wrong_paragraph_count():
    chunks = [[(0, "a"), (1, "b")]]
    with pytest.raises(ValueError):
        chunker.assemble(chunks, [["only one"]])


def test_a_small_tail_is_not_merged_past_the_limit():
    assert indices(chunker.make_chunks([para(0, 900), para(1, 140)])) == [[0], [1]]
