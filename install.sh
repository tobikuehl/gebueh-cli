#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
REPO_DIR="$(pwd)"

echo "=== GebüH-CLI Setup, Integritäts- & Backup-Check ==="

REQUIRED_FILES=(
    "gebueh.sh"
    ".core/dialogs.py"
    ".core/gebueh.py"
    ".core/gebueh_1985.json"
    ".core/honorare.py"
    ".core/rechnung.py"
    ".core/reports.py"
    ".core/storage.py"
    ".core/vorlage.html"
    ".templates/config.example.toml"
    ".templates/gebueh-cli.desktop.example"
    ".templates/gebueh_analog.example.json"
    ".templates/gebueh_core.example.json"
    ".templates/patienten.example.csv"
    ".templates/rechnungen.example.csv"
)

MISSING=0
for f in "${REQUIRED_FILES[@]}"; do
    if [ ! -f "$f" ]; then
        echo "✖ FEHLER: Pflichtdatei '$f' fehlt!"
        MISSING=1
    fi
done
[ "$MISSING" -eq 1 ] && exit 1
echo "✔ Alle Repo-Dateien vorhanden."

if [ ! -f ".core/gebueh_1985.sha256" ]; then
    sha256sum .core/gebueh_1985.json > .core/gebueh_1985.sha256
    echo "✔ Referenz-Hash '.core/gebueh_1985.sha256' erstellt."
else
    if sha256sum -c --status .core/gebueh_1985.sha256; then
        echo "✔ Integrität von '.core/gebueh_1985.json' (SHA256) bestätigt."
    else
        echo "⚠ WARNUNG: '.core/gebueh_1985.json' weicht vom Referenz-Hash ab!"
    fi
fi

if [ ! -d ".venv" ]; then
    echo "-> Erstelle Python .venv..."
    python3 -m venv .venv
    .venv/bin/python -m pip install --quiet --upgrade pip
    .venv/bin/python -m pip install --quiet -r requirements.txt
else
    .venv/bin/pip install --quiet --upgrade pip questionary weasyprint jinja2 python-docx "qrcode[pil]"
fi
echo "✔ Python-Umgebung (.venv) bereit und aktuell."

mkdir -p data archiv

declare -A TEMPLATES=(
    [".templates/config.example.toml"]="config.toml"
    [".templates/patienten.example.csv"]="data/patienten.csv"
    [".templates/rechnungen.example.csv"]="data/rechnungen.csv"
    [".templates/gebueh_core.example.json"]="data/gebueh_core.json"
    [".templates/gebueh_analog.example.json"]="data/gebueh_analog.json"
)

NEU_INITIALISIERT=0
for src in "${!TEMPLATES[@]}"; do
    dst="${TEMPLATES[$src]}"
    if [ ! -f "$dst" ]; then
        cp "$src" "$dst"
        echo "-> Vorlage kopiert: $src -> $dst"
        NEU_INITIALISIERT=1
    fi
done

if [ ! -f "gebueh-cli.desktop" ]; then
    sed "s|__REPO_DIR__|$REPO_DIR|g" .templates/gebueh-cli.desktop.example > gebueh-cli.desktop
    chmod +x gebueh-cli.desktop
    echo "-> Desktop-Starter 'gebueh-cli.desktop' erstellt."
fi

chmod +x gebueh.sh .core/rechnung.py

if [ "$NEU_INITIALISIERT" -eq 1 ]; then
    VERFUEGBAR=("tui")
    for tool in kdialog zenity; do
        command -v "$tool" >/dev/null 2>&1 && VERFUEGBAR+=("$tool")
    done

    DIALOG="tui"
    if [ "${#VERFUEGBAR[@]}" -gt 1 ]; then
        echo ""
        echo "Gefundene UI-Systeme: ${VERFUEGBAR[*]}"
        echo "Welches Dialog-System soll gebueh.sh als Launcher verwenden?"
        select auswahl in "${VERFUEGBAR[@]}"; do
            if [ -n "${auswahl:-}" ]; then
                DIALOG="$auswahl"
                break
            fi
        done
    fi

    sed -i "s/^dialog = .*/dialog = \"$DIALOG\"/" config.toml

    TERM_FLAG="false"
    [ "$DIALOG" = "tui" ] && TERM_FLAG="true"
    sed -i "s/^Terminal=.*/Terminal=$TERM_FLAG/" gebueh-cli.desktop

    read -r -p "Möchtest du deine Praxisdaten (config.toml) jetzt im Dialog eingeben? [J/n] " CFG_REPLY
    if [[ ! "${CFG_REPLY:-j}" =~ ^[nN]$ ]]; then
      .venv/bin/python .core/rechnung.py --action config
    fi

    echo "✔ Dialog-System '$DIALOG' (Terminal=$TERM_FLAG) gespeichert."
    echo ""
    echo "Erst-Setup abgeschlossen! Passe jetzt 'config.toml' und die Dateien in 'data/' an."
    exit 0
fi

# 1. Migration: Fehlende Config-Keys & CSV-Spalten aus Vorlagen ergänzen
.venv/bin/python - <<'PY'
import csv
import os
import re
import tempfile
import tomllib
from pathlib import Path

# A) config.toml mit config.example.toml abgleichen
def _toml_wert(v) -> str:
    if isinstance(v, str):
        esc = v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{esc}"'
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        return "[" + ", ".join(_toml_wert(x) for x in v) + "]"
    return str(v)


def fehlende_ergaenzen(text: str, vorlage: dict, lokal: dict) -> tuple[str, int]:
    anzahl = 0
    for section, werte in vorlage.items():
        if not isinstance(werte, dict):
            continue
        vorhanden = lokal.get(section, {})
        neu = [f"{k} = {_toml_wert(v)}" for k, v in werte.items() if k not in vorhanden]
        if not neu:
            continue
        anzahl += len(neu)
        kopf = re.search(rf"^[ \t]*\[{re.escape(section)}\][ \t]*(?:#.*)?$", text, re.M)
        if not kopf:                                   # Sektion fehlt → anhängen
            text = text.rstrip("\n") + f"\n\n[{section}]\n" + "\n".join(neu) + "\n"
            continue
        naechste = re.search(r"^[ \t]*\[[^\]]+\]", text[kopf.end():], re.M)
        ende = kopf.end() + naechste.start() if naechste else len(text)
        rumpf = text[kopf.end():ende].strip("\n")
        ersatz = "\n".join(([rumpf] if rumpf else []) + neu)
        text = text[:kopf.end()] + "\n" + ersatz + "\n\n" + text[ende:].lstrip("\n")
    return text, anzahl


tpl_cfg_path = Path(".templates/config.example.toml")
loc_cfg_path = Path("config.toml")
if tpl_cfg_path.exists() and loc_cfg_path.exists():
    with open(tpl_cfg_path, "rb") as f:
        tpl_cfg = tomllib.load(f)
    with open(loc_cfg_path, "rb") as f:
        loc_cfg = tomllib.load(f)

    text = loc_cfg_path.read_text(encoding="utf-8")
    neu, anzahl = fehlende_ergaenzen(text, tpl_cfg, loc_cfg)
    if anzahl:
        loc_cfg_path.write_text(neu, encoding="utf-8")
        print(f"-> config.toml aktualisiert ({anzahl} neue Option(en) ergänzt).")

# B) CSV-Spalten mit .example.csv abgleichen
def read_csv_auto(path: Path):
    for enc in ("utf-8-sig", "cp1252"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                reader = csv.DictReader(f, delimiter=";")
                return reader.fieldnames or [], list(reader), enc
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError(
        "utf-8/cp1252", b"", 0, 1, f"Unbekannte Zeichenkodierung in {path}"
    )

csv_pairs = [
    (Path(".templates/patienten.example.csv"), Path("data/patienten.csv")),
    (Path(".templates/rechnungen.example.csv"), Path("data/rechnungen.csv")),
]
for tpl_csv, loc_csv in csv_pairs:
    if tpl_csv.exists() and loc_csv.exists():
        tpl_fields, _, _ = read_csv_auto(tpl_csv)
        loc_fields, rows, used_enc = read_csv_auto(loc_csv)

        new_cols = [c for c in tpl_fields if c not in loc_fields]
        if new_cols or used_enc != "utf-8-sig":
            merged_fields = loc_fields + new_cols
            for r in rows:
                for col in new_cols:
                    r.setdefault(col, "")
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", newline="", dir=loc_csv.parent, delete=False
            ) as tf:
                tmp_name = tf.name
                writer = csv.DictWriter(tf, fieldnames=merged_fields, delimiter=";")
                writer.writeheader()
                writer.writerows(rows)
            os.replace(tmp_name, loc_csv)
            if new_cols:
                print(
                    f"-> {loc_csv} aktualisiert (Spalten ergänzt: {', '.join(new_cols)})."
                )
            elif used_enc != "utf-8-sig":
                print(f"-> {loc_csv} von {used_enc} nach UTF-8 konvertiert.")
PY

# 2. Syntax aller lokalen Konfigurations-, JSON- und CSV-Dateien prüfen
.venv/bin/python .core/rechnung.py --action check
echo "✔ Syntax aller Dateien geprüft und für gut befunden."

# 3. Praxis-Healthcheck (IBAN, Logo, Desktop-Pfad)
.venv/bin/python - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path(".core").resolve()))
from dialogs import bic_validieren, iban_validieren, logo_pfad_validieren
from storage import load_config

cfg = load_config()
bank = cfg.get("bank", {})
praxis = cfg.get("praxis", {})
warnungen = []

iban_res = iban_validieren(bank.get("iban", ""))
if iban_res is not True:
    warnungen.append(f"IBAN in config.toml: {iban_res}")

bic_res = bic_validieren(bank.get("bic", ""))
if bic_res is not True:
    warnungen.append(f"BIC in config.toml: {bic_res}")

logo_res = logo_pfad_validieren(praxis.get("logo_pfad", ""))
if logo_res is not True:
    warnungen.append(f"Logo in config.toml: {logo_res}")

if warnungen:
    print("⚠ Hinweise aus dem Praxis-Healthcheck:")
    for w in warnungen:
        print(f"  - {w}")
else:
    print("✔ Praxis-Healthcheck (IBAN, BIC, Logo) ohne Beanstandung.")
PY

if [ -f "gebueh-cli.desktop" ] && ! grep -qF "$REPO_DIR" gebueh-cli.desktop; then
    echo "⚠ Hinweis: 'gebueh-cli.desktop' verweist noch auf einen alten Verzeichnispfad."
    read -r -p "Soll 'gebueh-cli.desktop' auf '$REPO_DIR' aktualisiert werden? [J/n] " DESK_REPLY
    if [[ ! "${DESK_REPLY:-j}" =~ ^[nN]$ ]]; then
        sed "s|__REPO_DIR__|$REPO_DIR|g" .templates/gebueh-cli.desktop.example > gebueh-cli.desktop
        chmod +x gebueh-cli.desktop
        echo "✔ 'gebueh-cli.desktop' auf aktuellen Pfad aktualisiert."
    fi
fi

echo ""
read -r -p "Soll ein Backup deiner lokalen Praxisdaten (../gebueh-cli_backup_*.zip) erstellt werden? [j/N] " REPLY
if [[ "${REPLY:-n}" =~ ^[jJyY]$ ]]; then
    if ! command -v zip >/dev/null 2>&1; then
        echo "✖ 'zip' ist nicht installiert."
        exit 1
    fi
    BACKUP_FILE="../gebueh-cli_backup_$(date +%Y-%m-%d_%H%M).zip"
    zip -rq "$BACKUP_FILE" config.toml data/ archiv/
    echo "✔ Backup gespeichert unter: $(realpath "$BACKUP_FILE")"
fi

exit 0
