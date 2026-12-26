# CHANGELOG – gebueh-cli
Alle nennenswerten Änderungen an diesem Projekt.  
Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),  
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/).

Sechs Kategorien (Added, Changed, Deprecated, Removed, Fixed, Security) sind möglich.

## Planung
### Nächste Version: v1.3.0 – Struktur & Wartbarkeit
Ziel: aufräumen, ohne das Nutzerverhalten zu ändern.

- [ ] .core/ → core/, .templates/ → templates/ (S)
- [ ] gebueh-cli.desktop ins Mutterverzeichnis verschieben (S)

### Danach
- [ ] v1.4.0: Spalte „Ziffer/Code“ nur bei GebüH-Rechnungen (S)
- [ ] v1.4.0: Grußformel aus patienten.csv personalisieren (S)
- [ ] v1.4.0: DOCX → ODT (M)
- [ ] v1.5.0: Logging via logging, keine Patientendaten im Log (M)
- [ ] v2.0.0: XDG-Pfade + Migration + Installer-Umbau (L) ← BREAKING
- [ ] v2.1.0: Hex-Farbe anzeigen, Logo-Auswahl grafisch,
      Steuernummer-Plausibilität, Vorschau Rechnungsnummer (M)
- [ ] v2.2.0: Hilfe in der Anwendung, README überarbeiten (M)
- [ ] Backlog: echtes Python-Paket mit Entry-Point (M)

---

## [Unreleased]
- [x] Geändert: Tags v1/v1.1 zu v1.0.0/v1.1.0 normalisiert (Tag-Umbenennung, keine Codeänderung).
- [x] dialogs.py in Paket core/dialogs/ aufteilen (M)
      - [x] Rechnung, Patient, Status, Katalog, Config getrennt
      - [x] Geschäftslogik nach honorare.py / gebueh.py
      - [x] Aufrufer bleibt unverändert
- [x] CI: pytest + Ruff (S): CI in zwei Jobs gesplittet
      - [x] lint: Ruff + Mypy
      - [x] test: pytest mit Coverage (inkl. fail_under aus pyproject.toml)
- [x] Rechnungspositionen-Helfer aus rechnung_dialog.py in eigenes Modul
      .core/dialogs/positionen.py aufgeteilt (rechnungs_dialog.py 363→226 Zeilen)
- [x] Mypy-Fehler behoben (Typ-Casts in positionen.py und rechnung_dialog.py)
- [x] Coverage-Schwelle (fail_under=83) in pyproject.toml statt als CLI-Flag in der CI
- [x] CI: Testumgebung-Korrektur (Template-Quelle rechnungen.example.csv → Ziel data/rechnungen.csv)
- [x] README-Baum aktualisiert (.core/dialogs-Paket, test_documents.py, test_ui.py)
- [x] Artefakt `plz_ort` entfernt (wurde nur berechnet, nie gespeichert); `plz`/`ort` bleiben die einzigen Felder
- [x] CHANGELOG.md anlegen (Keep a Changelog), rückwirkend 1.0.0–1.1.2 (S)

### Changed

## [1.2.0] - 2026-12-18
### Added
- Document dataflow and UI aborts
- Add desktop actions and terminal fallback

### Changed
- Harden billing workflows and data handling

### Fixed
- Fix model types and path compatibility

## [1.1.2] - 2026-12-17
### Changed
- Data flow in README
- Improve config, CSV, and billing handling

## [1.1.1] - 2026-12-12
### Added
- Test files divided by Modules
- Tests for rechnung.py, Ruff linting, Coverage

### Changed
- Jinja autoescape fix
- Update test docs and install dependencies
- Improve dialog parsing and CI docs

## [1.1.0] - 2026-12-12
### Added
- Patient-spezifische Fee-Auswahl (inkl. Test für Syntax- und Edge-Cases)

### Changed
- Make scripts executable und CSVs normalisiert
- Improve installer updates and data validation
- Support multiline invoice texts in config
- Improve invoice configuration and payment details
- Update example patient names and cities
- Update installation instructions in README.md
- Normalize default invoice tariff

## [1.0.0] - 2026-12-06
### Added
- Steuerausgaben (CSV + ZIP) und überfällige Rechnungs-Erinnerungen
- Editierbare Rechnungen (DOCX) mit GiroCode-Export
- DOCX mit Logokonfiguration
- CI-Checks (Ruff) und GebüH-Unit-Tests in CI
- Configuration, catalog und data validation tools
- Rechnungsstatus als Aktion und Menüpunkt ergänzt
- Erfassung von Analogziffern und Basisleistungen erweitern
- Support patient address additions and validate required fields
- Show additional practice details on invoices
- Offer to reuse service selections across treatment days

### Changed
- CLI in fokussierte Module aufgeteilt (rechnung.py, storage.py, ui.py, honorare.py, model.py, gebueh.py, reports.py)
- App-Assets in versteckte Verzeichnisse verschoben
- Rechnungsauswahl bei Plausibilitätshinweisen korrigierbar
- Load the selected invoice catalog path
- Diagnose bei neuen Rechnungen verpflichtend
- Vereinfachen des kdialog-Aktionsmenüs
- Ignore Ideen.md (.gitignore)
- Clarify the example GebüH tariff notice
- Update README clone URL
- Move tests into pluralized directory

### Removed
- Delete Ideen.md
- Delete the root-level invoice script
- Remove editor swap file

### Fixed
- Korrigiere Template- und Archivpfade
- Fix argument handling for the --tui option
- Fix README hidden directory references
