import csv
import zipfile
from unittest.mock import MagicMock

import pytest
import questionary
import reports
from ui import Abbruch

RECHNUNGEN = (
    "rechnungsnummer;rechnungsdatum;behandlungstage;patient_id;patient_name;"
    "diagnose;tarif;ziffern;gesamtbetrag;status;pdf_datei\n"
    "2026-0001;2026-01-10;2026-01-10;P001;Mara Mustermann;Lumbalgie;gebueh;1;100.00;"
    "bezahlt;archiv/2026-0001_Mustermann.pdf\n"
    "2026-0002;2026-02-05;2026-02-05;P001;Mara Mustermann;Lumbalgie;honorar;—;50.00;"
    "offen;archiv/2026-0002_Mustermann.pdf\n"
    "2026-0003;2026-03-01;2026-03-01;P001;Mara Mustermann;Lumbalgie;honorar;—;75.00;"
    "storniert;archiv/2026-0003_Mustermann.pdf\n"
    "2025-0001;2025-11-01;2025-11-01;P001;Mara Mustermann;Lumbalgie;gebueh;1;40.00;"
    "bezahlt;archiv/2025-0001_Mustermann.pdf\n"
)


def test_status_aendern_schreibt_status_und_laesst_spalten_intakt(projekt, monkeypatch):
    projekt.rechnungen.write_text(RECHNUNGEN, encoding="utf-8")
    select = MagicMock()
    select.return_value.ask.side_effect = [
        "2026-0002 | Mara Mustermann | 50.00 € [offen]",
        "bezahlt",
    ]
    monkeypatch.setattr(questionary, "select", select)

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


# test_status_aendern_bricht_bei_abwahl_ohne_aenderung_ab — komplett:
def test_status_aendern_bricht_bei_abwahl_ohne_aenderung_ab(projekt, monkeypatch):
    projekt.rechnungen.write_text(RECHNUNGEN, encoding="utf-8")
    select = MagicMock()
    select.return_value.ask.return_value = None
    monkeypatch.setattr(questionary, "select", select)
    with pytest.raises(Abbruch):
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
    monkeypatch.setattr(questionary, "select", select)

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
        "2026-0001;2026-01-10;2026-01-10;P001;Mara Mustermann;Lumbalgie;gebueh;1;100.00;"
        "bezahlt;archiv/2026-0001_Mustermann.pdf\n"
        "2026-0002;2026-02-05;2026-02-05;P001;Mara Mustermann;Lumbalgie;honorar;—;50.00;"
        "offen;archiv/fehlt.pdf\n",
        encoding="utf-8",
    )
    (projekt.archiv / "2026-0001_Mustermann.pdf").write_bytes(b"%PDF-1.4")
    # archiv/fehlt.pdf wird absichtlich nicht angelegt

    select = MagicMock()
    select.return_value.ask.return_value = "2026"
    monkeypatch.setattr(questionary, "select", select)

    reports.steuer_export()   # darf nicht abstürzen

    with zipfile.ZipFile(projekt.data / "steuer_export_2026.zip") as zf:
        assert set(zf.namelist()) == {
            "steuer_export_2026.csv",
            "belege/2026-0001_Mustermann.pdf",
        }


OFFEN = [{
    "rechnungsnummer": "2026-0002",
    "rechnungsdatum": "2026-02-05",
    "patient_id": "P001",
    "patient_name": "Mara Mustermann",
    "diagnose": "Lumbalgie",
    "tarif": "honorar",
    "gesamtbetrag": "50.00",
    "status": "offen",
    "faellig_datum": "2026-02-19",
    "tage_ueberfaellig": 5,
}]


def test_zahlungserinnerung_ohne_ueberfaellige(projekt, monkeypatch):
    monkeypatch.setattr(reports, "ueberfaellige_rechnungen", list)
    confirm = MagicMock()
    monkeypatch.setattr(questionary, "confirm", confirm)

    reports.zahlungserinnerung_pruefen()
    confirm.assert_not_called()


def test_zahlungserinnerung_abbruch_bei_bestaetigung(projekt, monkeypatch, capsys):
    monkeypatch.setattr(reports, "ueberfaellige_rechnungen", lambda: OFFEN)
    confirm = MagicMock()
    confirm.return_value.ask.return_value = False
    monkeypatch.setattr(questionary, "confirm", confirm)

    reports.zahlungserinnerung_pruefen()
    assert "ÜBERFÄLLIGE RECHNUNGEN" in capsys.readouterr().out


def test_zahlungserinnerung_erstellt_pdf(projekt, monkeypatch):
    monkeypatch.setattr(reports, "ueberfaellige_rechnungen", lambda: OFFEN)
    confirm = MagicMock()
    confirm.return_value.ask.return_value = True
    select = MagicMock()
    select.return_value.ask.return_value = "2026-0002 | Mara Mustermann | 50.00 €"
    monkeypatch.setattr(questionary, "confirm", confirm)
    monkeypatch.setattr(questionary, "select", select)

    html_mock = MagicMock()
    monkeypatch.setattr(reports, "HTML", html_mock)
    monkeypatch.setattr(reports.subprocess, "Popen", MagicMock())

    reports.zahlungserinnerung_pruefen()

    html_mock.return_value.write_pdf.assert_called_once_with(
        projekt.tmp / "archiv" / "2026-0002_Mustermann_Erinnerung.pdf"
    )


def test_zahlungserinnerung_meldet_fehlenden_patienten(projekt, monkeypatch, capsys):
    monkeypatch.setattr(reports, "ueberfaellige_rechnungen", lambda: OFFEN)
    monkeypatch.setattr(reports, "load_csv", lambda *_a, **_k: [])
    confirm = MagicMock()
    confirm.return_value.ask.return_value = True
    select = MagicMock()
    select.return_value.ask.return_value = "2026-0002 | Mara Mustermann | 50.00 €"
    monkeypatch.setattr(questionary, "confirm", confirm)
    monkeypatch.setattr(questionary, "select", select)

    reports.zahlungserinnerung_pruefen()
    assert "Patientendaten nicht gefunden" in capsys.readouterr().out


def test_steuer_export_leer_abgebrochen_und_ohne_aktive_rechnungen(
    projekt, monkeypatch, capsys
):
    reports.steuer_export()
    assert "Keine Rechnungen vorhanden." in capsys.readouterr().out

    projekt.rechnungen.write_text(RECHNUNGEN, encoding="utf-8")
    select = MagicMock()
    select.return_value.ask.return_value = None
    monkeypatch.setattr(questionary, "select", select)
    with pytest.raises(Abbruch):          # <-- ESC wird jetzt erwartet
        reports.steuer_export()

    projekt.rechnungen.write_text(
        "rechnungsnummer;rechnungsdatum;behandlungstage;patient_id;patient_name;"
        "diagnose;tarif;ziffern;gesamtbetrag;status;pdf_datei\n"
        "2026-0003;2026-03-01;2026-03-01;P001;Mara Mustermann;Lumbalgie;"
        "honorar;—;75.00;storniert;archiv/2026-0003_Mustermann.pdf\n",
        encoding="utf-8",
    )
    select.return_value.ask.return_value = "2026"
    reports.steuer_export()               # <-- dritter Teil bleibt normal
    assert "Keine aktiven Rechnungen für 2026" in capsys.readouterr().out


def test_rechnungen_anzeigen_leer_und_gefuellt(projekt, capsys):
    reports.rechnungen_anzeigen()
    assert "Noch keine Rechnungen vorhanden." in capsys.readouterr().out

    projekt.rechnungen.write_text(RECHNUNGEN, encoding="utf-8")
    reports.rechnungen_anzeigen()
    out = capsys.readouterr().out
    assert "2026-0001" in out and "Mara Mustermann" in out


def test_status_aendern_bricht_bei_leerer_liste_ab(projekt, monkeypatch, capsys):
    reports.status_aendern()
    assert "Keine Rechnungen vorhanden." in capsys.readouterr().out

    projekt.rechnungen.write_text(RECHNUNGEN, encoding="utf-8")
    select = MagicMock()
    select.return_value.ask.return_value = None
    monkeypatch.setattr(questionary, "select", select)
    with pytest.raises(Abbruch):          # <-- dazwischen
        reports.status_aendern()
    assert projekt.rechnungen.read_text(encoding="utf-8") == RECHNUNGEN

