# App 1.2.0: Design- und Barrierefreiheitsprüfung

Geprüft am 27.12.2026: 20 Ansichten, Handy hell und dunkel, Handy 320 × 568, Tablet 1180 × 760, Schrift 200 %, Tastatur, axe-core (WCAG 2.1 A/AA). Nicht geprüft: TalkBack auf einem echten Gerät.

**Gut:** ein Akzent und eine klare Hauptaktion je Ansicht, Bedienflächen ab 48 px, Rückgängig für alles Gezeichnete, Textkontrast hell und dunkel ohne Verstoß.

## Design

| Schwere | Ansicht | Fund | Behoben durch |
|---|---|---|---|
| P1 | Plan | Namen lagen unter Symbolen und anderen Namen | freie Stelle suchen, sonst erst beim Heranzoomen |
| P1 | Kopfzeile | Projektname abgeschnitten, Pläne und Geschosse dahinter nicht erkennbar | Rückgängig/Wiederholen in den Plan, Pfeil am Titel |
| P1 | Karte, Plan | Zoomen nur mit zwei Fingern | Knöpfe Plus und Minus |
| P2 | Plan | Ansicht blieb nach dem Schließen der Angaben verschoben | geht an die alte Stelle zurück |
| P2 | Projektmenü | Haken für „sichern“, Kreuz für „löschen“ | eigene Zeichen, Löschen rot |
| P2 | Start | „noch nicht weitergegeben“ ging im Text unter | eigene Zeile mit Zeichen |
| P2 | Liste | mehrere Einträge „Wand“ ohne Unterschied | nummeriert |
| P2 | kleine Handys | Zeichen schrumpften, Werkzeugnamen stießen zusammen | feste Größe, engere Schrift |
| P3 | überall | uneinheitliche Rundung, Knopfreihe und Einzüge | angeglichen |

## Barrierefreiheit

| Schwere | WCAG | Fund | Behoben durch |
|---|---|---|---|
| schwer | 1.4.4 | Schriftgröße aus Android wirkte nicht | bis 200 % übernommen, Leisten brechen um |
| schwer | 2.1.1 | Zeichnen nur mit dem Finger | Fadenkreuz mit Pfeiltasten und Eingabe |
| schwer | 2.5.1 | Zoomen nur mit Zwei-Finger-Geste | Knöpfe Plus und Minus |
| schwer | 2.4.3 | Fokus ging beim Neuaufbau verloren | `tausche` hält ihn |
| mittel | 1.4.1 | Auswahl nur an der Farbe erkennbar | zusätzlich Rahmen |
| mittel | 1.4.3 | Platzhalter im dunklen Modus zu blass | Farbe `--muted` |
| mittel | 1.4.11 | dunkle Farbfelder im dunklen Modus unsichtbar | Rahmen |
| mittel | 4.1.2 | Fenster ohne Namen | Überschrift als Name |
| leicht | 1.3.1 | zwei Hauptbereiche bei offener Karte | Plan ausgeblendet |
| leicht | 3.3.2 | freiwillige Felder nicht gekennzeichnet | „(optional)“ |
| leicht | 2.2.1 | lange Meldungen zu kurz sichtbar | Dauer nach Textlänge |

Nachprüfung: axe ohne Verstöße in allen Ansichten.
