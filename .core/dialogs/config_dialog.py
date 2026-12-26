from ui import frage_text

from .validation import bic_validieren, iban_validieren, logo_pfad_validieren, nicht_leer


def _load_config():
    from . import load_config

    return load_config()


def _config_file():
    from . import CONFIG_FILE

    return CONFIG_FILE


def _frage(prompt: str, default: str = "", validate=None) -> str:
    return frage_text(prompt, default=default, validate=validate)


def _sammle_praxisdaten(praxis: dict) -> None:
    praxis["name"] = _frage("Praxisname:", default=praxis.get("name", ""))
    praxis["titel"] = _frage("Titel (optional):", default=praxis.get("titel", ""))
    praxis["inhaber"] = _frage("Inhaber/in:", default=praxis.get("inhaber", ""))
    praxis["berufsbezeichnung"] = _frage(
        "Berufsbezeichnung:", default=praxis.get("berufsbezeichnung", "")
    )
    praxis["co"] = _frage("c/o Zusatz (optional):", default=praxis.get("co", ""))
    praxis["strasse"] = _frage("Straße & Hausnummer:", default=praxis.get("strasse", ""))
    praxis["plz"] = _frage("PLZ:", default=praxis.get("plz", ""), validate=nicht_leer)
    praxis["ort"] = _frage("Ort:", default=praxis.get("ort", ""), validate=nicht_leer)
    praxis["plz_ort"] = f"{praxis['plz']} {praxis['ort']}".strip()
    praxis["telefon"] = _frage("Telefon:", default=praxis.get("telefon", ""))
    praxis["email"] = _frage("E-Mail:", default=praxis.get("email", ""))
    praxis["web"] = _frage("Website:", default=praxis.get("web", ""))
    praxis["steuernummer"] = _frage("Steuernummer:", default=praxis.get("steuernummer", ""))

    praxis["logo_pfad"] = _frage(
        "Logo-Dateipfad (z. B. assets/logo.png, leer = kein Logo):",
        default=praxis.get("logo_pfad", ""),
        validate=logo_pfad_validieren,
    )
    praxis["akzentfarbe"] = _frage(
        "Akzentfarbe (Hex-Code, z. B. #1a4f7c):",
        default=praxis.get("akzentfarbe", "#1a4f7c"),
    )

    default_begr = praxis.get(
        "begruessung",
        "Sehr geehrte Damen und Herren,\n"
        "vielen Dank für Ihr Vertrauen. "
        "Nachfolgend stelle ich Ihnen die erbrachten Leistungen in Rechnung:",
    ).replace("\n", "\\n")
    praxis["begruessung"] = _frage(
        "Begrüßungstext auf der Rechnung (\\n für Zeilenumbruch):",
        default=default_begr,
    ).replace("\\n", "\n")

    default_schluss = praxis.get(
        "schlusstext",
        "Bitte überweisen Sie den Rechnungsbetrag unter Angabe der Rechnungsnummer "
        "bis zum angegebenen Fälligkeitsdatum.",
    ).replace("\n", "\\n")
    praxis["schlusstext"] = _frage(
        "Schlusstext / Zahlungsaufforderung (\\n für Zeilenumbruch):",
        default=default_schluss,
    ).replace("\\n", "\n")

    praxis["sitzungshonorar"] = float(
        _frage(
            "Standard-Sitzungshonorar (EUR):",
            default=f"{float(praxis.get('sitzungshonorar', 125.0)):.2f}",
        ).replace(",", ".")
    )
    praxis["honorar_leistung"] = _frage(
        "Standard-Leistungstext (Honorar):",
        default=praxis.get("honorar_leistung", "Osteopathische Behandlung"),
    )

    verbaende_str = _frage(
        "Verbände (kommagetrennt, optional):",
        default=", ".join(praxis.get("verbaende", [])),
    )
    praxis["verbaende"] = [v.strip() for v in verbaende_str.split(",") if v.strip()]
    praxis["qualifikation_hinweis"] = _frage(
        "Qualifikations-/Gleichwertigkeitshinweis (optional):",
        default=praxis.get("qualifikation_hinweis", ""),
    )


def _sammle_bankdaten(bank: dict, praxis: dict) -> None:
    bank["inhaber"] = _frage(
        "Kontoinhaber (leer = Praxisinhaber):",
        default=bank.get("inhaber", praxis.get("inhaber", "")),
    )
    bank["bank_name"] = _frage("Bankname:", default=bank.get("bank_name", ""))
    iban_raw = _frage(
        "IBAN:", default=bank.get("iban", ""), validate=iban_validieren
    ).replace(" ", "").upper()
    bank["iban"] = " ".join(iban_raw[i : i + 4] for i in range(0, len(iban_raw), 4))
    bank["bic"] = _frage(
        "BIC:", default=bank.get("bic", ""), validate=bic_validieren
    ).replace(" ", "").upper()
    bank["zahlungsziel_tage"] = int(
        _frage("Zahlungsziel (Tage):", default=str(bank.get("zahlungsziel_tage", 14)))
    )
    bank["rechnungs_praefix"] = _frage(
        "Rechnungspräfix (leer = aktuelles Jahr):",
        default=bank.get("rechnungs_praefix", ""),
    )


def _esc(val: str) -> str:
    return (
        str(val)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _schreibe_config(sys_cfg: dict, praxis: dict, bank: dict, hinweise: dict) -> None:
    verbaende_toml = "[" + ", ".join(f'"{_esc(v)}"' for v in praxis.get("verbaende", [])) + "]"
    ust_hinweis = praxis.get(
        "umsatzsteuer_hinweis",
        "Gemäß § 4 Nr. 14 UStG umsatzsteuerbefreite Heilbehandlung.",
    )
    lines = [
        "[system]",
        f'dialog = "{_esc(sys_cfg.get("dialog", "tui"))}"',
        f'katalog = "{_esc(sys_cfg.get("katalog", "gebueh_core.json"))}"',
        "",
        "[praxis]",
        f'name = "{_esc(praxis["name"])}"',
        f'titel = "{_esc(praxis["titel"])}"',
        f'inhaber = "{_esc(praxis["inhaber"])}"',
        f'berufsbezeichnung = "{_esc(praxis["berufsbezeichnung"])}"',
        f'co = "{_esc(praxis["co"])}"',
        f'strasse = "{_esc(praxis["strasse"])}"',
        f'plz = "{_esc(praxis["plz"])}"',
        f'ort = "{_esc(praxis["ort"])}"',
        f'telefon = "{_esc(praxis["telefon"])}"',
        f'email = "{_esc(praxis["email"])}"',
        f'web = "{_esc(praxis["web"])}"',
        f'steuernummer = "{_esc(praxis["steuernummer"])}"',
        f'umsatzsteuer_hinweis = "{_esc(ust_hinweis)}"',
        f'logo_pfad = "{_esc(praxis.get("logo_pfad", ""))}"',
        f'akzentfarbe = "{_esc(praxis.get("akzentfarbe", "#1a4f7c"))}"',
        f'begruessung = "{_esc(praxis.get("begruessung", ""))}"',
        f'schlusstext = "{_esc(praxis.get("schlusstext", ""))}"',
        f"sitzungshonorar = {praxis['sitzungshonorar']:.2f}",
        f'honorar_leistung = "{_esc(praxis["honorar_leistung"])}"',
        f"verbaende = {verbaende_toml}",
        f'qualifikation_hinweis = "{_esc(praxis["qualifikation_hinweis"])}"',
        "",
        "[bank]",
        f'inhaber = "{_esc(bank.get("inhaber", ""))}"',
        f'bank_name = "{_esc(bank["bank_name"])}"',
        f'iban = "{_esc(bank["iban"])}"',
        f'bic = "{_esc(bank["bic"])}"',
        f"zahlungsziel_tage = {bank['zahlungsziel_tage']}",
        f'rechnungs_praefix = "{_esc(bank["rechnungs_praefix"])}"',
        "",
        "[tarif_hinweise]",
        f'gebueh = "{_esc(hinweise.get("gebueh", ""))}"',
        f'honorar = "{_esc(hinweise.get("honorar", ""))}"',
        "",
    ]
    with open(_config_file(), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def config_bearbeiten():
    cfg = _load_config()
    sys_cfg = cfg.get("system", {})
    praxis = cfg.get("praxis", {})
    bank = cfg.get("bank", {})
    hinweise = cfg.get("tarif_hinweise", {})

    print(
        "\n--- Praxisdaten & Konfiguration bearbeiten (Enter übernimmt bestehenden Wert) ---"
    )
    _sammle_praxisdaten(praxis)
    _sammle_bankdaten(bank, praxis)
    _schreibe_config(sys_cfg, praxis, bank, hinweise)
    print("✔ config.toml gespeichert.")
