from honorare import honorar_optional_validieren
from storage import PATIENTEN_FILE, append_csv, load_csv
from ui import frage_text, frage_wahl

from .validation import nicht_leer


def patient_anlegen() -> dict:
    patienten = load_csv(PATIENTEN_FILE)
    naechste = (
        max(
            (
                int(p["id"][1:])
                for p in patienten
                if p["id"].startswith("P") and p["id"][1:].isdigit()
            ),
            default=0,
        )
        + 1
    )
    next_id = f"P{naechste:03d}"
    anrede = frage_wahl("Anrede:", choices=["Frau", "Herr", "Divers", ""])
    titel = frage_text("Titel (optional, z. B. Dr.):")
    vorname = frage_text("Vorname:", validate=nicht_leer)
    nachname = frage_text("Nachname:", validate=nicht_leer)
    geburtsdatum = frage_text("Geburtsdatum (YYYY-MM-DD):", validate=nicht_leer)
    co = frage_text("Adresszusatz / c/o (optional):")
    strasse = frage_text("Straße & Hausnummer:", validate=nicht_leer)
    plz = frage_text("PLZ:", validate=nicht_leer)
    ort = frage_text("Ort:", validate=nicht_leer)
    tarif = frage_wahl("Standard-Tarif:", choices=["gebueh", "honorar"])
    patientenhonorar = frage_text(
        "Individuelles Patientenhonorar pro Sitzung (EUR, leer = Standardhonorar):",
        default="",
        validate=honorar_optional_validieren,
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
    print(f"\n✔ Patient {next_id} ({vorname} {nachname}) angelegt.")
    return row
