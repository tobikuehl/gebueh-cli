"""Tests für Dokumenterzeugung: GiroCode-PNG und DOCX-Rechnung."""
from unittest.mock import MagicMock

import pytest
from dialogs import erzeuge_docx_rechnung, erzeuge_girocode_png_bytes
from docx import Document

pytestmark = pytest.mark.skipif(
    isinstance(Document, MagicMock),
    reason="python-docx nicht installiert (docx ist im Teststub gemockt)",
)


# ------------------------------------------------------------------- documents


def _reichen_praxis():
    return {
        "name": "Praxis Test",
        "inhaber": "Mara Mustermann",
        "titel": "Dr.",
        "berufsbezeichnung": "Diplom-Berufstherapeutin",
        "strasse": "Musterstraße 1",
        "plz": "12345",
        "ort": "Berlin",
        "telefon": "030 123456",
        "email": "mara@example.de",
        "logo_pfad": "logo.png",
        "begruessung": "Guten Tag",
        "schlusstext": "Schluss",
    }


def _bank():
    return {
        "inhaber": "Mara Mustermann",
        "bank_name": "Musterbank",
        "iban": "DE89370400440532013000",
        "bic": "COBADEFFXXX",
    }


def _patient():
    return {
        "id": "P001",
        "anrede": "Frau",
        "vorname": "Mara",
        "nachname": "Mustermann",
        "co": "",
        "strasse": "Musterstraße 1",
        "plz": "12345",
        "ort": "Berlin",
    }


def _positionen():
    return [
        {
            "tag": "2026-03-01",
            "code": "1",
            "basis_code": "1",
            "beschreibung": "Erste Untersuchung",
            "betrag": 26.0,
            "begruendung": "Begründung X",
        }
    ]


def _docx_texte(doc):
    texte = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                texte.extend(p.text for p in cell.paragraphs)
    return texte


def _hat(texte, teil):
    return any(teil in t for t in texte)


def test_erzeugt_girocode_png_bytes_liefert_gueltiges_png():
    import io

    from PIL import Image

    qr_bytes = erzeuge_girocode_png_bytes(_bank(), "2026-0001", 26.0, {"name": "Praxis"})
    assert qr_bytes[:8] == b"\x89PNG\r\n\x1a\n"

    img = Image.open(io.BytesIO(qr_bytes))
    assert img.format == "PNG"


def test_erzeuge_docx_rechnung_inkl_brief_anschrift_und_logo(projekt):
    from PIL import Image

    Image.new("RGB", (2, 2), (255, 0, 0)).save(projekt.tmp / "logo.png")

    praxis = _reichen_praxis()
    positionen = _positionen()

    qr_bytes = erzeuge_girocode_png_bytes(_bank(), "2026-0001", 26.0, praxis)
    docx_pfad = projekt.tmp / "rechnung.docx"
    erzeuge_docx_rechnung(
        docx_pfad,
        praxis,
        _bank(),
        _patient(),
        "2026-0001",
        "2026-03-01",
        "2026-03-15",
        "Lumbalgie",
        positionen,
        26.0,
        qr_bytes,
        "",
        ["Begründung X"],
    )

    doc = Document(str(docx_pfad))
    texte = _docx_texte(doc)
    assert _hat(texte, "Guten Tag")
    assert _hat(texte, "Begründung X")
    assert _hat(texte, "Schluss")
    assert _hat(texte, "Diplom-Berufstherapeutin")
    assert _hat(texte, "Tel: 030 123456")
    assert _hat(texte, "E-Mail: mara@example.de")

    # Logo-Zelle im Kopfertabelle (Zelle rechts neben der Praxisangabe)
    header_tabelle = doc.tables[0]
    zelle = header_tabelle.rows[0].cells[1]
    assert zelle.paragraphs[0].runs


def test_erzeugt_docx_rechnung_standard_schlusstext(projekt):
    praxis = {"name": "Praxis X"}
    positionen = _positionen()
    positionen[0].pop("begruendung", None)

    docx_pfad = projekt.tmp / "rechnung_minimal.docx"
    erzeuge_docx_rechnung(
        docx_pfad,
        praxis,
        {},
        _patient(),
        "2026-0001",
        "2026-03-01",
        "2026-03-15",
        "Lumbalgie",
        positionen,
        26.0,
        b"",
        "",
    )

    doc = Document(str(docx_pfad))
    texte = _docx_texte(doc)
    assert _hat(
        texte,
        "Bitte überweisen Sie den Rechnungsbetrag",
    )
