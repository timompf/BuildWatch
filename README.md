# BuildWatch

Planung von Videoanlagen und weiterer Sicherheitstechnik auf Grundrissen, Luftbildern und Karten.

## Installieren

```
flatpak install --user BuildWatch.flatpak
flatpak run io.github.timompf.BuildWatch
```

Die Laufzeit `org.freedesktop.Platform//25.08` holt Flatpak dabei von Flathub.

Neue Fassungen meldet BuildWatch selbst und lädt nur signierte Pakete. Nach deiner Bestätigung installiert es sie und startet neu. Unter Linux ist dafür einmal ein Befehl im Terminal nötig, BuildWatch nennt ihn beim ersten Update. Abschalten: „Hilfe“, „Nach Updates suchen“.

### Windows

`BuildWatch.msi` doppelklicken (Windows 10 oder 11, 64 Bit). Eine neue Fassung ersetzt die alte. Das Paket ist nicht signiert, SmartScreen fragt daher nach.

### Android

**[BuildWatch-Vor-Ort.apk herunterladen](https://github.com/timompf/BuildWatch/raw/main/app/BuildWatch-Vor-Ort.apk)** (Android 10 und neuer), auf dem Gerät öffnen und die Installation aus unbekannter Quelle erlauben.

**BuildWatch Vor Ort** zeichnet beim Kunden Notizen, Gebäude und Zonen in dieselben Projektdateien: [app/README.md](app/README.md).

## Ablauf

1. Bild, PDF, DXF oder DWG öffnen, aus der Zwischenablage einfügen oder über **Karte** ein Haus suchen.
2. Erkannten Maßstab prüfen und übernehmen, sonst eine bekannte Strecke anlegen.
3. Gerät aus „Allgemein“ setzen oder unter **Kataloge** ein Modell von Axis, Hekatron, Esser, Hertek, Notifier, Telenot oder Honeywell wählen, am Griff drehen.
   Mehrere Sensoren: Nummer am Gerät anklicken oder ziehen, dann gelten Ausrichtung, Zoom und Neigung nur für diesen Sensor.
   Die Leiste links lässt sich an ihrem rechten Rand breiter und schmaler ziehen. Schon verwendete Modelle stehen dort oben.
4. Wände, Hecken, Bäume, Gegenstände und Zonen einzeichnen. Kabel ziehen (K): Geräte nacheinander anklicken.
   Genaue Längen: Richtung zeigen, Meter tippen, Eingabetaste.
   Switch, Rekorder oder USV auf einen Netzwerkschrank ziehen baut sie ein, im Plan bleibt nur der Schrank.
   Innenraum, Etage, Balkon oder Dach: **+ Geschoss** über dem Plan. Jedes Geschoss hat eigene Geräte, Wände und Zonen.
   Was auf mehreren gilt, nur einmal zeichnen und in den Eigenschaften unter „Gilt auch für“ anhaken.
   Liegt etwas übereinander: noch einmal klicken wählt das nächste darunter. Im Reiter **Ebenen** lässt sich alles suchen, sperren und ausblenden.
   Gezeichnetes anpassen: anklicken, Quadrate ziehen, mit dem Plus auf einer Seite neue Punkte setzen, Entf löscht den gewählten Punkt.
   Zonen der Sichtbereiche ausblenden: in der Legende anklicken, Rechtsklick blendet alles ab dieser Zone aus.
   Unter jeder Zone steht dort, was in ihr zu erkennen ist, ebenso in der PDF.
   Gebäude in einer Überwachungszone lassen sich in deren Eigenschaften einzeln von der Fläche abziehen.
   **Luftbild** (S) wechselt bei Plänen aus der Karte zwischen Luftbild und Karte, auch nachträglich. PDF und Dokumente folgen.
5. Je Kamera Aufgabe, Zweck, Zielstufe und Anschluss eintragen. F8 springt zum nächsten Gerät derselben Art.
   Unter **Auswertung** steht der Stand der Planung, ein Klick führt zum nächsten offenen Schritt. Die Statuszeile zählt, was zu klären ist.
   Mehrere Geräte zusammen ändern: Unterschiedliche Werte zeigen „verschieden“, eine Eingabe gilt für alle.
   **Geräte neu nummerieren** (Strg+Umschalt+N) vergibt fortlaufende Kennzeichen. Doppelte stehen im Plan rot und in der Statuszeile.
   Rekorder gesetzt: **Mit Kameras abgleichen** (rechts am Rekorder oder Menü „Projekt“) zeigt, wie viele Kameras in welcher Auflösung und Bildrate laufen.
6. **Dokumente** öffnen: Angaben ergänzen, Wahlpunkte ab- oder zuwählen, als PDF oder ODT ausgeben.
7. **PDF ausgeben** (Strg+P): je Geschoss und Planart (Gesamt, Kameras, Zonen, Kabel, Montage, Alarm) ein Blatt, mit Vorschau.
   Papier A4 bis A0, Hoch- oder Querformat, fester Maßstab notfalls auf mehrere Blätter verteilt, dazu Blattverzeichnis und Listen.
   Wahlweise eine PDF, eine PDF je Blatt oder ein PNG je Blatt. Listen gibt es auch als CSV.
8. **Strangschema** (Menü Datei): Blockschaltbild aus den Kabeln, mit Ringen, Stichen und Abzweigen. Als PDF oder als Datei für das Prüfbuch.

## Dokumente

- Regeln, Nutzungsarten und Quellen zum Hinweisschild: `buildwatch/signs.py`, mit Prüfdatum `STAND`. Bei neuen Vorgaben der Aufsicht dort ändern.
- Aufbau aller Dokumente: `buildwatch/docs/forms.py`. `must=True` steht immer im Dokument und lässt sich nicht abwählen.
- Inhalte aus der Planung: `buildwatch/docs/auto.py`. Zusammenstellung ohne Wiederholungen: `docs/engine.py`. Seiten: `ui/pages.py`. Fenster: `ui/docwindow.py`.
- Gleiche Schlüssel sind dieselbe Angabe. Sie wird einmal eingegeben und in der Gesamtdokumentation einmal gedruckt.
- Rechtliche Texte sind Arbeitshilfen und ersetzen keine Rechtsberatung. Der Wortlaut der DIN EN IEC 62676-4 lag bei der Entwicklung nicht vor, nur öffentliche Zusammenfassungen.

## Entwickeln

- Start: `python -m buildwatch` (Pakete aus `flatpak/requirements.txt`)
- Tests: `pytest -n4 -q` (zusätzlich `pytest-qt`, `pytest-xdist`, `pytest-timeout`)
- Paket: `PYTHON=python3.13 flatpak/build.sh`, danach installieren und `flatpak/pruefen.sh` laufen lassen. Das prüft in der echten Laufzeit, ob alle Bibliotheken und Module laden.
- Windows: `PYTHON=python3.13 windows/build.sh` baut unter Linux `BuildWatch.msi`, mit denselben Paketversionen. `windows/pakete.py check` prüft dabei, ob jede verlangte DLL beiliegt. Das ersetzt keinen Start unter echtem Windows.
- Veröffentlichen: Version in `buildwatch/__init__.py` und in der metainfo-Datei erhöhen, `docs/releases/<Version>.md` schreiben, bei GitHub Actions „Release“ mit „veroeffentlichen“ starten. Der Ablauf baut und prüft Flatpak und MSI aus demselben Stand.
- Updates: `buildwatch/updates.py` liest die neueste Veröffentlichung bei GitHub, `ui/updatedialog.py` lädt und prüft.
  - Angeboten wird nur, was signiert ist. Der Ablauf „Release“ legt `SHA256SUMS.sig` dazu. Fehlt ihm der Schlüssel, warnt er, dann `./signieren.sh <Version>` ausführen.
  - Zwei Schlüssel, beide öffentlichen Teile in `KEYS`: einer als Secret `SIGNATUR` in der GitHub-Umgebung `signatur`, nur für Abläufe auf `main` (`./signieren.sh github`), und Timons eigener als Reserve, nur auf Timons Rechner. Nie ins Repo. Wer auf `main` schreiben darf, kann damit Updates signieren, das hat Timon am 29.12.2026 so entschieden.
  - Passt der Schlüssel bei GitHub? Ablauf „Signatur prüfen“ auf `main` starten, er veröffentlicht nichts.
  - Flatpak: `ui/portal.py` bittet das System um das Update (Portal `org.freedesktop.portal.Flatpak`), die Sandbox bleibt zu. Flatpak holt es aus der GPG-signierten Quelle auf GitHub Pages, die der Ablauf „Release“ mit `flatpak/quelle.sh` baut.
  - Quelle einmalig einrichten: `./signieren.sh flatpak`, den öffentlichen Teil nach `buildwatch/data/flatpak.asc`. Ohne diese Datei lädt BuildWatch das Paket und nennt den Befehl. Den Schlüssel später nicht tauschen, sonst nehmen vorhandene Installationen keine Updates an.
  - Die Adresse der Quelle nie ins Paket schreiben (`--repo-url`): Über eine ältere Installation gelegt, prüft Flatpak die Signaturen dann nicht. Der Befehl im Programm trägt Adresse und Schlüssel zusammen ein.
  - Neuer Schlüssel: Die erste Fassung, die ihn kennt, muss noch mit einem alten signiert werden (`./signieren.sh <Version>`), sonst nehmen ältere Fassungen sie nicht an.
  - Die Pakete müssen `BuildWatch-<Version>.flatpak` und `BuildWatch-<Version>.msi` heißen, der Tag `v<Version>`. So legt der Ablauf „Release“ sie an.
  - Unter Windows installiert das Programm selbst. Das Flatpak bleibt in der Sandbox und zeigt den Befehl. `org.freedesktop.Flatpak` nicht freigeben: Ein Fehler beim Lesen fremder PDF- oder DWG-Dateien dürfte sonst beliebige Befehle ausführen.
- Abläufe bei GitHub nennen fremde Actions mit fester Prüfsumme statt Versionsnummer und haben nur Leserechte, bis auf das Veröffentlichen.
- Produkte: `buildwatch/data/axis.txt`, eine Zeile je Variante. `?` heißt: IR-Reichweite unbekannt.
- Rekorder und Switches: `buildwatch/data/axis-technik.txt`. Zubehör: `buildwatch/data/axis-zubehoer.txt`.
- Abgleich von Kameras und Rekorder: `buildwatch/capacity.py` rechnet, `ui/capacitydialog.py` zeigt es, `docs/auto.py` druckt es. Codecs und Anzeige je Rekorder: `buildwatch/data/axis-rekorder.txt`, Bildraten je Kamera bei 50 Hz mit und ohne WDR: `buildwatch/data/axis-bildraten.txt`. Jeder neue Rekorder und jede neue Kamera braucht dort eine Zeile, Tests prüfen das. Die Datenrate je Kamera steht in keinem Datenblatt: Eintrag an der Kamera, sonst Richtwert (`calc.CODECS`).
- Brand und Einbruch: Bauarten in `catalog.py` (`_alarm`, mit BHE-Kürzel in `symbol`), Modelle von Hekatron, Esser, Hertek, Notifier, Telenot und Honeywell in `buildwatch/data/melder.txt`, gelesen von `buildwatch/alarm.py`. Ein weiterer Hersteller braucht Zeilen dort und einen Eintrag in `alarm.MAKERS`, dann hat er seinen Katalog. Filtermerkmale stehen als Muster in `alarm.MARKS`. Quellen stehen im Kopf der Datei. Leere Felder heißen: nicht gefunden.
- Strom und Leitungen: `power.py` rechnet je Bus-System Strom, Länge, Teilnehmer, Spannung am letzten Gerät, Akku und PoE. Ringe werden mit einer Trennung an der Zentrale gerechnet. Angaben je Modell in `data/strom.txt`, Zentralen und Netzteile in `data/versorgung.txt`, Grenzen der Systeme in `data/bussysteme.txt`, jeweils mit Quelle. `?` heißt offen: Das Programm zeigt das an und rechnet nie still mit 0. Jedes neue Modell in `melder.txt` braucht dort eine Zeile, `tests/test_power.py` prüft das.
- DWG liest das eigenständige Programm `dwg2dxf` aus LibreDWG 0.13.3 (GPL-3.0-or-later). `flatpak/libredwg.sh` lädt den Quelltext und baut es.
- Technik je Modell (Schwenken, Neigen, Zoom, senkrechter Winkel, Bildrate, Ton, Leistung): `buildwatch/data/axis-datenblatt.txt`, aus den Axis-Datenblättern, Stand 27.12.2026. Der Kopf der Datei erklärt die Kürzel. Jedes neue Modell braucht dort eine Zeile, sonst schlägt der Test fehl.
- Sperren und Grenzen je Modell: `buildwatch/limits.py`. Fehlt eine Angabe oder ist ihr Nullpunkt unklar, sperrt BuildWatch nichts. Vorhandene Projekte behalten ihre Werte, bis jemand „An Datenblatt anpassen“ wählt.
- Mehrere Sensoren: `buildwatch/data/axis-sensoren.txt` sagt je Modell, was sich je Sensor einzeln einstellen lässt, mit Beleg. Ein Modell ohne Zeile lässt sich nur im Ganzen einstellen. Gespeichert wird in `Device.heads`, `head_hfov` und `head_tilt`. Rechnen und Ausgeben immer über `heads.views(d)`, das jeden Sensor als eigene Kamera liefert, ändern über `heads.Head`. Welcher Sensor gewählt ist, steht in `Doc.head`.
- Datenblatt im Programm: `buildwatch/ui/datasheet.py`, eigene Zusammenfassung mit Verweis auf axis.com. Keine Axis-PDFs oder Produktbilder ins Repo legen.
- Merkmale für Filter: `buildwatch/data/axis-merkmale.txt`, eine Zeile je Modell, bei Bedarf je Variante.
- Weitere Hersteller: Datei im selben Format ablegen und in `products.py` unter `FILES` eintragen.

- Geschosse: `buildwatch/floors.py` baut für jedes Geschoss die Umgebung, `coverage.py` rechnet damit wie bisher. Elemente tragen die Geschoss-ID in `floor`, leer ist die unterste Ebene. Neue Elementarten brauchen das Feld ebenfalls. Gilt ein Element auch für andere Geschosse, stehen deren IDs in `also`: Abfragen daher immer über `floors_of`. Zonen haben je Geschoss ein eigenes Ergebnis (`ZoneResult.floor`, `Sheet.zone_pairs`). Kameras offener Geschosse sehen auch auf tiefere: `floors.downward` liefert deren Umgebung mit Unterkanten (`Raised.base`), `Coverage.below` die Flächen je Geschoss.

- Ebenen: `buildwatch/layers.py` legt die eine Reihenfolge fest, nach der gezeichnet (`render.py`), angeklickt (`ui/picking.py`) und aufgelistet (`ui/layertree.py`) wird. Neue Elementarten dort eintragen. Ausgeblendetes und Gesperrtes steht als Schlüssel in `Sheet.hidden` und `Sheet.locked` und ändert nie die Berechnung. Dokumente zeichnen mit `Options(hidden=False)` immer alles. Verschieben und Löschen nur mit dem, was `Doc.free` übrig lässt.

- Karte und Luftbild: `Sheet.image` ist das geladene Bild, `alt_image` dieselbe Fläche in der anderen Ansicht, geholt von `mapdialog.AltFetch`. Wer den Plan zeichnet oder die Quelle nennt, nimmt `shown_image` und `shown_attribution`. Erkennung von Maßstab und Wänden bleibt bei `image`, nur dessen Pixel sind Planpixel. Fehlt `alt_image` in der Datei, etwa nach dem Bearbeiten in der Android-App, gilt das geladene Bild.

- PDF-Ausgabe: `buildwatch/plansets.py` kennt Planarten (`KINDS`), Papier und Aufteilung, `ui/report.py` zeichnet, `ui/printdialog.py` ist das Fenster. Eine neue Planart braucht einen Eintrag in `KINDS`, in `plansets.filled`, in `report.kind_options` und in `printdialog.SHORT`. Die Auswahl steht in `Project.prints`; Zeilen ohne Eintrag drucken den Gesamtplan, so sind neue Geschosse automatisch dabei.

- Netzwerkschrank: Eingebaute Geräte bleiben in `Sheet.devices` und tragen in `rack` die ID des Schranks. Ort und Geschoss übernimmt `Sheet.settle` vom Schrank, gezeichnet werden sie nicht (`render._shown`). Listen nennen den Schrank über `Sheet.place` oder `racks.labels`. Was hineinpasst, steht in `racks.FITS`.

- Strangschema: `buildwatch/strang.py` macht aus den Kabeln ein Bild im Datenmodell des Prüfbuchs, `buildwatch/blockbild.py` zeichnet es, `ui/strangdialog.py` ist das Fenster. Die Zeichnung ist Zeichen für Zeichen die des Prüfbuchs. `tests/data/blockschaltbild.json` hält dafür Prüfsummen, die dessen eigener Code erzeugt hat; Änderungen an der Zeichnung gehören deshalb in beide Programme. Neue Kabelarten in `catalog.CABLES` und `strang.CABLES` eintragen, neue Gerätearten bei den Rollen in `strang.py`.

- Zeichen für Brand und Einbruch: `buildwatch/data/symbole.json`, aus dem Prüfbuch und nach dem Prospekt „BHE-Zeichensymbole“ nachgezeichnet (`quelle`).

- Punkte gezeichneter Formen: `buildwatch/shapes.py` rechnet (Einfügen, Löschen, Seiten, Aussparungen), `Doc.point` hält den gewählten Punkt, `Canvas._point_handles` zeichnet die Griffe. Neue Elementarten mit `points` sind damit bearbeitbar, geschlossene in `shapes.closed` eintragen.

- Kennzeichen: `buildwatch/naming.py` findet doppelte und nummeriert neu, `ui/numberdialog.py` ist das Fenster mit Vorschau. Verweise zwischen Geräten laufen über IDs, ein neues Kennzeichen bricht sie nicht. Neue Gerätearten zählen je Kürzel (`DeviceType.prefix`) von selbst mit.

- Notizen: `buildwatch/notes.py` nummeriert und kennt die Ausgabearten. Eine `Note` mit `numbered` ist eine Notiz, sonst eine Beschriftung.
- Bemerkungen zum Zubehör: `Device.accessory_notes`, Text über `accessory_texts()`. Sie stehen nur in internen Unterlagen (Montageliste), nicht in denen für Kunden.

## Gestaltung

- **Festes Raster:** Geänderte Werte verschieben nichts, `tests/test_raster.py` prüft das. Dafür gilt:
  - Veränderlicher Text kommt in einen `Slot` mit fester Zeilenzahl, das Wichtigste zuerst. Zu langer Text endet mit „…“ und steht ganz im Hinweis.
  - Knöpfe stehen in gleich breiten Spalten (`cells`, `Raster`), Reiter mit Zahlen in `Tabs`. Nichts bricht um.
  - Was gerade nicht gilt, wird gesperrt statt ausgeblendet. Muss es verschwinden, hält `keep_space` den Platz frei.
  - Rollbalken über `fixed_scroll`. Zustände ändern Farbe und Fläche, nie Schriftstärke oder Rand.
- Höhen: Unter jedem Höhenfeld steht der Bezug (`Inspector._height_hint`), in Dokumenten schreibt ihn `floors.height_text`. Neue Höhenfelder bitte auch.
- Farben, Abstände (4, 8, 12, 16) und Rundungen (5, Karten 8) stehen nur in `buildwatch/ui/theme.py`.
- Obere Leiste: Projekt und Ansicht. Leiste über dem Plan: Geschosse. Spalte am Plan: Zeichenwerkzeuge. Links: Geräte und Katalog. Rechts: Eigenschaften (Auswahl oder Plan), Projekt, Ebenen, Auswertung.
- Erreichbarkeit, `tests/test_bedienung.py` prüft das:
  - Jede Funktion steht in einem Menü. Dort findet sie auch „Funktion suchen“ (F3, `ui/finder.py`), Stichwörter kommen in die Eigenschaft `words`.
  - Was für das ganze Projekt gilt, steht im Reiter „Projekt“ (`inspector.ProjectPage`). Neue Abschnitte in `SECTIONS` eintragen, das ergibt den Menüpunkt.
  - Einstellungen des Programms: `MainWindow._choice`. Sie erscheinen im Menü „Ansicht“ und unter „Einstellungen“.
  - Zeichnen geht auch mit Pfeiltasten und Eingabetaste (`Canvas._key`). Neue Werkzeuge gehören in `Canvas._use_tool`, dann gilt es für sie mit.
  - Text hat mindestens 4,5:1 Kontrast, Ränder von Eingabefeldern (`edge`) 3:1. Der Fokus ist immer zu sehen.
- Ablauf, `tests/test_ablauf.py` prüft das:
  - Schritte der Planung stehen in `progress.steps`. Ihre Verweise führt `MainWindow.follow` aus.
  - Mehrfachauswahl: Formularfelder zeigen Abweichungen selbst als „verschieden“ (`Form.mixed`). Nie still den Wert des ersten Elements zeigen.
  - Hilfetexte stehen in `window.HELP`, ein Absatz je Thema mit fetter Überschrift. `ui/helpdialog.py` macht daraus Liste und Suche.
  - Schwebende Flächen im Plan lassen sich zuklappen, „Ganzer Plan“ hält den Plan daneben frei (`Canvas.fit`).
- Menüs mit Haken sind ein `CheckMenu`: Sie bleiben beim An- und Abwählen offen.
- Seltene Angaben kommen in einen `Fold` mit Eckwerten in der Titelzeile, neue Ausgaben ins Menü Datei.
- Schlagwörter der Katalogsuche: `products.keywords`. Filter nach Winkel und Zonen: `products.aim`. Gemerkt werden Filter je Ort in den Einstellungen unter `katalog/`.
- Herstellerkataloge: `ui/filterlist.py` ist der gemeinsame Aufbau, `ui/catalogview.py` der Katalog von Axis, `ui/makerview.py` die übrigen und die Wahl des Herstellers, `ui/makersheet.py` deren Datenblatt. Modelle stehen nur in den Katalogen, unter „Allgemein“ nur Bauarten.
- Breite der linken Leiste: `DevicePanel.set_width`, gezogen am `widgets.Grip`, gemerkt unter `ansicht/katalogbreite`. Der Plan behält `DevicePanel.PLAN`.
- Filterauswahl und Sortierung bei Axis: `buildwatch/ui/catalogview.py`. Drei Seiten (Modell, Bild und Reichweite, Ausstattung), gesetzte Filter stehen als Schilder über der Liste. Jedes Eingabefeld hat ein `FieldReset` („×“ im Feld), neue Felder bitte auch. Sortierungen stehen in `SORTS`. Die Kurzbeschreibung beginnt immer mit der Bauform (`facts`).
- Vorschlag zur geplanten Kameraart: `products.SUGGEST`. Neue Kameraarten dort eintragen.
- Produktlinien M, P, Q, V: `products.LINES`, nach dem „Product naming structure guide“ von Axis. Axis veröffentlicht keine aktuellen Preiskategorien, BuildWatch leitet deshalb keine ab.
- Erklärungen der Zonen stehen bei den Stufen in `buildwatch/catalog.py`: `hint` in der Legende von Plan und PDF, `more` im Hinweis und in der Hilfe.
- Ausgeblendete Zonen der Sichtbereiche stehen in `Settings.hidden_levels` (px/m) und gelten für jede Zeichnung. Berechnung und Auswertung lesen das Feld nicht. Wer Sichtbereiche zeichnet, nimmt `Coverage.without`.
