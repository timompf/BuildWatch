# BuildWatch Vor Ort

App für Android 10 und neuer: beim Kunden Notizen mit Fotos, Gebäude, Überwachungszonen, Privatbereiche, Hindernisse (Gegenstand, Baum, Wand, Glas, Hecke) und Leuchten in den Plan zeichnen. Sie liest und schreibt dieselben `.buildwatch`-Dateien wie das Programm.

## Ablauf

1. Projektdatei aufs Gerät bringen (Mail, Cloud, USB) und in der App öffnen, oder ein neues Projekt anlegen: Karte, Foto vom Grundriss, Bild oder kariertes Blatt.
2. Einzeichnen. Ein Finger zeichnet, zwei Finger zoomen und verschieben. Jede Änderung liegt sofort auf dem Gerät.
3. **Weitergeben** und die Datei am Rechner in BuildWatch öffnen.

Die App führt Stände nicht zusammen: Während ein Projekt unterwegs ist, nicht gleichzeitig am Rechner daran arbeiten.

In der Karte: Adresse suchen oder **Mein Standort** antippen. Der Punkt zeigt die Lage, der Kreis die Genauigkeit. Der Standort wird nur bei offener Karte gelesen und nirgends gespeichert. Die Kartendienste sehen aber, welcher Ausschnitt geladen wird. **Luftbild** zeigt das amtliche Bild des Bundeslands in der Kartenmitte.

**Updates:** Einmal am Tag fragt die App beim Start bei GitHub nach einer neuen Version. Nach deiner Bestätigung lädt sie das Paket, Android fragt noch einmal nach und installiert es nur, wenn es mit demselben Schlüssel signiert ist. Die Projekte bleiben erhalten. Abschalten und selbst suchen: „i“ oben rechts. Übertragen werden keine Projektdaten.

Karte und Adresssuche brauchen Internet, alles andere nicht. Beim Löschen der App gehen die Projekte darin verloren.

## Gestaltung

- Bedienflächen mindestens 48 px, Texte mindestens 12 px, Kontrast nach WCAG 2.1 AA, hell und dunkel.
- Gewähltes erkennt man an Fläche und Rahmen, nicht nur an der Farbe.
- Alles geht mit einem Finger und per Tastatur, auch das Zeichnen: Pfeiltasten bewegen das Fadenkreuz, Eingabe setzt den Punkt.
- Schrift bis 200 % (Android-Einstellung) darf nichts abschneiden: Zeilen mit Text umbrechen lassen (`flex-wrap`), `em` wächst in Android nicht mit.
- Inhalte neu aufbauen nur mit `tausche` aus `teile.js`, sonst verlieren Tastatur und TalkBack ihre Stelle.
- Neue Version: `app/VERSION` erhöhen und oben in `web/neu.js` eintragen, was sich für den Nutzer ändert.

## Aufbau

- `web/`: Oberfläche ohne fremde Bibliotheken. `model.js` Projektdaten, `render.js` Zeichnung, `plan.js` Bearbeiten, `karte.js` Karte, `app.js` Projekte und Dateien, `speicher.js` Ablage auf dem Gerät.
- `web/daten.js` und `web/netz.txt` erzeugt `python app/daten.py` aus Katalog, Kartenquellen und Geschossen des Programms. `tests/test_app.py` meldet, wenn sie veraltet sind.
- `web/laender.js` erzeugt `python app/laender.py` aus den Verwaltungsgebieten des BKG (© BKG, dl-de/by-2-0, vereinfacht).
- `android/`: Hülle mit Dateiauswahl, Kamera, Weitergeben und Kartenabruf. Abrufbar sind nur die Dienste aus `netz.txt`. `Update.java` lädt neue Fassungen, `web/update.js` zeigt sie an.
- Neue Felder im Datenmodell überstehen den Weg durch die App unverändert.

## Entwickeln

- Im Browser ausprobieren: `python app/vorschau.py`, dann http://127.0.0.1:8765
- Tests: `python -m pytest tests/test_app.py` (braucht Node.js)
- Prüfung in einem Android-Emulator: `app/android/pruefen.sh`, läuft bei jedem Pull Request zur App (GitHub Actions „App“).
- Paket: `ANDROID_HOME=… SCHLUESSEL=… SCHLUESSEL_KENNWORT=… app/android/build.sh`. Version in `app/VERSION`, vor jedem neuen Paket erhöhen. Das fertig signierte Paket kommt nach `app/BuildWatch-Vor-Ort.apk`, von dort lädt man es herunter und nimmt es der Release-Ablauf. Der Schlüssel gehört nicht ins Repo. Mit einem anderen Schlüssel lässt sich eine installierte App nicht aktualisieren.
