import math
from typing import Literal, NotRequired, TypedDict

Tarif = Literal["gebueh", "honorar"]


class Ziffer(TypedDict):
    beschreibung: str
    max: float
    min: NotRequired[float]
    abschnitt: NotRequired[str]
    ausschluss_gleicher_tag: NotRequired[list[str]]
    ausschluss_alle_anderen: NotRequired[bool]
    max_pro_fall: NotRequired[int | None]
    hinweis: NotRequired[str]

class Position(TypedDict):
    tag: str
    code: str
    basis_code: str
    beschreibung: str
    betrag: float
    begruendung: NotRequired[str]

class Patient(TypedDict):
    id: str
    vorname: str
    nachname: str
    strasse: str
    plz: str
    ort: str
    tarif: str                      # erst nach Validierung: Tarif
    anrede: NotRequired[str]
    titel: NotRequired[str]
    co: NotRequired[str]
    geburtsdatum: NotRequired[str]
    patientenhonorar: NotRequired[str]

class AnalogEintrag(TypedDict):
    code: str
    analog_zu: str
    beschreibung: str
    betrag: float
    ist_analog: NotRequired[bool]
    begruendung: NotRequired[str]


def euro(text: str) -> float:
    try:
        wert = float(text.replace(",", "."))
    except (ValueError, AttributeError):
        raise ValueError(f"Kein gültiger Betrag: {text!r}") from None
    if not math.isfinite(wert) or wert <= 0:
        raise ValueError(f"Betrag muss > 0 sein: {text!r}")
    return wert

def patient_aus_row(row: dict[str, str]) -> Patient:
    p: Patient = {
        "id": row.get("id", ""),
        "vorname": row.get("vorname", ""),
        "nachname": row.get("nachname", ""),
        "strasse": row.get("strasse", ""),
        "plz": row.get("plz", ""),
        "ort": row.get("ort", ""),
        "tarif": row.get("tarif", "").strip().lower(),
    }
    if not p["id"]:
        raise ValueError("patienten.csv: Zeile ohne 'id'")
    if p["tarif"] not in ("gebueh", "honorar"):
        raise ValueError(f"patienten.csv {p['id']}: unbekannter Tarif {p['tarif']!r}")
    return p

def analog_aus_item(item: dict) -> AnalogEintrag:
    try:
        betrag = euro(str(item["betrag"]))
        return AnalogEintrag(
            code=item["code"],
            analog_zu=item["analog_zu"],
            beschreibung=item["beschreibung"],
            betrag=betrag,
            ist_analog=item.get("ist_analog", True),
            begruendung=item.get("begruendung", ""),
        )
    except KeyError as e:
        raise ValueError(f"gebueh_analog.json: Feld {e} fehlt") from None

