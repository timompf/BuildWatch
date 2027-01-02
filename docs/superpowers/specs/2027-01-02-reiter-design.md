# Reiter links und rechts: Entwurf

**Stand:** Vorschlag, wartet auf Timons Auswahl. Nichts davon ist umgesetzt.

**Ziel:** Jeder Reiter zeigt zuerst, was im aktuellen Arbeitsschritt zählt. Ablauf: planen, Technik festlegen, dokumentieren.

## Befund (1480 × 900, Beispielprojekt)

| Reiter | Befund |
|---|---|
| Eigenschaften, Kamera | 1700 px hoch bei 751 px Sicht. Zwölf Abschnitte ohne Gruppen. „Aufgabe“ mit allen Pflichtangaben zugeklappt ab 870 px |
| Eigenschaften, Kamera | Was fehlt, steht nur in „Auswertung“, nicht am Gerät und nicht am Feld |
| Eigenschaften, Technik | Rekorder 1561 px. „Anschlüsse“ und „Anschluss“ als Titel untereinander |
| Eigenschaften, alle | Dauerhaft gesperrte Felder ohne Nutzen: Schrank ohne Schrank, Geschoss ohne Geschosse. Duplizieren und Löschen erst am Ende |
| Projekt | Neun Abschnitte ohne Ordnung. „Nachtansicht“ doppelt, auch in der oberen Leiste |
| Ebenen | Rechts steht bei jeder Kamera dieselbe größte Reichweite. Wände heißen alle „Wand“. Kein Hinweis auf fehlende Angaben, kein Filter |
| Auswertung | Gleiche Hinweise wiederholen sich je Kamera. Hinweise lassen sich nicht ablegen. Keine Zahl am Reiter. Zonen nur aus dem offenen Plan |
| Kataloge | Liste beginnt bei 355 von 787 px: drei Reihen Hersteller und 76 px Reserve für Filter |
| Suche links | „K01“ findet nichts, obwohl das Gerät im Plan steht |

## Vorschläge

1. **Eigenschaften in drei Ansichten** „Planen“, „Technik“, „Doku“ mit festem Kopf. Die Ansicht bleibt beim Wechsel des Geräts, mit F8 lässt sich eine Angabe über alle Geräte eintragen. Mehrfachauswahl und andere Gewerke nutzen dieselben Ansichten, Zonen, Wände und Kabel bleiben einseitig.
2. **Pflichtangaben am Gerät:** Zeile „Fehlt: …“, Zahl an der Ansicht, roter Rand und Text am Feld. Nie nur Farbe.
3. **Werte übertragen:** gewählte Gruppen eines Geräts auf andere gleicher Art. Ein Schritt beim Rückgängigmachen.
4. **Auswertung:** nach Gerät geordnet, gleiche Hinweise zusammengefasst, Hinweise als geprüft ablegen (im Projekt gespeichert, Pflichtpunkte nicht), Zahl am Reiter.
5. **Ebenen:** rechts Zielstufe, Belegung, Abdeckung, Länge. Filter „Zu klären“, „Verborgen“, „Gesperrt“.
6. **Projekt:** Gruppen „Auftrag“, „Vorgaben für die Planung“, „Stand und Unterlagen“.
7. **Links:** Gewerk, dann Hersteller als Auswahlfeld. Modelle merken. Suche findet gesetzte Geräte.

Später möglich: **Geräteliste** als Tabelle für IP, MAC, Seriennummer und Firmware.

## Wege für „Eigenschaften“

| Weg | Vorteil | Nachteil |
|---|---|---|
| A: drei Ansichten (empfohlen) | folgt dem Ablauf, fast ohne Rollen | eine zweite Ebene unter den Reitern |
| B: eine Seite mit Sprungmarken | alles an einer Stelle | bleibt rund 1700 px lang |
| C: mehr Reiter in der obersten Reihe | keine zweite Ebene | 372 px reichen nicht für sieben Namen |

## Rahmen

- Festes Raster, `tests/test_raster.py` bleibt gültig. Die Pflichtzeile hält ihren Platz frei.
- Kontrast 4,5:1, jede Funktion im Menü und über F3, alles mit Tastatur.
- PR 31 (ähnliche Modelle) bekommt seinen Knopf neben „Datenblatt“.
- Keine neue Versionsnummer.
