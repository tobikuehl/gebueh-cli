from unittest.mock import patch

import pytest
from honorare import honorar_betrag_waehlen, honorar_validieren


def _choice_als_dict(title, value):
    return {"title": title, "value": value}


@pytest.mark.parametrize("eingabe", ["125,00", "125.00", "0,01", "125"])
def test_honorar_validieren_akzeptiert_positive_betraege(eingabe):
    assert honorar_validieren(eingabe) is True


@pytest.mark.parametrize("eingabe", ["inf", "nan", "-5", "0", "abc", "", "   "])
def test_honorar_validieren_lehnt_ungueltige_eingaben_ab(eingabe):
    assert isinstance(honorar_validieren(eingabe), str)


def test_patientenhonorar_wird_mit_dezimalkomma_uebernommen():
    with (
        patch("honorare.questionary.Choice", side_effect=_choice_als_dict),
        patch("honorare.questionary.select") as select,
    ):
        select.return_value.ask.return_value = "patient"
        betrag = honorar_betrag_waehlen(
            {"patientenhonorar": "149,50"}, {"sitzungshonorar": 125.00}
        )
    assert betrag == 149.50
    assert select.call_args.kwargs["choices"][0]["title"] == "Patientenhonorar (149.50 €)"


def test_leeres_patientenhonorar_verwendet_standardhonorar():
    with (
        patch("honorare.questionary.Choice", side_effect=_choice_als_dict),
        patch("honorare.questionary.select") as select,
    ):
        select.return_value.ask.return_value = "patient"
        betrag = honorar_betrag_waehlen(
            {"patientenhonorar": ""}, {"sitzungshonorar": 125.00}
        )
    assert betrag == 125.00
    assert select.call_args.kwargs["choices"][0]["title"] == "Patientenhonorar (125.00 €)"


def test_standardhonorar_kann_trotz_patientenhonorar_gewaehlt_werden():
    with (
        patch("honorare.questionary.Choice", side_effect=_choice_als_dict),
        patch("honorare.questionary.select") as select,
    ):
        select.return_value.ask.return_value = "standard"
        betrag = honorar_betrag_waehlen(
            {"patientenhonorar": "149.50"}, {"sitzungshonorar": 125.00}
        )
    assert betrag == 125.00


def test_einmaliges_sonderhonorar_akzeptiert_dezimalkomma():
    with (
        patch("honorare.questionary.Choice", side_effect=_choice_als_dict),
        patch("honorare.questionary.select") as select,
        patch("honorare.questionary.text") as text,
    ):
        select.return_value.ask.return_value = "einmalig"
        text.return_value.ask.return_value = "175,25"
        betrag = honorar_betrag_waehlen(
            {"patientenhonorar": "149.50"}, {"sitzungshonorar": 125.00}
        )
    assert betrag == 175.25
    validator = text.call_args.kwargs["validate"]
    assert validator("99,50") is True
    assert isinstance(validator("0"), str)
    assert isinstance(validator("ungültig"), str)


def test_abbruch_der_honorarauswahl_bricht_ohne_betragseingabe_ab():
    with (
        patch("honorare.questionary.select") as select,
        patch("honorare.questionary.text") as text,
    ):
        select.return_value.ask.return_value = None
        betrag = honorar_betrag_waehlen(
            {"patientenhonorar": ""}, {"sitzungshonorar": 125.00}
        )
    assert betrag is None
    text.assert_not_called()


def test_abbruch_der_sonderhonorareingabe_bricht_ab():
    with (
        patch("honorare.questionary.select") as select,
        patch("honorare.questionary.text") as text,
    ):
        select.return_value.ask.return_value = "einmalig"
        text.return_value.ask.return_value = None
        betrag = honorar_betrag_waehlen(
            {"patientenhonorar": ""}, {"sitzungshonorar": 125.00}
        )
    assert betrag is None

