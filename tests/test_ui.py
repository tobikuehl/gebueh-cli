
from unittest.mock import MagicMock

import pytest
import ui
from ui import Abbruch


def test_frage_mehrfach_liefert_nie_none(monkeypatch):
    mock = MagicMock()
    mock.return_value.ask.return_value = None
    monkeypatch.setattr(ui.questionary, "checkbox", mock)
    with pytest.raises(Abbruch):
        ui.frage_mehrfach("Test:", choices=["a", "b"])

