"""A PDF comes back as paragraphs, headings, lists and tables. All text here is synthetic (G2.2)."""
import docx
import pytest
from pypdf import PdfWriter

from worker import docio, pdftext
from worker.tests.sample import make_pdf

A = ["Meghbari Consulting is pleased to send this proposal to Oriel Garments for the new",
     "purchase process. The aim of the project is to cut the order cycle from 17 days to 9",
     "days and to show all committed spend."]
B = ["The work has three phases. In the first phase our team talks to 25 members of staff and",
     "writes down how approvals work today."]


def column(lines, y, x=72, size=11, bold=False, lead=14):
    return [(x, y - i * lead, size, bold, t) for i, t in enumerate(lines)]


def read(tmp_path, *pages):
    return pdftext.read(make_pdf(tmp_path / "in.pdf", [list(p) for p in pages]))


def shape(doc):
    return [(b["kind"], b.get("text") or b.get("rows")) for b in doc["blocks"]]


def test_headings_paragraphs_and_lists_stay_apart(tmp_path):
    doc = read(tmp_path, [
        (72, 760, 22, True, "Offer for Oriel Garments"), (72, 725, 14, True, "1. Summary"),
        *column(A, 705), *column(B, 705 - 3 * 14 - 10),
        (72, 610, 14, True, "2. Next steps"),
        (72, 590, 11, False, "\u2022 Send the signed offer."),
        *column(["\u2022 Name one person who can answer our questions during the first four weeks of the work and", "who can join a weekly call."], 576),
        (72, 548, 11, False, "\u2022 Pay the first part.")])
    assert shape(doc) == [
        ("title", "Offer for Oriel Garments"), ("heading", "1. Summary"), ("para", " ".join(A)), ("para", " ".join(B)),
        ("heading", "2. Next steps"), ("list", "Send the signed offer."),
        ("list", "Name one person who can answer our questions during the first four weeks of the work and who can join a weekly call."),
        ("list", "Pay the first part.")]
    assert [b.get("level") for b in doc["blocks"] if b["kind"] == "heading"] == [1, 1]


def test_without_a_gap_a_short_last_line_ends_a_paragraph(tmp_path):
    assert shape(read(tmp_path, column([*A, *B, *A], 700))) == [("para", " ".join(x)) for x in (A, B, A)]


def test_a_paragraph_goes_on_over_the_page_break_past_the_header_and_the_page_number(tmp_path):
    def page(n, lines):
        return [(72, 810, 9, False, "Meghbari Consulting, confidential"), *column(lines, 760), (290, 30, 9, False, f"Page {n} of 3")]
    doc = read(tmp_path, page(1, [*B, *A[:2]]), page(2, [A[2], *B]), page(3, A))
    assert shape(doc) == [("para", " ".join(B)), ("para", " ".join(A)), ("para", " ".join(B)), ("para", " ".join(A))]
    assert (doc["header"], doc["footer"]) == ("Meghbari Consulting, confidential", "")


def test_a_letter_keeps_its_greeting_and_its_sign_off(tmp_path):
    doc = read(tmp_path, [*column(["Dear Farzana,"], 700), *column(A, 676), *column(["Best regards,", "Tomas Reuter", "Process Analyst"], 610)])
    assert [t for _, t in shape(doc)] == ["Dear Farzana,", " ".join(A), "Best regards,", "Tomas Reuter", "Process Analyst"]


def test_table_rows_become_a_table(tmp_path):
    rows = [["Region", "Revenue", "Growth"], ["North", "$1.2 million", "12%"], ["South", "$0.9 million", "4%"]]
    cells = [(72 + 150 * j, 600 - 18 * i, 11, False, c) for i, row in enumerate(rows) for j, c in enumerate(row)]
    doc = read(tmp_path, [*column(A, 700), *cells, *column(B, 520)])
    assert shape(doc) == [("para", " ".join(A)), ("table", rows), ("para", " ".join(B))]


def test_two_columns_are_read_one_after_the_other(tmp_path):
    left = ["The left column holds this text about", "the terms of payment, which are thirty", "days for every phase."]
    right = ["The right column is about the warranty", "and covers parts and labour for twelve", "months."]
    doc = read(tmp_path, [*column(left, 700), *column(right, 700, x=320)])
    assert shape(doc) == [("para", " ".join(left)), ("para", " ".join(right))]


def test_a_word_cut_at_the_end_of_a_line_is_made_whole(tmp_path):
    # "informa-tion" is one word, and it stands elsewhere in the text. A real hyphen stays.
    (_, text), = shape(read(tmp_path, column([
        "The service-level agreement covers every order that our teams handle, and all informa-",
        "tion about an order is checked twice. This information is kept under the service-",
        "level rules for a year. It also covers every order that leaves the country as a cross-",
        "border sale."], 700)))
    assert "all information about" in text and "service-level rules" in text and "cross-border sale" in text


def test_bold_words_stay_bold(tmp_path):
    doc = read(tmp_path, [(72, 700, 11, True, "Note:"), (106, 700, 11, False, A[0][:70]), *column(A[1:], 686)])
    (block,) = doc["blocks"]
    assert block["runs"][0] == ["Note:", True] and block["runs"][1][1] is False
    assert block["text"].startswith("Note: Meghbari Consulting")


def test_the_word_file_made_from_a_pdf_has_styles_and_a_table(tmp_path):
    src = make_pdf(tmp_path / "in.pdf", [[
        (72, 760, 22, True, "Offer for Oriel Garments"), (72, 725, 14, True, "Summary"), *column(A, 705),
        (72, 640, 11, False, "\u2022 Send the signed offer."),
        (72, 600, 11, False, "Phase"), (250, 600, 11, False, "Fee"), (72, 584, 11, False, "One"), (250, 584, 11, False, "$12,000")]])
    out = docio.to_docx(src, tmp_path / "out.docx")
    d = docx.Document(str(out))
    assert [(p.style.name, p.text) for p in d.paragraphs] == [
        ("Title", "Offer for Oriel Garments"), ("Heading 1", "Summary"), ("Normal", " ".join(A)),
        ("List Bullet", "Send the signed offer.")]
    assert [[c.text for c in r.cells] for r in d.tables[0].rows] == [["Phase", "Fee"], ["One", "$12,000"]]
    assert [b["kind"] for b in docio.extract(out)] == ["keep", "keep", "para", "keep"]


def encrypted(tmp_path, password):
    writer = PdfWriter(clone_from=str(make_pdf(tmp_path / "in.pdf", [column(A, 700)])))
    writer.encrypt(password, "owner", algorithm="AES-256")
    writer.write(str(tmp_path / "locked.pdf"))
    return tmp_path / "locked.pdf"


def test_a_pdf_that_opens_without_a_password_is_read(tmp_path):
    # Locked against printing or copying only: the site can read it, so the worker must too.
    assert pdftext.read(encrypted(tmp_path, ""))["blocks"][0]["text"] == " ".join(A)


def test_a_locked_an_empty_and_a_broken_pdf_say_what_is_wrong(tmp_path):
    with pytest.raises(ValueError, match="password"):
        pdftext.read(encrypted(tmp_path, "secret"))
    with pytest.raises(ValueError, match="no text"):
        pdftext.read(make_pdf(tmp_path / "scan.pdf", [[]]))
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4 and then nothing")
    with pytest.raises(ValueError, match="could not be read"):
        pdftext.read(broken)


def test_a_pdf_that_takes_too_long_is_given_up(tmp_path):
    with pytest.raises(ValueError, match="took longer"):
        pdftext.read(make_pdf(tmp_path / "in.pdf", [column(A, 700)]), timeout=0.01)
