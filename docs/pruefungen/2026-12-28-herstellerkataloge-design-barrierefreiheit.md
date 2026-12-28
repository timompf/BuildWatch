# Herstellerkataloge und linke Leiste: Prüfung von Design und Barrierefreiheit

Geprüft am 28.12.2026 an Bildschirmfotos hell und dunkel, 240 bis 470 px breite Leiste, Fenster 960 bis 1480 px, Tab-Reihenfolge und Namen im laufenden Programm, Kontraste gerechnet (WCAG 2.1 AA). Ein `DESIGN.md` gibt es nicht, Maßstab war der Abschnitt „Gestaltung“ der README. Nicht geprüft: Screenreader, Ziehen des Griffs unter echtem Wayland.

**Gut:** gleicher Aufbau wie bei Axis, alle Hersteller ohne Aufklappen sichtbar, Textkontrast ab 4,6:1, Ränder der Herstellerknöpfe ab 3,2:1.

## Design

| Schwere | Fund | Behoben durch |
|---|---|---|
| P1 | Filterseite „Merkmale“ zu niedrig, Knöpfe halb abgeschnitten | jede Seite so hoch wie ihr Inhalt (`FilterList._fit_sheets`) |
| P2 | Zweite Zeile nannte die Bauart doppelt („Magnetkontakt, Öffnung, Magnetkontakt, weiß“) | Bauart entfällt, wenn die Beschreibung sie nennt |
| P2 | Reiter „Allgemein“ bei schmaler Leiste abgeschnitten | kleinere Reserve für die Trefferzahl |
| P2 | Trefferzahl nur bei kurzen Herstellernamen | Zahl bei allen oder bei keinem, im Hinweis immer |
| P2 | „×“ zum Entfernen fiel bei langen Filternamen weg | bleibt immer stehen |
| P3 | Sortierung „Axis-Reihenfolge“ abgeschnitten | „Katalog“ |
| P3 | Modellwahl zeigte einen einzelnen Reiter | ohne Reiter, wenn es nur eine Filterseite gibt |

## Barrierefreiheit

| Schwere | WCAG | Fund | Behoben durch |
|---|---|---|---|
| mittel | 2.4.3 | Tab führte auf „Axis“, auch wenn ein anderer Hersteller gewählt war | ein Halt auf dem gewählten Hersteller, Pfeiltasten wechseln |
| mittel | 2.4.3 | Modellwahl: Tab kam vor der Liste zu den Filtern | Reihenfolge wie auf dem Bildschirm |
| mittel | 2.1.1 | Breite sonst nur mit der Maus | Griff mit Tab erreichbar: Pfeiltasten, Pos1, Ende, Eingabetaste |
| leicht | 4.1.2 | Reiterleiste links ohne Namen, VdS-Klassen hießen nur „A“, „B“, „C“ | Namen ergänzt |
