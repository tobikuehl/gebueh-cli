"""GebuH-Positionauswahl: Katalog laden und Positionen pro Behandlungstag waehlen."""

from typing import cast

from gebueh import plausibilitaetspruefung
from model import Position, Tarif
from ui import frage_ja_nein, frage_mehrfach, frage_wahl


def _katalog_waehlen(cfg: dict, deps: dict) -> tuple[dict, list[dict]]:
    default_kat = cfg.get("system", {}).get("katalog", "gebueh_core.json")
    katalog_wahl = frage_wahl(
        "GebüH-Katalog:",
        choices=["gebueh_core.json", "gebueh_1985.json"],
        default=(
            default_kat
            if default_kat in ["gebueh_core.json", "gebueh_1985.json"]
            else "gebueh_core.json"
        ),
    )
    katalog_path = deps["CORE_FILE"] if katalog_wahl == "gebueh_core.json" else deps["FULL_FILE"]
    katalog = deps["load_json"](katalog_path)["ziffern"]
    analog_liste = (
        deps["load_json"](deps["ANALOG_FILE"]) if deps["ANALOG_FILE"].exists() else []
    )
    return katalog, analog_liste


def _ziffern_choices(
    katalog: dict, analog_liste: list[dict], auswahl_tag: list[tuple[str, str]], deps: dict
) -> list:
    questionary = deps["questionary"]
    choices = []
    for code, info in katalog.items():
        exkl = info.get("ausschluss_gleicher_tag", [])
        exkl_txt = (
            " [exkl: alle]"
            if info.get("ausschluss_alle_anderen")
            else (f" [exkl: {','.join(exkl)}]" if exkl else "")
        )
        max_txt = f" ({info['max']:.2f} €)" if info.get("max") is not None else ""
        titel = f"{code:>5} | {info['beschreibung'][:48]:<48}{max_txt}{exkl_txt}"
        choices.append(
            questionary.Choice(
                title=titel,
                value=("gebueh", code),
                checked=(("gebueh", code) in auswahl_tag),
            )
        )
    for a in analog_liste:
        basis_info = katalog.get(a["analog_zu"], {})
        exkl = basis_info.get("ausschluss_gleicher_tag", [])
        exkl_txt = f" [exkl: {','.join(exkl)}]" if exkl else ""
        titel = (
            f"{a['code']:>5} | [Analog {a['analog_zu']}] "
            f"{a['beschreibung'][:35]:<35} ({a['betrag']:.2f} €){exkl_txt}"
        )
        choices.append(
            questionary.Choice(
                title=titel,
                value=("analog", a["code"]),
                checked=(("analog", a["code"]) in auswahl_tag),
            )
        )
    return choices


def _position_auswahl(typ: str, code: str, tag: str, katalog: dict, analog_map: dict) -> dict:
    if typ == "gebueh":
        info = katalog[code]
        return {
            "tag": tag,
            "code": code,
            "basis_code": code,
            "beschreibung": info["beschreibung"],
            "betrag": float(info["max"]),
            "begruendung": "",
        }
    a = analog_map[code]
    anzeige_code = (
        f"{code} (analog {a['analog_zu']})" if a.get("ist_analog", True) else a["analog_zu"]
    )
    return {
        "tag": tag,
        "code": anzeige_code,
        "basis_code": a["analog_zu"],
        "beschreibung": a["beschreibung"],
        "betrag": float(a["betrag"]),
        "begruendung": a.get("begruendung", ""),
    }


def _gebueh_positionen(tage: list[str], patient: dict, tarif: str, cfg: dict, deps: dict):
    katalog, analog_liste = _katalog_waehlen(cfg, deps)
    analog_map = {a["code"]: a for a in analog_liste}
    auswahl_pro_tag: dict[str, list[tuple[str, str]]] = {tag: [] for tag in tage}

    while True:
        positionen = []
        uebernehmen_fuer_alle = False
        for idx, tag in enumerate(tage):
            if uebernehmen_fuer_alle:
                gewaehlt = list(auswahl_pro_tag[tage[0]])
                auswahl_pro_tag[tag] = gewaehlt
            else:
                choices = _ziffern_choices(katalog, analog_liste, auswahl_pro_tag[tag], deps)
                gewaehlt = frage_mehrfach(
                    f"Leistungen am {tag} (Leertaste = wählen, Enter = weiter):",
                    choices=choices,
                )
                auswahl_pro_tag[tag] = gewaehlt
                if idx == 0 and len(tage) > 1 and gewaehlt:
                    rest = len(tage) - 1
                    uebernehmen_fuer_alle = frage_ja_nein(
                        f"Selbe Leistungen für alle weiteren {rest} Behandlungstag(e) übernehmen?",
                        default=True,
                    )

            for typ, code in gewaehlt:
                positionen.append(_position_auswahl(typ, code, tag, katalog, analog_map))

        if not positionen:
            print("✖ Keine Positionen ausgewählt. Abbruch.")
            return None, katalog

        warnungen = plausibilitaetspruefung(
            patient["id"],
            cast(list[Position], positionen),
            katalog,
            cast(Tarif, tarif),
        )
        if not warnungen:
            return positionen, katalog

        print("\n⚠ PLAUSIBILITÄTS-HINWEISE (GebüH):")
        for w in warnungen:
            print(f"  - {w}")
        entscheidung = frage_wahl(
            "Wie möchtest du fortfahren?",
            choices=[
                "Auswahl korrigieren",
                "Trotzdem fortfahren und Rechnung erstellen",
                "Abbrechen",
            ],
        )
        if entscheidung == "Auswahl korrigieren":
            continue
        if entscheidung == "Trotzdem fortfahren und Rechnung erstellen":
            return positionen, katalog
        return None, katalog
