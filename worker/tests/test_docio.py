import docx
import pytest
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


def test_text_paragraphs_join_wrapped_lines():
    assert docio.paragraphs_from_text("First line one\nline two.\n\n\nSecond para.\r\n") == [
        "First line one line two.", "Second para."]


def test_txt_becomes_editable_docx(tmp_path):
    src = tmp_path / "in.txt"
    src.write_text("Alpha para.\n\nBeta para.", encoding="utf-8")
    out = docio.to_docx(src, tmp_path / "out.docx")
    assert [p.text for p in docx.Document(str(out)).paragraphs] == ["Alpha para.", "Beta para."]


def test_unsupported_type_is_refused(tmp_path):
    src = tmp_path / "in.odt"
    src.write_bytes(b"x")
    with pytest.raises(ValueError):
        docio.to_docx(src, tmp_path / "out.docx")


def test_rebuild_replaces_only_given_paragraphs(tmp_path):
    src = make_docx(tmp_path / "in.docx")
    out = tmp_path / "out.docx"
    docio.rebuild(src, {1: "New first text.", 3: "New second text."}, out)
    doc = docx.Document(str(out))
    assert [p.text for p in doc.paragraphs] == [
        "Quarterly Review", "New first text.", "Prepared by Ana", "New second text."]
    assert doc.paragraphs[0].style.name == "Heading 1"
    assert doc.tables[0].cell(0, 0).text == LONG
    runs = doc.paragraphs[3].runs
    assert len(runs) == 1 and runs[0].bold is True


def test_only_plain_text_paragraphs_are_humanized(tmp_path):
    d = docx.Document()
    base = "This paragraph is long enough to be humanized if it were plain text only."

    def para_with(child_of_run=None, child_of_p=None):
        p = d.add_paragraph(base)
        if child_of_run is not None:
            p.add_run()._r.append(child_of_run)
        if child_of_p is not None:
            p._p.append(child_of_p)

    fn = OxmlElement("w:footnoteReference")
    fn.set(qn("w:id"), "1")
    para_with(child_of_run=fn)
    para_with(child_of_run=OxmlElement("w:drawing"))
    p = d.add_paragraph(base)
    run = p.add_run()
    run._r.append(OxmlElement("w:br"))
    run._r.append(OxmlElement("w:br"))
    ins = OxmlElement("w:ins")
    ins.set(qn("w:id"), "2")
    ins.set(qn("w:author"), "Ana")
    ins.append(OxmlElement("w:r"))
    para_with(child_of_p=ins)
    para_with(child_of_p=OxmlElement("w:sdt"))
    d.add_paragraph(base)
    d.save(str(tmp_path / "n.docx"))
    assert [b["kind"] for b in docio.extract(tmp_path / "n.docx")] == ["keep"] * 5 + ["para"]


def test_txt_with_a_bom_has_no_stray_character(tmp_path):
    src = tmp_path / "in.txt"
    src.write_bytes(b"\xef\xbb\xbfAlpha para.\n\nBeta para.")
    out = docio.to_docx(src, tmp_path / "out.docx")
    assert docx.Document(str(out)).paragraphs[0].text == "Alpha para."
