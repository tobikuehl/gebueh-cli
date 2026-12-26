import csv
import fcntl
import json
import os
import tempfile
import tomllib
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CORE_DIR = BASE_DIR / ".core"
DATA_DIR = BASE_DIR / "data"

CONFIG_FILE = BASE_DIR / "config.toml"
PATIENTEN_FILE = DATA_DIR / "patienten.csv"
RECHNUNGEN_FILE = DATA_DIR / "rechnungen.csv"
ANALOG_FILE = DATA_DIR / "gebueh_analog.json"
CORE_FILE = DATA_DIR / "gebueh_core.json"
FULL_FILE = CORE_DIR / "gebueh_1985.json"


def _csv_encoding(path: Path) -> str:
    """Ermittelt die Kodierung einer CSV: UTF-8 (mit/ohne BOM) oder CP1252."""
    for enc in ("utf-8-sig", "cp1252"):
        try:
            with open(path, "r", encoding=enc) as f:
                f.read()
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"   # liest nie schief; Bytes bleiben erhalten statt Crash


def load_config() -> dict:
    with open(CONFIG_FILE, "rb") as f:
        cfg = tomllib.load(f)

    praxis = cfg.setdefault("praxis", {})
    if "plz" not in praxis or "ort" not in praxis:
        plz_ort = praxis.get("plz_ort", "").strip()
        teile = plz_ort.split(maxsplit=1)
        praxis.setdefault("plz", teile[0] if teile else "")
        praxis.setdefault("ort", teile[1] if len(teile) > 1 else "")
    plz = praxis.get("plz", "").strip()
    ort = praxis.get("ort", "").strip()
    praxis["plz_ort"] = f"{plz} {ort}".strip()
    return cfg


def load_json(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def load_csv(path: Path) -> list[dict[str, str]]:
    """Liest eine CSV als ROHDATEN: alle Werte sind Strings.

    Validierung und Typkonvertierung (float, Literal) passieren NICHT hier,
    sondern in den xxx_aus_row()-Funktionen in model.py.
    """
    if not path.exists():
        return []
    with open(path, "r", encoding=_csv_encoding(path), newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def append_csv(path: Path, fieldnames: list[str], row: dict):
    file_exists = path.exists() and path.stat().st_size > 0
    existing_rows = []
    encoding = "utf-8-sig"
    if file_exists:
        encoding = _csv_encoding(path)
        with open(path, "r", encoding=encoding, newline="") as f:
            reader = csv.DictReader(f, delimiter=";")
            existing_fieldnames = reader.fieldnames or []
            existing_rows = list(reader)
    else:
        existing_fieldnames = []

    fieldnames = list(dict.fromkeys([*existing_fieldnames, *fieldnames]))
    if file_exists and (fieldnames != existing_fieldnames or encoding != "utf-8-sig"):
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", newline="", dir=path.parent, delete=False
            ) as f:
                temp_path = Path(f.name)
                writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
                writer.writeheader()
                writer.writerows(existing_rows)
            os.replace(temp_path, path)
        except Exception:
            if temp_path and temp_path.exists():
                temp_path.unlink()
            raise

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="", dir=path.parent, delete=False
        ) as f:
            temp_path = Path(f.name)
            writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
            writer.writeheader()                     # schreibt IMMER header,
            writer.writerows(existing_rows)          # bestehende Zeilen
            writer.writerow({field: row.get(field, "") for field in fieldnames})
        os.replace(temp_path, path)
    except Exception:
        if temp_path and temp_path.exists():
            temp_path.unlink()
        raise


def naechste_rechnungsnummer(praefix: str) -> str:
    rechnungen = load_csv(RECHNUNGEN_FILE)
    max_nr = 0
    for r in rechnungen:
        nr_str = r.get("rechnungsnummer", "")
        if nr_str.startswith(praefix):
            suffix = nr_str[len(praefix) :]
            if suffix.isdigit():
                max_nr = max(max_nr, int(suffix))
    return f"{praefix}{max_nr + 1:04d}"


def _pruefe_config(fehler: list[str]) -> None:
    try:
        cfg = load_config()
        for sec in ("system", "praxis", "bank", "tarif_hinweise"):
            if sec not in cfg:
                fehler.append(f"config.toml: Sektion [{sec}] fehlt.")
    except (tomllib.TOMLDecodeError, OSError) as e:
        fehler.append(f"config.toml Syntaxfehler: {e}")


def _pruefe_core_katalog(fehler: list[str]) -> None:
    try:
        core = load_json(CORE_FILE)
        if "ziffern" not in core or not isinstance(core["ziffern"], dict):
            fehler.append("data/gebueh_core.json: Objekt 'ziffern' fehlt.")
            return
        for code, info in core["ziffern"].items():
            if "beschreibung" not in info or "max" not in info:
                fehler.append(
                    f"data/gebueh_core.json: Ziffer '{code}' fehlen 'beschreibung' oder 'max'."
                )
    except (json.JSONDecodeError, OSError) as e:
        fehler.append(f"data/gebueh_core.json Syntaxfehler: {e}")


def _pruefe_analog_katalog(fehler: list[str]) -> None:
    try:
        analog = load_json(ANALOG_FILE)
        if not isinstance(analog, list):
            fehler.append("data/gebueh_analog.json: Muss eine JSON-Liste [...] sein.")
            return
        for idx, item in enumerate(analog):
            for key in ("code", "analog_zu", "beschreibung", "betrag"):
                if key not in item:
                    fehler.append(
                        f"data/gebueh_analog.json: Eintrag #{idx + 1} fehlt Feld '{key}'."
                    )
    except (json.JSONDecodeError, OSError) as e:
        fehler.append(f"data/gebueh_analog.json Syntaxfehler: {e}")


def _pruefe_csv_dateien(fehler: list[str]) -> None:
    csv_checks = [
        (PATIENTEN_FILE, {"id", "vorname", "nachname", "strasse", "plz", "ort", "tarif"}),
        (
            RECHNUNGEN_FILE,
            {"rechnungsnummer", "rechnungsdatum", "patient_id", "gesamtbetrag", "status"},
        ),
    ]
    for path, req_cols in csv_checks:
        try:
            with open(path, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f, delimiter=";")
                headers = set(reader.fieldnames or [])
                fehlend = req_cols - headers
                if fehlend:
                    fehler.append(
                        f"{path.name}: Fehlende Spalten {sorted(fehlend)} "
                        "(Trennzeichen ';' beachten!)."
                    )
        except (OSError, UnicodeDecodeError, csv.Error) as e:
            fehler.append(f"{path.name} Lesefehler: {e}")


def dateien_pruefen(silent_ok: bool = False) -> bool:
    fehler: list[str] = []
    _pruefe_config(fehler)
    _pruefe_core_katalog(fehler)
    _pruefe_analog_katalog(fehler)
    _pruefe_csv_dateien(fehler)

    if fehler:
        print("\n✖ SYNTAX- / STRUKTURFEHLER GEFUNDEN:")
        for msg in fehler:
            print(f"  - {msg}")
        return False

    if not silent_ok:
        print("✔ Alle Konfigurations-, JSON- und CSV-Dateien sind syntaktisch valide.")
    return True


def ueberfaellige_rechnungen() -> list[dict]:
    cfg = load_config()
    ziel_tage = int(cfg.get("bank", {}).get("zahlungsziel_tage", 14))
    heute = datetime.now().date()
    ueberfaellig = []

    for r in load_csv(RECHNUNGEN_FILE):
        if r.get("status") != "offen":
            continue
        try:
            r_datum = datetime.strptime(r["rechnungsdatum"], "%Y-%m-%d").date()
            faellig = r_datum + timedelta(days=ziel_tage)
            if heute > faellig:
                r_copy = dict(r)
                r_copy["tage_ueberfaellig"] = str((heute - faellig).days)
                r_copy["faellig_datum"] = faellig.strftime("%Y-%m-%d")
                ueberfaellig.append(r_copy)
        except ValueError:
            continue
    return ueberfaellig


@contextmanager
def _datei_lock(pfad: Path):
    """Advisory-Lock (flock) für den Bereich Nummer-vergeben + Zeile-schreiben."""
    lock_datei = pfad.parent / ".gebueh.lock"
    lock_datei.touch(exist_ok=True)
    with open(lock_datei, "r") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)     # blockiert, bis der andere fertig ist
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def rechnung_speichern(row_bausteine: dict) -> str:
    """Vergibt die nächste freie Rechnungsnummer und hängt die Zeile atomar an.

    Liefert die vergebene Rechnungsnummer zurück.
    """
    praefix = row_bausteine.pop("_praefix")
    with _datei_lock(RECHNUNGEN_FILE):
        nr = naechste_rechnungsnummer(praefix)
        row = {"rechnungsnummer": nr, **row_bausteine}
        append_csv(RECHNUNGEN_FILE, list(row.keys()), row)
    return nr


