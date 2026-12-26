# BuildWatch: Umsetzungsplan

**Ziel:** Linux-Programm (Flatpak), das Videoanlagen auf Grundrissen, Luftbildern und Kartenausschnitten plant und Sichtbereiche maßstäblich zeigt.

**Aufbau:** Rechenkern ohne Oberfläche (`model`, `optics`, `coverage`, `calc`, `detect`, `store`), darüber eine Qt-Oberfläche (`ui/`). Gerätetypen stehen in einem Datenkatalog. Neue Gewerke kommen als Katalogeinträge dazu, nicht als Sonderfälle im Code.

**Technik:** Python 3.13, PySide6 (Qt 6), shapely (Geometrie), OpenCV und Tesseract (Maßstabserkennung), pypdfium2 (PDF). Flatpak auf `org.freedesktop.Platform//25.08`.

**Grundlage:** Auftrag von Timon vom 26.12.2026. Die Umsetzung über Nacht ist darin beauftragt.

## Feste Vorgaben

- Oberfläche auf Deutsch, Dezimalkomma, Meter.
- Pläne funktionieren vollständig offline. Netzwerk nur für Kartensuche und Kartenbilder, wenn der Mensch sie öffnet.
- Positionen in Bildpixeln, Höhen und Längen in Metern, `Sheet.m_per_px` verbindet beides. Eine Maßstabskorrektur verschiebt also nie ein Gerät im Bild.
- Ein erkannter Maßstab ist ein Vorschlag mit Begründung. Der Mensch bestätigt ihn.
- Stufen: EN 62676-4 (DORI: 25 / 62,5 / 125 / 250 px/m) und IEC 62676-4:2025 (20 / 40 / 80 / 125 / 250 / 500 / 1500 px/m), umschaltbar.
- Projektdatei `.buildwatch` ist ein ZIP mit `projekt.json` und den Planbildern.

## Funktionsumfang

| Bereich | Funktionen |
|---|---|
| Plan | PNG, JPG, WebP, TIFF, BMP, PDF; Einfügen aus der Zwischenablage; Drag-and-drop; mehrere Pläne je Projekt; Plan abblenden |
| Karte | Adresssuche, OpenStreetMap, basemap.de, amtliche Luftbilder aller Bundesländer, Maßstab direkt aus der Karte, Gebäudeumrisse übernehmen |
| Maßstab | Erkennung aus Kartenmaßstab, Maßketten, PDF-Maßstab; Maps-Link; Referenzstrecke von Hand |
| Kamera | Auflösung, Sensor, Brennweite ↔ Öffnungswinkel, Ausrichtung, Neigung (auch automatisch), Montagehöhe, IR-Reichweite, Schwenkbereich |
| Produkte | Axis-Katalog mit Suche; Modell setzt Auflösung, Brennweite, Winkel, Leistung; weitere Hersteller als Datei |
| Sichtbereich | Qualitätsstufen, toter Winkel unter der Kamera, Verdeckung mit Höhen, Tag/Nacht |
| Umgebung | Wände, Glas, Hecken/Zäune; Wände aus dem Grundriss übernehmen |
| Zonen | Überwachungszonen mit Mindeststufe und Deckungsgrad; Privatbereiche mit Warnung oder Maskierung |
| Technik | Kabelwege mit Länge und Reserve, Speicherbedarf, Bandbreite, PoE-Leistung |
| Ausgabe | PDF mit Plankopf, Legende und Geräteliste; PNG; CSV |
| Weitere Gewerke | Bewegungsmelder mit Erfassungsbereich, Kontakte, Sirenen, Rauchmelder, Zutritt, Netzwerk |

## Prüfschwerpunkte

1. Kein Maßstab gesetzt: Gerät lässt sich platzieren, Sichtbereich fehlt mit klarem Hinweis, kein Absturz.
2. Kamera sitzt auf oder in einer Wandlinie: sie sieht in Blickrichtung frei.
3. Kamera tiefer als die Bewertungshöhe: Bereich stimmt, keine negative Entfernung.
4. Beschädigte oder fremde Projektdatei: Fehlermeldung, offenes Projekt bleibt erhalten.
5. Sehr großes Bild (> 100 Mio. Pixel) oder mehrseitige PDF: Seitenwahl, begrenzte Auflösung.

## Aufgaben

Jede Aufgabe: Test schreiben, scheitern sehen, umsetzen, `pytest -q` grün, committen.

### 1. Optik (`optics.py`)
- `hfov_from_focal(focal_mm, sensor_w_mm) -> float`, `focal_from_hfov(hfov, sensor_w_mm) -> float`
- `vfov(hfov, res_w, res_h, lens) -> float`, `density(res_w, hfov, dist_m, lens) -> float`, `distance_for(px_per_m, res_w, hfov, lens) -> float`
- `vertical_limits(h, t, tilt, vfov) -> (near, far) | None`, `auto_tilt(h, t, vfov, reach) -> float`
- Test: 2688 px, 90° ergibt bei 10 m genau 134,4 px/m. `distance_for` ist die Umkehrung.

### 2. Modell, Katalog, Datei (`model.py`, `catalog.py`, `store.py`)
- Dataclasses `Project, Sheet, Device, Obstacle, Zone, Cable, Note`; `to_dict` / `from_dict`
- `store.save(project, path)`, `store.load(path) -> Project`, Fehler als `StoreError`
- Test: Speichern und Laden ergibt gleiches Projekt samt Bild. Abgeschnittene Datei ergibt `StoreError`.

### 3. Sichtbereich (`coverage.py`)
- `compute(sheet, device, settings) -> Coverage(visible, bands, swivel)` in Metern
- `analyse_zones(sheet, coverages, settings) -> list[ZoneResult]`
- Schatten hinter Hindernis der Höhe h, Kamera H, Bewertungshöhe t (H > t): von d bis d·(H−t)/(H−h), bei h ≥ H unbegrenzt.
- Test: Wand 3 m sperrt alles dahinter; Hecke 2 m bei H=4, t=1,6 sperrt von 5 m bis 6 m.

### 4. Kennzahlen (`calc.py`)
- `cable_length(sheet, cable)`, `bitrate_mbit(device)`, `summary(project) -> Summary`

### 5. Maßstab (`scale.py`, `detect.py`)
- `parse_maps_url(text, image_height) -> float | None`, `detect(image, pdf_scale) -> list[Candidate]`
- `detect_walls(image, m_per_px) -> list[polygon]`
- Test mit gezeichneten Vorlagen: Kartenbalken hell und dunkel, Maßketten in m und cm, leeres Bild ohne Treffer. Abweichung höchstens 2 %.

### 6. Import (`importer.py`), Ausgabe (`report.py`)

### 7. Oberfläche (`ui/`)
- `canvas.py` Zeichenfläche und Werkzeuge, `items.py` Symbole und Griffe, `inspector.py` Eigenschaften, `mapdialog.py` Karte mit Adresssuche, `window.py` Fenster, `theme.py` Gestaltung
- Rückgängig/Wiederholen über Zustandskopien, automatische Sicherung alle 60 s
- Test mit pytest-qt: platzieren, drehen, rückgängig, speichern, exportieren. Danach Sichtprüfung per Bildschirmfoto.

### 8. Flatpak
- Manifest, Desktop-Datei, MetaInfo, Symbol, MIME-Typ, Bundle mit `--runtime-repo` für Flathub
- Prüfung: Installation und Start in der echten Laufzeitumgebung

## Änderungen nach Rückmeldung vom 26.12.2026

- Name: BuildWatch statt des ersten Vorschlags. Anzeigename, Kennung und Version stehen in `buildwatch/__init__.py`.
- Kameravorschau entfällt.
- Karte mit Adresssuche kommt dazu (`geo.py`, `ui/mapdialog.py`). Google Maps und Apple Karten sind ausgenommen, weil ihre Bedingungen das Speichern und Weiterverarbeiten der Kartenbilder verbieten. Screenshots lassen sich weiterhin laden.
- Axis-Katalog: `data/axis.txt`, abgeglichen mit den Datenblättern (26.12.2026).
- Gebäudeumrisse: zweiter Overpass-Dienst als Ersatz. Kartenbilder über HTTP/1.1, weil Landesdienste viele gleichzeitige HTTP/2-Anfragen abweisen.
- Paketbau ohne `flatpak-builder`: `flatpak/build.sh` baut aus fertigen Python-Paketen.
