import base64
from datetime import datetime, timedelta
from typing import cast

from honorare import honorar_betrag_waehlen
from jinja2 import Environment, FileSystemLoader, select_autoescape
from model import Patient, patient_aus_row
from ui import frage_text, frage_wahl

from .documents import erzeuge_docx_rechnung, erzeuge_girocode_png_bytes
from .positionen import _gebueh_positionen


def _d():
    """Patchbare Abhängigkeiten über das dialogs-Paket auflösen."""
    import dialogs as pkg

    return {
        "ANALOG_FILE": pkg.ANALOG_FILE,
        "BASE_DIR": pkg.BASE_DIR,
        "CORE_DIR": pkg.CORE_DIR,
        "CORE_FILE": pkg.CORE_FILE,
        "FULL_FILE": pkg.FULL_FILE,
        "HTML": pkg.HTML,
        "PATIENTEN_FILE": pkg.PATIENTEN_FILE,
        "RECHNUNGEN_FILE": pkg.RECHNUNGEN_FILE,
        "append_csv": pkg.append_csv,
        "load_config": pkg.load_config,
        "load_csv": pkg.load_csv,
        "load_json": pkg.load_json,
        "naechste_rechnungsnummer": pkg.naechste_rechnungsnummer,
        "questionary": pkg.questionary,
        "subprocess": pkg.subprocess,
    }


def _patient_waehlen(patienten: list[dict]) -> dict:
    from .patient_dialog import patient_anlegen

    choices = [f"{p['id']} | {p['nachname']}, {p['vorname']} ({p['tarif']})" for p in patienten]
    choices.append("+ Neuen Patienten anlegen")
    auswahl = frage_wahl("Patient auswählen:", choices=choices)
    if auswahl.startswith("+"):
        return patient_anlegen()
    pid = auswahl.split(" | ")[0]
    return next(p for p in patienten if p["id"] == pid)


def _tarif_waehlen(patient: dict) -> str:
    default_tarif = (patient.get("tarif") or "").strip().lower()
    if default_tarif not in ("gebueh", "honorar"):
        default_tarif = "honorar"
    return frage_wahl(
        "Abrechnungsart (tarif):",
        choices=["gebueh", "honorar"],
        default=default_tarif,
    )


def _diagnose_fragen() -> str:
    return frage_text(
        "Diagnose / Befund (Pflichtfeld):",
        validate=lambda text: (
            True if len(text.strip()) > 0 else "Bitte eine Diagnose oder einen Befund eingeben."
        ),
    )


def _tage_fragen(default: str) -> list[str]:
    tage_raw = frage_text(
        "Behandlungstag(e) (kommagetrennt, YYYY-MM-DD):", default=default
    )
    return [t.strip() for t in tage_raw.split(",") if t.strip()]


def _honorar_positionen(tage: list[str], patient: dict, praxis: dict) -> list[dict] | None:
    honorar_betrag = honorar_betrag_waehlen(cast(Patient, patient), praxis)
    if honorar_betrag is None:
        return None
    default_leistung = praxis.get("honorar_leistung", "Osteopathische Behandlung")
    leistung_text = frage_text("Leistungsbeschreibung:", default=default_leistung)
    return [
        {
            "tag": tag,
            "code": "—",
            "basis_code": "",
            "beschreibung": leistung_text,
            "betrag": honorar_betrag,
            "begruendung": "",
        }
        for tag in tage
    ]


def _render_pdf(deps: dict, ctx: dict) -> None:
    env = Environment(
        loader=FileSystemLoader(deps["CORE_DIR"]),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("vorlage.html")
    html_out = template.render(
        praxis=ctx["praxis"],
        bank=ctx["bank"],
        patient=ctx["patient"],
        rechnungsnummer=ctx["rechnungsnummer"],
        rechnungsdatum=ctx["rechnungsdatum"],
        faellig_datum=ctx["faellig_datum"],
        diagnose=ctx["diagnose"],
        tarif=ctx["tarif"],
        tarif_hinweis=ctx["tarif_hinweis"],
        positionen=ctx["positionen"],
        gesamtbetrag=ctx["gesamtbetrag"],
        analog_begruendungen=ctx["analog_begruendungen"],
        qr_code_base64=ctx["qr_b64"],
    )
    deps["HTML"](string=html_out, base_url=str(deps["BASE_DIR"])).write_pdf(
        deps["BASE_DIR"] / ctx["pdf_datei"]
    )


def _speichere_rechnung(deps: dict, ctx: dict) -> None:
    row = {
        "rechnungsnummer": ctx["rechnungsnummer"],
        "rechnungsdatum": ctx["rechnungsdatum"],
        "behandlungstage": ", ".join(ctx["tage"]),
        "patient_id": ctx["patient"]["id"],
        "patient_name": f"{ctx['patient']['vorname']} {ctx['patient']['nachname']}",
        "diagnose": ctx["diagnose"],
        "tarif": ctx["tarif"],
        "ziffern": ", ".join(p["code"] for p in ctx["positionen"]),
        "gesamtbetrag": f"{ctx['gesamtbetrag']:.2f}",
        "status": "offen",
        "pdf_datei": ctx["pdf_datei"],
    }
    deps["append_csv"](deps["RECHNUNGEN_FILE"], list(row.keys()), row)


def neue_rechnung():
    deps = _d()
    cfg = deps["load_config"]()
    praxis = cfg["praxis"]
    bank = cfg["bank"]
    patienten = [patient_aus_row(r) for r in deps["load_csv"](deps["PATIENTEN_FILE"])]

    patient = _patient_waehlen(patienten)
    tarif = _tarif_waehlen(patient)
    rechnungsdatum = frage_text(
        "Rechnungsdatum (YYYY-MM-DD):", default=datetime.now().strftime("%Y-%m-%d")
    )
    diagnose = _diagnose_fragen()
    tage = _tage_fragen(rechnungsdatum)

    if tarif == "honorar":
        positionen = _honorar_positionen(tage, patient, praxis)
        if positionen is None:
            return
    else:
        positionen, _ = _gebueh_positionen(tage, patient, tarif, cfg, deps)
        if positionen is None:
            return

    if not positionen:
        print("✖ Keine Positionen vorhanden. Abbruch.")
        return

    praefix = bank.get("rechnungs_praefix") or f"{datetime.now().year}-"
    rechnungsnummer = deps["naechste_rechnungsnummer"](praefix)
    gesamtbetrag = sum(p["betrag"] for p in positionen)
    analog_begruendungen = [p["begruendung"] for p in positionen if p.get("begruendung")]
    pdf_datei = f"archiv/{rechnungsnummer}_{patient['nachname']}.pdf"
    docx_datei = f"archiv/{rechnungsnummer}_{patient['nachname']}.docx"

    qr_bytes = erzeuge_girocode_png_bytes(bank, rechnungsnummer, gesamtbetrag, praxis)
    qr_b64 = base64.b64encode(qr_bytes).decode("utf-8")
    faellig_datum = (
        datetime.strptime(rechnungsdatum, "%Y-%m-%d")
        + timedelta(days=int(bank.get("zahlungsziel_tage", 14)))
    ).strftime("%Y-%m-%d")
    tarif_hinweis = cfg.get("tarif_hinweise", {}).get(tarif, "")

    ctx = {
        "praxis": praxis,
        "bank": bank,
        "patient": patient,
        "rechnungsnummer": rechnungsnummer,
        "rechnungsdatum": rechnungsdatum,
        "faellig_datum": faellig_datum,
        "diagnose": diagnose,
        "tarif": tarif,
        "tarif_hinweis": tarif_hinweis,
        "positionen": positionen,
        "gesamtbetrag": gesamtbetrag,
        "analog_begruendungen": analog_begruendungen,
        "qr_b64": qr_b64,
        "pdf_datei": pdf_datei,
        "tage": tage,
    }

    _render_pdf(deps, ctx)
    erzeuge_docx_rechnung(
        docx_pfad=deps["BASE_DIR"] / docx_datei,
        praxis=praxis,
        bank=bank,
        patient=patient,
        rechnungsnummer=rechnungsnummer,
        rechnungsdatum=rechnungsdatum,
        faellig_datum=faellig_datum,
        diagnose=diagnose,
        positionen=positionen,
        gesamtbetrag=gesamtbetrag,
        qr_bytes=qr_bytes,
        tarif_hinweis=tarif_hinweis,
        analog_begruendungen=analog_begruendungen,
    )

    deps["subprocess"].Popen(
        ["xdg-open", str(deps["BASE_DIR"] / docx_datei)],
        stdout=deps["subprocess"].DEVNULL,
        stderr=deps["subprocess"].DEVNULL,
    )

    _speichere_rechnung(deps, ctx)
    print(
        f"\n✔ Rechnung {rechnungsnummer} über {gesamtbetrag:.2f} € erfolgreich generiert:"
    )
    print(f"  - PDF (Archiv):   {pdf_datei}")
    print(f"  - DOCX (Editierbar): {docx_datei}")
