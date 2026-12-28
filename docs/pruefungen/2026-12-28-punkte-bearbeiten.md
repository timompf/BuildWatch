# Punkte gezeichneter Formen bearbeiten: Prüfung von Gestaltung und Barrierefreiheit

Geprüft am 28.12.2026 gegen die Regeln in README „Gestaltung“ und WCAG 2.1 AA: hell und dunkel, Fenster 1300 und 960 px breit, Gebäude, Hecke, Kabel. Nicht geprüft: Screenreader (Orca, NVDA).

**Gut:** gleiche Griffe für alle Formen, gewählter Punkt größer und gefüllt statt nur andersfarbig, jeder Schritt rückgängig zu machen, rechte Spalte bleibt beim Wählen stehen.

| Schwere | WCAG | Fund | Behoben durch |
|---|---|---|---|
| schwer | 2.1.1 | Punkte nur mit der Maus änderbar | Eingabetaste wählt, Pfeiltasten verschieben, Einfg und Entf, Menü „Bearbeiten“, „Punkte der Form“ |
| schwer | – | Entf nach dem Löschen eines Punkts hätte die ganze Form gelöscht | der vorige Punkt wird gewählt, das Mindestmaß bleibt stehen |
| mittel | – | Doppelklick und erneuter Klick auf die Mitte einer Wand hätten einen Punkt gesetzt | das Plus gilt erst, wenn sich die Maus nach dem Auswählen bewegt hat |
| mittel | – | Längen lagen an kurzen Seiten unter dem Griff | stehen außen neben der Seite |
| mittel | – | Hinweis verdeckte die Legende | steht daneben und ist kürzer |
| leicht | 2.5.8 (2.2) | Plus nur auf 20 px greifbar | 24 px |
| leicht | 3.3.1 | überschnittener Umriss blieb unbemerkt, seine Fläche stimmt dann nicht | Hinweis in der Statuszeile |

Offen: Prüfung mit Screenreader. Im schmalsten Fenster (960 px) überdeckt der Hinweis weiter einen Teil der Legende.
