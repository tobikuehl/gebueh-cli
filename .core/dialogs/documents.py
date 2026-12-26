import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches, Pt, RGBColor

from .validation import hex_to_rgb


def erzeuge_girocode_png_bytes(
    bank: dict, rechnungsnummer: str, gesamtbetrag: float, praxis: dict | None = None
) -> bytes:
    """Generiert einen standardisierten EPC/GiroCode als PNG-Bytes."""
    from . import qrcode

    bic = bank.get("bic", "").strip()
    inhaber = (
        bank.get("inhaber")
        or (praxis.get("inhaber") if praxis else "")
        or (praxis.get("name") if praxis else "")
        or ""
    ).strip()
    iban = bank.get("iban", "").replace(" ", "").strip()

    epc_data = (
        f"BCD\n002\n1\nSCT\n"
        f"{bic}\n"
        f"{inhaber}\n"
        f"{iban}\n"
        f"EUR{gesamtbetrag:.2f}\n\n\n"
        f"{rechnungsnummer}"
    )

    qr = qrcode.QRCode(version=1, box_size=4, border=2)
    qr.add_data(epc_data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _praxis_info_zeilen(praxis: dict) -> list[str]:
    info_lines = []
    if praxis.get("inhaber"):
        titel_str = f", {praxis['titel']}" if praxis.get("titel") else ""
        info_lines.append(f"{praxis['inhaber']}{titel_str}")
    if praxis.get("berufsbezeichnung"):
        info_lines.append(praxis["berufsbezeichnung"])
    info_lines.append(
        f"{praxis.get('strasse', '')} · {praxis.get('plz', '')} {praxis.get('ort', '')}".rstrip()
    )
    if praxis.get("telefon") or praxis.get("email"):
        info_lines.append(
            f"Tel: {praxis.get('telefon', '')} · E-Mail: {praxis.get('email', '')}"
        )
    return info_lines


def _docx_seitenraender(doc) -> None:
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)


def _docx_header(doc, praxis: dict, akzent_rgb: RGBColor) -> None:
    from . import BASE_DIR

    table_hdr = doc.add_table(rows=1, cols=2)
    table_hdr.autofit = False
    cell_praxis = table_hdr.rows[0].cells[0]
    cell_logo = table_hdr.rows[0].cells[1]

    p_name = cell_praxis.paragraphs[0]
    run_name = p_name.add_run(praxis.get("name", "Praxis für Naturheilkunde"))
    run_name.font.size = Pt(14)
    run_name.font.bold = True
    run_name.font.color.rgb = akzent_rgb

    p_info = cell_praxis.add_paragraph()
    p_info.paragraph_format.space_before = Pt(2)
    run_info = p_info.add_run("\n".join(_praxis_info_zeilen(praxis)))
    run_info.font.size = Pt(8.5)
    run_info.font.color.rgb = RGBColor(100, 100, 100)

    logo_pfad_str = praxis.get("logo_pfad", "").strip()
    if logo_pfad_str:
        logo_full = BASE_DIR / logo_pfad_str
        if logo_full.exists() and logo_full.is_file():
            p_logo = cell_logo.paragraphs[0]
            p_logo.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            run_logo = p_logo.add_run()
            run_logo.add_picture(str(logo_full), width=Inches(1.8))


def _docx_meta_block(
    doc,
    praxis: dict,
    patient: dict,
    rechnungsnummer: str,
    rechnungsdatum: str,
    faellig_datum: str,
    akzent_rgb: RGBColor,
) -> None:
    table_meta = doc.add_table(rows=1, cols=2)
    cell_empf = table_meta.rows[0].cells[0]
    cell_rechn = table_meta.rows[0].cells[1]

    p_abs = cell_empf.paragraphs[0]
    r_abs = p_abs.add_run(
        f"{praxis.get('name', '')} · {praxis.get('strasse', '')} · "
        f"{praxis.get('plz', '')} {praxis.get('ort', '')}".rstrip()
    )
    r_abs.font.size = Pt(7.5)
    r_abs.font.color.rgb = RGBColor(120, 120, 120)

    p_empf = cell_empf.add_paragraph()
    anrede = f"{patient.get('anrede', '')} {patient.get('titel', '')}".strip()
    co_str = f"{patient['co']}\n" if patient.get("co") else ""
    p_empf.add_run(
        f"{anrede} {patient['vorname']} {patient['nachname']}\n"
        f"{co_str}{patient['strasse']}\n{patient['plz']} {patient['ort']}"
    )

    p_rhead = cell_rechn.paragraphs[0]
    p_rhead.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run_rh = p_rhead.add_run("RECHNUNG\n")
    run_rh.font.size = Pt(16)
    run_rh.font.bold = True
    run_rh.font.color.rgb = akzent_rgb

    run_rmeta = p_rhead.add_run(
        f"Rechnungs-Nr.: {rechnungsnummer}\n"
        f"Datum: {rechnungsdatum}\n"
        f"Zahlbar bis: {faellig_datum}\n"
        f"Patienten-ID: {patient.get('id', '')}"
    )
    run_rmeta.font.size = Pt(9)


def _docx_positionen_tabelle(doc, positionen: list[dict], akzent_hex: str) -> None:
    table_pos = doc.add_table(rows=1, cols=4)
    table_pos.style = "Table Grid"

    hdr_cells = table_pos.rows[0].cells
    headers = ["Datum", "Ziffer / Code", "Leistungsbeschreibung", "Betrag (€)"]
    for i, title in enumerate(headers):
        cell = hdr_cells[i]
        cell.text = title
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{akzent_hex.lstrip("#")}"/>')
        cell._tc.get_or_add_tcPr().append(shading)
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.bold = True
                r.font.color.rgb = RGBColor(255, 255, 255)
                r.font.size = Pt(9.5)

    for pos in positionen:
        row_cells = table_pos.add_row().cells
        row_cells[0].text = str(pos.get("tag", ""))
        row_cells[1].text = str(pos.get("code", ""))
        row_cells[2].text = str(pos.get("beschreibung", ""))
        row_cells[3].text = f"{pos.get('betrag', 0.0):.2f}"
        row_cells[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT


def _docx_footer(
    doc,
    praxis: dict,
    bank: dict,
    rechnungsnummer: str,
    qr_bytes: bytes,
    akzent_rgb: RGBColor,
) -> None:
    table_bank = doc.add_table(rows=1, cols=2)
    cell_binfo = table_bank.rows[0].cells[0]
    cell_bqr = table_bank.rows[0].cells[1]

    p_bhead = cell_binfo.paragraphs[0]
    r_bh = p_bhead.add_run("Zahlungsverbindung (SEPA)\n")
    r_bh.font.bold = True
    r_bh.font.color.rgb = akzent_rgb

    inhaber_name = bank.get("inhaber") or praxis.get("inhaber") or praxis.get("name", "")
    p_binfo = cell_binfo.add_paragraph(
        f"Empfänger: {inhaber_name}\n"
        f"Bank: {bank.get('bank_name', '')}\n"
        f"IBAN: {bank.get('iban', '')}\n"
        f"BIC: {bank.get('bic', '')}\n"
        f"Verwendungszweck: {rechnungsnummer}"
    )
    p_binfo.runs[0].font.size = Pt(9)

    if qr_bytes:
        p_qr = cell_bqr.paragraphs[0]
        p_qr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_qr.add_run().add_picture(io.BytesIO(qr_bytes), width=Inches(1.2))
        p_qrhint = cell_bqr.add_paragraph("GiroCode scannen")
        p_qrhint.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_qrhint.runs[0].font.size = Pt(7.5)
        p_qrhint.runs[0].font.color.rgb = RGBColor(120, 120, 120)


def erzeuge_docx_rechnung(
    docx_pfad,
    praxis: dict,
    bank: dict,
    patient: dict,
    rechnungsnummer: str,
    rechnungsdatum: str,
    faellig_datum: str,
    diagnose: str,
    positionen: list[dict],
    gesamtbetrag: float,
    qr_bytes: bytes,
    tarif_hinweis: str = "",
    analog_begruendungen: list[str] | None = None,
):
    """Erstellt ein editierbares Word-Dokument (.docx) der Rechnung mit Logo und Akzentfarbe."""
    doc = Document()
    _docx_seitenraender(doc)
    akzent_rgb = hex_to_rgb(praxis.get("akzentfarbe", "#1a4f7c"))

    _docx_header(doc, praxis, akzent_rgb)
    doc.add_paragraph()
    _docx_meta_block(
        doc, praxis, patient, rechnungsnummer, rechnungsdatum, faellig_datum, akzent_rgb
    )
    doc.add_paragraph()

    p_diag = doc.add_paragraph()
    r_dtitle = p_diag.add_run("Diagnose / Befund: ")
    r_dtitle.font.bold = True
    p_diag.add_run(diagnose)

    if praxis.get("begruessung"):
        doc.add_paragraph(praxis["begruessung"])

    _docx_positionen_tabelle(doc, positionen, praxis.get("akzentfarbe", "#1a4f7c"))

    p_summe = doc.add_paragraph()
    p_summe.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_summe.paragraph_format.space_before = Pt(12)
    run_s = p_summe.add_run(f"Gesamtbetrag: {gesamtbetrag:.2f} €")
    run_s.font.bold = True
    run_s.font.size = Pt(13)
    run_s.font.color.rgb = akzent_rgb

    if analog_begruendungen:
        p_an = doc.add_paragraph()
        p_an.add_run("Analog-Bewertungen & Begründungen:\n").font.bold = True
        for b in analog_begruendungen:
            doc.add_paragraph(f"• {b}", style="List Bullet")

    if tarif_hinweis:
        p_th = doc.add_paragraph()
        r_th = p_th.add_run(tarif_hinweis)
        r_th.font.italic = True
        r_th.font.size = Pt(8.5)

    if praxis.get("schlusstext"):
        doc.add_paragraph(praxis["schlusstext"])
    else:
        doc.add_paragraph(
            f"Bitte überweisen Sie den Rechnungsbetrag unter Angabe der Rechnungsnummer "
            f"{rechnungsnummer} bis zum {faellig_datum}."
        )

    _docx_footer(doc, praxis, bank, rechnungsnummer, qr_bytes, akzent_rgb)
    doc.save(str(docx_pfad))
