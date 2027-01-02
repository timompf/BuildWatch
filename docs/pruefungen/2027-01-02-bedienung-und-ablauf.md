# Oberfläche: Prüfung von Bedienung und Ablauf

Geprüft am 02.01.2027 auf dem Stand für 1.6.0: Hauptfenster hell und dunkel, 1000 × 640 bis 1920 × 1040, Hilfe, Auswertung, Mehrfachauswahl, Zeichnen. Vorgehen: erst Befund, dann Umbau, danach Design-Kritik, Design-Review und WCAG 2.1 AA am fertigen Stand.

**Gut:** Textkontrast ab 5,8:1 hell und 6,6:1 dunkel, feste Anordnung, jede Funktion im Menü und über F3, Zeichnen mit Tastatur.

## Befund vor dem Umbau

| Schwere | Fund | Behoben durch |
|---|---|---|
| schwer | Mehrfachauswahl zeigte still die Werte des ersten Geräts, bei Switch und USV sogar Felder des Rekorders | „verschieden“ im Feld, nur gemeinsame Felder |
| schwer | Hilfe war ein Meldungsfenster mit 4528 px Höhe, auf keinem Bildschirm lesbar | Fenster mit Themenliste und Suche, bleibt neben der Arbeit offen |
| mittel | Nirgends stand, was als Nächstes zu tun ist | „Stand der Planung“ mit Verweisen, „n zu klären“ in der Statuszeile |
| mittel | Legende verdeckte Geräte und ließ sich nur ganz ausblenden | zuklappbar, „Ganzer Plan“ rückt den Plan daneben |
| mittel | Genaue Längen nur durch Zielen mit der Maus | Länge beim Zeichnen eintippen |
| mittel | Jedes Gerät einzeln im Plan suchen und anklicken | F8 und Umschalt+F8, Feld bleibt gewählt |
| mittel | Verwendete Modelle jedes Mal neu suchen | Gruppe „Im Projekt verwendet“ |
| leicht | Werkzeuge nur als Symbol mit kleinem Text darunter | Name neben dem Symbol, wenn Platz ist |

## Prüfung nach dem Umbau

| Prüfung | Schwere | Fund | Stand |
|---|---|---|---|
| Design-Kritik | mittel | Schritt „Überwachte Bereiche“ trug einen Haken bei 67 % Abdeckung | behoben, nennt die Lücke und führt zur Zone |
| Design-Review | leicht | „verschieden“ in Zahlenfeldern dunkel, in Textfeldern grau | behoben, überall grau |
| Design-Review | leicht | Programmstart schrieb die Einstellung der Legende ungefragt | behoben |
| Design-Review | leicht | Werkzeugleiste maß beim Ziehen der linken Leiste mit deren alter Breite | behoben |
| Barrierefreiheit | leicht | „n zu klären“ nur 22 px hoch | behoben, 24 px |
| Abschlussprüfung | schwer | Halbe Eingabe, zweiter Klick oder Mausrad in einem Feld mit „verschieden“ überschrieb alle Geräte mit dem Wert des ersten | behoben, das Feld ist jetzt leer mit Platzhalter, nur ein gültiger Wert zählt |
| Abschlussprüfung | schwer | Rückgängig in einem Textfeld mit „verschieden“ leerte den Text aller Geräte | behoben, jedes bekommt seinen Text zurück |
| Abschlussprüfung | mittel | Zwei Längen nacheinander getippt: die zweite lief rückwärts | behoben |
| Abschlussprüfung | leicht | F8 verwarf beim Zeichnen die begonnene Linie, doppelter Eckpunkt bei getippten Umrissen, Geschoss ohne „verschieden“ | behoben |
| Design-Kritik | leicht | Legende verdeckt bei sehr breitem Plan weiter einen Teil | offen, lässt sich zuklappen |
| Design-Review | leicht | Beschriftungen dicht stehender Geräte überdecken sich im Plan | offen, bestand schon vorher |

## Messwerte

| Paar | hell | dunkel | nötig |
|---|---|---|---|
| Verweis auf Fläche | 8,1 | 7,0 | 4,5 |
| „n zu klären“ | 5,8 | 7,4 | 4,5 |
| gedämpfter Text, „verschieden“ | 5,9 | 6,6 | 4,5 |
| Haken „erledigt“ | 5,8 | 7,5 | 4,5 |
| Rand der Pfeilknöpfe | 3,3 | 3,7 | 3,0 |
| Fokusring | 7,2 | 7,0 | 3,0 |

- Tastatur: Pfeilknöpfe, Statuszeile und Verweise mit Tab erreichbar, Fokus bleibt nach dem Springen im Feld oder auf dem Knopf.
- Namen: alle Bedienelemente der Eigenschaften haben einen.
- Zustand nie nur über Farbe: Haken, Kreis und Text.
- Tempo mit 105 Geräten: Springen 58 ms, Prüfung der Pflichtangaben 4 ms.

Offen: Screenreader (Orca, NVDA), echtes Wayland und Windows.
