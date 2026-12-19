import math

import questionary
from model import Patient


def honorar_validieren(text: str):
    try:
        betrag = float(text.replace(",", "."))
    except (AttributeError, ValueError):
        return "Bitte einen gültigen Betrag eingeben (z. B. 125,00)."
    return (
        True
        if math.isfinite(betrag) and betrag > 0
        else "Das Honorar muss größer als 0 sein."
    )


def honorar_optional_validieren(text: str):
    return True if not text.strip() else honorar_validieren(text)


def honorar_betrag_waehlen(patient: Patient, praxis: dict) -> float | None:
    standardhonorar = float(praxis.get("sitzungshonorar", 125.00))
    patientenhonorar_text = patient.get("patientenhonorar", "").strip()
    patientenhonorar = (
        float(patientenhonorar_text.replace(",", "."))
        if patientenhonorar_text
        else standardhonorar
    )
    auswahl = questionary.select(
        "Honorar für diese Rechnung:",
        choices=[
            questionary.Choice(
                f"Patientenhonorar ({patientenhonorar:.2f} €)", value="patient"
            ),
            questionary.Choice(
                f"Standardhonorar ({standardhonorar:.2f} €)", value="standard"
            ),
            questionary.Choice("Einmaliges Sonderhonorar", value="einmalig"),
        ],
        default="patient",
    ).ask()
    if not auswahl:
        return None
    if auswahl == "patient":
        return patientenhonorar
    if auswahl == "standard":
        return standardhonorar

    betrag = questionary.text(
        "Einmaliges Sonderhonorar pro Sitzung in EUR:",
        default=f"{standardhonorar:.2f}",
        validate=honorar_validieren,
    ).ask()
    if betrag is None:
        return None
    return float(betrag.replace(",", "."))


