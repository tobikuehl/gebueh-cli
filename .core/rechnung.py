#!/usr/bin/env python3
import argparse
import csv
import json
import tomllib
from datetime import datetime, timedelta
from pathlib import Path
import questionary
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

BASE_DIR = Path(__file__).resolve().parent.parent
CORE_DIR = BASE_DIR / ".core"
DATA_DIR = BASE_DIR / "data"

CONFIG_FILE = BASE_DIR / "config.toml"
PATIENTEN_FILE = DATA_DIR / "patienten.csv"
RECHNUNGEN_FILE = DATA_DIR / "rechnungen.csv"
ANALOG_FILE = DATA_DIR / "gebueh_analog.json"
CORE_FILE = DATA_DIR / "gebueh_core.json"
FULL_FILE = CORE_DIR / "gebueh_1985.json"


def load_config() -> dict:
    with open(CONFIG_FILE, "rb") as f:
        return tomllib.load(f)


def load_json(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def load_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def append_csv(path: Path, fieldnames: list[str], row: dict):
    file_exists = path.exists() and path.stat().st_size > 0
    with open(path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def naechste_rechnungsnummer(praefix: str) -> str:
    rechnungen = load_csv(RECHNUNGEN_FILE)
    max_nr = 0
    for r in rechnungen:
        nr_str = r.get("rechnungsnummer", "")
        if nr_str.startswith(praefix):
            suffix = nr_str[len(praefix):]
            if suffix.isdigit():
                max_nr = max(max_nr, int(suffix))
    return f"{praefix}{max_nr + 1:04d}"


def nicht_leer(text: str):
    return True if len(text.strip()) > 0 else "Dieses Feld darf nicht leer sein."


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


def analogziffer_anlegen():
    analog_liste = load_json(ANALOG_FILE) if ANALOG_FILE.exists() else []
    full_katalog = load_json(FULL_FILE)["ziffern"]

    existing_codes = {a["code"] for a in analog_liste}
    default_code = f"A{len(analog_liste) + 1}"
    code = questionary.text("Kürzel der Analogziffer (z. B. A3 oder 34.1-BH):", default=default_code).ask().strip()
    if not code or code in existing_codes:
        print(f"✖ Code '{code}' ungültig oder existiert bereits.")
        return

    ziffern_choices = [
        questionary.Choice(
            title=f"{z:>5} | {info['beschreibung']} ({info['min']:.2f}–{info['max']:.2f} €)",
            value=z,
        )
        for z, info in full_katalog.items()
    ]

    analog_zu = questionary.select(
        "GebüH-Basisziffer auswählen (einfach tippen zum Filtern):",
        choices=ziffern_choices,
        use_search_filter=True,
        use_jk_keys=False,
    ).ask()
    if not analog_zu:
        return

    ist_analog = questionary.confirm(
        "Ist dies eine echte Analog-Bewertung (mit Analog-Vermerk & Begründung auf dem PDF)?",
        default=True,
    ).ask()

    basis_info = full_katalog[analog_zu]
    default_betrag = f"{basis_info['max']:.2f}"
    default_beschr = basis_info["beschreibung"] if not ist_analog else f" analog Ziffer {analog_zu}"

    beschreibung = questionary.text(
        "Leistungsbeschreibung auf der Rechnung:",
        default="" if ist_analog else basis_info["beschreibung"],
    ).ask().strip()
    betrag = float(questionary.text("Betrag in EUR:", default=default_betrag).ask().replace(",", "."))

    begruendung = ""
    if ist_analog:
        begruendung = questionary.text(
            "Begründung (erscheint als Fußnote):",
            default="Analoge Bewertung gemäß GebüH-Grundsätzen nach Art, Kosten- und Zeitaufwand.",
        ).ask().strip()

    analog_liste.append({
        "code": code,
        "analog_zu": analog_zu,
        "ist_analog": ist_analog,
        "beschreibung": beschreibung,
        "betrag": betrag,
        "begruendung": begruendung,
    })
    save_json(ANALOG_FILE, analog_liste)
    print(f"✔ Eintrag '{code}' (Basis {analog_zu}) in {ANALOG_FILE.name} gespeichert.")


def plausibilitaetspruefung(patient_id: str, positionen: list[dict], katalog: dict, tarif: str) -> list[str]:
    warnungen = []
    nach_tag: dict[str, list[dict]] = {}
    for pos in positionen:
        nach_tag.setdefault(pos["tag"], []).append(pos)

    for tag, tag_pos in nach_tag.items():
        codes_am_tag = [p["basis_code"] for p in tag_pos]
        for p in tag_pos:
            z_info = katalog.get(p["basis_code"])
            if not z_info:
                continue
            if z_info.get("ausschluss_alle_anderen") and len(codes_am_tag) > 1:
                warnungen.append(f"[{tag}] Ziffer {p['code']}: Nicht neben anderen Leistungen am selben Tag.")
            for verboten in z_info.get("ausschluss_gleicher_tag", []):
                if verboten in codes_am_tag:
                    warnungen.append(f"[{tag}] Ziffer {p['code']} schließt Ziffer {verboten} am selben Tag aus.")
            if tarif == "gebueh" and p["betrag"] > z_info["max"]:
                warnungen.append(
                    f"[{tag}] Ziffer {p['code']}: {p['betrag']:.2f} € überschreitet GebüH-Höchstsatz ({z_info['max']:.2f} €)."
                )

    rechnungen = load_csv(RECHNUNGEN_FILE)
    grenze = datetime.now() - timedelta(days=183)
    fruehere_ziffern = []
    for r in rechnungen:
        if r.get("patient_id") == patient_id:
            try:
                if datetime.strptime(r["rechnungsdatum"], "%Y-%m-%d") >= grenze:
                    fruehere_ziffern.extend([z.strip() for z in r.get("ziffern", "").split(",")])
            except ValueError:
                pass

    alle_neuen_basis = [p["basis_code"] for p in positionen]
    for code in set(alle_neuen_basis):
        z_info = katalog.get(code)
        if z_info and z_info.get("max_pro_fall") == 1:
            if fruehere_ziffern.count(code) + alle_neuen_basis.count(code) > 1:
                warnungen.append(f"Ziffer {code}: Maximal 1x im Behandlungs-/Krankheitsfall (6 Monate) zulässig.")
    return warnungen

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

        # Vorauswahl pro Tag merken, damit man bei Konflikten nur korrigieren muss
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
    pdf_datei = f"archiv/{rechnungsnummer}_{patient['nachname']}.pdf"
    analog_begruendungen = list(dict.fromkeys(p["begruendung"] for p in positionen if p["begruendung"]))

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
    )
    HTML(string=html_out, base_url=str(BASE_DIR)).write_pdf(BASE_DIR / pdf_datei)
    import subprocess
    subprocess.Popen(["xdg-open", str(BASE_DIR / pdf_datei)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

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
    print(f"\n✔ Rechnung {rechnungsnummer} über {gesamtbetrag:.2f} € erstellt: {pdf_datei}")


def rechnungen_anzeigen():
    rechnungen = load_csv(RECHNUNGEN_FILE)
    if not rechnungen:
        print("Noch keine Rechnungen vorhanden.")
        return
    print(f"\n{'Nr.':<12} {'Datum':<12} {'Patient':<22} {'Tarif':<8} {'Summe':>9} {'Status':<10}")
    print("-" * 78)
    for r in rechnungen:
        print(
            f"{r['rechnungsnummer']:<12} {r['rechnungsdatum']:<12} {r['patient_name'][:21]:<22} "
            f"{r['tarif']:<8} {float(r['gesamtbetrag']):>8.2f}€ {r['status']:<10}"
        )
    print()


def main():
    parser = argparse.ArgumentParser(description="GebüH-CLI Rechnungsstellung")
    parser.add_argument("--action", choices=["neu", "status", "analog", "liste", "patient"])
    args = parser.parse_args()

    action_map = {
        "neu": neue_rechnung,
        "status": status_aendern,
        "analog": analogziffer_anlegen,
        "liste": rechnungen_anzeigen,
        "patient": patient_anlegen,
    }
    if args.action:
        action_map[args.action]()
        return

    while True:
        wahl = questionary.select(
            "GebüH-CLI – Hauptmenü:",
            choices=[
                questionary.Choice("Neue Rechnung erstellen", value="neu"),
                questionary.Choice("Rechnungsstatus ändern (bezahlt/offen)", value="status"),
                questionary.Choice("Neue Analogziffer anlegen", value="analog"),
                questionary.Choice("Neuen Patienten anlegen", value="patient"),
                questionary.Choice("Rechnungsverzeichnis anzeigen", value="liste"),
                questionary.Choice("Beenden", value="exit"),
            ],
        ).ask()
        if not wahl or wahl == "exit":
            break
        action_map[wahl]()

def status_aendern():
    rechnungen = load_csv(RECHNUNGEN_FILE)
    if not rechnungen:
        print("Keine Rechnungen vorhanden.")
        return
    choices = [
        f"{r['rechnungsnummer']} | {r['patient_name']} | {r['gesamtbetrag']} € [{r['status']}]"
        for r in rechnungen
    ]
    wahl = questionary.select("Rechnung auswählen:", choices=choices).ask()
    if not wahl:
        return
    nr = wahl.split(" | ")[0]
    neuer_status = questionary.select("Neuer Status:", choices=["bezahlt", "offen", "storniert"]).ask()
    if not neuer_status:
        return

    for r in rechnungen:
        if r["rechnungsnummer"] == nr:
            r["status"] = neuer_status

    with open(RECHNUNGEN_FILE, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rechnungen[0].keys()), delimiter=";")
        writer.writeheader()
        writer.writerows(rechnungen)
    print(f"✔ Status von {nr} auf '{neuer_status}' gesetzt.")

if __name__ == "__main__":
    main()
