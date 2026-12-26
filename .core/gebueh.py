import re
from datetime import datetime, timedelta

import questionary
from model import Position, Tarif, Ziffer, analog_aus_item, euro
from storage import (
    ANALOG_FILE,
    CORE_FILE,
    FULL_FILE,
    RECHNUNGEN_FILE,
    load_csv,
    load_json,
    save_json,
)
from ui import frage_ja_nein, frage_mehrfach, frage_text, frage_wahl

_ANALOG_RE = re.compile(r"\(analog ([^)]+)\)")


def _basis_codes(ziffern_feld: str) -> list[str]:
    """Zerlegt gespeicherte Ziffernangaben in Basis-Codes.

    'A1 (analog 21.1)' -> '21.1', '1' -> '1', '—' -> '—'.
    """
    codes = []
    for teil in ziffern_feld.split(","):
        teil = teil.strip()
        if not teil:
            continue
        m = _ANALOG_RE.search(teil)
        codes.append(m.group(1).strip() if m else teil)
    return codes


def _warnungen_fuer_tag(
    tag: str, tag_pos: list[Position], tarif: Tarif, katalog: dict[str, Ziffer]
) -> list[str]:
    warnungen: list[str] = []
    codes_am_tag = [p["basis_code"] for p in tag_pos]
    for p in tag_pos:
        z_info = katalog.get(p["basis_code"])
        if not z_info:
            continue
        if z_info.get("ausschluss_alle_anderen") and len(codes_am_tag) > 1:
            warnungen.append(
                f"[{tag}] Ziffer {p['code']}: Nicht neben anderen Leistungen am selben Tag."
            )
        for verboten in z_info.get("ausschluss_gleicher_tag", []):
            if verboten in codes_am_tag:
                warnungen.append(
                    f"[{tag}] Ziffer {p['code']} schließt Ziffer {verboten} am selben Tag aus."
                )
        if tarif == "gebueh" and p["betrag"] > z_info["max"]:
            warnungen.append(
                f"[{tag}] Ziffer {p['code']}: {p['betrag']:.2f} € überschreitet "
                f"GebüH-Höchstsatz ({z_info['max']:.2f} €)."
            )
    return warnungen


def _fruehere_ziffern_im_fall(patient_id: str) -> list[str]:
    rechnungen = load_csv(RECHNUNGEN_FILE)
    grenze = datetime.now() - timedelta(days=183)
    fruehere: list[str] = []
    for r in rechnungen:
        if r.get("patient_id") != patient_id:
            continue
        try:
            if datetime.strptime(r["rechnungsdatum"], "%Y-%m-%d") >= grenze:
                fruehere.extend(_basis_codes(r.get("ziffern", "")))
        except ValueError:
            pass
    return fruehere


def plausibilitaetspruefung(
    patient_id: str, positionen: list[Position], katalog: dict[str, Ziffer], tarif: Tarif
) -> list[str]:
    warnungen: list[str] = []
    nach_tag: dict[str, list[Position]] = {}
    for pos in positionen:
        nach_tag.setdefault(pos["tag"], []).append(pos)

    for tag, tag_pos in nach_tag.items():
        warnungen.extend(_warnungen_fuer_tag(tag, tag_pos, tarif, katalog))

    fruehere_ziffern = _fruehere_ziffern_im_fall(patient_id)
    alle_neuen_basis = [p["basis_code"] for p in positionen]
    for code in set(alle_neuen_basis):
        z_info = katalog.get(code)
        if (
            z_info
            and z_info.get("max_pro_fall") == 1
            and fruehere_ziffern.count(code) + alle_neuen_basis.count(code) > 1
        ):
            warnungen.append(
                f"Ziffer {code}: Maximal 1x im Behandlungs-/Krankheitsfall (6 Monate) zulässig."
            )
    return warnungen


def analogziffer_anlegen():
    analog_liste = [
        analog_aus_item(i)
        for i in (load_json(ANALOG_FILE) if ANALOG_FILE.exists() else [])
    ]
    full_katalog = load_json(FULL_FILE)["ziffern"]

    existing_codes = {a["code"] for a in analog_liste}
    default_code = f"A{len(analog_liste) + 1}"
    code = (
        frage_text(
            "Kürzel der Analogziffer (z. B. A3 oder 34.1-BH):", default=default_code
        )
    )
    if not code or code in existing_codes:
        print(f"✖ Code '{code}' ungültig oder existiert bereits.")
        return

    ziffern_choices = [
        questionary.Choice(
            title=f"{z:>5} | {info['beschreibung']} ({info['min']:.2f}–{info['max']:.2f} €)",
            value=z,
        )
        for z, info in full_katalog.items()
    ]

    analog_zu = frage_wahl(
        "GebüH-Basisziffer auswählen (einfach tippen zum Filtern):",
        choices=ziffern_choices,
        use_search_filter=True,
        use_jk_keys=False,
    )

    ist_analog = frage_ja_nein(
        "Ist dies eine echte Analog-Bewertung (mit Analog-Vermerk & Begründung auf dem PDF)?",
        default=True,
    )

    basis_info = full_katalog[analog_zu]
    default_betrag = f"{basis_info['max']:.2f}"

    beschreibung = (
        frage_text(
            "Leistungsbeschreibung auf der Rechnung:",
            default="" if ist_analog else basis_info["beschreibung"],
        )
    )
    betrag = euro(
        frage_text("Betrag in EUR:", default=default_betrag)
    )

    begruendung = ""
    if ist_analog:
        begruendung = (
            frage_text(
                "Begründung (erscheint als Fußnote):",
                default=(
                    "Analoge Bewertung gemäß GebüH-Grundsätzen "
                    "nach Art, Kosten- und Zeitaufwand."
                ),
            )
        )

    analog_liste.append(
        {
            "code": code,
            "analog_zu": analog_zu,
            "ist_analog": ist_analog,
            "beschreibung": beschreibung,
            "betrag": betrag,
            "begruendung": begruendung,
        }
    )
    save_json(ANALOG_FILE, analog_liste)
    print(f"✔ Eintrag '{code}' (Basis {analog_zu}) in {ANALOG_FILE.name} gespeichert.")


def core_katalog_editor():
    full_data = load_json(FULL_FILE)
    full_ziffern = full_data["ziffern"]
    core_data = (
        load_json(CORE_FILE)
        if CORE_FILE.exists()
        else {
            "meta": {
                "titel": "GebüH 1985 – Kernkatalog",
                "waehrung": "EUR",
                "version": "1985-core",
            },
            "ziffern": {},
        }
    )
    aktuelle_codes = set(core_data.get("ziffern", {}).keys())

    choices = [
        questionary.Choice(
            title=f"{z:>5} | {info['beschreibung'][:55]:<55} ({info['max']:.2f} €)",
            value=z,
            checked=(z in aktuelle_codes),
        )
        for z, info in full_ziffern.items()
    ]

    gewaehlt = frage_mehrfach(
        "Aktive Ziffern für gebueh_core.json wählen (Leertaste = umschalten, Enter = speichern):",
        choices=choices,
    )

    neue_ziffern = {}
    for z in gewaehlt:
        if z in core_data["ziffern"]:
            neue_ziffern[z] = core_data["ziffern"][z]
        else:
            neue_ziffern[z] = full_ziffern[z]

    core_data["ziffern"] = neue_ziffern
    save_json(CORE_FILE, core_data)
    print(f"✔ {len(neue_ziffern)} Ziffern in {CORE_FILE.name} gespeichert.")


