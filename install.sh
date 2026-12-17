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
fi
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet questionary weasyprint jinja2 python-docx "qrcode[pil]"
echo "✔ Python-Umgebung (.venv) bereit."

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

# Syntax aller lokalen Konfigurations-, JSON- und CSV-Dateien prüfen
.venv/bin/python .core/rechnung.py --action check
echo "✔ Syntax aller Dateien geprüft und für gut befunden."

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
