# Programm 1.4.2: Prüfung von Bedienung und Barrierefreiheit

Geprüft am 28.12.2026 gegen WCAG 2.1 AA: Hauptfenster hell und dunkel, 960 bis 1480 px breit, Karte, Dokumente, Tab-Reihenfolge, Namen der Bedienelemente, Kontraste. Nicht geprüft: Screenreader (Orca, NVDA) und echte Mäuse mit Seitentasten.

**Gut:** Textkontrast hell und dunkel ab 4,6:1, alle Felder mit Namen, feste Anordnung.

| Schwere | WCAG | Fund | Behoben durch |
|---|---|---|---|
| schwer | – | Projekt-Eigenschaften nur ohne Auswahl sichtbar, ganz unten auf einer 1473 px hohen Seite, ohne Menüpunkt | Reiter „Projekt“, Knopf oben, Menü „Projekt“ mit allen Abschnitten, F4 |
| schwer | 2.1.1 | Zeichnen und Platzieren nur mit der Maus | Fadenkreuz mit Pfeiltasten und Eingabetaste |
| schwer | 2.1.1 | Zeichenwerkzeuge nur über Knöpfe ohne Tab-Halt oder auswendig gelernte Kürzel | Menü „Werkzeuge“ |
| mittel | – | Funktionen über viele Menüs verteilt | „Funktion suchen“ (F3) |
| mittel | – | Reiter rechts und Gerätesuche ohne Kürzel | Strg+1 bis Strg+4, Strg+Umschalt+F |
| mittel | 1.4.11 | Rand der Eingabefelder 1,4:1 | 3,3:1 hell, 4,2:1 dunkel |
| mittel | 2.4.7 | Fokus auf Hauptknopf, Haken, Regler, Reitern und Listen nicht oder kaum zu sehen | sichtbarer Ring, Farbe oder Fläche |
| mittel | 1.4.10 | Fenster unter 990 px: rechte Spalte ragte bis 28 px hinaus, Hinweis zum Werkzeug abgeschnitten | schmalerer Plan, Hinweis bricht um |
| leicht | 2.4.3 | leerer Tab-Halt vor den Eigenschaften | entfernt |
| leicht | 2.4.6 | Knöpfe „Anlegen“ und „Erkennen“ ohne Bezug | „Maßstab anlegen“, „Maßstab erkennen“ |
| leicht | 4.1.2 | Reiterleisten und Seiten ohne Namen | Namen ergänzt |
| leicht | – | lange Texte in Feldern zeigten das Ende | zeigen den Anfang |

Offen: Prüfung mit Screenreader, Haken in den Formularen sind 17 px hoch.
