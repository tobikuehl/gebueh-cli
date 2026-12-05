#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ] || [ ! -f "config.toml" ]; then
    echo "Bitte zuerst ./install.sh ausführen."
    exit 1
fi

PYTHON=".venv/bin/python"
SCRIPT="core/rechnung.py"
DIALOG=$(grep -E '^dialog\s*=' config.toml | head -n1 | cut -d'"' -f2)

if [[ "${1:-}" == "--tui" ]] || [[ "$DIALOG" == "tui" ]]; then
    exec "$PYTHON" "$SCRIPT" "${@/--tui/}"
fi

ACTION=""
if [[ "$DIALOG" == "kdialog" ]] && command -v kdialog >/dev/null 2>&1; then
    ACTION=$(kdialog --title "GebüH-CLI" --menu "Aktion wählen:" \
        "neu" "Neue Rechnung erstellen" \
        "analog" "Neue Analogziffer anlegen" \
        "liste" "Rechnungsverzeichnis anzeigen" \
        "patient" "Neuen Patienten anlegen") || exit 0
elif [[ "$DIALOG" == "zenity" ]] && command -v zenity >/dev/null 2>&1; then
    ACTION=$(zenity --list --title="GebüH-CLI" --text="Aktion wählen:" \
        --column="Aktion" --column="Beschreibung" \
        "neu" "Neue Rechnung erstellen" \
        "analog" "Neue Analogziffer anlegen" \
        "liste" "Rechnungsverzeichnis anzeigen" \
        "patient" "Neuen Patienten anlegen") || exit 0
fi

if [ -t 0 ]; then
    exec "$PYTHON" "$SCRIPT" ${ACTION:+--action "$ACTION"}
else
    for TERM_BIN in konsole gnome-terminal xfce4-terminal alacritty kitty xterm; do
        if command -v "$TERM_BIN" >/dev/null 2>&1; then
            exec "$TERM_BIN" -e "$PYTHON" "$SCRIPT" ${ACTION:+--action "$ACTION"}
        fi
    done
fi

exit 0
