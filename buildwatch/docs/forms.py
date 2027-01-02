"""Aufbau aller Dokumente. Ein neues Dokument entsteht durch einen Eintrag in DOCUMENTS.

Regeln:
- `must`: steht immer im Dokument und lässt sich nicht abwählen. Fehlt die Angabe, bleibt eine Schreiblinie.
- Alles andere entfällt von selbst, solange es leer ist, und lässt sich je Projekt abwählen.
- Gleiche Schlüssel sind dieselbe Angabe: einmal eingegeben, überall verwendet. In der Gesamtdokumentation
  erscheint sie nur an der ersten Stelle.
- Schlüssel mit @ stehen direkt im Projekt, z. B. @customer.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..notes import MODES
from ..signs import EIGEN, NUTZUNG, WER


@dataclass(frozen=True)
class F:
    key: str
    label: str
    kind: str = "text"  # text | long | date | choice | multi | table | checks | auto | sign
    must: bool = False
    help: str = ""
    options: tuple = ()  # choice, multi: Texte. checks: (Schlüssel, Text, Pflicht)
    cols: tuple = ()  # table: (Schlüssel, Titel, Breite, Auswahl)
    default: object = None
    when: Callable | None = None  # (Werte) -> bool, sonst entfällt das Feld ganz
    quiet: bool = False  # nur Eingabe, der Wert steht in einer berechneten Tabelle
    blank_rows: int = 3  # leere Zeilen einer Pflichttabelle ohne Einträge


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    fields: tuple[F, ...]
    intro: str = ""


@dataclass(frozen=True)
class Document:
    key: str
    title: str
    group: str
    sections: tuple[Section, ...]
    basis: str = ""  # Grundlage, erscheint im Fenster
    internal: bool = False  # nur für den Errichter
    alone: bool = False  # Aushang: muss für sich vollständig sein, nie Teil der Gesamtdokumentation
    multi: bool = False  # mehrere Termine
    optional: bool = False  # gehört nicht von selbst zur Gesamtdokumentation


YES_NO = ("Ja", "Nein")

LAENDER = {
    "Baden-Württemberg": ("Landesbeauftragter für den Datenschutz und die Informationsfreiheit Baden-Württemberg", "baden-wuerttemberg.datenschutz.de"),
    "Bayern": ("Bayerisches Landesamt für Datenschutzaufsicht", "lda.bayern.de"),
    "Berlin": ("Berliner Beauftragte für Datenschutz und Informationsfreiheit", "datenschutz-berlin.de"),
    "Brandenburg": ("Landesbeauftragte für den Datenschutz und für das Recht auf Akteneinsicht Brandenburg", "lda.brandenburg.de"),
    "Bremen": ("Landesbeauftragte für Datenschutz und Informationsfreiheit Bremen", "datenschutz.bremen.de"),
    "Hamburg": ("Hamburgischer Beauftragter für Datenschutz und Informationsfreiheit", "datenschutz-hamburg.de"),
    "Hessen": ("Hessischer Beauftragter für Datenschutz und Informationsfreiheit", "datenschutz.hessen.de"),
    "Mecklenburg-Vorpommern": ("Landesbeauftragter für Datenschutz und Informationsfreiheit Mecklenburg-Vorpommern", "datenschutz-mv.de"),
    "Niedersachsen": ("Landesbeauftragter für den Datenschutz Niedersachsen", "lfd.niedersachsen.de"),
    "Nordrhein-Westfalen": ("Landesbeauftragte für Datenschutz und Informationsfreiheit Nordrhein-Westfalen", "ldi.nrw.de"),
    "Rheinland-Pfalz": ("Landesbeauftragter für den Datenschutz und die Informationsfreiheit Rheinland-Pfalz", "datenschutz.rlp.de"),
    "Saarland": ("Unabhängiges Datenschutzzentrum Saarland", "datenschutz.saarland.de"),
    "Sachsen": ("Sächsische Datenschutz- und Transparenzbeauftragte", "datenschutz.sachsen.de"),
    "Sachsen-Anhalt": ("Landesbeauftragte für den Datenschutz Sachsen-Anhalt", "datenschutz.sachsen-anhalt.de"),
    "Schleswig-Holstein": ("Unabhängiges Landeszentrum für Datenschutz Schleswig-Holstein", "datenschutzzentrum.de"),
    "Thüringen": ("Thüringer Landesbeauftragter für den Datenschutz und die Informationsfreiheit", "tlfdi.de"),
}

BASES = ("Art. 6 Abs. 1 Buchst. f DSGVO (berechtigtes Interesse)", "Art. 6 Abs. 1 Buchst. e DSGVO (öffentliche Aufgabe)",
         "Art. 6 Abs. 1 Buchst. a DSGVO (Einwilligung)")
_f = lambda v: str(v.get("ds.rechtsgrundlage", BASES[0])).startswith("Art. 6 Abs. 1 Buchst. f")
_dsb = lambda v: v.get("dsb.status") == "Benannt"

# --- Gemeinsame Abschnitte ---
BETREIBER = Section("betreiber", "Betreiber", (
    F("@customer", "Name / Firma", must=True),
    F("betreiber.anschrift", "Anschrift", "long", must=True),
    F("betreiber.vertreter", "Vertreten durch"),
    F("betreiber.ansprechpartner", "Ansprechpartner"),
    F("betreiber.telefon", "Telefon"),
    F("betreiber.mail", "E-Mail"),
))
ERRICHTER = Section("errichter", "Errichter", (
    F("errichter.firma", "Firma", must=True),
    F("errichter.anschrift", "Anschrift", "long", must=True),
    F("errichter.fachkraft", "Verantwortliche Fachkraft", must=True),
    F("errichter.telefon", "Telefon"),
    F("errichter.mail", "E-Mail"),
    F("errichter.zertifikat", "Zertifizierung", help="z. B. DIN EN 16763, VdS- oder BHE-Nummer"),
))
DSB = Section("dsb", "Datenschutzbeauftragter", (
    F("dsb.status", "Datenschutzbeauftragter", "choice", must=True, options=("Benannt", "Nicht benannt")),
    F("dsb.kontakt", "Kontakt", "long", must=True, when=_dsb, help="Eine Adresse oder E-Mail reicht, der Name ist nicht nötig"),
))
RECHT = Section("rechtsgrundlage", "Rechtsgrundlage und Betroffene", (
    F("ds.rechtsgrundlage", "Rechtsgrundlage", "choice", must=True, options=BASES, default=BASES[0]),
    F("ds.betroffene", "Betroffene Personen", "multi", must=True,
      options=("Kunden und Besucher", "Beschäftigte", "Lieferanten", "Bewohner", "Passanten", "Unbefugte")),
    F("ds.daten", "Datenkategorien", "multi", must=True, default=["Bilddaten", "Ort, Datum und Uhrzeit"],
      options=("Bilddaten", "Ort, Datum und Uhrzeit", "Kfz-Kennzeichen", "Metadaten der Bildanalyse", "Zugriffsprotokolle")),
))
EMPFAENGER = Section("empfaenger", "Empfänger und Übermittlung", (
    F("ds.empfaenger", "Empfänger", "long", must=True,
      default="Polizei und Staatsanwaltschaft bei Straftaten, Versicherer und Rechtsanwälte zur Durchsetzung von Ansprüchen",
      help="Auch Wartungsfirmen und Leitstellen mit Zugriff auf Bilder"),
    F("ds.drittland", "Übermittlung in Drittländer", "long", must=True, default="Findet nicht statt.",
      help="Betrifft auch Cloud-Dienste mit Servern außerhalb der EU"),
    F("ds.auftrag", "Auftragsverarbeiter", "long", help="Dienstleister mit Vertrag nach Art. 28 DSGVO"),
))

# Hinweisschild: Pflicht und Zuständigkeit gelten im ganzen Projekt, die Angaben erscheinen in mehreren Protokollen
_schild = lambda v: v.get("schild.nutzung") != EIGEN or v.get("schild.wer") != WER[2]
_haengt = lambda v: _schild(v) and v.get("schild.stand") == "Angebracht"
_offen = lambda v: _schild(v) and v.get("schild.stand") != "Angebracht"
_nutzung = F("schild.nutzung", "Art der Nutzung", "choice", must=True, quiet=True, options=NUTZUNG, help="Entscheidet, ob ein Schild vorgeschrieben ist")
_land = F("ds.land", "Bundesland", "choice", must=True, quiet=True, options=tuple(LAENDER), help="Bestimmt Aufsichtsbehörde und übliche Speicherdauer")
_wer = dict(key="schild.wer", label="Schild übernimmt", kind="choice", must=True, options=WER, default=WER[0],
            help="Betreiber: Der Errichter übergibt ihm die Aufgabe im Übergabeprotokoll")
_orte = F("auto.schild_orte", "Standorte der Schilder", "auto", must=True, when=_schild)

# Prüfpunkte der Begehung
BEGEHUNG = (
    ("strom", "Stromversorgung am Technikstandort", True), ("netz", "Netzwerk und Internetanschluss", True),
    ("wege", "Kabelwege und Durchbrüche", True), ("licht", "Beleuchtung bei Tag und Nacht", True),
    ("sicht", "Sichthindernisse, auch Bewuchs im Sommer", True), ("privat", "Nachbargrundstücke und öffentliche Flächen im Bild", True),
    ("brand", "Brandabschnitte", False), ("blitz", "Blitz- und Überspannungsschutz", False),
    ("montage", "Montagehilfen, Zufahrt, Arbeitshöhe", False), ("untergrund", "Tragfähigkeit und Schadstoffe am Untergrund", False),
    ("recht", "Zustimmung des Eigentümers, Denkmalschutz", False), ("schrank", "Technikraum: Zutritt, Temperatur, Platz", False),
)
IT = (
    ("kennwort", "Einzelne, sichere Kennwörter statt Werkszugang", True), ("https", "Verschlüsselter Zugriff auf Kameras und Rekorder", True),
    ("trennung", "Kameranetz vom übrigen Netz getrennt", False), ("dienste", "Nicht benötigte Dienste abgeschaltet", False),
    ("8021x", "Anschlüsse gegen fremde Geräte gesichert (IEEE 802.1X oder Portsperre)", False),
    ("updates", "Zuständigkeit für Sicherheitsupdates geregelt", True), ("backup", "Konfiguration gesichert", False),
)
TOM = ("Zugriff nur für berechtigte Personen mit eigenem Benutzerkonto", "Protokollierung der Zugriffe",
       "Verschlüsselte Übertragung", "Rekorder in verschlossenem Raum oder Schrank", "Automatische Löschung nach Ablauf der Speicherdauer",
       "Maskierung nicht benötigter Bereiche", "Tonaufnahme abgeschaltet", "Verschlüsselte Datenträger", "Regelmäßige Sicherheitsupdates")
DSFA = (
    ("oeffentlich", "Systematische, umfangreiche Überwachung öffentlich zugänglicher Bereiche (Art. 35 Abs. 3 Buchst. c DSGVO)"),
    ("bewertung", "Bewertung oder Einstufung von Personen, z. B. Verhaltensanalyse"),
    ("automatik", "Automatische Entscheidungen mit rechtlicher oder ähnlicher Wirkung"),
    ("sensibel", "Sensible Daten, z. B. in Praxen, Kliniken oder biometrische Erkennung"),
    ("umfang", "Datenverarbeitung in großem Umfang"),
    ("abgleich", "Abgleich oder Zusammenführen mit anderen Datenbeständen"),
    ("schutz", "Schutzbedürftige Personen, z. B. Beschäftigte, Kinder, Patienten"),
    ("neu", "Neue Technik oder neuartige Nutzung, z. B. Gesichtserkennung"),
    ("hindern", "Betroffene werden an einem Recht oder einer Leistung gehindert, z. B. Zutritt nur nach Bildabgleich"),
)
WARTUNG_STD = [
    {"aufgabe": "Sichtprüfung: Kameras, Halterungen, Kabel, Gehäuse", "intervall": "Vierteljährlich", "wer": "Betreiber"},
    {"aufgabe": "Bildqualität, Bildausschnitt und Maskierung mit den Referenzbildern vergleichen", "intervall": "Vierteljährlich", "wer": "Betreiber"},
    {"aufgabe": "Aufzeichnung, Wiedergabe und Löschung nach Speicherdauer prüfen", "intervall": "Vierteljährlich", "wer": "Betreiber"},
    {"aufgabe": "Objektive und Kuppeln reinigen, Bewuchs zurückschneiden", "intervall": "Halbjährlich", "wer": "Errichter"},
    {"aufgabe": "Uhrzeit, Benutzerkonten und Zugriffsprotokoll prüfen", "intervall": "Halbjährlich", "wer": "Betreiber"},
    {"aufgabe": "Firmware und Sicherheitsupdates einspielen", "intervall": "Halbjährlich", "wer": "Errichter"},
    {"aufgabe": "Festplattenzustand, USV und Wiederanlauf nach Stromausfall prüfen", "intervall": "Jährlich", "wer": "Errichter"},
    {"aufgabe": "Hinweisschilder: vorhanden, lesbar, Angaben aktuell", "intervall": "Halbjährlich", "wer": "Betreiber"},
    {"aufgabe": "Zweck und Erforderlichkeit der Überwachung prüfen", "intervall": "Jährlich", "wer": "Betreiber"},
]
INTERVALLE = ("Monatlich", "Vierteljährlich", "Halbjährlich", "Jährlich", "Alle 2 Jahre", "Bei Bedarf")
TEILNEHMER = (("name", "Name", 30, ()), ("funktion", "Firma, Funktion", 40, ()))
MAENGEL = (("text", "Mangel oder offene Arbeit", 46, ()), ("wer", "Zuständig", 18, ()), ("bis", "Bis", 12, ()), ("status", "Stand", 14, ("Offen", "Erledigt")))
NORMEN = ("DIN EN IEC 62676-4 (Videosicherheit, Anwendungsregeln)", "DIN VDE 0100 (Niederspannungsanlagen)",
          "DIN EN 50173 / 50174 (Verkabelung)", "VdS 2366", "Pflichtenkatalog der Polizei", "DGUV Vorschrift 25", "DIN EN 16763 (Dienstleistungen)")

DOCUMENTS: tuple[Document, ...] = (
    Document("projektdaten", "Projektdaten", "Kundendokumentation", basis="Kopfdaten aller Dokumente", sections=(
        Section("projekt", "Projekt", (
            F("@name", "Projekt", must=True), F("@number", "Projektnummer"),
            F("@address", "Standort der Anlage", must=True),
            F("projekt.massnahme", "Art der Maßnahme", "choice", options=("Neuerrichtung", "Erweiterung", "Änderung", "Verlegung")),
            F("projekt.normen", "Angewandte Regeln", "multi", options=NORMEN, default=[NORMEN[0]]),
            F("projekt.kurz", "Kurzbeschreibung", "long"),
        )),
        BETREIBER, ERRICHTER, DSB,
        Section("weitere", "Weitere Beteiligte", (
            F("beteiligte.planer", "Planer", help="Nur wenn nicht der Errichter"), F("beteiligte.versicherer", "Versicherer"),
            F("beteiligte.leitstelle", "Leitstelle"), F("beteiligte.liste", "Weitere", "table", cols=TEILNEHMER),
        )),
        Section("stand", "Änderungsstand", (F("auto.revisionen", "Änderungsstand", "auto"),)),
    )),
    Document("sicherungskonzept", "Sicherungskonzept", "Kundendokumentation", basis="DIN EN IEC 62676-4, Phase 2", sections=(
        Section("anlass", "Anlass und Schutzziele", (
            F("konzept.anlass", "Anlass", "long", must=True), F("konzept.ziele", "Schutzziele", "long", must=True),
            F("konzept.gueter", "Zu schützende Werte", "long"),
        )),
        Section("risiken", "Risiken", (
            F("konzept.risiken", "Risikobewertung", "table", must=True, cols=(
                ("gefahr", "Gefahr", 24, ()), ("ort", "Bereich", 16, ()), ("w", "Wahrscheinlichkeit", 19, ("Gering", "Mittel", "Hoch")),
                ("a", "Auswirkung", 13, ("Gering", "Mittel", "Hoch")), ("massnahme", "Maßnahme", 28, ()))),
            F("konzept.vorfaelle", "Bisherige Vorfälle", "table", help="Belegt das berechtigte Interesse", cols=(
                ("datum", "Datum", 14, ()), ("was", "Vorfall", 44, ()), ("schaden", "Schaden", 20, ()), ("beleg", "Nachweis", 22, ()))),
        )),
        Section("massnahmen", "Maßnahmen", (
            F("konzept.reaktion", "Reaktion auf einen Vorfall", "long", must=True, help="Wer wird wie benachrichtigt, wer greift ein?"),
            F("konzept.baulich", "Baulich und mechanisch", "long"), F("konzept.technisch", "Weitere Technik", "long", help="z. B. Einbruchmeldeanlage, Beleuchtung"),
            F("konzept.organisatorisch", "Organisatorisch und personell", "long"),
        )),
        Section("grad", "Sicherheitsgrad", (
            F("konzept.grad", "Grad nach DIN EN 62676", "choice", options=("Grad 1", "Grad 2", "Grad 3", "Grad 4")),
            F("konzept.gradgrund", "Begründung", "long"),
        )),
    )),
    Document("anforderungen", "Betriebsanforderungen", "Kundendokumentation", basis="DIN EN IEC 62676-4, Phase 3", sections=(
        Section("aufgaben", "Aufgaben der Kameras", (F("auto.aufgaben", "Aufgaben der Kameras", "auto", must=True),
                                                     F("auto.zonen", "Überwachungszonen", "auto"))),
        Section("aufzeichnung", "Aufzeichnung", (F("auto.aufzeichnung", "Aufzeichnung", "auto", must=True),)),
        Section("nutzung", "Nutzung", (
            F("betrieb.zeiten", "Betriebszeiten", must=True, default="Rund um die Uhr"),
            F("betrieb.rechte", "Zugriffsrechte", "table", must=True, cols=(
                ("rolle", "Rolle oder Person", 36, ()), ("live", "Livebild", 16, YES_NO), ("wdg", "Wiedergabe", 16, YES_NO),
                ("export", "Export", 16, YES_NO), ("admin", "Verwaltung", 16, YES_NO)),
              default=[{"rolle": "Betreiber", "live": "Ja", "wdg": "Ja", "export": "Ja", "admin": "Nein"}]),
            F("betrieb.arbeitsplatz", "Bildschirmarbeitsplätze", "long"),
            F("betrieb.export", "Herausgabe von Aufnahmen", "long", help="Wer entscheidet, in welchem Format, mit welchem Nachweis?"),
        )),
        Section("verfuegbarkeit", "Verfügbarkeit und Übertragung", (
            F("betrieb.fern", "Fernzugriff", "choice", options=("Kein Fernzugriff", "Nur Betreiber", "Betreiber und Errichter", "Leitstelle")),
            F("betrieb.uebertragung", "Übertragung an Dritte", "choice", options=("Keine", "Leitstelle", "Polizei über Leitstelle", "Andere besetzte Stelle")),
            F("betrieb.stoerung", "Meldung von Störungen", "long"), F("betrieb.ausfall", "Betrieb bei Stromausfall"),
            F("betrieb.umgebung", "Umgebungsbedingungen", "long"), F("betrieb.erweiterung", "Geplante Erweiterungen", "long"),
        )),
    )),
    Document("begehung", "Begehungsprotokoll", "Protokolle", basis="DIN EN IEC 62676-4, Phase 4", sections=(
        Section("termin", "Termin", (
            F("begehung.datum", "Datum", "date", must=True),
            F("begehung.teilnehmer", "Teilnehmer", "table", must=True, cols=TEILNEHMER),
            F("begehung.wetter", "Wetter und Licht"),
        )),
        Section("standorte", "Kamerastandorte", (F("auto.standorte", "Kamerastandorte", "auto", must=True),)),
        Section("oertlich", "Örtliche Bedingungen", (F("begehung.punkte", "Prüfpunkte", "checks", must=True, options=BEGEHUNG),)),
        Section("hinweisschild", "Hinweisschild", (_nutzung, _land, F("auto.schildpflicht", "Pflicht", "auto", must=True), F(**_wer), _orte)),
        Section("fotos", "Fotos", (F("auto.fotos", "Fotos", "auto"),)),
        Section("offen", "Offene Punkte", (F("begehung.offen", "Offene Punkte", "table", cols=MAENGEL), F("begehung.bemerkung", "Bemerkungen", "long"))),
        Section("unterschrift", "Unterschriften", (F("begehung.sign", "Unterschriften", "sign", options=("Betreiber", "Errichter")),)),
    )),
    Document("system", "Systemplanung", "Kundendokumentation", basis="DIN EN IEC 62676-4, Phase 5", sections=(
        Section("lageplan", "Lagepläne", (F("auto.plaene", "Lagepläne", "auto", must=True),)),
        Section("notizen", "Notizen zum Plan", (
            F("plan.notizen", "Ausgabe", "choice", quiet=True, options=MODES, default=MODES[0], help="Gilt für alle Pläne des Projekts"),
            F("auto.notizen", "Notizliste", "auto"))),
        Section("geraete", "Geräte", (F("auto.geraete", "Geräteliste", "auto", must=True),)),
        Section("kameras", "Kamerablätter", (F("auto.kamerablaetter", "Kamerablätter", "auto"),)),
        Section("netz", "Netzwerk und Versorgung", (
            F("auto.netz", "Switches und Anschlüsse", "auto"), F("auto.usv", "Notstrom", "auto"),
            F("system.ueberspannung", "Blitz- und Überspannungsschutz", "long"), F("system.netz", "Erläuterung zum Netzwerk", "long"),
        )),
        Section("speicher", "Rekorder und Speicher", (F("auto.speicher", "Rekorder und Speicher", "auto"),)),
        Section("kabel", "Kabel", (F("auto.kabel", "Kabelliste", "auto"),)),
        Section("strom", "Strom und Leitungen", (F("auto.strom", "Ringe, Busse, Akkus und PoE", "auto"),)),
        Section("material", "Stückliste", (F("auto.stueckliste", "Stückliste", "auto"),)),
        Section("it", "IT-Sicherheit", (F("system.it", "IT-Sicherheit", "checks", options=IT),)),
    )),
    Document("pruefung", "Prüfplan und Prüfprotokoll", "Protokolle", basis="DIN EN IEC 62676-4, Phasen 6 und 7", sections=(
        Section("pruefung", "Prüfung", (
            F("pruefung.datum", "Datum", "date", must=True), F("pruefung.pruefer", "Prüfer", must=True),
            F("pruefung.licht", "Lichtverhältnisse", help="Tag- und Nachtprüfung getrennt angeben"), F("pruefung.mittel", "Prüfmittel", help="z. B. Prüftafel, Kabeltester mit Seriennummer"),
        )),
        Section("kamerapruefung", "Kameras", (F("auto.pruef_kameras", "Prüfpunkte je Kamera", "auto", must=True),)),
        Section("systempruefung", "Gesamtanlage", (F("auto.pruef_system", "Prüfpunkte der Anlage", "auto", must=True),)),
        Section("kabelpruefung", "Verkabelung", (F("auto.pruef_kabel", "Messung der Kabel", "auto"),)),
        Section("eigenepruefung", "Weitere Prüfpunkte", (F("pruefung.eigene", "Weitere Prüfpunkte", "table", cols=(
            ("text", "Prüfpunkt", 40, ()), ("soll", "Soll", 24, ()), ("ist", "Ist", 18, ()), ("r", "Ergebnis", 18, ("In Ordnung", "Mangel", "Entfällt")))),)),
        Section("pruefergebnis", "Ergebnis", (
            F("pruefung.ergebnis", "Gesamtergebnis", "choice", must=True, options=("Bestanden", "Bestanden mit Mängeln", "Nicht bestanden")),
            F("pruefung.maengel", "Mängel", "table", cols=MAENGEL), F("pruefung.bemerkung", "Bemerkungen", "long"),
            F("pruefung.sign", "Unterschrift", "sign", must=True, options=("Prüfer",)),
        )),
    )),
    Document("uebergabe", "Übergabe- und Abnahmeprotokoll", "Protokolle", basis="DIN EN IEC 62676-4, Phase 8", sections=(
        Section("uebergabetermin", "Termin", (
            F("uebergabe.datum", "Datum", "date", must=True), F("uebergabe.teilnehmer", "Teilnehmer", "table", must=True, cols=TEILNEHMER))),
        Section("unterlagen", "Übergebene Unterlagen", (
            F("auto.unterlagen", "Unterlagen", "auto", must=True),
            F("uebergabe.sachen", "Außerdem übergeben", "checks", options=(
                ("zugang", "Zugangsdaten, persönlich und getrennt von dieser Dokumentation", True), ("anleitung", "Bedienungsanleitungen", True),
                ("schluessel", "Schlüssel für Schrank und Gehäuse", False),
                ("konfig", "Sicherung der Konfiguration", False), ("ersatz", "Ersatzteile und Zubehör", False))),
        )),
        Section("einweisung", "Einweisung", (F("uebergabe.einweisung", "Eingewiesene Personen", "table", must=True, cols=(
            ("name", "Name", 26, ()), ("funktion", "Funktion", 22, ()), ("themen", "Inhalt", 32, ()), ("sign", "Unterschrift", 20, ("",)))),)),
        Section("schilduebergabe", "Hinweisschild", (
            _nutzung, _land, F(**_wer, quiet=True), F("auto.schild_aufgabe", "Aufgabe", "auto", must=True), _orte,
            F("schild.stand", "Stand bei Übergabe", "choice", must=True, options=("Angebracht", "Noch nicht angebracht"), when=_schild),
            F("schild.datum", "Angebracht am", "date", must=True, when=_haengt),
            F("schild.frist", "Anzubringen bis", "date", must=True, when=_offen),
            F("schild.person", "Zuständige Person beim Betreiber", when=lambda v: v.get("schild.wer") == "Betreiber"),
            F("schild.bemerkung", "Bemerkung zum Schild", "long"),
        )),
        Section("abnahme", "Abnahme", (
            F("uebergabe.abnahme", "Ergebnis", "choice", must=True, options=("Abgenommen", "Abgenommen unter Vorbehalt", "Abnahme verweigert")),
            F("uebergabe.vorbehalt", "Vorbehalte oder Gründe", "long", must=True, when=lambda v: v.get("uebergabe.abnahme") not in (None, "", "Abgenommen")),
            F("uebergabe.rest", "Restarbeiten", "table", cols=MAENGEL), F("uebergabe.gewaehr", "Beginn der Gewährleistung", "date"),
            F("uebergabe.vertrag", "Instandhaltungsvertrag", "choice", must=True, options=("Abgeschlossen", "Angeboten", "Nicht gewünscht")),
            F("uebergabe.sign", "Unterschriften", "sign", must=True, options=("Betreiber", "Errichter")),
        )),
    )),
    Document("wartungsplan", "Wartungsplan", "Kundendokumentation", basis="DIN EN IEC 62676-4, Phasen 9 und 10", sections=(
        Section("wartungsaufgaben", "Aufgaben", (F("wartung.plan", "Wartungsaufgaben", "table", must=True, default=WARTUNG_STD, cols=(
            ("aufgabe", "Aufgabe", 60, ()), ("intervall", "Intervall", 20, INTERVALLE), ("wer", "Zuständig", 20, ("Betreiber", "Errichter")))),)),
        Section("stoerungen", "Störungen", (
            F("wartung.kontakt", "Störungsannahme", must=True, help="Telefon oder E-Mail"), F("wartung.reaktion", "Vereinbarte Reaktionszeit"),
            F("wartung.naechste", "Nächster Termin", "date"))),
    )),
    Document("wartung", "Wartungsprotokoll", "Protokolle", multi=True, basis="DIN EN IEC 62676-4, Phase 10", sections=(
        Section("wartungstermin", "Termin", (
            F("w.datum", "Datum", "date", must=True), F("w.techniker", "Techniker", must=True),
            F("w.anlass", "Anlass", "choice", must=True, options=("Wartung", "Inspektion", "Störung", "Änderung"), default="Wartung"),
            F("w.meldung", "Gemeldete Störung", "long", must=True, when=lambda v: v.get("w.anlass") == "Störung"))),
        Section("wartungspunkte", "Durchgeführte Arbeiten", (F("auto.wartung", "Arbeiten nach Wartungsplan", "auto", must=True),
                                                             F("w.arbeiten", "Weitere Arbeiten", "long"))),
        Section("teile", "Teile und Software", (F("w.teile", "Getauschte Teile und Updates", "table", cols=(
            ("geraet", "Gerät", 20, ()), ("alt", "Alt", 26, ()), ("neu", "Neu, mit Seriennummer oder Version", 34, ()), ("grund", "Grund", 20, ()))),)),
        Section("wartungsergebnis", "Ergebnis", (
            F("w.ergebnis", "Zustand der Anlage", "choice", must=True, options=("Betriebsbereit", "Eingeschränkt betriebsbereit", "Außer Betrieb")),
            F("w.maengel", "Mängel", "table", cols=MAENGEL), F("w.naechste", "Nächster Termin", "date"), F("w.bemerkung", "Bemerkungen", "long"),
            F("w.sign", "Unterschriften", "sign", must=True, options=("Techniker", "Betreiber")))),
    )),
    Document("betriebsbuch", "Betriebsbuch", "Protokolle", basis="DIN EN IEC 62676-4, Phase 9", sections=(
        Section("eintraege", "Einträge", (F("buch.eintraege", "Einträge", "table", must=True, blank_rows=18,
          help="Störungen, Wartungen, Begehungen, Änderungen, Herausgabe von Aufnahmen", cols=(
            ("datum", "Datum", 13, ()), ("art", "Art", 16, ("Störung", "Wartung", "Inspektion", "Änderung", "Herausgabe", "Einweisung", "Sonstiges")),
            ("was", "Ereignis", 32, ()), ("getan", "Maßnahme", 25, ()), ("wer", "Name", 14, ()))),)),
    )),
    Document("abwaegung", "Interessenabwägung", "Datenschutz", basis="Art. 5, 6 DSGVO, Orientierungshilfe der Datenschutzkonferenz", sections=(
        RECHT,
        Section("zwecke", "Zweck und Anlass je Kamera", (F("auto.interessen", "Zweck und Anlass je Kamera", "auto", must=True),)),
        Section("erforderlich", "Erforderlichkeit", (
            F("ds.alternativen", "Geprüfte mildere Mittel", "long", must=True, help="z. B. Beleuchtung, Schlösser, Zutrittskontrolle, Aufsicht, und warum sie nicht reichen"),
            F("ds.begrenzung", "Begrenzung auf das Nötige", "long", must=True, help="Zeiten, Bildausschnitt, Auflösung"),
            F("auto.privat", "Geschützte Bereiche", "auto"))),
        Section("abwaegen", "Abwägung", (
            F("ds.interessen", "Interessen der Betroffenen", "long", must=True, when=_f), F("ds.ergebnis", "Ergebnis", "long", must=True),
            F("ds.beschaeftigte", "Beschäftigte im Bild", "choice", must=True, options=YES_NO),
            F("ds.betriebsrat", "Regelung für Beschäftigte", "long", must=True, when=lambda v: v.get("ds.beschaeftigte") == "Ja",
              help="Betriebsvereinbarung, falls es einen Betriebsrat gibt. Sonst Information der Beschäftigten"),
            F("ds.pruefung", "Nächste Überprüfung", "date", must=True),
            F("ds.sign", "Unterschrift", "sign", options=("Betreiber",)))),
    )),
    Document("verzeichnis", "Verzeichnis der Verarbeitungstätigkeit", "Datenschutz", basis="Art. 30 DSGVO", sections=(
        Section("verarbeitung", "Verarbeitung", (F("ds.name", "Bezeichnung", must=True, default="Videoüberwachung"), F("ds.seit", "Beginn", "date"))),
        BETREIBER, DSB,
        Section("vvt_zwecke", "Zwecke", (F("auto.zwecke", "Zwecke", "auto", must=True),)),
        RECHT, EMPFAENGER,
        Section("loeschung", "Löschfristen", (F("auto.fristen", "Löschfristen", "auto", must=True),)),
        Section("tom", "Technische und organisatorische Maßnahmen", (F("ds.tom", "Maßnahmen", "multi", must=True, options=TOM), F("ds.tomtext", "Ergänzungen", "long"))),
    )),
    Document("dsfa", "Prüfung auf Datenschutz-Folgenabschätzung", "Datenschutz", basis="Art. 35 DSGVO, WP 248", sections=(
        Section("kriterien", "Kriterien", (F("ds.dsfa", "Kriterien", "checks", must=True, options=tuple((k, t, True) for k, t in DSFA)),),
                intro="Trifft das erste Kriterium zu oder mindestens zwei der übrigen, ist in der Regel eine Folgenabschätzung nötig."),
        Section("dsfa_ergebnis", "Ergebnis", (F("auto.dsfa", "Auswertung", "auto", must=True), F("ds.dsfa_grund", "Begründung", "long", must=True),
                                              F("ds.dsfa_sign", "Unterschrift", "sign", options=("Betreiber",)))),
    )),
    Document("schild", "Hinweisschild", "Datenschutz", alone=True, basis="Art. 13 DSGVO, Muster der Datenschutzkonferenz. Mindestens DIN A4, in Augenhöhe, vor dem überwachten Bereich", sections=(
        BETREIBER, DSB,
        Section("schild_zweck", "Zweck und Rechtsgrundlage", (F("auto.zwecke", "Zwecke", "auto", must=True),
                                                              F("ds.rechtsgrundlage", "Rechtsgrundlage", "choice", must=True, options=BASES, default=BASES[0]),
                                                              F("ds.interesse_kurz", "Berechtigte Interessen", must=True, when=_f, help="Kurz, z. B. Schutz vor Einbruch und Vandalismus"))),
        Section("schild_dauer", "Speicherdauer", (F("auto.dauer", "Speicherdauer", "auto", must=True),)),
        Section("schild_info", "Weitere Informationen", (F("ds.info_ort", "Vollständige Informationen erhalten Sie", must=True, help="z. B. am Empfang oder unter einer Internetadresse"),)),
    )),
    Document("infoblatt", "Informationsblatt zur Videoüberwachung", "Datenschutz", alone=True, basis="Art. 13 DSGVO. Vor Ort zugänglich, als Aushang mindestens DIN A3", sections=(
        BETREIBER, DSB,
        Section("info_zweck", "Zwecke und Rechtsgrundlage", (F("auto.zwecke", "Zwecke", "auto", must=True),
                                                             F("ds.rechtsgrundlage", "Rechtsgrundlage", "choice", must=True, options=BASES, default=BASES[0]),
                                                             F("ds.interesse_kurz", "Berechtigte Interessen", must=True, when=_f))),
        Section("info_dauer", "Speicherdauer", (F("auto.dauer", "Speicherdauer", "auto", must=True),)),
        EMPFAENGER,
        Section("rechte", "Ihre Rechte", (F("auto.rechte", "Ihre Rechte", "auto", must=True),
                                          F("ds.land", "Bundesland der Aufsichtsbehörde", "choice", must=True, options=tuple(LAENDER)))),
    )),
    Document("merkblatt", "Merkblatt zum Hinweisschild", "Datenschutz", alone=True, basis="Regeln zum Schild mit Quellen, passend zu Nutzung und Bundesland", sections=(
        Section("m_pflicht", "Pflicht", (_nutzung, _land, F("auto.schildpflicht", "Pflicht", "auto", must=True))),
        Section("m_regeln", "Regeln", (F("auto.schild_regeln", "Regeln", "auto", must=True),)),
        Section("m_grenzen", "Besonderheiten dieser Nutzung", (F("auto.schild_grenzen", "Besonderheiten", "auto"),)),
        Section("m_quellen", "Quellen", (F("auto.schild_quellen", "Quellen", "auto", must=True),)),
    )),
    Document("anlagenbeschreibung", "Anlagenbeschreibung für Versicherer und Polizei", "Kundendokumentation", optional=True,
             basis="Angaben für das Formblatt VdS 3426. Ersetzt das Formblatt nicht", sections=(
        Section("vds_rahmen", "Regeln und Rechtsrahmen", (
            F("vds.regeln", "Angewandte Richtlinien", "multi", must=True, options=("VdS 2366 Klasse A", "VdS 2366 Klasse B", "VdS 2366 Klasse C",
              "Pflichtenkatalog Polizei Klasse A", "Pflichtenkatalog Polizei Klasse B", "Pflichtenkatalog Polizei Klasse C", "DGUV Vorschrift 25",
              "DIN EN 62676 Grad 1", "DIN EN 62676 Grad 2", "DIN EN 62676 Grad 3", "DIN EN 62676 Grad 4", "ÜEA-Richtlinie Polizei")),
            F("vds.anschluss", "Anschluss an", "choice", must=True, options=("Kein Anschluss", "Leitstelle", "Polizei", "Sonstige Stelle")),
            _nutzung, F("auto.rahmen", "Rechtsrahmen", "auto", must=True),
            F("vds.bereich", "Überwachter Bereich", "multi", must=True, options=("Frei zugänglich", "Nicht frei zugänglich", "Arbeitsstätte")),
            F("vds.nummer", "Kennnummer"))),
        Section("vds_betrieb", "Betrieb und Übertragung", (
            F("vds.modus", "Betriebsart", "choice", must=True, options=("Livebild ohne Aufzeichnung", "Livebild mit Aufzeichnung", "Nur Aufzeichnung")),
            F("vds.uebertragung", "Bildübertragung", "long", must=True, default="Nicht vorhanden"),
            F("vds.stoerung", "Automatische Störungsmeldung", "long", must=True, default="Nicht vorhanden"),
            F("betrieb.fern", "Fernzugriff", "choice", options=("Kein Fernzugriff", "Nur Betreiber", "Betreiber und Errichter", "Leitstelle")),
            F("system.ueberspannung", "Blitz- und Überspannungsschutz", "long"))),
        Section("vds_kameras", "Kameras und Bildspeicherung", (F("auto.vds", "Kameras und Bildspeicherung", "auto", must=True),
                                                               F("vds.klassen", "Klassen je Kamera", "table", cols=(
            ("name", "Kamera", 16, ()), ("klasse", "Klassenkombination", 30, ()), ("umwelt", "Umweltklasse", 18, ("I", "II", "III", "IV")), ("ausloeser", "Auslöser", 36, ()))))),
        Section("vds_abweichung", "Abweichungen", (F("vds.abweichung", "Abweichungen und Begründung", "long", must=True, default="Keine"),)),
        Section("vds_sign", "Bestätigungen", (F("vds.sign", "Unterschriften", "sign", must=True, options=("Errichter", "Betreiber", "Versicherer")),)),
    )),
    Document("montage", "Montageliste", "Intern", internal=True, basis="Arbeitsblatt für die Montage", sections=(
        Section("m_kameras", "Kameras montieren", (F("auto.montage", "Kameras", "auto"),)),
        Section("m_schraenke", "Schränke bestücken", (F("auto.schraenke", "Schränke", "auto"),)),
        Section("m_notizen", "Notizen", (F("auto.alle_notizen", "Notizliste", "auto"),)),
        Section("m_kabel", "Kabel verlegen", (F("auto.kabel", "Kabelliste", "auto"),)),
        Section("m_material", "Material", (F("auto.stueckliste", "Stückliste", "auto"),)),
        Section("m_hinweise", "Hinweise", (F("intern.montage", "Hinweise für die Montage", "long"), F("intern.werkzeug", "Werkzeug und Hilfsmittel", "long"))),
    )),
    Document("kalkulation", "Kalkulation", "Intern", internal=True, basis="Material mit Preisen", sections=(
        Section("k_material", "Material", (F("auto.preise", "Material mit Preisen", "auto"),)),
        Section("k_arbeit", "Arbeit und Nebenkosten", (F("intern.arbeit", "Arbeit und Nebenkosten", "table", cols=(
            ("was", "Leistung", 46, ()), ("menge", "Menge", 14, ()), ("einheit", "Einheit", 14, ("h", "Stück", "pauschal", "km")), ("preis", "€ je Einheit", 14, ()))),)),
        Section("k_summe", "Summe", (F("auto.summe", "Summe", "auto"), F("intern.aufschlag", quiet=True, label="Aufschlag auf Material (%)"), F("intern.mwst", quiet=True, label="Umsatzsteuer (%)", default="19"))),
    )),
    Document("varianten", "Variantenvergleich", "Intern", internal=True, basis="Vergleich der abgelegten Planungsstände", sections=(
        Section("v_vergleich", "Vergleich", (F("auto.varianten", "Vergleich", "auto"),)),
        Section("v_empfehlung", "Empfehlung", (F("intern.empfehlung", "Empfehlung", "long"),)),
    )),
    Document("planungspruefung", "Planungsprüfung", "Intern", internal=True, basis="Offene Punkte der Planung", sections=(
        Section("p_offen", "Offene Punkte", (F("auto.offen", "Offene Punkte", "auto"),)),
    )),
)
BY_KEY = {d.key: d for d in DOCUMENTS}
