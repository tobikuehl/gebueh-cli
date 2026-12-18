# gebueh-cli
Ein schlankes Kommandozeilen-Werkzeug für Heilpraktikerinnen und Heilpraktiker unter Linux zur Erstellung von **GebüH-Liquidationen** und **freien Honorarrechnungen** (PDF-Export in A4 via WeasyPrint + CSV-Rechnungsverzeichnis).

Entwickelt nach dem Local-First-Prinzip ohne Cloud-Abhängigkeiten oder Datenbanken.

---

## Funktionen
+ **Zwei Abrechnungsmodi (`tarif`):**
  - `gebueh`: Auswahl aus dem vollständigen **GebüH 1985** (`gebueh_1985.json`) oder einem fokussierten Praxis-Kernkatalog (`gebueh_core.json`) inklusive eigener **Analogziffern** (`gebueh_analog.json`). Setzt standardmäßig die GebüH-Höchstsätze (`max`) ein.
  - `honorar`: Reine Sitzungspauschale ohne GebüH-Ziffern (mit konfigurierbarem Standardhonorar und Leistungsbeschreibung in `config.toml`).
+ **GebüH-Plausibilitätsprüfung:** Prüft tagesbezogene Ausschlussziffern (z. B. `1`/`2`/`3`/`4`, `19.1`/`19.2`, `34.1`/`34.2`), Einzelleistungsregeln (Ziffer `5`) sowie 6-Monats-Fallbegrenzungen anhand der bisherigen Rechnungen.
+ **Mehrtägige Sammelrechnungen:** Zuordnung einzelner Behandlungstage je Leistung bzw. Sitzung.
+ **Dualer Export (PDF & DOCX):** Erzeugt bei jeder Rechnungsstellung automatisch zwei Dateien im Ordner `archiv/`:
  - PDF: Unveränderbares, *DIN 5008-konformes* Archivdokument (via WeasyPrint).
  - DOCX: Vollständig editierbares Word-Dokument (via python-docx) für individuelle Nachbearbeitungen.
+ **SEPA GiroCode (EPC-QR-Code):** Druckt automatisch einen **Überweisungs-QR-Code** auf PDF und DOCX, damit Patienten den Betrag direkt per Banking-App scannen und bezahlen können.
+ **Design & Personalisierung:** Individuelles Praxis-Logo (PNG, JPG/JPEG, GIF, BMP), wählbare Akzentfarbe (Hex), Begrüßungstext und Schlusstext (konfigurierbar über `config.toml` oder CLI); die eingegebenen IBAN/BIC werden automatisch validiert.
+ **Lückenloses Rechnungsverzeichnis:** Protokolliert alle Rechnungen in `rechnungen.csv` und zählt den Nummernkreis automatisch hoch. Bestehende Alt-Rechnungen können vorab einfach per CSV/Tabellenkalkulation eingetragen werden.
+ **Linux-Desktop- & Terminal-Integration:** Automatische Erkennung von `kdialog` (KDE) oder `zenity` (GTK) als Launcher sowie vollständige Bedienung im Terminal (TUI: `questionary`).

---

## Voraussetzungen (Linux)
+ **Python 3.11+** (nutzt `tomllib` aus der Standardbibliothek)
+ Systembibliotheken für **WeasyPrint** (Pango, Cairo, GDK-PixBuf):
  - **openSUSE:** `sudo zypper install python3-pip pango cairo gdk-pixbuf`
  - **Debian / Ubuntu:** `sudo apt install python3-venv libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf-2.0-0`
  - **Arch Linux:** `sudo pacman -S python pango cairo gdk-pixbuf2`
+ Optional: `kdialog` oder `zenity` für den grafischen Menü-Launcher.

---

## Installation & Einrichtung
```bash
git clone https://github.com/tobikuehl/gebueh-cli
cd gebueh-cli
./install.sh
```

Das Setup-Skript erledigt automatisch:
1. Anlegen einer lokalen `.venv` und Installation von `questionary`, `weasyprint`, `jinja2`, `python-docx` und `qrcode[pil]`.
2. Kopieren der `.example`-Vorlagen in die lokalen Arbeitsdateien (falls noch nicht vorhanden).
3. Erkennung installierter Dialog-Systeme (`kdialog`, `zenity`, `tui`) und Speicherung in `config.toml`.

Anschließend **config.toml** öffnen (oder über das Menü *„Praxisdaten bearbeiten“* starten) und Praxisdaten, Steuernummer, Bankverbindung, Nummernkreis-Präfix sowie Standard-Sitzungshonorar anpassen. IBAN, BIC und Logo-Pfad werden direkt geprüft, und in mehrzeiligen Textfeldern wie Begrüßungs- und Schlusstext können Zeilenumbrüche im Terminal-Dialog einfach als `\n` eingegeben werden.

---

## Nutzung
```bash
# Start (nutzt konfigurierten Launcher aus config.toml)
./gebueh.sh

# Direkter Start im Terminal-Modus
./gebueh.sh --tui
```

### Bestehende Rechnungen einfügen
Öffne `rechnungen.csv` (Semikolon-getrennt) in einem Editor oder LibreOffice Calc und trage deine bisherigen Rechnungen mit den vergebenen Nummern ein. Das Skript ermittelt automatisch die höchste Nummer zum konfigurierten Präfix und zählt ab dort weiter.

---

## Individualisierung: Beihilfe-Sätze & eigene Analogziffern
Da Beihilfestellen (Bund und Länder) sowie einzelne Versicherungen teilweise unterhalb der GebüH-Höchstsätze (`max`) deckeln, gibt es zwei Wege zur Anpassung (beide bleiben über `.gitignore` lokal):

1. **Praxisweiter Standard (`gebueh_core.json`):** Passe den Wert `"max"` der gewünschten Ziffern in deiner lokalen `data/gebueh_core.json` direkt auf deinen bevorzugten Satz an. `.core/gebueh_1985.json` sollte dabei als unveränderte historische Referenz erhalten bleiben.
2. **Parallele Sätze für PKV & Beihilfe (`gebueh_analog.json`):** Lege in `data/gebueh_analog.json` eigene Varianten an. Setzt du `"ist_analog": false` und `"begruendung": ""`, wird die Position auf dem PDF als reguläre GebüH-Ziffer (z. B. `34.1`) ohne Analog-Fußnote gedruckt, nutzt aber deinen hinterlegten Betrag und durchläuft sauber die GebüH-Plausibilitätsprüfung.

Für **individuelle Sitzungshonorare** gibt es in `data/patienten.csv` die optionale Spalte `patientenhonorar`. Trage dort pro Patient einen Betrag ein (z. B. `150.00`); ein leeres Feld verwendet das Standard-Sitzungshonorar aus `config.toml`. Bei jeder Honorarrechnung kannst du zwischen Patientenhonorar, Standardhonorar und einem einmaligen Sonderhonorar wählen. Ältere Patientendateien ohne diese Spalte werden beim Anlegen eines neuen Patienten automatisch um die Spalte erweitert.

---

## Datenschutz & Repository-Struktur
Alle sensiblen Praxis-, Patienten- und Rechnungsdaten liegen gesammelt in `config.toml` sowie im Ordner `data/` und sind über `.gitignore` vollständig vom Git-Tracking ausgeschlossen. Im Repository liegen ausschließlich anonymisierte Vorlagen unter `.templates/`:

```text
gebueh-cli/
├── install.sh                       # Setup, Integritäts- & Backup-Check
├── gebueh.sh                        # Starter-Skript (kdialog / zenity / TUI)
├── gebueh-cli.desktop               # Desktop-Starter (aus .templates/ erzeugt, git-ignored)
├── config.toml                      # Praxis-Konfiguration (git-ignored)
├── README.md
├── data/                            # Alle lokalen Praxis-CSVs & Kataloge (git-ignored)
│   ├── patienten.csv
│   ├── rechnungen.csv
│   ├── gebueh_core.json
│   └── gebueh_analog.json
├── archiv/                          # Generierte Rechnungs-PDFs (git-ignored)
├── .core/                           # Programmlogik & GebüH-1985-Referenz
│   ├── rechnung.py                  # Einstiegspunkt & Hauptmenü
│   ├── dialogs.py                   # Interaktive Formulare (Neue Rechnung, Patient, Status, Config)
│   ├── gebueh.py                    # GebüH-Plausibilitätsprüfung, Analogziffern & Katalog-Editor
│   ├── storage.py                   # Datei-Helfer (TOML, JSON, CSV, Rechnungsnummer, Syntax-Check)
│   ├── honorare.py                  # Berechnung und Auswahl individueller und Standard-Honorare
│   ├── reports.py                   # Offene-Posten-Verwaltung, Zahlungserinnerungen und Steuer-Exporte
│   ├── vorlage.html                 # HTML/CSS-Rechnungstemplate
│   ├── gebueh_1985.json             # Referenzkatalog
│   └── gebueh_1985.sha256           # Prüfsumme
├── .templates/                      # Anonymisierte Vorlagen fürs Git-Repo
│   ├── gebueh-cli.desktop.example
│   ├── config.example.toml
│   ├── patienten.example.csv
│   ├── rechnungen.example.csv
│   ├── gebueh_core.example.json
│   └── gebueh_analog.example.json
├── tests/
│   └── test_gebueh.py               # Automated pytest 
├── tests/
│   ├── conftest.py                  # sys.path, optionale Modul-Stubs, Fixture "projekt"
│   ├── test_honorare.py             # TestHonorarAuswahl + honorar_validieren
│   ├── test_storage.py              # Config-Migration, append_csv, Rechnungsnummer, Überfälligkeit, dateien_pruefen
│   ├── test_gebueh_plausibilitaet.py # Höchstsatz, Ausschlüsse, max_pro_fall
│   ├── test_dialogs.py              # IBAN/BIC/Logo, GIROCode, config_bearbeiten, hex_to_rgb
│   ├── test_rechnung_integration.py # neue_rechnung (gebueh + honorar), Template-Escaping
│   └── test_reports.py              # status_aendern, steuer_export
└── .github/workflows/
    └── ci.yml                       # GitHub Actions CI Workflow
```

---

## Wartung, Updates & Backup
Nach einem Update über `git pull` (oder zur regelmäßigen Systemprüfung) kann `./install.sh` jederzeit erneut gestartet werden. Dabei werden automatisch:

- Python-Abhängigkeiten in der `.venv` aktualisiert.
- Neue Konfigurationsoptionen und CSV-Spalten aus `.templates/` in deine bestehenden lokalen Dateien übernommen, ohne eigene Daten zu überschreiben.
- Syntax, SHA256-Prüfsumme des GebüH-Katalogs sowie Bankdaten (IBAN/BIC) und Logo-Pfad geprüft.
- Bei Bedarf ein ZIP-Backup der lokalen Praxisdaten im übergeordneten Verzeichnis angelegt.

## Tests & Continuous Integration (CI)
Das Repository ist mit automatisierten Unit-Tests (pytest) und einer GitHub Actions CI-Pipeline ausgestattet.

```bash
# Tests lokal ausführen
ruff check
.venv/bin/pytest tests/
```

Bei jedem Push/Pull-Request auf main führt GitHub Actions automatisch den Syntax-Check, die SHA256-Integritätsprüfung des GebüH-Katalogs sowie die Testsuite aus.

---

## Rechtlicher Hinweis zur Abrechnung
+ **GebüH 1985:** Das Gebührenverzeichnis für Heilpraktiker ist keine verbindliche Gebührenordnung wie die GOÄ, sondern eine Orientierungshilfe. Im Modus `gebueh` verwendet dieses Tool die Höchstsätze (`max`) des GebüH 1985.
+ **Erstattung (PKV, Beihilfe, GKV):** Gesetzliche Krankenkassen (im Rahmen freiwilliger Satzungsleistungen), private Krankenversicherungen und Beihilfestellen (z. B. Anlage 2 BBhV beim Bund oder abweichende Landesbeihilfeverordnungen) erstatten häufig nur bis zu eigenen Höchstbeträgen oder den Mindestsätzen (`min`) des GebüH. Differenzbeträge verbleiben ggf. als Eigenanteil bei den Patientinnen und Patienten.
+ **Honorarvereinbarung:** Im Modus `honorar` erfolgt die Liquidation unabhängig vom GebüH auf Basis einer vorab geschlossenen Behandlungs- und Honorarvereinbarung (§ 630a BGB).
+ **Umsatzsteuer:** Heilbehandlungen durch Heilpraktiker sind gemäß **§ 4 Nr. 14 UStG** von der Umsatzsteuer befreit (gilt nicht für reine Präventions- oder Wellnessleistungen ohne medizinische Indikation).

---

## Lizenz
AGPL License
