"""A small business DOCX for tests: heading, two long paragraphs, a short line, a table."""
import docx

LONG = "The quarterly report shows that revenue grew by twelve percent while costs stayed flat."
LONG2 = "Our main client renewed the contract for two years and asked for weekly progress calls."


def make_docx(path):
    d = docx.Document()
    d.add_heading("Quarterly Review", level=1)
    d.add_paragraph(LONG)
    d.add_paragraph("Prepared by Ana")
    table = d.add_table(rows=1, cols=1)
    table.cell(0, 0).text = LONG
    p = d.add_paragraph()
    p.add_run("Our main client ").bold = True
    p.add_run(LONG2[len("Our main client "):])
    d.save(str(path))
    return path
