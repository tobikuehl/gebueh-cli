"""Dialoge und Dokumenterzeugung (Kompatibilitäts-Paket).

Patchbare Abhängigkeiten (Tests/Monkeypatching) werden hier als Modulattribute
bereitgestellt; Submodule lösen sie zur Laufzeit über dieses Paket auf.
"""

import subprocess

import qrcode
import questionary
from docx.shared import RGBColor
from weasyprint import HTML

from .config_dialog import config_bearbeiten
from .documents import erzeuge_docx_rechnung, erzeuge_girocode_png_bytes
from .patient_dialog import patient_anlegen
from .rechnung_dialog import neue_rechnung
from .validation import (
    ERLAUBTE_LOGO_ENDUNGEN,
    bic_validieren,
    hex_to_rgb,
    iban_validieren,
    logo_pfad_validieren,
    nicht_leer,
)

# Namen, die aus storage re-exportiert / patch-kompatibel bereitgestellt werden.
_STORAGE_NAMES = {
    "ANALOG_FILE",
    "BASE_DIR",
    "CONFIG_FILE",
    "CORE_DIR",
    "CORE_FILE",
    "FULL_FILE",
    "PATIENTEN_FILE",
    "RECHNUNGEN_FILE",
    "append_csv",
    "load_config",
    "load_csv",
    "load_json",
    "naechste_rechnungsnummer",
}

__all__ = [
    "ANALOG_FILE",
    "BASE_DIR",
    "CONFIG_FILE",
    "CORE_DIR",
    "CORE_FILE",
    "ERLAUBTE_LOGO_ENDUNGEN",
    "FULL_FILE",
    "HTML",
    "PATIENTEN_FILE",
    "RECHNUNGEN_FILE",
    "RGBColor",
    "append_csv",
    "bic_validieren",
    "config_bearbeiten",
    "erzeuge_docx_rechnung",
    "erzeuge_girocode_png_bytes",
    "hex_to_rgb",
    "iban_validieren",
    "load_config",
    "load_csv",
    "load_json",
    "logo_pfad_validieren",
    "naechste_rechnungsnummer",
    "neue_rechnung",
    "nicht_leer",
    "patient_anlegen",
    "qrcode",
    "questionary",
    "subprocess",
]


def __getattr__(name: str):
    if name in _STORAGE_NAMES:
        import storage

        return getattr(storage, name)
    raise AttributeError(name)
