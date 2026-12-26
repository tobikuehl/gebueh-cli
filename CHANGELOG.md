# CHANGELOG – gebueh-cli
Alle nennenswerten Änderungen an diesem Projekt.  
Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),  
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/).

Sechs Kategorien (Added, Changed, Deprecated, Removed, Fixed, Security) sind möglich.

## Planung
### Nächste Version: v1.3.0 – Struktur & Wartbarkeit
Ziel: aufräumen, ohne das Nutzerverhalten zu ändern.

- [ ] CHANGELOG.md anlegen (Keep a Changelog), rückwirkend 1.0.0–1.1.2 (S)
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

### Changed

## [1.2.0] - 2026-12-18

### Fixed

## [1.1.2] - 2026-12-17

### Fixed

## [1.1.1] - 2026-12-12

### Fixed

## [1.1.0] - 2026-12-12

### Fixed

## [1.0.0] - 2026-12-06

### Added
- Erste stabile Version: GebüH- und Honorarrechnungen, PDF/DOCX-Export, GiroCode, Plausibilitätsprüfung, Offene-Posten-Verwaltung

