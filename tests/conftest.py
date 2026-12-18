import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

REPO = Path(__file__).resolve().parent.parent
CORE_DIR = REPO / ".core"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

# Optionale Module nur stubben, wenn sie wirklich fehlen
for _mod in ("jinja2", "questionary", "qrcode", "weasyprint"):
    if importlib.util.find_spec(_mod) is None:
        sys.modules[_mod] = MagicMock()

if importlib.util.find_spec("docx") is None:
    for _mod in (
        "docx", "docx.enum", "docx.enum.text",
        "docx.oxml", "docx.oxml.ns", "docx.shared",
    ):
        sys.modules[_mod] = MagicMock()

import dialogs
import gebueh
import reports
import storage

PATIENTEN_HEADER = "id;vorname;nachname;strasse;plz;ort;tarif;patientenhonorar"
RECHNUNGEN_HEADER = (
    "rechnungsnummer;rechnungsdatum;behandlungstage;patient_id;patient_name;"
    "diagnose;tarif;ziffern;gesamtbetrag;status;pdf_datei"
)

KATALOG = {
    "1": {
        "beschreibung": "Die erste eingehende Untersuchung einschließlich Beratung",
        "min": 12.5,
        "max": 26.0,
        "ausschluss_gleicher_tag": ["2"],
        "max_pro_fall": 1,
        "hinweis": "",
    },
    "2": {
        "beschreibung": "Durchführung des Heilplans",
        "min": 5.5,
        "max": 10.5,
        "ausschluss_gleicher_tag": [],
        "max_pro_fall": None,
        "hinweis": "",
    },
}

CONFIG_TOML = """\
[system]
dialog = "tui"
katalog = "gebueh_core.json"

[praxis]
name = "Praxis Test"
inhaber = "Mara Mustermann"
strasse = "Musterstraße 1"
plz = "12345"
ort = "Berlin"
akzentfarbe = "#1F6E68"
sitzungshonorar = 125.00
honorar_leistung = "Osteopathische Behandlung"

[bank]
inhaber = "Mara Mustermann"
bank_name = "Musterbank"
iban = "DE89370400440532013000"
bic = "COBADEFFXXX"
zahlungsziel_tage = 14
rechnungs_praefix = ""

[tarif_hinweise]
gebueh = "GebüH-Hinweis"
honorar = "Honorar-Hinweis"
"""


@pytest.fixture
def projekt(tmp_path, monkeypatch):
    """Kopiert die Pfadkonstanten aller Module in ein temporäres Mini-Repo."""
    data = tmp_path / "data"
    archiv = tmp_path / "archiv"
    data.mkdir()
    archiv.mkdir()

    config = tmp_path / "config.toml"
    config.write_text(CONFIG_TOML, encoding="utf-8")

    patienten = data / "patienten.csv"
    patienten.write_text(
        PATIENTEN_HEADER + "\n"
        "P001;Mara;Mustermann;Musterstraße 1;12345;Berlin;gebueh;\n",
        encoding="utf-8",
    )

    rechnungen = data / "rechnungen.csv"
    rechnungen.write_text(RECHNUNGEN_HEADER + "\n", encoding="utf-8")

    core_json = data / "gebueh_core.json"
    core_json.write_text(
        json.dumps({"meta": {"titel": "Test"}, "ziffern": KATALOG}, ensure_ascii=False),
        encoding="utf-8",
    )

    analog_json = data / "gebueh_analog.json"
    analog_json.write_text("[]", encoding="utf-8")

    full_json = tmp_path / "gebueh_1985.json"
    full_json.write_text(
        json.dumps({"ziffern": KATALOG}, ensure_ascii=False), encoding="utf-8"
    )

    pfade = {
        "CONFIG_FILE": config,
        "PATIENTEN_FILE": patienten,
        "RECHNUNGEN_FILE": rechnungen,
        "ANALOG_FILE": analog_json,
        "CORE_FILE": core_json,
        "FULL_FILE": full_json,
        "BASE_DIR": tmp_path,
    }
    for modul in (storage, dialogs, gebueh, reports):
        for name, wert in pfade.items():
            if hasattr(modul, name):
                monkeypatch.setattr(modul, name, wert)

    return SimpleNamespace(
        tmp=tmp_path, data=data, archiv=archiv, config=config,
        patienten=patienten, rechnungen=rechnungen,
        core_json=core_json, analog_json=analog_json, full_json=full_json,
    )

