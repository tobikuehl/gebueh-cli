import csv
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import storage
from storage import (
    append_csv,
    load_config,
    load_csv,
    naechste_rechnungsnummer,
    ueberfaellige_rechnungen,
)


def test_load_config_ergaenzt_plz_und_ort_aus_altem_plz_ort_feld():
    with tempfile.TemporaryDirectory() as temp_dir:
        config_file = Path(temp_dir) / "config.toml"
        config_file.write_text(
            '[praxis]\nstrasse = "Musterstraße 12"\nplz_ort = "12345 Berlin"\n',
            encoding="utf-8",
        )
        with patch("storage.CONFIG_FILE", config_file):
            cfg = load_config()
    praxis = cfg["praxis"]
    assert praxis["plz"] == "12345"
    assert praxis["ort"] == "Berlin"
    assert praxis["plz_ort"] == "12345 Berlin"


def test_append_csv_erweitert_bestehende_spalten_ohne_datenverlust():
    with tempfile.TemporaryDirectory() as temp_dir:
        patienten_csv = Path(temp_dir) / "patienten.csv"
        patienten_csv.write_text(
            "id;vorname;tarif\nP001;Mara;honorar\n", encoding="utf-8"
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
    assert rows[0]["patientenhonorar"] == ""
    assert rows[1]["patientenhonorar"] == "150.00"


def test_naechste_rechnungsnummer_zaehlt_innerhalb_des_praefixes_hoch():
    bestand = [
        {"rechnungsnummer": "2026-0001"},
        {"rechnungsnummer": "2026-0005"},
    ]
    with patch("storage.load_csv", return_value=bestand):
        assert naechste_rechnungsnummer("2026-") == "2026-0006"
        assert naechste_rechnungsnummer("2027-") == "2027-0001"


def test_ueberfaellige_rechnungen_nur_offene_mit_ueberzogenem_zahlungsziel():
    vor_20_tagen = (datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d")
    rechnungen = [
        {"rechnungsnummer": "2026-0001", "rechnungsdatum": vor_20_tagen,
         "patient_id": "P001", "status": "offen"},
        {"rechnungsnummer": "2026-0002", "rechnungsdatum": vor_20_tagen,
         "patient_id": "P002", "status": "bezahlt"},
    ]
    with (
        patch("storage.load_csv", return_value=rechnungen),
        patch("storage.load_config", return_value={"bank": {"zahlungsziel_tage": 14}}),
    ):
        ueberfaellig = ueberfaellige_rechnungen()
    assert len(ueberfaellig) == 1
    assert ueberfaellig[0]["rechnungsnummer"] == "2026-0001"
    assert ueberfaellig[0]["tage_ueberfaellig"] == "6"


def test_dateien_pruefen_akzeptiert_vollstaendige_konfiguration(projekt):
    assert storage.dateien_pruefen(silent_ok=True) is True


def test_dateien_pruefen_meldet_config_json_und_csv_fehler(projekt, capsys):
    projekt.config.write_text('[praxis]\nname = "X"\n', encoding="utf-8")
    projekt.core_json.write_text("{ kaputt", encoding="utf-8")
    projekt.patienten.write_text("id;vorname\nP001;Mara\n", encoding="utf-8")

    assert storage.dateien_pruefen(silent_ok=True) is False

    out = capsys.readouterr().out
    assert "config.toml: Sektion [system] fehlt." in out
    assert "gebueh_core.json Syntaxfehler" in out
    assert "patienten.csv: Fehlende Spalten" in out


def test_load_csv_liest_cp1252_und_append_csv_konvertiert_nach_utf8():
    with tempfile.TemporaryDirectory() as temp_dir:
        patienten_csv = Path(temp_dir) / "patienten.csv"
        patienten_csv.write_text(
            "id;vorname;tarif\nP001;Müller;gebueh\n", encoding="cp1252"
        )
        assert load_csv(patienten_csv)[0]["vorname"] == "Müller"

        append_csv(
            patienten_csv,
            ["id", "vorname", "tarif"],
            {"id": "P002", "vorname": "Jürgen", "tarif": "honorar"},
        )

        with open(patienten_csv, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, delimiter=";"))
    assert [r["vorname"] for r in rows] == ["Müller", "Jürgen"]

