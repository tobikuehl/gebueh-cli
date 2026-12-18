# tests/test_reports.py
import csv
import zipfile
from unittest.mock import MagicMock

import reports

RECHNUNGEN = (
    "rechnungsnummer;rechnungsdatum;behandlungstage;patient_id;patient_name;"
    "diagnose;tarif;ziffern;gesamtbetrag;status;pdf_datei\n"
    "2026-0001;2026-01-10;2026-01-10;P001;Mara Mustermann;Lumbalgie;gebueh;1;100.00;bezahlt;archiv/2026-0001_Mustermann.pdf\n"
    "2026-0002;2026-02-05;2026-02-05;P001;Mara Mustermann;Lumbalgie;honorar;—;50.00;offen;archiv/2026-0002_Mustermann.pdf\n"
    "2026-0003;2026-03-01;2026-03-01;P001;Mara Mustermann;Lumbalgie;honorar;—;75.00;storniert;archiv/2026-0003_Mustermann.pdf\n"
    "2025-0001;2025-11-01;2025-11-01;P001;Mara Mustermann;Lumbalgie;gebueh;1;40.00;bezahlt;archiv/2025-0001_Mustermann.pdf\n"
)


def test_status_aendern_schreibt_status_und_laesst_spalten_intakt(projekt, monkeypatch):
    projekt.rechnungen.write_text(RECHNUNGEN, encoding="utf-8")
    select = MagicMock()
    select.return_value.ask.side_effect = [
        "2026-0002 | Mara Mustermann | 50.00 € [offen]",
        "bezahlt",
    ]
    monkeypatch.setattr(reports.questionary, "select", select)

    reports.status_aendern()

    with open(projekt.rechnungen, encoding="utf-8", newline="") as f:
        rows = {r["rechnungsnummer"]: r for r in csv.DictReader(f, delimiter=";")}

    assert rows["2026-0002"]["status"] == "bezahlt"
    assert rows["2026-0002"]["diagnose"] == "Lumbalgie"
    assert rows["2026-0002"]["gesamtbetrag"] == "50.00"
    assert rows["2026-0001"]["status"] == "bezahlt"
    # atomarer Rewrite: keine liegengebliebenen Temp-Dateien im data/
    assert sorted(p.name for p in projekt.data.iterdir()) == [
        "gebueh_analog.json", "gebueh_core.json", "patienten.csv", "rechnungen.csv",
    ]


def test_status_aendern_bricht_bei_abwahl_ohne_aenderung_ab(projekt, monkeypatch):
    projekt.rechnungen.write_text(RECHNUNGEN, encoding="utf-8")
    select = MagicMock()
    select.return_value.ask.return_value = None
    monkeypatch.setattr(reports.questionary, "select", select)

    reports.status_aendern()

    assert projekt.rechnungen.read_text(encoding="utf-8") == RECHNUNGEN


def test_steuer_export_zip_enthaelt_belege_ohne_storno(projekt, monkeypatch, capsys):
    projekt.rechnungen.write_text(RECHNUNGEN, encoding="utf-8")
    for name in (
        "2026-0001_Mustermann.pdf", "2026-0002_Mustermann.pdf",
        "2026-0003_Mustermann.pdf", "2025-0001_Mustermann.pdf",
    ):
        (projekt.archiv / name).write_bytes(b"%PDF-1.4")

    select = MagicMock()
    select.return_value.ask.return_value = "2026"
    monkeypatch.setattr(reports.questionary, "select", select)

    reports.steuer_export()

    export_csv = projekt.data / "steuer_export_2026.csv"
    export_zip = projekt.data / "steuer_export_2026.zip"
    assert export_csv.is_file() and export_zip.is_file()

    with open(export_csv, encoding="utf-8", newline="") as f:
        nummern = {r["rechnungsnummer"] for r in csv.DictReader(f, delimiter=";")}
    assert nummern == {"2026-0001", "2026-0002"}   # Storno und Vorjahr ausgeschlossen

    with zipfile.ZipFile(export_zip) as zf:
        names = set(zf.namelist())
    assert names == {
        "steuer_export_2026.csv",
        "belege/2026-0001_Mustermann.pdf",
        "belege/2026-0002_Mustermann.pdf",
    }

    out = capsys.readouterr().out
    assert "Bezahlte Rechnungen (1): 100.00 €" in out
    assert "Noch offene Rechnungen (1): 50.00 €" in out


def test_steuer_export_ueberspringt_fehlende_belege(projekt, monkeypatch, capsys):
    projekt.rechnungen.write_text(
        "rechnungsnummer;rechnungsdatum;behandlungstage;patient_id;patient_name;"
        "diagnose;tarif;ziffern;gesamtbetrag;status;pdf_datei\n"
        "2026-0001;2026-01-10;2026-01-10;P001;Mara Mustermann;Lumbalgie;gebueh;1;100.00;bezahlt;archiv/2026-0001_Mustermann.pdf\n"
        "2026-0002;2026-02-05;2026-02-05;P001;Mara Mustermann;Lumbalgie;honorar;—;50.00;offen;archiv/fehlt.pdf\n",
        encoding="utf-8",
    )
    (projekt.archiv / "2026-0001_Mustermann.pdf").write_bytes(b"%PDF-1.4")
    # archiv/fehlt.pdf wird absichtlich nicht angelegt

    select = MagicMock()
    select.return_value.ask.return_value = "2026"
    monkeypatch.setattr(reports.questionary, "select", select)

    reports.steuer_export()   # darf nicht abstürzen

    with zipfile.ZipFile(projekt.data / "steuer_export_2026.zip") as zf:
        assert set(zf.namelist()) == {
            "steuer_export_2026.csv",
            "belege/2026-0001_Mustermann.pdf",
        }
