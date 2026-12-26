# Integrationstest für neue_rechnung()
import csv
from datetime import datetime
from unittest.mock import MagicMock

import dialogs
import pytest
from docx import Document

pytestmark = pytest.mark.skipif(
    isinstance(Document, MagicMock),
    reason="python-docx nicht installiert (docx ist im Teststub gemockt)",
)


def _dialoge(monkeypatch, *, selects, texts, checkboxes=(), confirms=(False,)):
    """Ersetzt die questionary-Dialoge durch Antwortlisten."""
    antworten = {
        "select": list(selects),
        "text": list(texts),
        "checkbox": list(checkboxes),
        "confirm": list(confirms),
    }
    for name, answers in antworten.items():
        mock = MagicMock()
        mock.return_value.ask.side_effect = answers
        monkeypatch.setattr(dialogs.questionary, name, mock)


def _gebueh_rechnung_ausfuehren(monkeypatch, patient_choice="P001 | Mustermann, Mara (gebueh)"):
    _dialoge(
        monkeypatch,
        selects=[patient_choice, "gebueh", "gebueh_core.json"],
        texts=["2026-03-01", "Lumbalgie", "2026-03-01"],
        checkboxes=[[("gebueh", "1")]],
    )
    html_mock = MagicMock()
    monkeypatch.setattr(dialogs, "HTML", html_mock)
    monkeypatch.setattr(dialogs.subprocess, "Popen", MagicMock())
    dialogs.neue_rechnung()
    return html_mock


def _docx_text(pfad):
    doc = Document(str(pfad))
    texte = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            texte.extend(cell.text for cell in row.cells)
    return "\n".join(texte)


def test_neue_rechnung_gebueh_erzeugt_docx_csv_und_pdf_aufruf(projekt, monkeypatch):
    html_mock = _gebueh_rechnung_ausfuehren(monkeypatch)

    nr = f"{datetime.now().year}-0001"
    docx_pfad = projekt.archiv / f"{nr}_Mustermann.docx"
    pdf_pfad = projekt.archiv / f"{nr}_Mustermann.pdf"

    assert docx_pfad.is_file()
    html_mock.return_value.write_pdf.assert_called_once_with(pdf_pfad)

    text = _docx_text(docx_pfad)
    assert "RECHNUNG" in text
    assert "Lumbalgie" in text
    assert "Die erste eingehende Untersuchung" in text
    assert "Gesamtbetrag: 26.00 €" in text

    with open(projekt.rechnungen, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    row = rows[0]
    assert row["rechnungsnummer"] == nr
    assert row["rechnungsdatum"] == "2026-03-01"
    assert row["patient_id"] == "P001"
    assert row["tarif"] == "gebueh"
    assert row["ziffern"] == "1"
    assert row["gesamtbetrag"] == "26.00"
    assert row["status"] == "offen"
    assert row["pdf_datei"] == f"archiv/{nr}_Mustermann.pdf"


def test_neue_rechnung_honorar_nutzt_sitzungshonorar(projekt, monkeypatch):
    _dialoge(
        monkeypatch,
        selects=["P001 | Mustermann, Mara (gebueh)", "honorar", "patient"],
        texts=["2026-03-01", "Lumbalgie", "2026-03-01", "Osteopathische Behandlung"],
    )
    monkeypatch.setattr(dialogs, "HTML", MagicMock())
    monkeypatch.setattr(dialogs.subprocess, "Popen", MagicMock())

    dialogs.neue_rechnung()

    with open(projekt.rechnungen, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    row = rows[0]
    assert row["tarif"] == "honorar"
    assert row["ziffern"] == "—"
    assert row["gesamtbetrag"] == "125.00"


def test_vorlage_escaped_html_in_patientendaten(projekt, monkeypatch):
    projekt.patienten.write_text(
        "id;vorname;nachname;strasse;plz;ort;tarif;patientenhonorar\n"
        "P001;<b>Mara</b> & Co;Mustermann;Musterstraße 1;12345;Berlin;gebueh;\n",
        encoding="utf-8",
    )
    html_mock = _gebueh_rechnung_ausfuehren(
        monkeypatch, patient_choice="P001 | Mustermann, <b>Mara</b> & Co (gebueh)"
    )

    html_out = html_mock.call_args.kwargs["string"]
    assert "<b>Mara</b>" not in html_out          # rohes Tag wurde nicht übernommen
    assert "&lt;b&gt;Mara&lt;/b&gt; &amp; Co" in html_out



def _csv_zeilen(pfad):
    with open(pfad, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def test_neue_rechnung_ohne_positionen_bricht_ab(projekt, monkeypatch):
    _dialoge(
        monkeypatch,
        selects=["P001 | Mustermann, Mara (gebueh)", "gebueh", "gebueh_core.json"],
        texts=["2026-03-01", "Lumbalgie", "2026-03-01"],
        checkboxes=[[]],
    )
    dialogs.neue_rechnung()

    assert len(_csv_zeilen(projekt.rechnungen)) == 0


def test_neue_rechnung_honorar_ohne_honorar_betrag_bricht_ab(projekt, monkeypatch):
    _dialoge(
        monkeypatch,
        selects=["P001 | Mustermann, Mara (gebueh)", "honorar", None],
        texts=["2026-03-01", "Lumbalgie", "2026-03-01"],
    )
    dialogs.neue_rechnung()

    assert len(_csv_zeilen(projekt.rechnungen)) == 0


def test_neue_rechnung_waehlt_neuen_patient_ueber_plus_option(projekt, monkeypatch):
    monkeypatch.setattr(
        "dialogs.patient_dialog.patient_anlegen",
        lambda: {
            "id": "P002",
            "anrede": "Herr",
            "vorname": "Neu",
            "nachname": "Patient",
            "tarif": "gebueh",
            "co": "",
            "strasse": "Musterstraße 1",
            "plz": "12345",
            "ort": "Berlin",
        },
    )
    _dialoge(
        monkeypatch,
        selects=["+ Neuen Patienten anlegen", "gebueh", "gebueh_core.json"],
        texts=["2026-03-01", "Lumbalgie", "2026-03-01"],
        checkboxes=[[("gebueh", "1")]],
    )
    monkeypatch.setattr(dialogs, "HTML", MagicMock())
    monkeypatch.setattr(dialogs.subprocess, "Popen", MagicMock())

    dialogs.neue_rechnung()

    zeilen = _csv_zeilen(projekt.rechnungen)
    assert len(zeilen) == 1
    assert zeilen[0]["patient_id"] == "P002"


def test_neue_rechnung_mit_beispielkatalog_und_analog_katalog(projekt, monkeypatch):
    from pathlib import Path

    core_pfad = Path(__file__).resolve().parent.parent / ".templates" / "gebueh_core.example.json"
    analog_pfad = (
        Path(__file__).resolve().parent.parent / ".templates" / "gebueh_analog.example.json"
    )
    projekt.core_json.write_text(core_pfad.read_text(encoding="utf-8"), encoding="utf-8")
    projekt.analog_json.write_text(analog_pfad.read_text(encoding="utf-8"), encoding="utf-8")

    _dialoge(
        monkeypatch,
        selects=["P001 | Mustermann, Mara (gebueh)", "gebueh", "gebueh_core.json"],
        texts=["2026-03-01", "Lumbalgie", "2026-03-01"],
        checkboxes=[[("gebueh", "1"), ("analog", "A1")]],
    )
    monkeypatch.setattr(dialogs, "HTML", MagicMock())
    monkeypatch.setattr(dialogs.subprocess, "Popen", MagicMock())

    dialogs.neue_rechnung()

    with open(projekt.rechnungen, encoding="utf-8", newline="") as f:
        zeilen = list(csv.DictReader(f, delimiter=";"))
    assert len(zeilen) == 1
    assert zeilen[0]["ziffern"] == "1, A1 (analog 13.1)"
    assert zeilen[0]["gesamtbetrag"] == "51.50"
