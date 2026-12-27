"""Small business files for tests: a DOCX with a heading, two long paragraphs, a short line and a
table, and PDFs with text at exact places."""
from pathlib import Path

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


def make_pdf(path, pages):
    """A PDF with one text per tuple: pages = [[(x, y, size, bold, text), ...], ...]. y counts from
    the bottom of the page, as PDFs do."""
    def esc(t):
        return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Kids [{' '.join(f'{5 + 2 * i} 0 R' for i in range(len(pages)))}] /Count {len(pages)} >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    for i, texts in enumerate(pages):
        content = "\n".join(f"BT /F{2 if bold else 1} {size} Tf {x} {y} Td ({esc(t)}) Tj ET" for x, y, size, bold, t in texts)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {6 + 2 * i} 0 R "
                       "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>")
        objects.append(f"<< /Length {len(content.encode('cp1252'))} >>\nstream\n{content}\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode("cp1252")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(b"%010d 00000 n \n" % n for n in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    Path(path).write_bytes(out)
    return Path(path)
