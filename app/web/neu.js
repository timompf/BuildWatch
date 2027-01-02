// Versionshinweise der App. Der erste Eintrag muss zu app/VERSION passen, tests/test_app.py prüft das.
export default [
  { version: "1.4.0", datum: "02.01.2027", punkte: [
    "Updates: Die App sucht einmal am Tag bei GitHub nach einer neuen Version und installiert sie nach deiner Bestätigung",
    "Selbst suchen und abschalten: über das „i“ oben rechts",
  ] },
  { version: "1.3.0", datum: "27.12.2026", punkte: [
    "Versionshinweise in der App: nach einem Update auf der Startseite, sonst über das „i“ oben rechts",
    "Knöpfe zum Zoomen in Plan und Karte",
    "Rückgängig und Wiederholen liegen im Plan, dadurch ist der Projektname länger lesbar",
    "Namen im Plan verdecken sich nicht mehr",
    "Nach dem Schließen der Angaben rückt der Plan an seine alte Stelle",
    "Die in Android eingestellte Schriftgröße gilt auch hier",
    "Bedienbar mit Tastatur, bessere Ansagen für TalkBack",
  ] },
  { version: "1.2.0", datum: "27.12.2026", punkte: [
    "„Mein Standort“ in der Karte",
    "Luftbild ohne vorherige Adresssuche",
    "Luftbild in Mecklenburg-Vorpommern repariert",
  ] },
  { version: "1.1.0", datum: "27.12.2026", punkte: [
    "Hindernisse einzeichnen: Gegenstand, Baum, Wand, Glas, Hecke",
    "Leuchten mit Reichweite und Höhe",
  ] },
  { version: "1.0.0", datum: "27.12.2026", punkte: ["Erste Version: Notizen mit Fotos, Gebäude, Überwachungszonen und Privatbereiche"] },
];
