import sys
from unittest.mock import MagicMock

import pytest
import rechnung as cli


def test_action_check_ueberspringt_zahlungserinnerung(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["rechnung.py", "--action", "check"])
    erinnerung = MagicMock()
    check = MagicMock()
    monkeypatch.setattr(cli, "zahlungserinnerung_pruefen", erinnerung)
    monkeypatch.setattr(cli, "dateien_pruefen", check)

    cli.main()

    erinnerung.assert_not_called()
    check.assert_called_once_with()


@pytest.mark.parametrize(
    "action, ziel",
    [
        ("neu", "neue_rechnung"),
        ("status", "status_aendern"),
        ("analog", "analogziffer_anlegen"),
        ("liste", "rechnungen_anzeigen"),
        ("patient", "patient_anlegen"),
        ("core", "core_katalog_editor"),
        ("config", "config_bearbeiten"),
        ("export", "steuer_export"),
    ],
)
def test_action_prueft_erinnerungen_und_dispatcht(monkeypatch, action, ziel):
    monkeypatch.setattr(sys, "argv", ["rechnung.py", "--action", action])
    erinnerung = MagicMock()
    funktion = MagicMock()
    monkeypatch.setattr(cli, "zahlungserinnerung_pruefen", erinnerung)
    monkeypatch.setattr(cli, ziel, funktion)

    cli.main()

    erinnerung.assert_called_once_with()
    funktion.assert_called_once_with()


def test_hauptmenue_fuehrt_gewaehlte_aktion_aus_und_beendet_bei_exit(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["rechnung.py"])
    monkeypatch.setattr(cli, "zahlungserinnerung_pruefen", MagicMock())
    neu = MagicMock()
    monkeypatch.setattr(cli, "neue_rechnung", neu)
    select = MagicMock()
    select.return_value.ask.side_effect = ["neu", "exit"]
    monkeypatch.setattr(cli.questionary, "select", select)

    cli.main()

    neu.assert_called_once_with()


def test_hauptmenue_bricht_bei_abbruch_ab(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["rechnung.py"])
    monkeypatch.setattr(cli, "zahlungserinnerung_pruefen", MagicMock())
    neu = MagicMock()
    monkeypatch.setattr(cli, "neue_rechnung", neu)
    select = MagicMock()
    select.return_value.ask.return_value = None
    monkeypatch.setattr(cli.questionary, "select", select)

    cli.main()

    neu.assert_not_called()

