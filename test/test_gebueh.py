import csv
import json
from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

# Mock questionary falls es im Test-Runner fehlt
try:
    import questionary
except ImportError:
    sys.modules["questionary"] = MagicMock()

# Ordner .core zum Python-Pfad hinzufügen
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / ".core"))

from gebueh import plausibilitaetspruefung
from storage import naechste_rechnungsnummer, ueberfaellige_rechnungen


class TestGebuehCLI(unittest.TestCase):

    def test_naechste_rechnungsnummer(self):
        """Prüft die Fortlauf-Generierung von Rechnungsnummern."""
        test_csv_content = [
            {"rechnungsnummer": "2026-0001", "rechnungsdatum": "2026-01-01", "patient_id": "P001", "gesamtbetrag": "100.00", "status": "bezahlt"},
            {"rechnungsnummer": "2026-0005", "rechnungsdatum": "2026-01-05", "patient_id": "P002", "gesamtbetrag": "50.00", "status": "offen"},
        ]
        with patch("storage.load_csv", return_value=test_csv_content):
            self.assertEqual(naechste_rechnungsnummer("2026-"), "2026-0006")
            self.assertEqual(naechste_rechnungsnummer("2027-"), "2027-0001")

    def test_plausibilitaet_ausschluss_gleicher_tag(self):
        """Prüft, ob gegenseitige Ausschluss-Ziffern am selben Tag gewarnt werden."""
        katalog = {
            "1": {"beschreibung": "Untersuchung", "max": 25.0, "ausschluss_gleicher_tag": ["2"]},
            "2": {"beschreibung": "Sonderleistung", "max": 30.0, "ausschluss_gleicher_tag": []},
        }

        positionen = [
            {"tag": "2026-02-01", "code": "1", "basis_code": "1", "betrag": 20.0, "begruendung": ""},
            {"tag": "2026-02-01", "code": "2", "basis_code": "2", "betrag": 25.0, "begruendung": ""},
        ]

        with patch("gebueh.load_csv", return_value=[]):
            warnungen = plausibilitaetspruefung("P001", positionen, katalog, "gebueh")
            self.assertEqual(len(warnungen), 1)
            self.assertIn("Ziffer 1 schließt Ziffer 2 am selben Tag aus", warnungen[0])

    def test_plausibilitaet_hoechstsatz(self):
        """Prüft, ob das Überschreiten des GebüH-Höchstsatzes gewarnt wird."""
        katalog = {
            "1": {"beschreibung": "Untersuchung", "max": 20.0},
        }

        positionen = [
            {"tag": "2026-02-01", "code": "1", "basis_code": "1", "betrag": 25.0, "begruendung": ""},
        ]

        with patch("gebueh.load_csv", return_value=[]):
            warnungen = plausibilitaetspruefung("P001", positionen, katalog, "gebueh")
            self.assertEqual(len(warnungen), 1)
            self.assertIn("überschreitet GebüH-Höchstsatz", warnungen[0])

    def test_plausibilitaet_ausschluss_alle_anderen(self):
        """Prüft den Ausschluss von allen anderen Ziffern am selben Tag."""
        katalog = {
            "10": {"beschreibung": "Erstanamnese", "max": 80.0, "ausschluss_alle_anderen": True},
            "1": {"beschreibung": "Untersuchung", "max": 20.0},
        }

        positionen = [
            {"tag": "2026-02-01", "code": "10", "basis_code": "10", "betrag": 80.0, "begruendung": ""},
            {"tag": "2026-02-01", "code": "1", "basis_code": "1", "betrag": 20.0, "begruendung": ""},
        ]

        with patch("gebueh.load_csv", return_value=[]):
            warnungen = plausibilitaetspruefung("P001", positionen, katalog, "gebueh")
            self.assertTrue(any("Nicht neben anderen Leistungen am selben Tag" in w for w in warnungen))

    def test_ueberfaellige_rechnungen(self):
        """Prüft die Erkennung überfälliger Rechnungen."""
        vor_20_tagen = (datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d")
        rechnungen_mock = [
            {"rechnungsnummer": "2026-0001", "rechnungsdatum": vor_20_tagen, "patient_id": "P001", "gesamtbetrag": "100.00", "status": "offen"},
            {"rechnungsnummer": "2026-0002", "rechnungsdatum": vor_20_tagen, "patient_id": "P002", "gesamtbetrag": "50.00", "status": "bezahlt"},
        ]

        with patch("storage.load_csv", return_value=rechnungen_mock), \
             patch("storage.load_config", return_value={"bank": {"zahlungsziel_tage": 14}}):
            ueberfaellig = ueberfaellige_rechnungen()
            self.assertEqual(len(ueberfaellig), 1)
            self.assertEqual(ueberfaellig[0]["rechnungsnummer"], "2026-0001")
            self.assertEqual(ueberfaellig[0]["tage_ueberfaellig"], 6)


if __name__ == "__main__":
    unittest.main()
