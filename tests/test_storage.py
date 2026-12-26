import csv
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
import storage
from storage import (
    _csv_encoding,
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
# --------------------------------------------------------------------- storage


def test_csv_encoding_fallback_auf_latin1(tmp_path):
    pfad = tmp_path / "bin.csv"
    pfad.write_bytes(b"\x81\x82")
    assert _csv_encoding(pfad) == "latin-1"


def test_append_csv_beim_umbenennen_wenn_schreib_ohne_tmp_fehlt(monkeypatch, tmp_path):
    pfad = tmp_path / "alt.csv"
    pfad.write_bytes("id;vorname\nP001;Müller\n".encode("cp1252"))

    def _boom(*args, **kwargs):
        raise OSError("kein Schreibzugriff")

    monkeypatch.setattr(storage.tempfile, "NamedTemporaryFile", _boom)

    with pytest.raises(OSError):
        storage.append_csv(
            pfad, ["id", "vorname", "tarif"], {"id": "P002", "vorname": "Hans", "tarif": "gebueh"}
        )
    assert list(tmp_path.iterdir()) == [pfad]


def test_append_csv_neue_datei_beim_schreib_ohne_tmp_fehlt(monkeypatch, tmp_path):
    pfad = tmp_path / "neu.csv"

    def _boom(*args, **kwargs):
        raise OSError("kein Schreibzugriff")

    monkeypatch.setattr(storage.tempfile, "NamedTemporaryFile", _boom)

    with pytest.raises(OSError):
        storage.append_csv(pfad, ["id"], {"id": "P001"})
    assert list(tmp_path.iterdir()) == []


def test_dateien_pruefen_meldet_config_syntax_fehler(projekt, capsys):
    projekt.config.write_text("x = [", encoding="utf-8")
    assert storage.dateien_pruefen(silent_ok=True) is False
    out = capsys.readouterr().out
    assert "config.toml Syntaxfehler" in out


def test_dateien_pruefen_meldet_fehlende_sektion(projekt, capsys):
    projekt.config.write_text(
        '[system]\ndialog = "tui"\nkatalog = "x"\n', encoding="utf-8"
    )
    assert storage.dateien_pruefen(silent_ok=True) is False
    out = capsys.readouterr().out
    assert "Sektion [bank] fehlt." in out


def test_dateien_pruefen_meldet_core_katalog_fehler(projekt, capsys):
    projekt.core_json.write_text("{}", encoding="utf-8")
    assert storage.dateien_pruefen(silent_ok=True) is False
    out = capsys.readouterr().out
    assert "Objekt 'ziffern' fehlt." in out

    projekt.core_json.write_text(
        '{"ziffern": {"1": {"beschreibung": "x"}}}', encoding="utf-8"
    )
    assert storage.dateien_pruefen(silent_ok=True) is False
    out = capsys.readouterr().out
    assert "Ziffer '1' fehlen" in out


def test_dateien_pruefen_meldet_analog_katalog_fehler(projekt, capsys):
    projekt.analog_json.write_text('{"a": 1}', encoding="utf-8")
    assert storage.dateien_pruefen(silent_ok=True) is False
    out = capsys.readouterr().out
    assert "Muss eine JSON-Liste" in out

    projekt.analog_json.write_text('[{"code": "a"}]', encoding="utf-8")
    assert storage.dateien_pruefen(silent_ok=True) is False
    out = capsys.readouterr().out
    assert "fehlt Feld 'analog_zu'" in out


def test_dateien_pruefen_meldet_csv_lesefehler(projekt, monkeypatch, capsys):
    monkeypatch.setattr(
        storage, "PATIENTEN_FILE", projekt.tmp / "gibt_es_nicht.csv"
    )
    assert storage.dateien_pruefen(silent_ok=True) is False
    out = capsys.readouterr().out
    assert "gibt_es_nicht.csv Lesefehler" in out


def test_dateien_pruefen_gibt_erfolgsmeldung_aus(projekt, capsys):
    assert storage.dateien_pruefen() is True
    out = capsys.readouterr().out
    assert "✔" in out


def test_ueberfaellige_rechnungen_ignoriert_falsches_datum(projekt):
    projekt.rechnungen.write_text(
        "rechnungsnummer;rechnungsdatum;behandlungstage;patient_id;patient_name;"
        "diagnose;tarif;ziffern;gesamtbetrag;status;pdf_file\n"
        "2026-0001;keinwort;;;P001;;gebueh;;offen;\n",
        encoding="utf-8",
    )
    assert storage.ueberfaellige_rechnungen() == []


def test_rechnung_speichern_vergeben_nummer_und_zeile(projekt):
    nr = storage.rechnung_speichern(
        {
            "_praefix": "2026-",
            "patient_id": "P001",
            "patient_name": "Mara Mustermann",
            "rechnungsdatum": "2026-03-01",
            "behandlungstage": "2026-03-01",
            "diagnose": "Lumbalgie",
            "tarif": "gebueh",
            "ziffern": "1",
            "gesamtbetrag": "26.00",
            "status": "offen",
            "pdf_datei": "archiv/2026-0001_Mustermann.pdf",
        }
    )
    assert nr == "2026-0001"

    zeilen = _csv_zeilen(projekt.rechnungen)
    assert len(zeilen) == 1
    assert zeilen[0]["rechnungsnummer"] == "2026-0001"
    assert zeilen[0]["patient_id"] == "P001"


def _csv_zeilen(pfad):
    with open(pfad, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))
