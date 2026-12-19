import copy
import tempfile
import tomllib
from pathlib import Path
from unittest.mock import MagicMock, patch

import dialogs
import pytest
from dialogs import (
    bic_validieren,
    config_bearbeiten,
    erzeuge_girocode_png_bytes,
    iban_validieren,
    logo_pfad_validieren,
)
from ui import Abbruch


def test_iban_akzeptiert_gueltige_iban_mit_und_ohne_leerzeichen():
    assert iban_validieren("DE89 3704 0044 0532 0130 00") is True
    assert iban_validieren("de89370400440532013000") is True


def test_iban_lehnt_zahlendreher_kurze_und_leere_eingabe_ab():
    assert isinstance(iban_validieren("DE89 3704 0044 0532 0130 01"), str)
    assert isinstance(iban_validieren("12345"), str)
    assert isinstance(iban_validieren(""), str)


def test_bic_akzeptiert_8_und_11_zeichen_und_leere_eingabe():
    assert bic_validieren("COBADEFFXXX") is True
    assert bic_validieren("COBADEFF") is True
    assert bic_validieren("") is True


def test_bic_lehnt_zu_kurze_eingabe_ab():
    assert isinstance(bic_validieren("123"), str)


def test_hex_to_rgb_gueltig_und_fallback(monkeypatch):
    monkeypatch.setattr(dialogs, "RGBColor", lambda r, g, b: (r, g, b))
    assert dialogs.hex_to_rgb("#1F6E68") == (31, 110, 104)
    assert dialogs.hex_to_rgb("1f6e68") == (31, 110, 104)
    assert dialogs.hex_to_rgb("") == (26, 79, 124)
    assert dialogs.hex_to_rgb("#zzzzzz") == (26, 79, 124)
    assert dialogs.hex_to_rgb("#12345") == (26, 79, 124)


def test_logo_pfad_akzeptiert_leer_gueltige_datei_und_gross_endung():
    assert logo_pfad_validieren("") is True
    assert logo_pfad_validieren("   ") is True

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_base = Path(tmp_dir)
        (tmp_base / "assets").mkdir()
        (tmp_base / "assets" / "logo.png").write_bytes(b"fake-png")
        (tmp_base / "assets" / "logo.JPG").write_bytes(b"fake-jpg")
        (tmp_base / "assets" / "logo.svg").write_text("<svg></svg>", encoding="utf-8")
        with patch("dialogs.BASE_DIR", tmp_base):
            assert logo_pfad_validieren("assets/logo.png") is True
            assert logo_pfad_validieren("assets/logo.JPG") is True
            assert logo_pfad_validieren("assets/logo.svg") == (
                "Nicht unterstütztes Bildformat (.svg). "
                "Erlaubt für PDF & DOCX: .bmp, .gif, .jpeg, .jpg, .png"
            )
            assert "nicht gefunden" in logo_pfad_validieren("assets/gibts_nicht.png")


def test_girocode_empfaenger_fallback_nutzt_praxis_statt_bankname():
    bank_ohne_inhaber = {
        "bank_name": "Musterbank",
        "iban": "DE89 3704 0044 0532 0130 00",
        "bic": "COBADEFFXXX",
    }
    praxis = {"name": "Praxis für Naturheilkunde", "inhaber": "Mara Mustermann"}

    with patch("dialogs.qrcode.QRCode") as mock_qr_cls:
        mock_qr = mock_qr_cls.return_value
        mock_qr.make_image.return_value.save.side_effect = lambda buf, format: (
            buf.write(b"PNGDATA")
        )

        result = erzeuge_girocode_png_bytes(
            bank_ohne_inhaber, "2026-0001", 125.50, praxis
        )
        assert result == b"PNGDATA"
        epc = mock_qr.add_data.call_args[0][0]
        assert "\nMara Mustermann\n" in epc
        assert "Musterbank" not in epc
        assert "\nDE89370400440532013000\n" in epc
        assert "\nEUR125.50\n" in epc

        erzeuge_girocode_png_bytes(
            bank_ohne_inhaber, "2026-0002", 80.00, {"name": "Naturheilpraxis"}
        )
        assert "\nNaturheilpraxis\n" in mock_qr.add_data.call_args[0][0]

        bank_mit_inhaber = {**bank_ohne_inhaber, "inhaber": "Praxis GbR"}
        erzeuge_girocode_png_bytes(bank_mit_inhaber, "2026-0003", 50.00, praxis)
        assert "\nPraxis GbR\n" in mock_qr.add_data.call_args[0][0]


def test_config_bearbeiten_speichert_umbrueche_und_anfuehrungszeichen_als_valides_toml():
    start_cfg = {
        "system": {"dialog": "tui", "katalog": "gebueh_core.json"},
        "praxis": {
            "name": "Alt", "plz": "12345", "ort": "Berlin",
            "begruessung": "Zeile 1\nZeile 2",
            "schlusstext": "Gruß 1\nGruß 2",
        },
        "bank": {"bank_name": "Musterbank", "iban": "DE89370400440532013000", "bic": "BIC"},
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

    assert geladen["praxis"]["begruessung"] == 'Hallo "Patient",\nvielen Dank!'
    assert geladen["praxis"]["schlusstext"] == "Bitte zahlen.\nHerzliche Grüße"


def test_config_bearbeiten_schreibt_alle_schluessel_der_vorlage(tmp_path):
    vorlage = (
        Path(__file__).resolve().parent.parent / ".templates" / "config.example.toml"
    )
    with open(vorlage, "rb") as f:
        start_cfg = tomllib.load(f)

    tmp_config = tmp_path / "config.toml"

    def fake_text(_prompt, default="", **_kwargs):
        mock_q = MagicMock()
        mock_q.ask.return_value = str(default)
        return mock_q

    with (
        patch("dialogs.CONFIG_FILE", tmp_config),
        patch("dialogs.load_config", return_value=copy.deepcopy(start_cfg)),
        patch("dialogs.questionary.text", side_effect=fake_text),
    ):
        config_bearbeiten()

    with open(tmp_config, "rb") as f:
        geladen = tomllib.load(f)

    assert set(geladen) == set(start_cfg)
    for section, werte in start_cfg.items():
        if isinstance(werte, dict):
            assert set(geladen[section]) == set(werte), section


def test_patient_anlegen_bricht_bei_esc_mit_abbruch_aus(projekt, monkeypatch):
    mock = MagicMock()
    mock.return_value.ask.return_value = None          # simuliert ESC
    monkeypatch.setattr(dialogs.questionary, "select", mock)
    monkeypatch.setattr(dialogs.questionary, "text", mock)

    with pytest.raises(Abbruch):
        dialogs.patient_anlegen()

