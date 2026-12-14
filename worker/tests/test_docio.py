from worker import docio
from worker.tests.sample import LONG, LONG2, make_docx


def test_extract_marks_only_long_body_paragraphs(tmp_path):
    blocks = docio.extract(make_docx(tmp_path / "in.docx"))
    assert [(b["i"], b["kind"], b["text"]) for b in blocks] == [
        (0, "keep", "Quarterly Review"),
        (1, "para", LONG),
        (2, "keep", "Prepared by Ana"),
        (3, "para", LONG2),
    ]
