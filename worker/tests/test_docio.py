import docx
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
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


def test_links_fields_title_and_short_lines_are_kept(tmp_path):
    d = docx.Document()
    d.add_heading("Annual Plan", level=0)  # Title style
    d.add_paragraph("one two three four five six seven")  # 7 words
    d.add_paragraph("one two three four five six seven eight")  # 8 words
    p = d.add_paragraph("See the full pricing details and all the terms on our ")
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), d.part.relate_to("https://example.com", RT.HYPERLINK, is_external=True))
    run = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "website"
    run.append(t)
    link.append(run)
    p._p.append(link)
    q = d.add_paragraph("This report keeps its page number field in the same line here ")
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    q._p.append(fld)
    r = d.add_paragraph("Old documents store their links as a field code inside a run ")
    instr = OxmlElement("w:instrText")
    instr.text = 'HYPERLINK "https://example.com"'
    r.add_run()._r.append(instr)
    d.save(str(tmp_path / "k.docx"))
    assert [b["kind"] for b in docio.extract(tmp_path / "k.docx")] == [
        "keep", "keep", "para", "keep", "keep", "keep"]
