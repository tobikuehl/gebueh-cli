import csv
import importlib.util
import sys
import tempfile
import tomllib
import unittest

# Mock questionary falls es im Test-Runner fehlt
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

for optional_mod in ("jinja2", "questionary", "qrcode", "weasyprint"):
    if importlib.util.find_spec(optional_mod) is None:
        sys.modules[optional_mod] = MagicMock()

if importlib.util.find_spec("docx") is None:
    for mod_name in (
        "docx",
        "docx.enum",
        "docx.enum.text",
        "docx.oxml",
        "docx.oxml.ns",
        "docx.shared",
    ):
        sys.modules[mod_name] = MagicMock()

# Ordner .core zum Python-Pfad hinzufügen
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / ".core"))

from dialogs import (
    bic_validieren,
    config_bearbeiten,
    erzeuge_girocode_png_bytes,
    iban_validieren,
    logo_pfad_validieren,
)
from gebueh import plausibilitaetspruefung
from honorare import honorar_betrag_waehlen
from storage import (
    append_csv,
    load_config,
    naechste_rechnungsnummer,
    ueberfaellige_rechnungen,
)


class TestHonorarAuswahl(unittest.TestCase):
    def setUp(self):
        self.choice_patcher = patch(
            "honorare.questionary.Choice",
            side_effect=lambda title, value: {"title": title, "value": value},
        )
        self.choice_patcher.start()
        self.addCleanup(self.choice_patcher.stop)

    def test_patientenhonorar_wird_mit_dezimalkomma_uebernommen(self):
        with patch("honorare.questionary.select") as select:
            select.return_value.ask.return_value = "patient"

            betrag = honorar_betrag_waehlen(
                {"patientenhonorar": "149,50"},
                {"sitzungshonorar": 125.00},
            )

        self.assertEqual(betrag, 149.50)
        choices = select.call_args.kwargs["choices"]
        self.assertEqual(choices[0]["title"], "Patientenhonorar (149.50 €)")

    def test_leeres_patientenhonorar_verwendet_standardhonorar(self):
        with patch("honorare.questionary.select") as select:
            select.return_value.ask.return_value = "patient"

            betrag = honorar_betrag_waehlen(
                {"patientenhonorar": ""},
                {"sitzungshonorar": 125.00},
            )

        self.assertEqual(betrag, 125.00)
        choices = select.call_args.kwargs["choices"]
        self.assertEqual(choices[0]["title"], "Patientenhonorar (125.00 €)")

    def test_standardhonorar_kann_trotz_patientenhonorar_gewaehlt_werden(self):
        with patch("honorare.questionary.select") as select:
            select.return_value.ask.return_value = "standard"

            betrag = honorar_betrag_waehlen(
                {"patientenhonorar": "149.50"},
                {"sitzungshonorar": 125.00},
            )

        self.assertEqual(betrag, 125.00)

    def test_einmaliges_sonderhonorar_akzeptiert_dezimalkomma(self):
        with (
            patch("honorare.questionary.select") as select,
            patch("honorare.questionary.text") as text,
        ):
            select.return_value.ask.return_value = "einmalig"
            text.return_value.ask.return_value = "175,25"

            betrag = honorar_betrag_waehlen(
                {"patientenhonorar": "149.50"},
                {"sitzungshonorar": 125.00},
            )

        self.assertEqual(betrag, 175.25)
        validator = text.call_args.kwargs["validate"]
        self.assertTrue(validator("99,50"))
        self.assertNotEqual(validator("0"), True)
        self.assertNotEqual(validator("ungültig"), True)

    def test_abbruch_der_honorarauswahl_bricht_ohne_betragseingabe_ab(self):
        with (
            patch("honorare.questionary.select") as select,
            patch("honorare.questionary.text") as text,
        ):
            select.return_value.ask.return_value = None

            betrag = honorar_betrag_waehlen(
                {"patientenhonorar": ""},
                {"sitzungshonorar": 125.00},
            )

        self.assertIsNone(betrag)
        text.assert_not_called()

    def test_abbruch_der_sonderhonorareingabe_bricht_ab(self):
        with (
            patch("honorare.questionary.select") as select,
            patch("honorare.questionary.text") as text,
        ):
            select.return_value.ask.return_value = "einmalig"
            text.return_value.ask.return_value = None

            betrag = honorar_betrag_waehlen(
                {"patientenhonorar": ""},
                {"sitzungshonorar": 125.00},
            )

        self.assertIsNone(betrag)


class TestGebuehCLI(unittest.TestCase):
    def test_load_config_migriert_alte_praxis_plz_ort_angabe(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_file = Path(temp_dir) / "config.toml"
            config_file.write_text(
                '[praxis]\nstrasse = "Musterstraße 12"\nplz_ort = "12345 Berlin"\n',
                encoding="utf-8",
            )
            with patch("storage.CONFIG_FILE", config_file):
                cfg = load_config()
            praxis = cfg["praxis"]
            self.assertEqual(praxis["plz"], "12345")
            self.assertEqual(praxis["ort"], "Berlin")
            self.assertEqual(praxis["plz_ort"], "12345 Berlin")

    def test_append_csv_erweitert_bestehende_spalten_ohne_datenverlust(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            patienten_csv = Path(temp_dir) / "patienten.csv"
            patienten_csv.write_text(
                "id;vorname;tarif\nP001;Mara;honorar\n",
                encoding="utf-8",
            )

            append_csv(
                patienten_csv,
                ["id", "vorname", "tarif", "patientenhonorar"],
                {
                    "id": "P002",
                    "vorname": "Hans",
                    "tarif": "honorar",
                    "patientenhonorar": "150.00",
                },
            )

            with open(patienten_csv, encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f, delimiter=";"))
            self.assertEqual(rows[0]["patientenhonorar"], "")
            self.assertEqual(rows[1]["patientenhonorar"], "150.00")

    def test_naechste_rechnungsnummer(self):
        """Prüft die Fortlauf-Generierung von Rechnungsnummern."""
        test_csv_content = [
            {
                "rechnungsnummer": "2026-0001",
                "rechnungsdatum": "2026-01-01",
                "patient_id": "P001",
                "gesamtbetrag": "100.00",
                "status": "bezahlt",
            },
            {
                "rechnungsnummer": "2026-0005",
                "rechnungsdatum": "2026-01-05",
                "patient_id": "P002",
                "gesamtbetrag": "50.00",
                "status": "offen",
            },
        ]
        with patch("storage.load_csv", return_value=test_csv_content):
            self.assertEqual(naechste_rechnungsnummer("2026-"), "2026-0006")
            self.assertEqual(naechste_rechnungsnummer("2027-"), "2027-0001")

    def test_plausibilitaet_ausschluss_gleicher_tag(self):
        """Prüft, ob gegenseitige Ausschluss-Ziffern am selben Tag gewarnt werden."""
        katalog = {
            "1": {
                "beschreibung": "Untersuchung",
                "max": 25.0,
                "ausschluss_gleicher_tag": ["2"],
            },
            "2": {
                "beschreibung": "Sonderleistung",
                "max": 30.0,
                "ausschluss_gleicher_tag": [],
            },
        }

        positionen = [
            {
                "tag": "2026-02-01",
                "code": "1",
                "basis_code": "1",
                "betrag": 20.0,
                "begruendung": "",
            },
            {
                "tag": "2026-02-01",
                "code": "2",
                "basis_code": "2",
                "betrag": 25.0,
                "begruendung": "",
            },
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
            {
                "tag": "2026-02-01",
                "code": "1",
                "basis_code": "1",
                "betrag": 25.0,
                "begruendung": "",
            },
        ]

        with patch("gebueh.load_csv", return_value=[]):
            warnungen = plausibilitaetspruefung("P001", positionen, katalog, "gebueh")
            self.assertEqual(len(warnungen), 1)
            self.assertIn("überschreitet GebüH-Höchstsatz", warnungen[0])

    def test_plausibilitaet_ausschluss_alle_anderen(self):
        """Prüft den Ausschluss von allen anderen Ziffern am selben Tag."""
        katalog = {
            "10": {
                "beschreibung": "Erstanamnese",
                "max": 80.0,
                "ausschluss_alle_anderen": True,
            },
            "1": {"beschreibung": "Untersuchung", "max": 20.0},
        }

        positionen = [
            {
                "tag": "2026-02-01",
                "code": "10",
                "basis_code": "10",
                "betrag": 80.0,
                "begruendung": "",
            },
            {
                "tag": "2026-02-01",
                "code": "1",
                "basis_code": "1",
                "betrag": 20.0,
                "begruendung": "",
            },
        ]

        with patch("gebueh.load_csv", return_value=[]):
            warnungen = plausibilitaetspruefung("P001", positionen, katalog, "gebueh")
            self.assertTrue(
                any(
                    "Nicht neben anderen Leistungen am selben Tag" in w
                    for w in warnungen
                )
            )

    def test_ueberfaellige_rechnungen(self):
        """Prüft die Erkennung überfälliger Rechnungen."""
        vor_20_tagen = (datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d")
        rechnungen_mock = [
            {
                "rechnungsnummer": "2026-0001",
                "rechnungsdatum": vor_20_tagen,
                "patient_id": "P001",
                "gesamtbetrag": "100.00",
                "status": "offen",
            },
            {
                "rechnungsnummer": "2026-0002",
                "rechnungsdatum": vor_20_tagen,
                "patient_id": "P002",
                "gesamtbetrag": "50.00",
                "status": "bezahlt",
            },
        ]

        with (
            patch("storage.load_csv", return_value=rechnungen_mock),
            patch(
                "storage.load_config", return_value={"bank": {"zahlungsziel_tage": 14}}
            ),
        ):
            ueberfaellig = ueberfaellige_rechnungen()
            self.assertEqual(len(ueberfaellig), 1)
            self.assertEqual(ueberfaellig[0]["rechnungsnummer"], "2026-0001")
            self.assertEqual(ueberfaellig[0]["tage_ueberfaellig"], 6)


class TestGiroCode(unittest.TestCase):
    def test_girocode_empfaenger_fallback_nutzt_praxis_statt_bankname(self):
        """Prüft, dass beim GiroCode niemals der Bankname als Empfänger verwendet wird."""
        bank_ohne_inhaber = {
            "bank_name": "Musterbank",
            "iban": "DE89 3704 0044 0532 0130 00",
            "bic": "COBADEFFXXX",
        }
        praxis = {
            "name": "Praxis für Naturheilkunde",
            "inhaber": "Mara Mustermann",
        }

        with patch("dialogs.qrcode.QRCode") as mock_qr_cls:
            mock_qr = mock_qr_cls.return_value
            mock_qr.make_image.return_value.save.side_effect = lambda buf, format: (
                buf.write(b"PNGDATA")
            )

            # 1. Fallback auf praxis.inhaber (wenn bank.inhaber fehlt)
            result = erzeuge_girocode_png_bytes(
                bank_ohne_inhaber, "2026-0001", 125.50, praxis
            )
            self.assertEqual(result, b"PNGDATA")
            epc_1 = mock_qr.add_data.call_args[0][0]
            self.assertIn("\nMara Mustermann\n", epc_1)
            self.assertNotIn("Musterbank", epc_1)
            self.assertIn("\nDE89370400440532013000\n", epc_1)
            self.assertIn("\nEUR125.50\n", epc_1)

            # 2. Fallback auf praxis.name (wenn auch praxis.inhaber fehlt)
            erzeuge_girocode_png_bytes(
                bank_ohne_inhaber, "2026-0002", 80.00, {"name": "Naturheilpraxis"}
            )
            epc_2 = mock_qr.add_data.call_args[0][0]
            self.assertIn("\nNaturheilpraxis\n", epc_2)

            # 3. Expliziter bank.inhaber hat Vorrang
            bank_mit_inhaber = {**bank_ohne_inhaber, "inhaber": "Praxis GbR"}
            erzeuge_girocode_png_bytes(bank_mit_inhaber, "2026-0003", 50.00, praxis)
            epc_3 = mock_qr.add_data.call_args[0][0]
            self.assertIn("\nPraxis GbR\n", epc_3)


class TestConfigBearbeiten(unittest.TestCase):
    def test_config_bearbeiten_erzeugt_valides_toml_mit_zeilenumbruechen(self):
        """Prüft, dass \\n und Sonderzeichen im Dialog als valides TOML gespeichert werden."""
        start_cfg = {
            "system": {"dialog": "tui", "katalog": "gebueh_core.json"},
            "praxis": {
                "name": "Alt",
                "plz": "12345",
                "ort": "Berlin",
                "begruessung": "Zeile 1\nZeile 2",
                "schlusstext": "Gruß 1\nGruß 2",
            },
            "bank": {
                "bank_name": "Musterbank",
                "iban": "DE89370400440532013000",
                "bic": "BIC",
            },
            "tarif_hinweise": {"gebueh": "Hinweis GebüH", "honorar": "Hinweis Honorar"},
        }

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_config = Path(tmp_dir) / "config.toml"

            def fake_text(_prompt, default="", **_kwargs):
                mock_q = MagicMock()
                if "Begrüßungstext" in _prompt:
                    mock_q.ask.return_value = 'Hallo "Patient",\\nvielen Dank!'
                elif "Schlusstext" in _prompt:
                    mock_q.ask.return_value = "Bitte zahlen.\\nHerzliche Grüße"
                else:
                    mock_q.ask.return_value = str(default)
                return mock_q

            with (
                patch("dialogs.CONFIG_FILE", tmp_config),
                patch("dialogs.load_config", return_value=start_cfg),
                patch("dialogs.questionary.text", side_effect=fake_text),
            ):
                config_bearbeiten()

            with open(tmp_config, "rb") as f:
                geladen = tomllib.load(f)

            self.assertEqual(
                geladen["praxis"]["begruessung"], 'Hallo "Patient",\nvielen Dank!'
            )
            self.assertEqual(
                geladen["praxis"]["schlusstext"], "Bitte zahlen.\nHerzliche Grüße"
            )


class TestBankValidierung(unittest.TestCase):
    def test_iban_validierung(self):
        # Offizielle Bundesbank-/SEPA-Test-IBAN (mit und ohne Leerzeichen)
        self.assertIs(iban_validieren("DE89 3704 0044 0532 0130 00"), True)
        self.assertIs(iban_validieren("de89370400440532013000"), True)

        # Zahlendreher -> ungültige Prüfsumme
        self.assertIsInstance(iban_validieren("DE89 3704 0044 0532 0130 01"), str)
        # Zu kurz / ungültiger Ländercode
        self.assertIsInstance(iban_validieren("12345"), str)
        self.assertIsInstance(iban_validieren(""), str)

    def test_bic_validierung(self):
        self.assertIs(bic_validieren("COBADEFFXXX"), True)
        self.assertIs(bic_validieren("COBADEFF"), True)
        self.assertIs(bic_validieren(""), True)
        self.assertIsInstance(bic_validieren("123"), str)


class TestLogoValidierung(unittest.TestCase):
    def test_logo_pfad_validierung(self):
        # Leerer Pfad ist optional und gültig
        self.assertIs(logo_pfad_validieren(""), True)
        self.assertIs(logo_pfad_validieren("   "), True)

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_base = Path(tmp_dir)
            (tmp_base / "assets").mkdir()
            (tmp_base / "assets" / "logo.png").write_bytes(b"fake-png")
            (tmp_base / "assets" / "logo.JPG").write_bytes(b"fake-jpg")
            (tmp_base / "assets" / "logo.svg").write_text(
                "<svg></svg>", encoding="utf-8"
            )

            with patch("dialogs.BASE_DIR", tmp_base):
                # Gültige Dateien (inkl. Großbuchstaben bei der Endung)
                self.assertIs(logo_pfad_validieren("assets/logo.png"), True)
                self.assertIs(logo_pfad_validieren("assets/logo.JPG"), True)

                # Nicht vorhandene Datei -> Fehlermeldung
                res_missing = logo_pfad_validieren("assets/gibts_nicht.png")
                self.assertIsInstance(res_missing, str)
                self.assertIn("nicht gefunden", res_missing)

                # Nicht unterstütztes Format (SVG) -> Fehlermeldung
                res_svg = logo_pfad_validieren("assets/logo.svg")
                self.assertIsInstance(res_svg, str)
                self.assertIn(".svg", res_svg)


if __name__ == "__main__":
    unittest.main()
