#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
REPO_DIR="$(pwd)"

if [ ! -d "$REPO_DIR/.venv" ] || [ ! -f "$REPO_DIR/config.toml" ]; then
    echo "Bitte zuerst ./install.sh ausführen."
    exit 1
fi

PYTHON="$REPO_DIR/.venv/bin/python"
SCRIPT="$REPO_DIR/.core/rechnung.py"
# Falls in der config.toml der Dialog-Wert in Hochkommata (') gesetzt ist:
DIALOG=$(sed -nE 's/^dialog[[:space:]]*=[[:space:]]*["'\'']?([^"'\'']+)["'\'']?.*/\1/p' "$REPO_DIR/config.toml" | head -n1 || true)

if [[ "${1:-}" == "--tui" ]]; then
    shift
    if [ ! -t 0 ]; then       # ohne Terminal: erst eins spawnen
        exec bash "$0" "$@"    # Re-Entry mit TTY-Kind-Terminal (Fallback-Kegel unten)
    fi
    exec "$PYTHON" "$SCRIPT" "$@"
elif [[ "$DIALOG" == "tui" ]]; then
    if [ ! -t 0 ]; then
        exec bash "$0" "$@"    # dito
    fi
    exec "$PYTHON" "$SCRIPT" "$@"
fi

ACTION=""
if [[ "$DIALOG" == "kdialog" ]] && command -v kdialog >/dev/null 2>&1; then
    set +e
    kdialog --title "GebüH-CLI" \
        --yes-label "Neue Rechnung" \
        --no-label "Status ändern" \
        --cancel-label "Weitere / Beenden" \
        --yesnocancel "Was möchtest du tun?"
    RC=$?
    set -e
    if [ "$RC" -eq 0 ]; then
        ACTION="neu"
    elif [ "$RC" -eq 1 ]; then
        ACTION="status"
    else
        ACTION=$(kdialog --title "GebüH-CLI" --menu "Weitere Aktionen:" \
            "liste" "Rechnungsverzeichnis anzeigen" \
            "export" "Steuer-Export erstellen (CSV + ZIP)" \
            "patient" "Neuen Patienten anlegen" \
            "analog" "Neue Analogziffer / Beihilfesatz anlegen" \
            "core" "Kernkatalog bearbeiten (gebueh_core.json)" \
            "config" "Praxisdaten bearbeiten (config.toml)" \
            "check" "Syntax aller Dateien prüfen") || exit 0
    fi
elif [[ "$DIALOG" == "zenity" ]] && command -v zenity >/dev/null 2>&1; then
    ACTION=$(zenity --list --title="GebüH-CLI" --text="Aktion wählen:" \
        --column="Aktion" --column="Beschreibung" \
        "neu" "Neue Rechnung erstellen" \
        "status" "Rechnungsstatus ändern (bezahlt/offen)" \
        "liste" "Rechnungsverzeichnis anzeigen" \
        "export" "Steuer-Export erstellen (CSV + ZIP)" \
        "patient" "Neuen Patienten anlegen" \
        "analog" "Neue Analogziffer / Beihilfesatz anlegen" \
        "core" "Kernkatalog bearbeiten (gebueh_core.json)" \
        "config" "Praxisdaten bearbeiten (config.toml)" \
        "check" "Syntax aller Dateien prüfen") || exit 0
fi

if [ ! -t 0 ]; then
    INNER="\"$PYTHON\" \"$SCRIPT\" ${ACTION:+--action \"$ACTION\"}; RC=\$?; echo ''; read -r -p 'Enter drücken zum Schließen...'"
    if command -v konsole >/dev/null 2>&1; then
        exec konsole --workdir "$REPO_DIR" -e bash -c "$INNER"
    fi
    for TERM_BIN in gnome-terminal xfce4-terminal alacritty kitty xterm; do
        if command -v "$TERM_BIN" >/dev/null 2>&1; then
            case "$TERM_BIN" in
                gnome-terminal) exec gnome-terminal -- bash -c "$INNER" ;;
                *)              exec "$TERM_BIN" -e bash -c "$INNER" ;;
            esac
        fi
    done
    echo "✖ Kein Terminalprogramm gefunden (konsole/gnome-terminal/xfce4-terminal/...)." >&2
    exit 1
fi

exit 0
