import json
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import gebueh

KATALOG = {
    "1": {
        "beschreibung": "Erste eingehende Untersuchung",
        "max": 26.00,
        "ausschluss_gleicher_tag": ["2"],
        "max_pro_fall": 1,
    },
    "2": {
        "beschreibung": "Heilplan",
        "max": 10.50,
        "ausschluss_gleicher_tag": [],
        "max_pro_fall": None,
    },
}


def _pos(code, betrag, tag="2026-02-01"):
    return {"tag": tag, "code": code, "basis_code": code, "betrag": betrag, "begruendung": ""}


def _alte_rechnung(patient_id, tage, ziffern):
    return {
        "patient_id": patient_id,
        "rechnungsdatum": (datetime.now() - timedelta(days=tage)).strftime("%Y-%m-%d"),
        "ziffern": ziffern,
    }


def _ohne_rechnungen(monkeypatch):
    monkeypatch.setattr(gebueh, "load_csv", lambda *_a, **_k: [])


def test_betrag_genau_hoechstsatz_ist_keine_warnung(monkeypatch):
    _ohne_rechnungen(monkeypatch)
    assert gebueh.plausibilitaetspruefung("P001", [_pos("1", 26.00)], KATALOG, "gebueh") == []


def test_ein_cent_ueber_hoechstsatz_wird_gewarnt(monkeypatch):
    _ohne_rechnungen(monkeypatch)
    warnungen = gebueh.plausibilitaetspruefung("P001", [_pos("1", 26.01)], KATALOG, "gebueh")
    assert len(warnungen) == 1
    assert "überschreitet GebüH-Höchstsatz" in warnungen[0]


def test_hoechstsatz_warnung_nur_fuer_tarif_gebueh(monkeypatch):
    _ohne_rechnungen(monkeypatch)
    assert gebueh.plausibilitaetspruefung("P001", [_pos("1", 26.01)], KATALOG, "honorar") == []


def test_ausschluss_gleicher_tag_warnt_gegenseitig(monkeypatch):
    _ohne_rechnungen(monkeypatch)
    positionen = [_pos("1", 20.0), _pos("2", 10.0)]
    warnungen = gebueh.plausibilitaetspruefung("P001", positionen, KATALOG, "gebueh")
    assert len(warnungen) == 1
    assert "Ziffer 1 schließt Ziffer 2 am selben Tag aus" in warnungen[0]


def test_ausschluss_alle_anderen_warnt_neben_anderer_leistung(monkeypatch):
    _ohne_rechnungen(monkeypatch)
    katalog = {
        "10": {"beschreibung": "Erstanamnese", "max": 80.0, "ausschluss_alle_anderen": True},
        "1": {"beschreibung": "Untersuchung", "max": 20.0},
    }
    positionen = [_pos("10", 80.0), _pos("1", 20.0)]
    warnungen = gebueh.plausibilitaetspruefung("P001", positionen, katalog, "gebueh")
    assert any("Nicht neben anderen Leistungen am selben Tag" in w for w in warnungen)


def test_max_pro_fall_warnt_wenn_bereits_abgerechnet(monkeypatch):
    monkeypatch.setattr(gebueh, "load_csv", lambda *_a, **_k: [_alte_rechnung("P001", 10, "1")])
    warnungen = gebueh.plausibilitaetspruefung("P001", [_pos("1", 20.00)], KATALOG, "gebueh")
    assert any("Maximal 1x im Behandlungs-/Krankheitsfall" in w for w in warnungen)


def test_max_pro_fall_ignoriert_alte_rechnungen(monkeypatch):
    monkeypatch.setattr(gebueh, "load_csv", lambda *_a, **_k: [_alte_rechnung("P001", 200, "1")])
    assert gebueh.plausibilitaetspruefung("P001", [_pos("1", 20.00)], KATALOG, "gebueh") == []


def test_max_pro_fall_ignoriert_anderen_patienten(monkeypatch):
    monkeypatch.setattr(gebueh, "load_csv", lambda *_a, **_k: [_alte_rechnung("P002", 10, "1")])
    assert gebueh.plausibilitaetspruefung("P001", [_pos("1", 20.00)], KATALOG, "gebueh") == []


def test_max_pro_fall_erkennt_analogziffern_in_altrechnungen(monkeypatch):
    monkeypatch.setattr(
        gebueh, "load_csv", lambda *_a, **_k: [_alte_rechnung("P001", 10, "A1 (analog 1)")]
    )
    warnungen = gebueh.plausibilitaetspruefung("P001", [_pos("1", 20.00)], KATALOG, "gebueh")
    assert any("Maximal 1x im Behandlungs-/Krankheitsfall" in w for w in warnungen)


def test_unbekannter_basis_code_wird_uebersprungen(monkeypatch):
    _ohne_rechnungen(monkeypatch)
    assert gebueh.plausibilitaetspruefung(
        "P001", [_pos("999", 10.0)], KATALOG, "gebueh"
    ) == []


def test_ungueltiges_rechnungsdatum_wird_ignoriert(monkeypatch):
    monkeypatch.setattr(
        gebueh,
        "load_csv",
        lambda *_a, **_k: [
            {"patient_id": "P001", "rechnungsdatum": "01.02.2026", "ziffern": "1"}
        ],
    )
    assert gebueh.plausibilitaetspruefung(
        "P001", [_pos("1", 20.00)], KATALOG, "gebueh"
    ) == []


def test_analogziffer_anlegen_speichert_eintrag(projekt, monkeypatch):
    select = MagicMock()
    select.return_value.ask.return_value = "1"
    confirm = MagicMock()
    confirm.return_value.ask.return_value = True
    text = MagicMock()
    text.return_value.ask.side_effect = ["A1", "Dry Needling", "26,00", "Begründung"]
    monkeypatch.setattr(gebueh.questionary, "select", select)
    monkeypatch.setattr(gebueh.questionary, "confirm", confirm)
    monkeypatch.setattr(gebueh.questionary, "text", text)

    gebueh.analogziffer_anlegen()

    daten = json.loads(projekt.analog_json.read_text(encoding="utf-8"))
    assert len(daten) == 1
    assert daten[0]["code"] == "A1"
    assert daten[0]["analog_zu"] == "1"
    assert daten[0]["betrag"] == 26.00
    assert daten[0]["begruendung"] == "Begründung"


def test_analogziffer_anlegen_lehnt_doppelten_code_ab(projekt, monkeypatch, capsys):
    projekt.analog_json.write_text(
        json.dumps([{"code": "A1", "analog_zu": "1", "beschreibung": "x", "betrag": 1.0}]),
        encoding="utf-8",
    )
    text = MagicMock()
    text.return_value.ask.return_value = "A1"
    monkeypatch.setattr(gebueh.questionary, "text", text)

    gebueh.analogziffer_anlegen()

    assert "existiert bereits" in capsys.readouterr().out


def test_core_katalog_editor_behaelt_anpassungen_und_ergaenzt_ziffern(projekt, monkeypatch):
    projekt.core_json.write_text(
        json.dumps({
            "meta": {"titel": "Test"},
            "ziffern": {"1": {"beschreibung": "Angepasst", "max": 99.0}},
        }),
        encoding="utf-8",
    )
    checkbox = MagicMock()
    checkbox.return_value.ask.return_value = ["1", "2"]
    monkeypatch.setattr(gebueh.questionary, "checkbox", checkbox)

    gebueh.core_katalog_editor()

    daten = json.loads(projekt.core_json.read_text(encoding="utf-8"))
    assert set(daten["ziffern"]) == {"1", "2"}
    assert daten["ziffern"]["1"]["beschreibung"] == "Angepasst"
    assert daten["ziffern"]["1"]["max"] == 99.0
    assert daten["ziffern"]["2"]["beschreibung"] == "Durchführung des Heilplans"

