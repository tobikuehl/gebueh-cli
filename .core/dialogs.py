import base64
import io
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import qrcode
import questionary
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches, Pt, RGBColor
from gebueh import plausibilitaetspruefung
from honorare import honorar_betrag_waehlen, honorar_optional_validieren
from jinja2 import Environment, FileSystemLoader, select_autoescape
from storage import (
    ANALOG_FILE,
    BASE_DIR,
    CONFIG_FILE,
    CORE_DIR,
    CORE_FILE,
    FULL_FILE,
    PATIENTEN_FILE,
    RECHNUNGEN_FILE,
    append_csv,
    load_config,
    load_csv,
    load_json,
    naechste_rechnungsnummer,
)
from weasyprint import HTML


def nicht_leer(text: str):
    return True if len(text.strip()) > 0 else "Dieses Feld darf nicht leer sein."


def iban_validieren(text: str):
    """Prüft Format und ISO-13616-Prüfsumme (Mod 97) einer IBAN."""
    iban = text.replace(" ", "").strip().upper()
    if not iban:
        return "Bitte eine IBAN eingeben."
    if not re.match(r"^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$", iban):
        return "Ungültiges IBAN-Format (z. B. DE89 3704 0044 0532 0130 00)."

    # Erste 4 Zeichen ans Ende schieben & Buchstaben in Zahlen (A=10 .. Z=35) wandeln
    umgestellt = iban[4:] + iban[:4]
    ziffern_str = "".join(
        str(ord(ch) - 55) if ch.isalpha() else ch for ch in umgestellt
    )
    if int(ziffern_str) % 97 != 1:
        return "IBAN-Prüfsumme ist ungültig (Zahlendreher?)."
    return True


def bic_validieren(text: str):
    """Prüft das ISO-9362-Format einer BIC (8 oder 11 Zeichen, optional leer)."""
    bic = text.replace(" ", "").strip().upper()
    if not bic:
        return True
    if not re.match(r"^[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$", bic):
        return "Ungültige BIC (muss 8 oder 11 Zeichen lang sein, z. B. COBADEFFXXX)."
    return True


ERLAUBTE_LOGO_ENDUNGEN = {".png", ".jpg", ".jpeg", ".gif", ".bmp"}


def logo_pfad_validieren(text: str):
    """Prüft, ob der Logo-Pfad leer ist oder auf eine unterstützte Bilddatei verweist."""
    pfad_str = text.strip()
    if not pfad_str:
        return True
    logo_full = BASE_DIR / pfad_str
    if not logo_full.exists() or not logo_full.is_file():
        return f"Datei nicht gefunden: {pfad_str}"
    if logo_full.suffix.lower() not in ERLAUBTE_LOGO_ENDUNGEN:
        erlaubt = ", ".join(sorted(ERLAUBTE_LOGO_ENDUNGEN))
        return f"Nicht unterstütztes Bildformat ({logo_full.suffix}). Erlaubt für PDF & DOCX: {erlaubt}"
    return True


def hex_to_rgb(hex_str: str, default=(26, 79, 124)) -> RGBColor:
    """Konvertiert einen Hex-Farbcode (z.B. '#1a4f7c') in ein RGBColor-Objekt."""
    if not hex_str:
        return RGBColor(*default)
    hex_str = hex_str.lstrip("#").strip()
    if len(hex_str) == 6:
        try:
            r = int(hex_str[0:2], 16)
            g = int(hex_str[2:4], 16)
            b = int(hex_str[4:6], 16)
            return RGBColor(r, g, b)
        except ValueError:
            pass
    return RGBColor(*default)


def erzeuge_girocode_png_bytes(
    bank: dict, rechnungsnummer: str, gesamtbetrag: float, praxis: dict | None = None
) -> bytes:
    """Generiert einen standardisierten EPC/GiroCode als PNG-Bytes."""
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


def erzeuge_docx_rechnung(
    docx_pfad: Path,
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

    # Ränder auf 2cm setzen
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    akzent_rgb = hex_to_rgb(praxis.get("akzentfarbe", "#1a4f7c"))

    # Header-Tabelle für Logo & Praxis-Absender
    table_hdr = doc.add_table(rows=1, cols=2)
    table_hdr.autofit = False

    cell_praxis = table_hdr.rows[0].cells[0]
    cell_logo = table_hdr.rows[0].cells[1]

    # Praxis-Infos links
    p_name = cell_praxis.paragraphs[0]
    run_name = p_name.add_run(praxis.get("name", "Praxis für Naturheilkunde"))
    run_name.font.size = Pt(14)
    run_name.font.bold = True
    run_name.font.color.rgb = akzent_rgb

    p_info = cell_praxis.add_paragraph()
    p_info.paragraph_format.space_before = Pt(2)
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

    run_info = p_info.add_run("\n".join(info_lines))
    run_info.font.size = Pt(8.5)
    run_info.font.color.rgb = RGBColor(100, 100, 100)

    # Logo rechts (falls vorhanden)
    logo_pfad_str = praxis.get("logo_pfad", "").strip()
    if logo_pfad_str:
        logo_full = BASE_DIR / logo_pfad_str
        if logo_full.exists() and logo_full.is_file():
            p_logo = cell_logo.paragraphs[0]
            p_logo.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            run_logo = p_logo.add_run()
            run_logo.add_picture(str(logo_full), width=Inches(1.8))

    doc.add_paragraph()  # Abstand

    # Empfänger & Rechnungs-Metadaten
    table_meta = doc.add_table(rows=1, cols=2)
    cell_empf = table_meta.rows[0].cells[0]
    cell_rechn = table_meta.rows[0].cells[1]

    # Absenderzeile klein
    p_abs = cell_empf.paragraphs[0]
    r_abs = p_abs.add_run(
        f"{praxis.get('name', '')} · {praxis.get('strasse', '')} · "
        f"{praxis.get('plz', '')} {praxis.get('ort', '')}".rstrip()
    )
    r_abs.font.size = Pt(7.5)
    r_abs.font.color.rgb = RGBColor(120, 120, 120)

    # Empfänger
    p_empf = cell_empf.add_paragraph()
    anrede = f"{patient.get('anrede', '')} {patient.get('titel', '')}".strip()
    co_str = f"{patient['co']}\n" if patient.get("co") else ""
    p_empf.add_run(
        f"{anrede} {patient['vorname']} {patient['nachname']}\n{co_str}{patient['strasse']}\n{patient['plz']} {patient['ort']}"
    )

    # Rechnungs-Titel & Daten rechts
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

    doc.add_paragraph()

    # Diagnose
    p_diag = doc.add_paragraph()
    r_dtitle = p_diag.add_run("Diagnose / Befund: ")
    r_dtitle.font.bold = True
    p_diag.add_run(diagnose)

    # Begrüßung
    if praxis.get("begruessung"):
        doc.add_paragraph(praxis["begruessung"])

    # Positionen-Tabelle
    table_pos = doc.add_table(rows=1, cols=4)
    table_pos.style = "Table Grid"

    hdr_cells = table_pos.rows[0].cells
    headers = ["Datum", "Ziffer / Code", "Leistungsbeschreibung", "Betrag (€)"]
    for i, title in enumerate(headers):
        cell = hdr_cells[i]
        cell.text = title
        shading = parse_xml(
            f'<w:shd {nsdecls("w")} w:fill="{praxis.get("akzentfarbe", "#1a4f7c").lstrip("#")}"/>'
        )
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

        # Betrag rechtsbündig
        row_cells[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT

    # Gesamtsumme
    p_summe = doc.add_paragraph()
    p_summe.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_summe.paragraph_format.space_before = Pt(12)
    run_s = p_summe.add_run(f"Gesamtbetrag: {gesamtbetrag:.2f} €")
    run_s.font.bold = True
    run_s.font.size = Pt(13)
    run_s.font.color.rgb = akzent_rgb

    # Analog-Begründungen & Tarifhinweise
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

    # Schlusstext
    if praxis.get("schlusstext"):
        doc.add_paragraph(praxis["schlusstext"])
    else:
        doc.add_paragraph(
            f"Bitte überweisen Sie den Rechnungsbetrag unter Angabe der Rechnungsnummer {rechnungsnummer} bis zum {faellig_datum}."
        )

    # Bankverbindung & GiroCode
    table_bank = doc.add_table(rows=1, cols=2)
    cell_binfo = table_bank.rows[0].cells[0]
    cell_bqr = table_bank.rows[0].cells[1]

    p_bhead = cell_binfo.paragraphs[0]
    r_bh = p_bhead.add_run("Zahlungsverbindung (SEPA)\n")
    r_bh.font.bold = True
    r_bh.font.color.rgb = akzent_rgb

    inhaber_name = (
        bank.get("inhaber") or praxis.get("inhaber") or praxis.get("name", "")
    )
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

    doc.save(docx_pfad)


def patient_anlegen() -> dict:
    patienten = load_csv(PATIENTEN_FILE)
    next_id = f"P{len(patienten) + 1:03d}"
    anrede = questionary.select("Anrede:", choices=["Frau", "Herr", "Divers", ""]).ask()
    titel = questionary.text("Titel (optional, z. B. Dr.):").ask().strip()
    vorname = questionary.text("Vorname:", validate=nicht_leer).ask().strip()
    nachname = questionary.text("Nachname:", validate=nicht_leer).ask().strip()
    geburtsdatum = (
        questionary.text("Geburtsdatum (YYYY-MM-DD):", validate=nicht_leer)
        .ask()
        .strip()
    )
    co = questionary.text("Adresszusatz / c/o (optional):").ask().strip()
    strasse = (
        questionary.text("Straße & Hausnummer:", validate=nicht_leer).ask().strip()
    )
    plz = questionary.text("PLZ:", validate=nicht_leer).ask().strip()
    ort = questionary.text("Ort:", validate=nicht_leer).ask().strip()
    tarif = questionary.select("Standard-Tarif:", choices=["gebueh", "honorar"]).ask()
    patientenhonorar = (
        questionary.text(
            "Individuelles Patientenhonorar pro Sitzung (EUR, leer = Standardhonorar):",
            default="",
            validate=honorar_optional_validieren,
        )
        .ask()
        .strip()
    )

    row = {
        "id": next_id,
        "anrede": anrede,
        "titel": titel,
        "vorname": vorname,
        "nachname": nachname,
        "geburtsdatum": geburtsdatum,
        "co": co,
        "strasse": strasse,
        "plz": plz,
        "ort": ort,
        "tarif": tarif,
        "patientenhonorar": patientenhonorar,
    }
    append_csv(PATIENTEN_FILE, list(row.keys()), row)
    print(f"✔ Patient {vorname} {nachname} ({next_id}) gespeichert.")
    return row


def neue_rechnung():
    cfg = load_config()
    praxis = cfg["praxis"]
    bank = cfg["bank"]
    patienten = load_csv(PATIENTEN_FILE)

    choices = [
        f"{p['id']} | {p['nachname']}, {p['vorname']} ({p['tarif']})" for p in patienten
    ]
    choices.append("+ Neuen Patienten anlegen")
    auswahl = questionary.select("Patient auswählen:", choices=choices).ask()
    if not auswahl:
        return
    if auswahl.startswith("+"):
        patient = patient_anlegen()
    else:
        pid = auswahl.split(" | ")[0]
        patient = next(p for p in patienten if p["id"] == pid)

    default_tarif = (patient.get("tarif") or "").strip().lower()
    if default_tarif not in ("gebueh", "honorar"):
        default_tarif = "honorar"

    tarif = questionary.select(
        "Abrechnungsart (tarif):",
        choices=["gebueh", "honorar"],
        default=default_tarif,
    ).ask()

    rechnungsdatum = (
        questionary.text(
            "Rechnungsdatum (YYYY-MM-DD):", default=datetime.now().strftime("%Y-%m-%d")
        )
        .ask()
        .strip()
    )
    diagnose = (
        questionary.text(
            "Diagnose / Befund (Pflichtfeld):",
            validate=lambda text: (
                True
                if len(text.strip()) > 0
                else "Bitte eine Diagnose oder einen Befund eingeben."
            ),
        )
        .ask()
        .strip()
    )

    tage_raw = questionary.text(
        "Behandlungstag(e) (kommagetrennt, YYYY-MM-DD):", default=rechnungsdatum
    ).ask()
    tage = [t.strip() for t in tage_raw.split(",") if t.strip()]

    positionen = []
    katalog = {}

    if tarif == "honorar":
        honorar_betrag = honorar_betrag_waehlen(patient, praxis)
        if honorar_betrag is None:
            return
        default_leistung = praxis.get("honorar_leistung", "Osteopathische Behandlung")
        leistung_text = (
            questionary.text(
                "Leistungsbeschreibung:",
                default=default_leistung,
            )
            .ask()
            .strip()
        )

        for tag in tage:
            positionen.append(
                {
                    "tag": tag,
                    "code": "—",
                    "basis_code": "",
                    "beschreibung": leistung_text,
                    "betrag": honorar_betrag,
                    "begruendung": "",
                }
            )
    else:
        default_kat = cfg.get("system", {}).get("katalog", "gebueh_core.json")
        katalog_wahl = questionary.select(
            "GebüH-Katalog:",
            choices=["gebueh_core.json", "gebueh_1985.json"],
            default=default_kat
            if default_kat in ["gebueh_core.json", "gebueh_1985.json"]
            else "gebueh_core.json",
        ).ask()
        katalog_path = CORE_FILE if katalog_wahl == "gebueh_core.json" else FULL_FILE
        katalog = load_json(katalog_path)["ziffern"]
        analog_liste = load_json(ANALOG_FILE) if ANALOG_FILE.exists() else []
        analog_map = {a["code"]: a for a in analog_liste}

        auswahl_pro_tag: dict[str, list[tuple[str, str]]] = {tag: [] for tag in tage}

        while True:
            positionen = []
            uebernehmen_fuer_alle = False

            for idx, tag in enumerate(tage):
                if uebernehmen_fuer_alle:
                    gewaehlt = list(auswahl_pro_tag[tage[0]])
                    auswahl_pro_tag[tag] = gewaehlt
                else:
                    ziffern_choices = []
                    for code, info in katalog.items():
                        exkl = info.get("ausschluss_gleicher_tag", [])
                        exkl_txt = (
                            " [exkl: alle]"
                            if info.get("ausschluss_alle_anderen")
                            else (f" [exkl: {','.join(exkl)}]" if exkl else "")
                        )
                        titel = f"{code:>5} | {info['beschreibung'][:48]:<48} ({info['max']:.2f} €){exkl_txt}"
                        ziffern_choices.append(
                            questionary.Choice(
                                title=titel,
                                value=("gebueh", code),
                                checked=(("gebueh", code) in auswahl_pro_tag[tag]),
                            )
                        )
                    for a in analog_liste:
                        basis_info = katalog.get(a["analog_zu"], {})
                        exkl = basis_info.get("ausschluss_gleicher_tag", [])
                        exkl_txt = f" [exkl: {','.join(exkl)}]" if exkl else ""
                        titel = f"{a['code']:>5} | [Analog {a['analog_zu']}] {a['beschreibung'][:35]:<35} ({a['betrag']:.2f} €){exkl_txt}"
                        ziffern_choices.append(
                            questionary.Choice(
                                title=titel,
                                value=("analog", a["code"]),
                                checked=(("analog", a["code"]) in auswahl_pro_tag[tag]),
                            )
                        )

                    gewaehlt = questionary.checkbox(
                        f"Leistungen am {tag} (Leertaste = wählen, Enter = weiter):",
                        choices=ziffern_choices,
                    ).ask()
                    if gewaehlt is None:
                        return
                    auswahl_pro_tag[tag] = gewaehlt

                    if idx == 0 and len(tage) > 1 and gewaehlt:
                        uebernehmen_fuer_alle = questionary.confirm(
                            f"Selbe Leistungen für alle weiteren {len(tage) - 1} Behandlungstag(e) übernehmen?",
                            default=True,
                        ).ask()

                for typ, code in gewaehlt:
                    if typ == "gebueh":
                        info = katalog[code]
                        positionen.append(
                            {
                                "tag": tag,
                                "code": code,
                                "basis_code": code,
                                "beschreibung": info["beschreibung"],
                                "betrag": float(info["max"]),
                                "begruendung": "",
                            }
                        )
                    else:
                        a = analog_map[code]
                        anzeige_code = (
                            f"{code} (analog {a['analog_zu']})"
                            if a.get("ist_analog", True)
                            else a["analog_zu"]
                        )
                        positionen.append(
                            {
                                "tag": tag,
                                "code": anzeige_code,
                                "basis_code": a["analog_zu"],
                                "beschreibung": a["beschreibung"],
                                "betrag": float(a["betrag"]),
                                "begruendung": a.get("begruendung", ""),
                            }
                        )

            if not positionen:
                print("✖ Keine Positionen ausgewählt. Abbruch.")
                return

            warnungen = plausibilitaetspruefung(
                patient["id"], positionen, katalog, tarif
            )
            if not warnungen:
                break

            print("\n⚠ PLAUSIBILITÄTS-HINWEISE (GebüH):")
            for w in warnungen:
                print(f"  - {w}")

            entscheidung = questionary.select(
                "Wie möchtest du fortfahren?",
                choices=[
                    "Auswahl korrigieren",
                    "Trotzdem fortfahren und Rechnung erstellen",
                    "Abbrechen",
                ],
            ).ask()

            if entscheidung == "Auswahl korrigieren":
                continue
            elif entscheidung == "Trotzdem fortfahren und Rechnung erstellen":
                break
            else:
                return

    if not positionen:
        print("✖ Keine Positionen vorhanden. Abbruch.")
        return

    praefix = bank.get("rechnungs_praefix") or f"{datetime.now().year}-"
    rechnungsnummer = naechste_rechnungsnummer(praefix)
    gesamtbetrag = sum(p["betrag"] for p in positionen)

    pdf_datei = f"archiv/{rechnungsnummer}_{patient['nachname']}.pdf"
    docx_datei = f"archiv/{rechnungsnummer}_{patient['nachname']}.docx"
    analog_begruendungen = list(
        dict.fromkeys(p["begruendung"] for p in positionen if p["begruendung"])
    )

    # 1. GiroCode generieren
    qr_bytes = erzeuge_girocode_png_bytes(bank, rechnungsnummer, gesamtbetrag, praxis)
    qr_b64 = base64.b64encode(qr_bytes).decode("utf-8")

    # 2. PDF generieren (WeasyPrint / vorlage.html)
    env = Environment(
        loader=FileSystemLoader(CORE_DIR),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("vorlage.html")
    faellig_datum = (
        datetime.strptime(rechnungsdatum, "%Y-%m-%d")
        + timedelta(days=int(bank.get("zahlungsziel_tage", 14)))
    ).strftime("%Y-%m-%d")

    tarif_hinweis = cfg.get("tarif_hinweise", {}).get(tarif, "")

    html_out = template.render(
        praxis=praxis,
        bank=bank,
        patient=patient,
        rechnungsnummer=rechnungsnummer,
        rechnungsdatum=rechnungsdatum,
        faellig_datum=faellig_datum,
        diagnose=diagnose,
        tarif=tarif,
        tarif_hinweis=tarif_hinweis,
        positionen=positionen,
        gesamtbetrag=gesamtbetrag,
        analog_begruendungen=analog_begruendungen,
        qr_code_base64=qr_b64,
    )
    HTML(string=html_out, base_url=str(BASE_DIR)).write_pdf(BASE_DIR / pdf_datei)

    # 3. DOCX generieren (python-docx)
    erzeuge_docx_rechnung(
        docx_pfad=BASE_DIR / docx_datei,
        praxis=praxis,
        bank=bank,
        patient=patient,
        rechnungsnummer=rechnungsnummer,
        rechnungsdatum=rechnungsdatum,
        faellig_datum=faellig_datum,
        diagnose=diagnose,
        positionen=positionen,
        gesamtbetrag=gesamtbetrag,
        qr_bytes=qr_bytes,
        tarif_hinweis=tarif_hinweis,
        analog_begruendungen=analog_begruendungen,
    )

    subprocess.Popen(
        ["xdg-open", str(BASE_DIR / docx_datei)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    row = {
        "rechnungsnummer": rechnungsnummer,
        "rechnungsdatum": rechnungsdatum,
        "behandlungstage": ", ".join(tage),
        "patient_id": patient["id"],
        "patient_name": f"{patient['vorname']} {patient['nachname']}",
        "diagnose": diagnose,
        "tarif": tarif,
        "ziffern": ", ".join(p["code"] for p in positionen),
        "gesamtbetrag": f"{gesamtbetrag:.2f}",
        "status": "offen",
        "pdf_datei": pdf_datei,
    }
    append_csv(RECHNUNGEN_FILE, list(row.keys()), row)
    print(
        f"\n✔ Rechnung {rechnungsnummer} über {gesamtbetrag:.2f} € erfolgreich generiert:"
    )
    print(f"  - PDF (Archiv):   {pdf_datei}")
    print(f"  - DOCX (Editierbar): {docx_datei}")


def config_bearbeiten():
    cfg = load_config()
    sys_cfg = cfg.get("system", {})
    praxis = cfg.get("praxis", {})
    bank = cfg.get("bank", {})
    hinweise = cfg.get("tarif_hinweise", {})

    print(
        "\n--- Praxisdaten & Konfiguration bearbeiten (Enter übernimmt bestehenden Wert) ---"
    )
    praxis["name"] = (
        questionary.text("Praxisname:", default=praxis.get("name", "")).ask().strip()
    )
    praxis["titel"] = (
        questionary.text("Titel (optional):", default=praxis.get("titel", ""))
        .ask()
        .strip()
    )
    praxis["inhaber"] = (
        questionary.text("Inhaber/in:", default=praxis.get("inhaber", "")).ask().strip()
    )
    praxis["berufsbezeichnung"] = (
        questionary.text(
            "Berufsbezeichnung:", default=praxis.get("berufsbezeichnung", "")
        )
        .ask()
        .strip()
    )
    praxis["co"] = (
        questionary.text("c/o Zusatz (optional):", default=praxis.get("co", ""))
        .ask()
        .strip()
    )
    praxis["strasse"] = (
        questionary.text("Straße & Hausnummer:", default=praxis.get("strasse", ""))
        .ask()
        .strip()
    )
    praxis["plz"] = (
        questionary.text("PLZ:", default=praxis.get("plz", ""), validate=nicht_leer)
        .ask()
        .strip()
    )
    praxis["ort"] = (
        questionary.text("Ort:", default=praxis.get("ort", ""), validate=nicht_leer)
        .ask()
        .strip()
    )
    praxis["plz_ort"] = f"{praxis['plz']} {praxis['ort']}".strip()
    praxis["telefon"] = (
        questionary.text("Telefon:", default=praxis.get("telefon", "")).ask().strip()
    )
    praxis["email"] = (
        questionary.text("E-Mail:", default=praxis.get("email", "")).ask().strip()
    )
    praxis["web"] = (
        questionary.text("Website:", default=praxis.get("web", "")).ask().strip()
    )
    praxis["steuernummer"] = (
        questionary.text("Steuernummer:", default=praxis.get("steuernummer", ""))
        .ask()
        .strip()
    )

    # Design / Personalisierung
    praxis["logo_pfad"] = (
        questionary.text(
            "Logo-Dateipfad (z. B. assets/logo.png, leer = kein Logo):",
            default=praxis.get("logo_pfad", ""),
            validate=logo_pfad_validieren,
        )
        .ask()
        .strip()
    )
    praxis["akzentfarbe"] = (
        questionary.text(
            "Akzentfarbe (Hex-Code, z. B. #1a4f7c):",
            default=praxis.get("akzentfarbe", "#1a4f7c"),
        )
        .ask()
        .strip()
    )
    default_begr = praxis.get(
        "begruessung",
        "Sehr geehrte Damen und Herren,\nvielen Dank für Ihr Vertrauen. Nachfolgend stelle ich Ihnen die erbrachten Leistungen in Rechnung:",
    ).replace("\n", "\\n")
    praxis["begruessung"] = (
        questionary.text(
            "Begrüßungstext auf der Rechnung (\\n für Zeilenumbruch):",
            default=default_begr,
        )
        .ask()
        .strip()
        .replace("\\n", "\n")
    )

    default_schluss = praxis.get(
        "schlusstext",
        "Bitte überweisen Sie den Rechnungsbetrag unter Angabe der Rechnungsnummer bis zum angegebenen Fälligkeitsdatum.",
    ).replace("\n", "\\n")
    praxis["schlusstext"] = (
        questionary.text(
            "Schlusstext / Zahlungsaufforderung (\\n für Zeilenumbruch):",
            default=default_schluss,
        )
        .ask()
        .strip()
        .replace("\\n", "\n")
    )

    praxis["sitzungshonorar"] = float(
        questionary.text(
            "Standard-Sitzungshonorar (EUR):",
            default=f"{float(praxis.get('sitzungshonorar', 125.0)):.2f}",
        )
        .ask()
        .replace(",", ".")
    )
    praxis["honorar_leistung"] = (
        questionary.text(
            "Standard-Leistungstext (Honorar):",
            default=praxis.get("honorar_leistung", "Osteopathische Behandlung"),
        )
        .ask()
        .strip()
    )

    verbaende_str = (
        questionary.text(
            "Verbände (kommagetrennt, optional):",
            default=", ".join(praxis.get("verbaende", [])),
        )
        .ask()
        .strip()
    )
    verbaende_list = [v.strip() for v in verbaende_str.split(",") if v.strip()]
    praxis["qualifikation_hinweis"] = (
        questionary.text(
            "Qualifikations-/Gleichwertigkeitshinweis (optional):",
            default=praxis.get("qualifikation_hinweis", ""),
        )
        .ask()
        .strip()
    )

    bank["inhaber"] = (
        questionary.text(
            "Kontoinhaber (leer = Praxisinhaber):",
            default=bank.get("inhaber", praxis.get("inhaber", "")),
        )
        .ask()
        .strip()
    )
    bank["bank_name"] = (
        questionary.text("Bankname:", default=bank.get("bank_name", "")).ask().strip()
    )
    iban_raw = (
        questionary.text(
            "IBAN:", default=bank.get("iban", ""), validate=iban_validieren
        )
        .ask()
        .replace(" ", "")
        .strip()
        .upper()
    )
    # Optional in 4er-Blöcke formatieren für bessere Lesbarkeit auf der Rechnung
    bank["iban"] = " ".join(iban_raw[i : i + 4] for i in range(0, len(iban_raw), 4))
    bank["bic"] = (
        questionary.text("BIC:", default=bank.get("bic", ""), validate=bic_validieren)
        .ask()
        .replace(" ", "")
        .strip()
        .upper()
    )
    bank["zahlungsziel_tage"] = int(
        questionary.text(
            "Zahlungsziel (Tage):", default=str(bank.get("zahlungsziel_tage", 14))
        ).ask()
    )
    bank["rechnungs_praefix"] = (
        questionary.text(
            "Rechnungspräfix (leer = aktuelles Jahr):",
            default=bank.get("rechnungs_praefix", ""),
        )
        .ask()
        .strip()
    )

    def esc(val: str) -> str:
        return (
            str(val)
            .replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\r\n", "\\n")
            .replace("\n", "\\n")
        )

    verbaende_toml = "[" + ", ".join(f'"{esc(v)}"' for v in verbaende_list) + "]"
    ust_hinweis = praxis.get(
        "umsatzsteuer_hinweis",
        "Gemäß § 4 Nr. 14 UStG umsatzsteuerbefreite Heilbehandlung.",
    )

    lines = [
        "[system]",
        f'dialog = "{esc(sys_cfg.get("dialog", "tui"))}"',
        f'katalog = "{esc(sys_cfg.get("katalog", "gebueh_core.json"))}"',
        "",
        "[praxis]",
        f'name = "{esc(praxis["name"])}"',
        f'titel = "{esc(praxis["titel"])}"',
        f'inhaber = "{esc(praxis["inhaber"])}"',
        f'berufsbezeichnung = "{esc(praxis["berufsbezeichnung"])}"',
        f'co = "{esc(praxis["co"])}"',
        f'strasse = "{esc(praxis["strasse"])}"',
        f'plz = "{esc(praxis["plz"])}"',
        f'ort = "{esc(praxis["ort"])}"',
        f'telefon = "{esc(praxis["telefon"])}"',
        f'email = "{esc(praxis["email"])}"',
        f'web = "{esc(praxis["web"])}"',
        f'steuernummer = "{esc(praxis["steuernummer"])}"',
        f'umsatzsteuer_hinweis = "{esc(ust_hinweis)}"',
        f'logo_pfad = "{esc(praxis.get("logo_pfad", ""))}"',
        f'akzentfarbe = "{esc(praxis.get("akzentfarbe", "#1a4f7c"))}"',
        f'begruessung = "{esc(praxis.get("begruessung", ""))}"',
        f'schlusstext = "{esc(praxis.get("schlusstext", ""))}"',
        f"sitzungshonorar = {praxis['sitzungshonorar']:.2f}",
        f'honorar_leistung = "{esc(praxis["honorar_leistung"])}"',
        f"verbaende = {verbaende_toml}",
        f'qualifikation_hinweis = "{esc(praxis["qualifikation_hinweis"])}"',
        "",
        "[bank]",
        f'inhaber = "{esc(bank.get("inhaber", ""))}"',
        f'bank_name = "{esc(bank["bank_name"])}"',
        f'iban = "{esc(bank["iban"])}"',
        f'bic = "{esc(bank["bic"])}"',
        f"zahlungsziel_tage = {bank['zahlungsziel_tage']}",
        f'rechnungs_praefix = "{esc(bank["rechnungs_praefix"])}"',
        "",
        "[tarif_hinweise]",
        f'gebueh = "{esc(hinweise.get("gebueh", ""))}"',
        f'honorar = "{esc(hinweise.get("honorar", ""))}"',
        "",
    ]

    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("✔ config.toml gespeichert.")
