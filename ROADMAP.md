# ROADMAP – gebueh-cli
Versionen werden beim Release vergeben; die hier genannte Nummer ist die erwartete, verbindlich ist das CHANGELOG.

## Konventionen
- **SemVer** ab `v1.0.0`: MAJOR = Bruch von Oberfläche, `config.toml`-Schlüsseln, CSV-Schemata oder Ablageorten· MINOR = neue Funktionen, additiv· PATCH = Fixes.
- **Keep a Changelog**: `Unreleased` oben, Kategorien `Added / Changed / Deprecated / Removed / Fixed / Security`. Breaking Changes beginnen unter `Changed` mit „BREAKING“ und verweisen auf den Migrationsabschnitt im README.
- **Arbeitsweise**: erst CI + Tests als Netz, dann umbauen. Größere Umbenennungen als eigener Commit (`git mv`), damit `git log --follow` sie mitmacht.
- **Definition of Done** (gilt für jedes Paket): Tests grün, Coverage nicht gesunken, `CHANGELOG.md` ergänzt, README-Baum aktualisiert, `install.sh` auf frischem Clone **und** auf Bestandsinstallation geprüft.

Legende: `[ ]` offen · `[x]` erledigt · `(S)`/`(M)`/`(L)` Aufwand

---

## ToDo
- [ ] GebüH-Dialoge werfen aktuell Fehler (Honorar geht)

## v1.3.0 – Struktur & Wartbarkeit (M)
Ziel: Pfade und Schnittstellen aufräumen, Wartbarkeit verbessern, ohne das Nutzerverhalten anzufassen.  
Minor: Kein Bruch; Repo-intern und Feldvalidierung, Dateiformat unverändert (bis auf die csv-Anpassungen).

- [ ] `.core/` → `core/` (S)  
      Betroffen: `install.sh` (REQUIRED_FILES), `gebueh.sh`, `.desktop.example`, `tests/conftest.py`, `pyproject.toml` (Ruff/pytest/Coverage-Pfade), README-Baum
- [ ] `.templates/` → `templates/` (S) – Punkt-Präfixe nur noch für Tool-Generiertes
- [ ] `gebueh-cli.desktop` aus dem App-Ordner in das Mutterverzeichnis legen (S) *Vorgriff auf XDG.*  
      Hinweis: Die XDG-konforme Endstation ist `~/.local/share/applications/`, das kommt mit v2.0.0.
- [ ] `dialogs.py` (~1k Zeilen) in ein Paket `core/dialogs/` aufteilen (M)
      - [ ] je Datei: Rechnungsanlage, Patientenstamm, Status/Offene Posten, Katalog-Editor, Praxisdaten/Config
      - [ ] gemeinsame questionary-Bausteine in `_common.py` oder `ui.py`
      - [ ] Config-Schreibseite absichern: `config_bearbeiten` schreibt TOML von Hand und verliert dabei Kommentare und unbekannte Schlüssel (z. B. künftiges `[logging]`) → Feldliste als einzige Quelle oder `tomli_w` (M) – Schlüsselnamen und Format bleiben unverändert
      - [ ] akzentfarbe mit Validator und Normalisierung, Anzeige des Werts im Dialog
      - [x] Geschäftslogik aus den Dialogen nach `honorare.py` / `gebueh.py` verschieben – Dialoge rufen nur auf
      - [x] GiroCode-Erzeugung und `hex_to_rgb` an ihren fachlichen Ort (Rechnungs-Pipeline bzw. Template-Helfer) umziehen
      - [x] öffentliche Aufrufe unverändert (`rechnung.main` merkt nichts)
      - [x] GebuH-Positionauswahl-Helfer (`_katalog_waehlen`, `_ziffern_choices`, `_position_auswahl`, `_gebueh_positionen`) aus `rechnung_dialog.py` in `positionen.py` aufgeteilt
      - [x] Artefakt `plz_ort` entfernt (wurde nur berechnet, nie gespeichert) (S)
- [ ] die `csv`-Dateien (`patienten.csv` und `rechungen.csv`) konvertieren in `utf-8-sig`
- [ ] Portierung der `gebueh_core.json` und der `gebueh_analog.json` in `csv`-Dateien zur einfacheren Pflege (die Mechanik wie Ziffern-Ausschluss verbleibt im Haupt-Katalog `gebueh_1985.json`)
      - [ ] Liste an Standard-Ziffern für unterschiedliche Schwerpunkte (Osteopathie, Psychotherapie, TCM) geben, die automatisch eingetragen werden.
      - [ ] Modul zur Übertragung gewählter Ziffern (ob per Liste oder explizit angegeben) in die `gebueh_core` oder `gebueh_analog`.
- [x] `CHANGELOG.md` einführen, rückwirkend aus `git log` für 1.0.0–1.1.2 befüllen (S)
- [x] CI: `pytest` + `ruff` als Pflichtprüfung, Tag-Konvention `vX.Y.Z` (S)

**Abnahme:** Diff besteht überwiegend aus Umbenennungen, alle Tests unverändert grün, jeder Dialog einzeln testbar, `csv`-Dateien editierbar.

## v1.4.0 – Rechnungsausgabe bereinigen (S–M)
Ziel: die drei konkret anstehenden Ausgabeverbesserungen, jede für sich klein.

- [ ] Honorar-Rechnungen: Spalte **„Ziffer/Code“** und Angabe **"Patienten-ID"** weglassen (S)  
      GebüH-Rechnungen behalten sie, Honorar-Rechnungen nicht – Template-Abzweig in `vorlage.html`, Testfall ergänzen. Im Changelog unter `Changed` erwähnen.
- [ ] **Begrüßung personalisieren** (S)
      - [ ] neues optionales Feld in `patienten.csv` (z. B. `anrede`), additive Spaltenerweiterung – passt zum Append-Union-Mechanismus
      - [ ] Fallback auf die bisherige generische Grußformel, wenn leer
      - [ ] Template-Escaping berücksichtigen, Test in `test_rechnung_integration.py`
- [ ] **DOCX → ODT** umstellen (M)
      - [ ] Writer auf `odfpy` umstellen (neben `python-docx`, das nur per aktiver Anforderung ausgegeben wird), Formatierung an `vorlage.html` angleichen; PDF-Weg über WeasyPrint bleibt unberührt
      - [ ] suche nach einer Möglichkeit, die Rechnungsdaten zu muten (damit hier keine Diskrepanz zum gespeicherten PDF entsteht)
      - [ ] Entscheidung festhalten: DOCX nur noch als Option oder ganz raus – bei Wegfall unter `Changed` mit Hinweis aufführen
      - [ ] Alt-Dateien in `archiv/` bleiben gültig, keine Migration nötig
      - [ ] Docx wird `Deprecated`
- [ ] Grußformel personalisieren: aus `anrede`/`nachname` in patienten.csv (Feld existiert bereits), Fallback auf bisherigen Text (S)
- [ ] Spalte „Ziffer/Code“ nur bei GebüH: DOCX-Tabelle und vorlage.html, Honorar-Positionen (`code: "—"`) prüfen (S)
- [ ] Speicherung der pdf-Datei unter dem Namen `<nummer>_Name.orig.pdf`, damit Änderungen in exportierten PDFs sichtbar sind (S)

**Abnahme:** Beispielrechnungen (GebüH und Honorar) in LibreOffice geöffnet und stichprobenartig gegen das HTML-Original geprüft.

Alles weitere sind Kann-Entwicklungen, falls die Nutzerzahl `n = 1` überschreiten sollte.

---

## v1.5.0 – Logging & Diagnose (M)
- [ ] `logging` aus der Standardbibliothek, Wurzel-Logger, Konfiguration in `config.toml` unter `[logging]` (`level`, optional Datei) (M)
- [ ] Rotation (`RotatingFileHandler`), Schreibfehler brechen die App nicht ab (Fallback stderr)
- [ ] Logdatei an neuem Ort (`~/.local/state/gebueh-cli/`) – additiv, damit bereits ein Testlauf der späteren Pfad-Auflösung
- [ ] **Keine Patientendaten ins Log** (Namen, Diagnosen, Beträge, IBAN): zentrale Logger-Hülle, Rechnungsnummern und Fehlerkontext genügen (M)

**Abnahme:** ein Fehlerfall erzeugt einen Log-Eintrag mit Traceback, ohne personenbezogene Angaben.

## v1.6.0 – Auswertungen (M)
Setzt v1.2.0 voraus (Dialogpaket), nutzt `reports.py` und `storage`.  
<!-- Könnte auf 2.1 verschoben werden. -->

- [ ] Auswertung über `rechnungen.csv`: Umsatz je Monat/Jahr, GebüH vs. Honorar, Zahlungsstatus, offene Summe je Patient (Felder sind vorhanden) (S)
- [ ] eigener Dialog im Paket `core/dialogs/`, Menüpunkt im Hauptmenü (S)
- [ ] optionaler CSV-Export der Auswertung (Excel-sicher wie Steuer-Export) (S)
- [ ] nur lesende Zugriffe, keine Änderung an Bestandsdaten (S)

---

## v2.0.0 – XDG-Trennung & Migration (L) · BREAKING
Der einzige echte Bruch: `config.toml`, `data/`, `archiv/` wandern.
Deshalb eine eigene Major-Version mit ausführlicher Release-Note.

- [ ] zentrales `paths.py` (oder Funktionen in `storage`), Auflösung über `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME` mit Standardwerten (M)
      - Code read-only, getrennt von Nutzerdaten (z. B. `~/.local/share/gebueh-cli/`)
      - Konfiguration: `~/.config/gebueh-cli/config.toml`
      - Daten + `archiv/`: `~/.local/share/gebueh-cli/`
      - Logs, Backups: `~/.local/state/gebueh-cli/`
- [ ] `install.sh` zweigleisig: installieren/aktualisieren/deinstallieren **und** migrieren (M–L)
- [ ] Migration: altes Layout erkennen → Bestätigung → Backup-ZIP (vorhandenen Mechanismus nutzen) → kopieren, erst nach erfolgreichem Start entfernen → Konfliktmeldung, wenn beide Orte Dateien haben → idempotent (L)
- [ ] `.desktop` verweist auf den Installationsort; Installation nach `~/.local/share/applications/` (S)
- [ ] `hex_to_rgb…`/Farb- und Logopfade aus `config.toml` über `paths.py` auflösen (S)
- [ ] README: Abschnitt „Wo liegen meine Daten?“ mit allen Pfaden und „Upgrade von 1.x“ (S)
- [ ] Deinstallation lässt Nutzerdaten standardmäßig stehen (S)
- [ ] Docx wird entgültig abgeschaltet (S)

**Abnahme:** frische Installation legt ausschließlich XDG-Pfade an

+ Bestandsinstallation migriert verlustfrei und zweimal hintereinander ohne Nebenwirkung
+ Backup vorhanden.

---

## Backlog
### Komfort & Validierung (M)
Baut auf `paths.py` (v2.0) und der gewonnenen Übersicht auf.

- [ ] **Logo-Auswahl grafisch** (M):  
      Dateidialog bzw. Auswahl aus einem Logo-Ordner unter XDG-Daten, Vorschau in der Terminal-/kdialog-Umgebung
- [ ] **Steuernummer formatprüfen** (M):  
      Hinweis analog zur IBAN-Prüfung. Achtung: Die Steuernummer hat keine bundesweit einheitliche Prüfziffer – nur Format-/Plausibilitätswarnung, kein harter Block
- [ ] **Format-Vorschau Rechnungsnummer** (S):  
      Präfix + nächste Nummer vor der Rechnungsanlage anzeigen, ohne den Nummernkreis zu verbrauchen
- [ ] **Visualisierung der statistischen Daten** (M):  
      Stelle die statistisch erhobenen Daten dar. Zweck: Identifizierung von Schwachstellen der eigenen Abläufe.  
      Konkretere Ideen tba.

### Dokumentation im Betrieb (M)
- [ ] README überarbeiten (Installation, täglicher Ablauf, Datenpfade, FAQ) (M)
- [ ] Hilfe aus der Anwendung heraus abrufbar, offline (S–M)
      - [ ] Hilfe-Ansicht im TUI-Menü und als Desktop-Eintrag
      - [ ] Kurzreferenz zu GebüH-Plausibilität, Analogziffern, Honoraren
- [ ] optional: Man-Page aus derselben Quelle erzeugen (S)

### misc
- [ ] echtes Python-Paket:  
      `pyproject.toml` mit Build-Backend und Konsolen-Entry-Point `gebueh-cli`, Installation via `pipx` (M)
- [ ] Ordner-basierte App innerhalb eines (verschlüsselbaren) Containers?
- [ ] Packen/Entpacken einer Praxis-Sicherung aus der Anwendung heraus (M)
- [ ] Prüfung der Schreibbarkeit wichtiger Pfade beim Start (S)
