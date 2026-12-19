"""UI-Helfer: Frage-Wrapper, die bei Abbruch (ESC/Ctrl+C) eine Ausnahme werfen."""

import questionary


class Abbruch(Exception):
    """Nutzer hat den Dialog abgebrochen (Ctrl+C / ESC)."""


def _ask(frage):
    """Interne Zentrale: eine questionary-Frage stellen, Abbruch vereinheitlichen."""
    try:
        return frage.ask()
    except KeyboardInterrupt:
        raise Abbruch from None


def frage_text(prompt: str, default: str = "", validate=None) -> str:
    antwort = _ask(questionary.text(prompt, default=default, validate=validate))
    if antwort is None:
        raise Abbruch
    return antwort.strip()


def frage_wahl(prompt: str, choices, **kwargs):
    wahl = _ask(questionary.select(prompt, choices=choices, **kwargs))
    if wahl is None:
        raise Abbruch
    return wahl


def frage_ja_nein(prompt: str, default: bool = False) -> bool:
    wahl = _ask(questionary.confirm(prompt, default=default))
    if wahl is None:
        raise Abbruch
    return wahl


def frage_mehrfach(prompt: str, choices, **kwargs):
    wahl = _ask(questionary.checkbox(prompt, choices=choices, **kwargs))
    if wahl is None:
        raise Abbruch
    return wahl


