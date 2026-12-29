import io
import json
import zipfile

import docx
import pytest
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from worker import ROOT, docio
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
    runs = doc.paragraphs[3].runs  # most of it was plain, so it stays plain
    assert len(runs) == 1 and not runs[0].bold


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


# Plan 6: pasted text, odd characters, formatting inside a paragraph.
def lines(*rows):
    return docio.paragraphs_from_text("\n".join(rows))


SHORT = "Revenue grew in every region this year."
LONGER = LONG + " " + LONG2


def test_text_with_one_line_per_paragraph_keeps_its_paragraphs():
    # What a browser gives for text pasted from Word or Google Docs.
    rows = ["Summary", LONGER, SHORT, LONGER, "Next steps", LONG2]
    assert lines(*rows) == rows


def test_a_wrapped_email_joins_its_lines_but_not_its_greeting_or_sign_off():
    assert lines(
        "Dear Farzana,",
        "",
        "Thank you for the call on Tuesday. As agreed, the move to the new office will",
        "take place on 24 April, and the facilities team has 12 days to finish the",
        "network. Please tell me by Friday if this is a problem.",
        "",
        "Best regards,",
        "Tomas Reuter",
        "Process Analyst") == [
        "Dear Farzana,",
        "Thank you for the call on Tuesday. As agreed, the move to the new office will take place on 24 April, "
        "and the facilities team has 12 days to finish the network. Please tell me by Friday if this is a problem.",
        "Best regards,", "Tomas Reuter", "Process Analyst"]


def test_list_items_in_text_stay_apart():
    assert lines(
        "These points need to be done before the move to the new office can start:",
        "- Send the floor plan to all heads of department before the end of next week,",
        "  with the names of the people who sit in each room.",
        "- Test the doors.",
        "1. First",
        "2) Second") == [
        "These points need to be done before the move to the new office can start:",
        "- Send the floor plan to all heads of department before the end of next week, with the names of the people who sit in each room.",
        "- Test the doors.", "1. First", "2) Second"]


def test_control_characters_never_reach_the_word_file(tmp_path):
    src = tmp_path / "in.txt"
    src.write_text("The team\x00 met\x07 the\x08 target.\x0bA new line.\x0cA new page.\ufeff Soft\u00adhyphen.", encoding="utf-8")
    out = docio.to_docx(src, tmp_path / "out.docx")
    assert [p.text for p in docx.Document(str(out)).paragraphs] == ["The team met the target.", "A new line.", "A new page. Softhyphen."]


def test_a_text_file_from_windows_is_read(tmp_path):
    src = tmp_path / "in.txt"
    src.write_bytes("The client\u2019s budget \u2013 \u20ac5,000 \u2013 is fixed.".encode("cp1252"))
    assert docx.Document(str(docio.to_docx(src, tmp_path / "a.docx"))).paragraphs[0].text == "The client\u2019s budget \u2013 \u20ac5,000 \u2013 is fixed."
    src.write_bytes("Alpha para.".encode("utf-16"))
    assert docx.Document(str(docio.to_docx(src, tmp_path / "b.docx"))).paragraphs[0].text == "Alpha para."


def rewritten(tmp_path, parts, new):
    """[(text, bold, italic)] of a paragraph made of (text, style) parts, after its text was replaced."""
    d = docx.Document()
    p = d.add_paragraph()
    for text, style in parts:
        run = p.add_run(text)
        run.bold, run.italic = "b" in style or None, "i" in style or None
    d.save(str(tmp_path / "in.docx"))
    docio.rebuild(tmp_path / "in.docx", {0: new}, tmp_path / "out.docx")
    return [(r.text, bool(r.bold), bool(r.italic)) for r in docx.Document(str(tmp_path / "out.docx")).paragraphs[0].runs]


def test_a_bold_lead_in_stays_bold_and_the_rest_does_not(tmp_path):
    assert rewritten(tmp_path, [("Summary.", "b"), (" The team met the target this quarter.", "")],
                     "Summary. This quarter the team hit the target.") == [
        ("Summary.", True, False), (" This quarter the team hit the target.", False, False)]


def test_bold_and_italic_words_inside_a_paragraph_keep_their_look(tmp_path):
    assert rewritten(tmp_path, [("We signed with ", ""), ("North", "b"), ("wind ", "b"), ("in May, a ", ""), ("very", "i"), (" good deal.", "")],
                     "In May we signed a good deal with Northwind.") == [
        ("In May we signed a good deal with ", False, False), ("Northwind", True, False), (".", False, False)]


def test_a_paragraph_that_was_all_bold_stays_bold(tmp_path):
    assert rewritten(tmp_path, [("The team met ", "b"), ("the target.", "b")], "The target was met.") == [("The target was met.", True, False)]


def test_a_typed_number_or_bullet_is_not_part_of_the_text(tmp_path):
    # Word's own numbers are not in the text at all. Typed ones went to the engine and could be lost.
    d = docx.Document()
    for t in ("1. " + LONG, "(b) " + LONG, "\u2022\t" + LONG, "2026 was a good year for the whole team in Dhaka."):
        d.add_paragraph(t)
    d.save(str(tmp_path / "in.docx"))
    blocks = docio.extract(tmp_path / "in.docx")
    assert [(b["kind"], b["text"]) for b in blocks] == [("para", LONG)] * 3 + [("para", "2026 was a good year for the whole team in Dhaka.")]
    docio.rebuild(tmp_path / "in.docx", {i: "New text." for i in range(4)}, tmp_path / "out.docx")
    assert [p.text for p in docx.Document(str(tmp_path / "out.docx")).paragraphs] == [
        "1. New text.", "(b) New text.", "\u2022\tNew text.", "New text."]


def test_a_word_file_that_unpacks_too_large_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(docio, "MAX_UNPACKED_MB", 1)
    src = make_docx(tmp_path / "in.docx")
    with zipfile.ZipFile(src, "a", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/media/big.xml", b"0" * (2 * 1024 * 1024))
    assert src.stat().st_size < 100_000
    with pytest.raises(ValueError, match="too large"):
        docio.to_docx(src, tmp_path / "out.docx")


def test_a_file_that_is_no_word_file_says_so(tmp_path):
    src = tmp_path / "in.docx"
    src.write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="not a Word file"):
        docio.to_docx(src, tmp_path / "out.docx")
    with io.BytesIO() as f:
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("hello.txt", "hi")
        src.write_bytes(f.getvalue())
    with pytest.raises(ValueError, match="not a Word file"):
        docio.to_docx(src, tmp_path / "out.docx")


PASTED = json.loads((ROOT / "web" / "tests" / "fixtures" / "pasted.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", PASTED, ids=lambda c: c["name"])
def test_the_site_and_the_worker_find_the_same_paragraphs_in_a_paste(tmp_path, case):
    """web/tests/words.test.ts reads the same examples: what the site takes, the worker must be able to rewrite."""
    src = tmp_path / "in.txt"
    src.write_bytes(case["text"].encode("utf-8"))
    assert docio.paragraphs_from_text(case["text"]) == case["paragraphs"]
    blocks = docio.extract(docio.to_docx(src, tmp_path / "out.docx"))
    assert sum(len(b["text"].split()) for b in blocks if b["kind"] == "para") == case["rewritten"]


def test_a_block_without_spaces_stays_as_it_is(tmp_path):
    """The number check takes hours for a long run of digits and commas, and all other orders would wait."""
    doc = docx.Document()
    for text in (LONG, f"{LONG} {'1,' * 3000}", f"{LONG} https://example.com/{'a' * 300}"):
        doc.add_paragraph(text)
    doc.save(str(tmp_path / "in.docx"))
    assert [b["kind"] for b in docio.extract(tmp_path / "in.docx")] == ["para", "keep", "para"]
