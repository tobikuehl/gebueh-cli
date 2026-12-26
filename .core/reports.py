import csv
import os
import subprocess
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from storage import (
    BASE_DIR,
    CORE_DIR,
    PATIENTEN_FILE,
    RECHNUNGEN_FILE,
    load_config,
    load_csv,
    ueberfaellige_rechnungen,
)
from ui import frage_ja_nein, frage_wahl
from weasyprint import HTML


def _excel_sicher(wert: str) -> str:
    """Prefixt Werte, die Excel als Formel interpretieren koennte, mit einem Apostroph."""
    if isinstance(wert, str) and wert[:1] in "=+-@\t\r":
        return "'" + wert
    return wert


def rechnungen_anzeigen():
    rechnungen = load_csv(RECHNUNGEN_FILE)
    if not rechnungen:
        print("Noch keine Rechnungen vorhanden.")
        return
    print(
        f"\n{'Nr.':<12} {'Datum':<12} {'Patient':<22} {'Tarif':<8} {'Summe':>9} {'Status':<10}"
    )
    print("-" * 78)
    for r in rechnungen:
        print(
            f"{r['rechnungsnummer']:<12} {r['rechnungsdatum']:<12} {r['patient_name'][:21]:<22} "
            f"{r['tarif']:<8} {float(r['gesamtbetrag']):>8.2f}€ {r['status']:<10}"
        )
    print()


def status_aendern():
    rechnungen = load_csv(RECHNUNGEN_FILE)
    if not rechnungen:
        print("Keine Rechnungen vorhanden.")
        return
    choices = [
        f"{r['rechnungsnummer']} | {r['patient_name']} | {r['gesamtbetrag']} € [{r['status']}]"
        for r in rechnungen
    ]
    wahl = frage_wahl("Rechnung auswählen:", choices=choices)
    nr = wahl.split(" | ")[0]
    neuer_status = frage_wahl(
        "Neuer Status:", choices=["bezahlt", "offen", "storniert"]
    )

    for r in rechnungen:
        if r["rechnungsnummer"] == nr:
            r["status"] = neuer_status

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="", dir=RECHNUNGEN_FILE.parent, delete=False
        ) as f:
            temp_path = Path(f.name)
            writer = csv.DictWriter(
                f, fieldnames=list(rechnungen[0].keys()), delimiter=";"
            )
            writer.writeheader()
            writer.writerows(rechnungen)
        os.replace(temp_path, RECHNUNGEN_FILE)
    except Exception:
        if temp_path and temp_path.exists():
            temp_path.unlink()
        raise
    print(f"✔ Status von {nr} auf '{neuer_status}' gesetzt.")


def zahlungserinnerung_pruefen():
    offene = ueberfaellige_rechnungen()
    if not offene:
        return

    print("\n⚠ ÜBERFÄLLIGE RECHNUNGEN:")
    for r in offene:
        print(
            f"  - {r['rechnungsnummer']} | {r['patient_name']} | {float(r['gesamtbetrag']):.2f} € "
            f"(fällig seit {r['faellig_datum']}, +{r['tage_ueberfaellig']} Tage)"
        )

    if not frage_ja_nein(
        "Zahlungserinnerung (PDF) für eine dieser Rechnungen erstellen?", default=False
    ):
        return

    choices = [
        f"{r['rechnungsnummer']} | {r['patient_name']} | {r['gesamtbetrag']} €"
        for r in offene
    ]
    wahl = frage_wahl("Für welche Rechnung?", choices=choices)

    nr = wahl.split(" | ")[0]
    r = next(item for item in offene if item["rechnungsnummer"] == nr)
    patient = next(
        (p for p in load_csv(PATIENTEN_FILE) if p["id"] == r["patient_id"]), None
    )
    if not patient:
        print("✖ Patientendaten nicht gefunden.")
        return

    cfg = load_config()
    praxis, bank = cfg["praxis"], cfg["bank"]
    heute_str = datetime.now().strftime("%Y-%m-%d")
    neue_frist = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")
    pdf_datei = f"archiv/{nr}_{patient['nachname']}_Erinnerung.pdf"

    env = Environment(
        loader=FileSystemLoader(CORE_DIR),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("vorlage.html")
    html_out = template.render(
        praxis=praxis,
        bank=bank,
        patient=patient,
        rechnungsnummer=f"{nr} (Zahlungserinnerung)",
        rechnungsdatum=heute_str,
        faellig_datum=neue_frist,
        diagnose=(
            f"Zahlungserinnerung zur Rechnung {nr} vom {r['rechnungsdatum']} ({r['diagnose']})"
        ),
        tarif=r["tarif"],
        tarif_hinweis=(
            "Sollte sich Ihre Zahlung mit diesem Schreiben gekreuzt haben, "
            "betrachten Sie diese Erinnerung bitte als gegenstandslos."
        ),
        positionen=[
            {
                "tag": r["rechnungsdatum"],
                "code": nr,
                "beschreibung": f"Offener Rechnungsbetrag aus Liquidation {nr}",
                "betrag": float(r["gesamtbetrag"]),
            }
        ],
        gesamtbetrag=float(r["gesamtbetrag"]),
        analog_begruendungen=[],
    )
    HTML(string=html_out, base_url=str(BASE_DIR)).write_pdf(BASE_DIR / pdf_datei)
    subprocess.Popen(
        ["xdg-open", str(BASE_DIR / pdf_datei)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"✔ Zahlungserinnerung erstellt: {pdf_datei}")


def steuer_export():
    rechnungen = load_csv(RECHNUNGEN_FILE)
    if not rechnungen:
        print("Keine Rechnungen vorhanden.")
        return

    jahre = sorted(
        {
            r["rechnungsdatum"][:4]
            for r in rechnungen
            if len(r.get("rechnungsdatum", "")) >= 4
        },
        reverse=True,
    )
    jahr = frage_wahl("Steuerjahr auswählen:", choices=jahre)

    gefiltert = [
        r
        for r in rechnungen
        if r.get("rechnungsdatum", "").startswith(jahr)
        and r.get("status") != "storniert"
    ]
    if not gefiltert:
        print(f"Keine aktiven Rechnungen für {jahr} gefunden.")
        return

    bezahlt = [r for r in gefiltert if r.get("status") == "bezahlt"]
    offen = [r for r in gefiltert if r.get("status") == "offen"]

    summe_bezahlt = sum(float(r["gesamtbetrag"]) for r in bezahlt)
    summe_offen = sum(float(r["gesamtbetrag"]) for r in offen)

    export_csv = BASE_DIR / "data" / f"steuer_export_{jahr}.csv"
    with open(export_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(gefiltert[0].keys()), delimiter=";")
        writer.writeheader()
        writer.writerows(
            {k: _excel_sicher(v) for k, v in r.items()} for r in gefiltert
        )

    export_zip = BASE_DIR / "data" / f"steuer_export_{jahr}.zip"
    archiv_wurzel = (BASE_DIR / "archiv").resolve()
    with zipfile.ZipFile(export_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(export_csv, arcname=export_csv.name)
        for r in gefiltert:
            pdf_path = (BASE_DIR / r.get("pdf_datei", "")).resolve()
            if pdf_path.is_relative_to(archiv_wurzel) and pdf_path.exists():
                zf.write(pdf_path, arcname=f"belege/{pdf_path.name}")

    print(f"\n✔ Steuer-Export für {jahr} abgeschlossen:")
    print(f"  - Bezahlte Rechnungen ({len(bezahlt)}): {summe_bezahlt:.2f} €")
    print(f"  - Noch offene Rechnungen ({len(offen)}): {summe_offen:.2f} €")
    print(f"  - CSV-Tabelle: {export_csv.relative_to(BASE_DIR)}")
    print(f"  - Komplett-ZIP (CSV + Belege): {export_zip.relative_to(BASE_DIR)}\n")

