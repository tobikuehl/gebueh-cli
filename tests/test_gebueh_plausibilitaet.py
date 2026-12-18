from datetime import datetime, timedelta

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

