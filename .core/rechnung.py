#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

import questionary

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dialogs import config_bearbeiten, neue_rechnung, patient_anlegen
from gebueh import analogziffer_anlegen, core_katalog_editor
from reports import (
    rechnungen_anzeigen,
    status_aendern,
    steuer_export,
    zahlungserinnerung_pruefen,
)
from storage import dateien_pruefen
from ui import Abbruch


def main():
    parser = argparse.ArgumentParser(description="GebüH-CLI Rechnungsstellung")
    parser.add_argument(
        "--action",
        choices=[
            "neu",
            "status",
            "analog",
            "liste",
            "patient",
            "core",
            "config",
            "check",
            "export",
        ],
    )
    args = parser.parse_args()

    # Halbautomatischer Check auf überfällige Rechnungen (außer beim reinen Syntax-Check)

    action_map = {
        "neu": neue_rechnung,
        "status": status_aendern,
        "analog": analogziffer_anlegen,
        "liste": rechnungen_anzeigen,
        "patient": patient_anlegen,
        "core": core_katalog_editor,
        "config": config_bearbeiten,
        "check": dateien_pruefen,
        "export": steuer_export,
    }
    try:
        # Halbautomatischer Check auf überfällige Rechnungen (außer beim reinen Syntax-Check)
        if args.action != "check":
            zahlungserinnerung_pruefen()
        if args.action:
            action_map[args.action]()
            return
        while True:
            wahl = questionary.select(
                "GebüH-CLI – Hauptmenü:",
                choices=[
                    questionary.Choice("Neue Rechnung erstellen", value="neu"),
                    questionary.Choice("Rechnungsstatus ändern (bezahlt/offen)", value="status"),
                    questionary.Choice("Rechnungsverzeichnis anzeigen", value="liste"),
                    questionary.Choice("Steuer-Export erstellen (CSV + ZIP)", value="export"),
                    questionary.Choice("Neuen Patienten anlegen", value="patient"),
                    questionary.Choice("Neue Analogziffer / Beihilfesatz anlegen", value="analog"),
                    questionary.Choice("Kernkatalog bearbeiten (gebueh_core.json)", value="core"),
                    questionary.Choice("Praxisdaten bearbeiten (config.toml)", value="config"),
                    questionary.Choice("Syntax aller Dateien prüfen", value="check"),
                    questionary.Choice("Beenden", value="exit"),
                ],
            ).ask()
            if not wahl or wahl == "exit":
                break
            action_map[wahl]()
    except Abbruch:
        print("\nAbgebrochen — keine Daten geändert.")


if __name__ == "__main__":
    main()

