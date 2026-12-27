"""Regeln zum Hinweisschild. Arbeitshilfe, keine Rechtsberatung. Quellen geprüft am STAND."""
from __future__ import annotations

from .model import Project

STAND = "27.12.2026"
NUTZUNG = ("Gewerbe, Praxis oder Verein", "Behörde oder öffentliche Stelle", "Mehrfamilienhaus (Vermieter, Eigentümergemeinschaft)",
           "Privat, auch gemeinsame oder fremde Flächen im Bild", "Privat, nur eigener Bereich und eigener Haushalt")
FIRMA, AMT, HAUS, PRIVAT, EIGEN = NUTZUNG
WER = ("Errichter", "Betreiber", "Kein Schild")
VAGE = {"sicherheit", "zu ihrer sicherheit", "zur sicherheit", "überwachung", "videoüberwachung"}

LFD_FAQ = ("LfD Niedersachsen, Häufige Fragen zur Videoüberwachung, Juli 2026", "lfd.niedersachsen.de/download/230036")
LFD_SCHILD = ("LfD Niedersachsen, Hinweisbeschilderung nichtöffentlicher Stellen", "lfd.niedersachsen.de/download/123755")
LFD_BLATT = ("LfD Niedersachsen, Muster für das Informationsblatt", "lfd.niedersachsen.de/download/123757")
NDSG = ("Niedersächsisches Datenschutzgesetz, § 14", "lfd.niedersachsen.de/download/132258")
DSK = ("Datenschutzkonferenz, Orientierungshilfe Videoüberwachung, 2020", "datenschutzkonferenz-online.de/media/oh/20200903_oh_vü_dsk.pdf")
ULD = ("ULD Schleswig-Holstein, Praxisreihe 5 Videoüberwachung, 2024", "datenschutzzentrum.de/uploads/praxisreihe/Praxisreihe-5-Videoueberwachung.pdf")
SACHSEN = ("Sächsische Datenschutzbeauftragte, Private Kameras im Wohnumfeld, 27.11.2025",
           "datenschutz.sachsen.de/download/20251127_Private_Kameras_-_Was_ist_bei_der_Videoueberwachung_im_Wohnumfeld_erlaubt.pdf")
IHK = ("IHK Osnabrück, Datenschutzgerechte Videoüberwachung (Beschäftigte)",
       "ihk.de/osnabrueck/recht-und-fair-play/recht/datenschutzrecht/datenschutzgerechte-videoueberwachung-6221042")
BAYERN = ("BayLDA, Videoüberwachung durch Privatpersonen", "lda.bayern.de/media/Informationen_zur_Videoueberwachung_durch_Privatpersonen.pdf")
EUGH = ("EuGH, C-422/24, 18.12.2025 (Hinweis in zwei Stufen)", "curia.europa.eu/site/upload/docs/application/pdf/2025-12/cp250161de.pdf")
BGH = ("BGH, V ZR 220/12, 24.05.2013 (Eigentümergemeinschaft), Zusammenfassung bei Haufe",
       "haufe.de/immobilien/verwaltung/bgh-videoueberwachung-in-weg-grundsaetzlich-erlaubt_258_188840.html")


def _value(p: Project, key: str) -> str:
    v = p.docs.get("werte")
    v = v.get(key) if isinstance(v, dict) else ""
    return v if isinstance(v, str) else ""


def use(p: Project) -> str:
    v = _value(p, "schild.nutzung")
    return v if v in NUTZUNG else ""


def land(p: Project) -> str:
    return _value(p, "ds.land")


def who(p: Project) -> str:
    v = _value(p, "schild.wer")
    return v if v in WER else WER[0]


def duty(p: Project) -> bool | None:
    """Ist ein Schild vorgeschrieben? None, solange die Nutzung nicht angegeben ist."""
    return None if not use(p) else use(p) != EIGEN


def planned(p: Project) -> bool:
    """Ein Schild gehört zur Anlage: vorgeschrieben, noch ungeklärt oder freiwillig."""
    return duty(p) is not False or who(p) != WER[2]


def signs(p: Project) -> list:
    return sorted((d for d in p.devices() if d.type == "sign"), key=lambda d: d.name)


def reason(p: Project) -> str:
    u = use(p)
    if u == FIRMA:
        return "Die DSGVO gilt. Betroffene sind beim Betreten zu informieren (Art. 13 DSGVO)."
    if u == AMT:
        return ("Pflicht nach § 14 Abs. 2 NDSG und Art. 13 DSGVO." if land(p) == "Niedersachsen" else
                "Pflicht nach Art. 13 DSGVO und dem Datenschutzgesetz des Landes oder § 4 BDSG.")
    if u == HAUS:
        return "Gemeinschaftsflächen gehören nicht zum privaten Bereich. Die DSGVO gilt (Art. 13)."
    if u == PRIVAT:
        return "Das Bild reicht über den eigenen Bereich hinaus. Damit gilt die DSGVO auch für Privatpersonen (Art. 13)."
    if u == EIGEN:
        return ("Die DSGVO gilt nicht, solange nur der persönliche oder familiäre Bereich im Bild ist (Art. 2 Abs. 2 Buchst. c). "
                "Ein Schild ist trotzdem ratsam, wenn Lieferanten, Handwerker oder Besucher ins Bild kommen.")
    return ""


def limit_days(p: Project) -> float:
    """Speicherdauer, ab der die Aufsicht eine besondere Begründung verlangt."""
    return 2.0 if land(p) == "Niedersachsen" else 3.0


def rules(p: Project) -> list[tuple[str, str]]:
    n = land(p) == "Niedersachsen"
    return [
        ("Zeitpunkt", "Vor dem Betreten des überwachten Bereichs erkennbar, an jedem Zugang."),
        ("Anbringung", "Etwa in Augenhöhe, gut sichtbar und lesbar. Empfohlen mindestens DIN A4."),
        ("Inhalt des Schildes", "Kamerasymbol, Name und Kontakt des Verantwortlichen, Datenschutzbeauftragter falls benannt, Zwecke, Rechtsgrundlage, "
                                "berechtigtes Interesse, Speicherdauer, Rechte der Betroffenen, Fundstelle der vollständigen Informationen."),
        ("Zweck", "Konkret benennen, z. B. „Schutz vor Einbruch und Vandalismus“. „Zu Ihrer Sicherheit“ reicht nicht."),
        ("Informationsblatt", "Alle Angaben nach Art. 13 DSGVO, leicht zugänglich vor Ort, z. B. am Empfang. Ein Aushang hat empfohlen mindestens DIN A3. "
                              "Nur im Internet reicht nicht."),
        ("Speicherdauer", "Niedersachsen: grundsätzlich höchstens 48 Stunden. Länger nur in begründeten Ausnahmefällen." if n else
         "In der Regel höchstens 72 Stunden. Länger nur mit besonderer Begründung."),
        ("Verantwortung", "Verantwortlich nach DSGVO ist, wer über Zweck und Mittel entscheidet, in der Regel der Betreiber. "
                          "Das Anbringen kann er dem Errichter überlassen."),
        ("Grenze", "Das Schild macht eine unzulässige Überwachung nicht zulässig. Fehlende Information kann ein Bußgeld auslösen (Art. 83 Abs. 5 DSGVO)."),
    ]


def limits(p: Project) -> list[tuple[str, str]]:
    """Besonderheiten der gewählten Nutzung."""
    u = use(p)
    if u in (FIRMA, AMT):
        return [("Beschäftigte", "Keine ständige Kontrolle. Zusätzlich § 26 BDSG beachten und den Betriebs- oder Personalrat beteiligen."),
                ("Sperrzonen", "Umkleiden, Toiletten und Sozialräume nicht überwachen."),
                ("Straße und Nachbarn", "Öffentlichen Raum und Nachbargrundstücke aussparen oder maskieren.")]
    if u == HAUS:
        return [("Eigentümergemeinschaft", "Zweck, Zugriff, Verwendung und Löschfrist vorher durch Beschluss festlegen (BGH V ZR 220/12)."),
                ("Einzelne Bewohner", "Dürfen Gemeinschaftsflächen in der Regel nicht selbst überwachen.")]
    if u == PRIVAT:
        return [("Grundstücksgrenze", "Die Überwachung endet in der Regel an der Grenze des eigenen Grundstücks."),
                ("Nachbarn", "Nachbargrundstücke und Bereiche mit Wegerecht aussparen."),
                ("Türkamera", "Nur beim Klingeln, nur kurz und ohne dauerhafte Speicherung.")]
    if u == EIGEN:
        return [("Grenze", "Gilt nur, solange Gehweg, Nachbargrundstück und Gemeinschaftsflächen nicht im Bild sind."),
                ("Vermietung, Gewerbe", "Bei beruflicher oder gewerblicher Nutzung entfällt die Ausnahme.")]
    return []


def sources(p: Project) -> list[tuple[str, str]]:
    n, u = land(p) == "Niedersachsen", use(p)
    out = [DSK, EUGH, LFD_SCHILD, LFD_BLATT]
    if n:
        out.insert(0, LFD_FAQ)
    if n and u == AMT:
        out.append(NDSG)
    if u == FIRMA:
        out.append(IHK)
    if land(p) == "Schleswig-Holstein":
        out.append(ULD)
    if u == HAUS:
        out += [BGH, SACHSEN]
    if u in (PRIVAT, EIGEN):
        out += [BAYERN, SACHSEN]
    return out


def problems(p: Project) -> list[tuple[str, bool]]:
    """Für die Planungsprüfung: (Text, zu klären)."""
    out = []
    if duty(p) is None:
        out.append(("Hinweisschild: Art der Nutzung fehlt, die Pflicht ist noch nicht geklärt", True))
    if duty(p) and who(p) == WER[2]:
        out.append(("Hinweisschild ist vorgeschrieben, vorgesehen ist keines", True))
    elif duty(p) and not signs(p):
        out.append(("Noch kein Hinweisschild im Plan", False))
    return out
