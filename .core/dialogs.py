import base64
import io
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
import questionary
import qrcode
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML
from gebueh import plausibilitaetspruefung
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


def nicht_leer(text: str):
    return True if len(text.strip()) > 0 else "Dieses Feld darf nicht leer sein."


def erzeuge_girocode_png_bytes(bank: dict, rechnungsnummer: str, gesamtbetrag: float) -> bytes:
    """Generiert einen standardisierten EPC/GiroCode als PNG-Bytes für SEPA-Überweisungen."""
    bic = bank.get("bic", "").strip()
    inhaber = (bank.get("inhaber") or bank.get("bank_name", "")).strip()
    iban = bank.get("iban", "").replace(" ", "").strip()

    # Standardisierter EPC-QR-Code String (SCT)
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
):
    """Erstellt ein editierbares Word-Dokument (.docx) der Rechnung."""
    doc = Document()

    # Praxis-Kopfzeile (rechtsbündig, dezent)
    p_praxis = doc.add_paragraph()
    p_praxis.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    praxis_text = f"{praxis.get('name', '')}\n{praxis.get('inhaber', '')}\n{praxis.get('strasse', '')}, {praxis.get('plz_ort', '')}"
    if praxis.get("telefon"):
        praxis_text += f"\nTel: {praxis.get('telefon')}"
    run_p = p_praxis.add_run(praxis_text)
    run_p.font.size = Pt(9)
    run_p.font.color.rgb = RGBColor(100, 100, 100)

    # Empfänger-Adresse
    doc.add_paragraph()
    p_empfaenger = doc.add_paragraph()
    anrede = f"{patient.get('anrede', '')} {patient.get('titel', '')}".strip()
    empf_text = f"{anrede} {patient['vorname']} {patient['nachname']}\n"
    if patient.get("co"):
        empf_text += f"c/o {patient['co']}\n"
    empf_text += f"{patient['strasse']}\n{patient['plz']} {patient['ort']}"
    p_empfaenger.add_run(empf_text)

    # Rechnungs-Titel & Metadaten
    doc.add_paragraph()
    h = doc.add_heading(f"Rechnung Nr. {rechnungsnummer}", level=1)
    p_meta = doc.add_paragraph(f"Rechnungsdatum: {rechnungsdatum}  |  Fällig bis: {faellig_datum}\nDiagnose / Befund: {diagnose}")
    p_meta.runs[0].font.italic = True

    # Begrüßungstext
    if praxis.get("begruessung"):
        doc.add_paragraph(praxis["begruessung"])

    # Leistungstabelle
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = "Datum"
    hdr_cells[1].text = "Ziffer / Code"
    hdr_cells[2].text = "Leistungsbeschreibung"
    hdr_cells[3].text = "Betrag (€)"
    for cell in hdr_cells:
        cell.paragraphs[0].runs[0].font.bold = True

    for pos in positionen:
        row_cells = table.add_row().cells
        row_cells[0].text = str(pos.get("tag", ""))
        row_cells[1].text = str(pos.get("code", ""))
        row_cells[2].text = str(pos.get("beschreibung", ""))
        row_cells[3].text = f"{pos.get('betrag', 0.0):.2f}"
        row_cells[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT

    # Gesamtsumme
    p_summe = doc.add_paragraph()
    p_summe.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run_s = p_summe.add_run(f"\nGesamtbetrag: {gesamtbetrag:.2f} €")
    run_s.font.bold = True
    run_s.font.size = Pt(12)

    # Schlusstext & Zahlungsverbindung
    if praxis.get("schlusstext"):
        doc.add_paragraph(praxis["schlusstext"])
    else:
        doc.add_paragraph(f"Bitte überweisen Sie den Rechnungsbetrag von {gesamtbetrag:.2f} € bis zum {faellig_datum} auf das unten stehende Konto.")

    p_bank = doc.add_paragraph(
        f"Bankverbindung: {bank.get('bank_name', '')} | IBAN: {bank.get('iban', '')} | BIC: {bank.get('bic', '')}"
    )
    p_bank.runs[0].font.size = Pt(9)
    p_bank.runs[0].font.color.rgb = RGBColor(80, 80, 80)

    # Steuer- / Umsatsteuerhinweis
    if praxis.get("umsatzsteuer_hinweis"):
        p_ust = doc.add_paragraph(praxis["umsatzsteuer_hinweis"])
        p_ust.runs[0].font.size = Pt(8)
        p_ust.runs[0].font.italic = True

    # GiroCode QR-Code einbinden
    if qr_bytes:
        doc.add_paragraph("\nGiroCode für schnelle SEPA-Überweisung (per Banking-App scannen):")
        doc.add_picture(io.BytesIO(qr_bytes), width=Inches(1.5))

    doc.save(docx_pfad)


def patient_anlegen() -> dict:
    patienten = load_csv(PATIENTEN_FILE)
    next_id = f"P{len(patienten) + 1:03d}"
    anrede = questionary.select("Anrede:", choices=["Frau", "Herr", "Divers", ""]).ask()
    titel = questionary.text("Titel (optional, z. B. Dr.):").ask().strip()
    vorname = questionary.text("Vorname:", validate=nicht_leer).ask().strip()
    nachname = questionary.text("Nachname:", validate=nicht_leer).ask().strip()
    geburtsdatum = questionary.text("Geburtsdatum (YYYY-MM-DD):", validate=nicht_leer).ask().strip()
    co = questionary.text("Adresszusatz / c/o (optional):").ask().strip()
    strasse = questionary.text("Straße & Hausnummer:", validate=nicht_leer).ask().strip()
    plz = questionary.text("PLZ:", validate=nicht_leer).ask().strip()
    ort = questionary.text("Ort:", validate=nicht_leer).ask().strip()
    tarif = questionary.select("Standard-Tarif:", choices=["gebueh", "honorar"]).ask()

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
    }
    append_csv(PATIENTEN_FILE, list(row.keys()), row)
    print(f"✔ Patient {vorname} {nachname} ({next_id}) gespeichert.")
    return row


def neue_rechnung():
    cfg = load_config()
    praxis = cfg["praxis"]
    bank = cfg["bank"]
    patienten = load_csv(PATIENTEN_FILE)

    choices = [f"{p['id']} | {p['nachname']}, {p['vorname']} ({p['tarif']})" for p in patienten]
    choices.append("+ Neuen Patienten anlegen")
    auswahl = questionary.select("Patient auswählen:", choices=choices).ask()
    if not auswahl:
        return
    if auswahl.startswith("+"):
        patient = patient_anlegen()
    else:
        pid = auswahl.split(" | ")[0]
        patient = next(p for p in patienten if p["id"] == pid)

    tarif = questionary.select(
        "Abrechnungsart (tarif):",
        choices=["gebueh", "honorar"],
        default=patient.get("tarif", "gebueh"),
    ).ask()

    rechnungsdatum = questionary.text(
        "Rechnungsdatum (YYYY-MM-DD):", default=datetime.now().strftime("%Y-%m-%d")
    ).ask().strip()
    diagnose = questionary.text(
        "Diagnose / Befund (Pflichtfeld):",
        validate=lambda text: True if len(text.strip()) > 0 else "Bitte eine Diagnose oder einen Befund eingeben.",
    ).ask().strip()

    tage_raw = questionary.text(
        "Behandlungstag(e) (kommagetrennt, YYYY-MM-DD):", default=rechnungsdatum
    ).ask()
    tage = [t.strip() for t in tage_raw.split(",") if t.strip()]

    positionen = []
    katalog = {}

    if tarif == "honorar":
        default_honorar = float(praxis.get("sitzungshonorar", 125.00))
        default_leistung = praxis.get("honorar_leistung", "Osteopathische Behandlung")
        honorar_betrag = float(
            questionary.text(
                "Honorar pro Sitzung in EUR:",
                default=f"{default_honorar:.2f}",
            ).ask().replace(",", ".")
        )
        leistung_text = questionary.text(
            "Leistungsbeschreibung:",
            default=default_leistung,
        ).ask().strip()

        for tag in tage:
            positionen.append({
                "tag": tag,
                "code": "—",
                "basis_code": "",
                "beschreibung": leistung_text,
                "betrag": honorar_betrag,
                "begruendung": "",
            })
    else:
        default_kat = cfg.get("system", {}).get("katalog", "gebueh_core.json")
        katalog_wahl = questionary.select(
            "GebüH-Katalog:",
            choices=["gebueh_core.json", "gebueh_1985.json"],
            default=default_kat if default_kat in ["gebueh_core.json", "gebueh_1985.json"] else "gebueh_core.json",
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
                        exkl_txt = " [exkl: alle]" if info.get("ausschluss_alle_anderen") else (f" [exkl: {','.join(exkl)}]" if exkl else "")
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
                        positionen.append({
                            "tag": tag,
                            "code": code,
                            "basis_code": code,
                            "beschreibung": info["beschreibung"],
                            "betrag": float(info["max"]),
                            "begruendung": "",
                        })
                    else:
                        a = analog_map[code]
                        anzeige_code = f"{code} (analog {a['analog_zu']})" if a.get("ist_analog", True) else a["analog_zu"]
                        positionen.append({
                            "tag": tag,
                            "code": anzeige_code,
                            "basis_code": a["analog_zu"],
                            "beschreibung": a["beschreibung"],
                            "betrag": float(a["betrag"]),
                            "begruendung": a.get("begruendung", ""),
                        })

            if not positionen:
                print("✖ Keine Positionen ausgewählt. Abbruch.")
                return

            warnungen = plausibilitaetspruefung(patient["id"], positionen, katalog, tarif)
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
    
    # 1. Dateipfade festlegen
    pdf_datei = f"archiv/{rechnungsnummer}_{patient['nachname']}.pdf"
    docx_datei = f"archiv/{rechnungsnummer}_{patient['nachname']}.docx"
    analog_begruendungen = list(dict.fromkeys(p["begruendung"] for p in positionen if p["begruendung"]))

    # 2. GiroCode (SEPA QR-Code) generieren
    qr_bytes = erzeuge_girocode_png_bytes(bank, rechnungsnummer, gesamtbetrag)
    qr_b64 = base64.b64encode(qr_bytes).decode("utf-8")

    # 3. PDF generieren (Unveränderliche Archivkopie)
    env = Environment(loader=FileSystemLoader(CORE_DIR))
    template = env.get_template("vorlage.html")
    faellig_datum = (
        datetime.strptime(rechnungsdatum, "%Y-%m-%d") + timedelta(days=int(bank.get("zahlungsziel_tage", 14)))
    ).strftime("%Y-%m-%d")

    html_out = template.render(
        praxis=praxis,
        bank=bank,
        patient=patient,
        rechnungsnummer=rechnungsnummer,
        rechnungsdatum=rechnungsdatum,
        faellig_datum=faellig_datum,
        diagnose=diagnose,
        tarif=tarif,
        tarif_hinweis=cfg.get("tarif_hinweise", {}).get(tarif, ""),
        positionen=positionen,
        gesamtbetrag=gesamtbetrag,
        analog_begruendungen=analog_begruendungen,
        qr_code_base64=qr_b64,
    )
    HTML(string=html_out, base_url=str(BASE_DIR)).write_pdf(BASE_DIR / pdf_datei)

    # 4. DOCX generieren (Editierbare Kopie für Kunden/Nachbearbeitung)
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
    )

    # DOCX zum Bearbeiten öffnen
    subprocess.Popen(["xdg-open", str(BASE_DIR / docx_datei)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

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
    print(f"\n✔ Rechnung {rechnungsnummer} über {gesamtbetrag:.2f} € erstellt:")
    print(f"  - PDF (Archiv):     {pdf_datei}")
    print(f"  - DOCX (Editierbar): {docx_datei}")


def config_bearbeiten():
    cfg = load_config()
    sys_cfg = cfg.get("system", {})
    praxis = cfg.get("praxis", {})
    bank = cfg.get("bank", {})
    hinweise = cfg.get("tarif_hinweise", {})

    print("\n--- Praxisdaten & Konfiguration bearbeiten (Enter übernimmt bestehenden Wert) ---")
    praxis["name"] = questionary.text("Praxisname:", default=praxis.get("name", "")).ask().strip()
    praxis["titel"] = questionary.text("Titel (optional):", default=praxis.get("titel", "")).ask().strip()
    praxis["inhaber"] = questionary.text("Inhaber/in:", default=praxis.get("inhaber", "")).ask().strip()
    praxis["berufsbezeichnung"] = questionary.text("Berufsbezeichnung:", default=praxis.get("berufsbezeichnung", "")).ask().strip()
    praxis["co"] = questionary.text("c/o Zusatz (optional):", default=praxis.get("co", "")).ask().strip()
    praxis["strasse"] = questionary.text("Straße & Hausnummer:", default=praxis.get("strasse", "")).ask().strip()
    praxis["plz_ort"] = questionary.text("PLZ & Ort:", default=praxis.get("plz_ort", "")).ask().strip()
    praxis["telefon"] = questionary.text("Telefon:", default=praxis.get("telefon", "")).ask().strip()
    praxis["email"] = questionary.text("E-Mail:", default=praxis.get("email", "")).ask().strip()
    praxis["web"] = questionary.text("Website:", default=praxis.get("web", "")).ask().strip()
    praxis["steuernummer"] = questionary.text("Steuernummer:", default=praxis.get("steuernummer", "")).ask().strip()
    praxis["begruessung"] = questionary.text("Begrüßungstext:", default=praxis.get("begruessung", "Sehr geehrte Damen und Herren,\nvielen Dank für Ihr Vertrauen. Nachfolgend stelle ich Ihnen die erbrachten Leistungen in Rechnung:")).ask().strip()
    praxis["schlusstext"] = questionary.text("Schlusstext:", default=praxis.get("schlusstext", "Bitte überweisen Sie den Rechnungsbetrag bis zum angegebenen Fälligkeitsdatum.")).ask().strip()
    praxis["sitzungshonorar"] = float(
        questionary.text("Standard-Sitzungshonorar (EUR):", default=f"{float(praxis.get('sitzungshonorar', 125.0)):.2f}").ask().replace(",", ".")
    )
    praxis["honorar_leistung"] = questionary.text("Standard-Leistungstext (Honorar):", default=praxis.get("honorar_leistung", "Osteopathische Behandlung")).ask().strip()

    verbaende_str = questionary.text(
        "Verbände (kommagetrennt, optional):",
        default=", ".join(praxis.get("verbaende", [])),
    ).ask().strip()
    verbaende_list = [v.strip() for v in verbaende_str.split(",") if v.strip()]
    praxis["qualifikation_hinweis"] = questionary.text(
        "Qualifikations-/Gleichwertigkeitshinweis (optional):",
        default=praxis.get("qualifikation_hinweis", ""),
    ).ask().strip()

    bank["bank_name"] = questionary.text("Bankname:", default=bank.get("bank_name", "")).ask().strip()
    bank["iban"] = questionary.text("IBAN:", default=bank.get("iban", "")).ask().strip()
    bank["bic"] = questionary.text("BIC:", default=bank.get("bic", "")).ask().strip()
    bank["zahlungsziel_tage"] = int(questionary.text("Zahlungsziel (Tage):", default=str(bank.get("zahlungsziel_tage", 14))).ask())
    bank["rechnungs_praefix"] = questionary.text("Rechnungspräfix (leer = aktuelles Jahr):", default=bank.get("rechnungs_praefix", "")).ask().strip()

    def esc(val: str) -> str:
        return val.replace("\\", "\\\\").replace('"', '\\"')

    verbaende_toml = "[" + ", ".join(f'"{esc(v)}"' for v in verbaende_list) + "]"
    ust_hinweis = praxis.get("umsatzsteuer_hinweis", "Gemäß § 4 Nr. 14 UStG umsatzsteuerbefreite Heilbehandlung.")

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
        f'plz_ort = "{esc(praxis["plz_ort"])}"',
        f'telefon = "{esc(praxis["telefon"])}"',
        f'email = "{esc(praxis["email"])}"',
        f'web = "{esc(praxis["web"])}"',
        f'steuernummer = "{esc(praxis["steuernummer"])}"',
        f'umsatzsteuer_hinweis = "{esc(ust_hinweis)}"',
        f'begruessung = "{esc(praxis["begruessung"])}"',
        f'schlusstext = "{esc(praxis["schlusstext"])}"',
        f'sitzungshonorar = {praxis["sitzungshonorar"]:.2f}',
        f'honorar_leistung = "{esc(praxis["honorar_leistung"])}"',
        f'verbaende = {verbaende_toml}',
        f'qualifikation_hinweis = "{esc(praxis["qualifikation_hinweis"])}"',
        "",
        "[bank]",
        f'bank_name = "{esc(bank["bank_name"])}"',
        f'iban = "{esc(bank["iban"])}"',
        f'bic = "{esc(bank["bic"])}"',
        f'zahlungsziel_tage = {bank["zahlungsziel_tage"]}',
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
