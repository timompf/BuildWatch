# Handhabung und Ablauf: Umsetzungsplan

> Umsetzung nach superpowers:executing-plans, Aufgabe für Aufgabe, Test zuerst.

**Ziel:** Weniger Wege und weniger Rätsel bei der täglichen Planung. Auftrag Timon, 02.01.2027: „prüfe die gesamte oberfläche auf verbesserungen. wichtig sind mir handhabung und workflow.“

**Grundlage:** 1.5.0 samt PR 36 (1.6.0), 37 (Updates) und 38 (Strom). Stil, Raster und Farben bleiben, siehe README „Gestaltung“.

## Befunde

| Nr. | Schwere | Befund |
|---|---|---|
| 1 | schwer | „Bedienung“ (F1) ist ein Meldungsfenster mit 4528 px Höhe, der Knopf liegt außerhalb des Bildschirms |
| 2 | schwer | Mehrere Geräte gewählt: Die Felder zeigen Werte des ersten, Unterschiede sind nicht zu sehen. Rekorder, Switch und USV zusammen zeigen Rekorderfelder für alle |
| 3 | schwer | Nichts sagt, was als Nächstes zu tun ist. Offene Pflichtangaben stehen nur im Reiter „Auswertung“, Zonen dort sind nicht anklickbar |
| 4 | mittel | Die Legende verdeckt Plan und Geräte, auch nach „Ganzen Plan zeigen“ |
| 5 | mittel | Unter 860 px Planhöhe, also auch auf Full HD, haben die 15 Werkzeuge keine Namen |
| 6 | mittel | Beim Zeichnen lassen sich bekannte Maße nicht eintippen |
| 7 | mittel | Gleiche Angaben an vielen Geräten: nach jedem Gerät zurück in den Plan, das nächste anklicken, Feld wieder suchen |
| 8 | mittel | Ein schon verwendetes Modell muss für jedes weitere Gerät neu im Katalog gesucht werden |

## Wege

- **A Gezielt ausbauen (gewählt):** vorhandene Anordnung bleibt, jeder Befund bekommt eine kleine Lösung. Kein Umlernen, kaum Konflikte mit offenen PRs.
- **B Geführter Ablauf mit Schritten als Hauptnavigation:** klarer für Neulinge, aber Timon springt täglich zwischen Plan, Daten und Dokumenten. Verworfen.
- **C Neuer Aufbau mit Werkzeugen oben und Eigenschaften schwebend:** großer Umbau ohne belegten Nutzen. Verworfen.

## Rahmen

- Keine neuen Abhängigkeiten. Nichts verschiebt sich durch geänderte Werte (`tests/test_raster.py`).
- Jede Funktion steht in einem Menü und ist über F3 zu finden. Text ab 4,5:1 Kontrast.
- Texte auf Deutsch, Version und Veröffentlichung bleiben unverändert.

## Prüfschwerpunkte

- Gleichen Wert eintippen, den schon das erste Gerät hat: gilt trotzdem für alle.
- Tippen einer Länge ohne Maßstab oder ohne Mausbewegung: bricht nichts ab.
- Springen, wenn nichts, mehreres oder ein Gerät im Schrank gewählt ist.
- Verwendete Modelle nach Rückgängig, Projektwechsel und während einer Suche.
- Stand der Planung ohne Plan und bei Projekten ohne Kameras.

## Aufgaben

### 1 Bedienhilfe
Dateien: `ui/helpdialog.py` (neu), `window.py`, `tests/test_ablauf.py`.
- [x] `topics(html) -> list[tuple[str, str]]` zerlegt `HELP` in Titel und Text, ohne Verlust.
- [x] `HelpDialog(parent, html)`: Suche, Themenliste, Text. Nicht modal, damit man beim Lesen arbeiten kann. Höchstens 620 px hoch.

### 2 Unterschiedliche Werte
Dateien: `widgets.py` (`Form`, `Spin`, `IntSpin`), `inspector.py`.
- [x] Weichen die Ziele ab, zeigt das Feld „verschieden“, der Haken den Zwischenzustand. Eine Eingabe gilt für alle, auch der Wert des ersten.
- [x] Gerätefelder nur bei gleicher Art (`type`), Reichweite nennt das Gerät, zu dem sie gehört.

### 3 Stand der Planung
Dateien: `buildwatch/progress.py` (neu), `window.py`.
- [x] `steps(p) -> list[Step(title, done, text, link)]`: Plan, Maßstab, Geräte, Zonen, Angaben, Zuordnung. Oben in der Auswertung, Verweis führt an die Stelle.
- [x] Zonen in der Auswertung anklickbar. Statuszeile: „n zu klären“, Klick öffnet die Auswertung. „Kein Maßstab“ ist ein Knopf zum Anlegen.

### 4 Legende
Dateien: `canvas.py`, `window.py`.
- [x] Kopfzeile klappt zu und auf, gespeichert, auch im Menü „Ansicht“. `fit()` rückt den Plan in freien Raum neben oder über die Legende, ohne ihn zu verkleinern.

### 5 Werkzeugnamen
- [x] Name neben dem Symbol, solange der Plan breit genug bleibt, sonst nur Symbole.

### 6 Länge eintippen
Dateien: `canvas.py`.
- [x] Beim Zeichnen Ziffern und Komma tippen, Eingabetaste setzt den Punkt in Blickrichtung der Maus mit genau dieser Länge. Rücktaste kürzt, Esc verwirft.

### 7 Gerät zu Gerät
Dateien: `inspector.py`, `window.py`.
- [x] `step_device(1|-1)`: F8 und Umschalt+F8, Knöpfe neben dem Titel. Gleiche Art, Reihenfolge nach Kennzeichen, auch über Pläne. Das aktive Feld bleibt aktiv.

### 8 Im Projekt verwendet
Dateien: `devices.py`, `window.py`.
- [x] Gruppe oben unter „Allgemein“: jedes Modell des Projekts einmal, Klick setzt ein weiteres.

### 9 Abschluss
- [x] README, Hilfe, alle Tests, Design-Kritik, Design-Review, Barrierefreiheit, Bericht unter `docs/pruefungen/`.
