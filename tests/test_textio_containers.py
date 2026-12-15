"""The synthetic-data scan only sees what textio extracts: cover every container shape."""

import time
from email.message import EmailMessage

import docx
import openpyxl

from tabco.pii import scan_text
from tabco.textio import extract_text


def _flags(path):
    return sorted({f.value for f in scan_text(extract_text(path), [])})


def test_xlsx_keyword_in_header_row_or_adjacent_cell(tmp_path):
    p = tmp_path / "base.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["Nombre", "C.C.", "Celular"])
    ws.append(["Ana", "79.123.456", "601 345 6789"])
    ws.append(["Luis", "00.000.311", "+57 601 000 0412"])
    ws.append(["Cédula", "52123456"])          # keyword and value in adjacent cells
    wb.save(p)
    assert _flags(p) == ["52123456", "601 345 6789", "79.123.456"]


def test_docx_nested_tables_headers_and_comments_are_scanned(tmp_path):
    p = tmp_path / "doc.docx"
    d = docx.Document()
    outer = d.add_table(rows=1, cols=2)
    outer.cell(0, 0).text = "Datos"
    inner = outer.cell(0, 1).add_table(rows=1, cols=2)
    inner.cell(0, 0).text = "C.C."
    inner.cell(0, 1).text = "79.123.456"
    d.sections[0].header.add_paragraph("NIT 830.123.456-7")
    run = d.add_paragraph().add_run("texto comentado")
    d.add_comment(run, text="Llamar al 315 123 4567", author="Revisor")
    d.save(p)
    assert _flags(p) == ["315 123 4567", "79.123.456", "830.123.456-7"]


def test_eml_html_part_and_attachments_are_scanned(tmp_path):
    att = tmp_path / "anexo.docx"
    a = docx.Document(); a.add_paragraph("Contratista C.C. 52.123.456"); a.save(att)
    m = EmailMessage()
    m["From"] = "socia@firma.example"; m["To"] = "asociado@firma.example"; m["Subject"] = "x"
    m.set_content("Texto plano sin datos.")
    m.add_alternative("<p>Contacto: juan@gmail.com, C.C.&nbsp;79.123.456</p>", subtype="html")
    m.add_attachment("Tel: 601 345 6789", filename="nota.txt")
    m.add_attachment(att.read_bytes(), maintype="application",
                     subtype="vnd.openxmlformats-officedocument.wordprocessingml.document", filename="anexo.docx")
    p = tmp_path / "c.eml"; p.write_bytes(bytes(m))
    found = scan_text(extract_text(p), [])
    assert {f.kind for f in found} == {"identifier_not_fictitious", "email_domain_not_reserved"}
    assert {"79.123.456", "601 345 6789", "52.123.456"} <= {f.value for f in found}


def test_scan_is_linear_on_adversarial_input():
    for s in ["NIT " + "No. " * 20000 + "x", "C.C. " + " " * 50000 + "1", "Tel " + "Bogotá " * 20000,
              "3" * 60000, "Tel: " + "1 " * 30000, "cuenta " + "Banco Del " * 10000]:
        t = time.perf_counter(); scan_text(s, []); assert time.perf_counter() - t < 0.5


# ── adversarial review, round 2 ────────────────────────────────────

def test_xlsx_title_row_above_header_comments_and_page_header(tmp_path):
    from openpyxl.comments import Comment
    p = tmp_path / "t.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["Relación de trabajadores — diciembre 2026"])
    ws.append(["Nombre", "C.C."])
    ws.append(["Ana", "79.123.456"])
    ws["A3"].comment = Comment("Celular de Ana: 315 123 4567", "RRHH")
    ws.oddHeader.center.text = "NIT 830.123.456-7"
    wb.save(p)
    assert _flags(p) == ["315 123 4567", "79.123.456", "830.123.456-7"]


def test_docx_properties_and_hyperlinks(tmp_path):
    p = tmp_path / "d.docx"
    d = docx.Document(); d.add_paragraph("Texto")
    d.core_properties.author = "juan@gmail.com"
    part = d.part
    part.relate_to("mailto:maria@hotmail.com", docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    d.save(p)
    found = {f.value for f in scan_text(extract_text(p), [])}
    assert {"juan@gmail.com", "maria@hotmail.com"} <= found


def test_eml_forwarded_headers_and_csv_attachment(tmp_path):
    inner = EmailMessage()
    inner["From"] = "cliente@empresa.com.co"; inner["To"] = "socia@firma.example"; inner["Subject"] = "datos"
    inner.set_content("ver adjunto")
    m = EmailMessage()
    m["From"] = "socia@firma.example"; m["To"] = "asociado@firma.example"; m["Subject"] = "RV"
    m.set_content("Reenvío")
    m.add_attachment(inner)
    m.add_attachment("nombre,cedula\nAna,79123456\n", subtype="csv", filename="base.csv")
    p = tmp_path / "f.eml"; p.write_bytes(bytes(m))
    found = {f.value for f in scan_text(extract_text(p), [])}
    assert "cliente@empresa.com.co" in found and any("79123456" in v for v in found)


def test_odd_but_valid_emails_do_not_crash_and_unscanned_parts_are_marked(tmp_path):
    from tabco.textio import UNREADABLE, UNSCANNED
    raw = (b"From: a@firma.example\nTo: b@firma.example\nSubject: x\nMIME-Version: 1.0\n"
           b"Content-Type: multipart/mixed; boundary=XX\n\n--XX\nContent-Type: text/plain; charset=x-unknown-cs\n\n"
           b"C.C. 79.123.456\n--XX\nContent-Type: application/octet-stream\nContent-Disposition: attachment; "
           b"filename=roto.docx\n\nnot a zip\n--XX\nContent-Type: application/pdf\nContent-Disposition: attachment; "
           b"filename=anexo.pdf\n\n%PDF-1.4\n--XX\nContent-Type: application/zip\nContent-Disposition: attachment; "
           b"filename=anexo.zip\n\nPK\n--XX--\n")
    p = tmp_path / "e.eml"; p.write_bytes(raw)
    text = extract_text(p)
    assert "79.123.456" in {f.value for f in scan_text(text, [])}
    assert f"{UNREADABLE}roto.docx" in text and f"{UNSCANNED}anexo.zip" in text
    # R3-CD-10: a .pdf attachment goes through extract_text: this truncated one cannot be read
    # (or, without pdfplumber, is reported as not scanned)
    try:
        import pdfplumber  # noqa: F401
        assert f"{UNREADABLE}anexo.pdf" in text
    except ImportError:
        assert f"{UNSCANNED}anexo.pdf" in text


def test_header_with_a_year_is_still_a_label(tmp_path):
    p = tmp_path / "y.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["Nombre", "Cédula (Decreto 1074 de 2015)"]); ws.append(["Ana", "79123456"])
    wb.save(p)
    assert _flags(p) == ["79123456"]


def test_stacked_tables_do_not_share_labels(tmp_path):
    p = tmp_path / "s.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["Nombre", "Cédula"]); ws.append(["Ana", "00.000.311"])
    ws.append([]); ws.append(["Concepto", "Monto"]); ws.append(["Honorarios", "315123456"])
    wb.save(p)
    assert _flags(p) == []
