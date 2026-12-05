#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
REPO_DIR="$(pwd)"

echo "=== GebüH-CLI Setup, Integritäts- & Backup-Check ==="

# 1. Pflichtdateien in core/ und templates/ prüfen
REQUIRED_FILES=(
    "gebueh.sh"
    "gebueh-cli.desktop.example"
    "core/rechnung.py"
    "core/vorlage.html"
    "core/gebueh_1985.json"
    "templates/config.example.toml"
    "templates/patienten.example.csv"
    "templates/rechnungen.example.csv"
    "templates/gebueh_core.example.json"
    "templates/gebueh_analog.example.json"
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

# 2. SHA256-Integrität von core/gebueh_1985.json prüfen
if [ ! -f "core/gebueh_1985.sha256" ]; then
    sha256sum core/gebueh_1985.json > core/gebueh_1985.sha256
    echo "✔ Referenz-Hash 'core/gebueh_1985.sha256' erstellt."
else
    if sha256sum -c --status core/gebueh_1985.sha256; then
        echo "✔ Integrität von 'core/gebueh_1985.json' (SHA256) bestätigt."
    else
        echo "⚠ WARNUNG: 'core/gebueh_1985.json' weicht vom Referenz-Hash ab!"
    fi
fi

# 3. Python .venv & Pakete einrichten
if [ ! -d ".venv" ]; then
    echo "-> Erstelle Python .venv..."
    python3 -m venv .venv
fi
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet questionary weasyprint jinja2
echo "✔ Python-Umgebung (.venv) bereit."

# 4. Ordner data/ und lokale Arbeitsdateien anlegen
mkdir -p data/archiv

declare -A TEMPLATES=(
    ["templates/config.example.toml"]="config.toml"
    ["templates/patienten.example.csv"]="data/patienten.csv"
    ["templates/rechnungen.example.csv"]="data/rechnungen.csv"
    ["templates/gebueh_core.example.json"]="data/gebueh_core.json"
    ["templates/gebueh_analog.example.json"]="data/gebueh_analog.json"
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

# 5. .desktop-Starter mit lokalem Pfad generieren
if [ ! -f "gebueh-cli.desktop" ]; then
    sed "s|__REPO_DIR__|$REPO_DIR|g" gebueh-cli.desktop.example > gebueh-cli.desktop
    chmod +x gebueh-cli.desktop
    echo "-> Desktop-Starter 'gebueh-cli.desktop' erstellt (optional nach ~/.local/share/applications/ kopieren)."
fi

chmod +x gebueh.sh core/rechnung.py

# 6. Dialog-System wählen bei Erst-Setup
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

    echo "✔ Dialog-System '$DIALOG' (Terminal=$TERM_FLAG) gespeichert."
    echo ""
    echo "Erst-Setup abgeschlossen! Passe jetzt 'config.toml' und die Dateien in 'data/' an."
    exit 0
fi

# 7. Backup-ZIP bei bereits genutztem Repository
echo ""
read -r -p "Soll ein Backup deiner lokalen Praxisdaten (../gebueh-cli_backup_*.zip) erstellt werden? [j/N] " REPLY
if [[ "${REPLY:-n}" =~ ^[jJyY]$ ]]; then
    if ! command -v zip >/dev/null 2>&1; then
        echo "✖ 'zip' ist nicht installiert."
        exit 1
    fi
    BACKUP_FILE="../gebueh-cli_backup_$(date +%Y-%m-%d_%H%M).zip"
    zip -rq "$BACKUP_FILE" config.toml data/
    echo "✔ Backup gespeichert unter: $(realpath "$BACKUP_FILE")"
fi
