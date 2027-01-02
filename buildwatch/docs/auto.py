"""Inhalte, die sich aus der Planung ergeben. Niemand trägt sie im Dokument noch einmal ein."""
from __future__ import annotations

from .. import calc, capacity, catalog, floors, hardware, heads, limits, notes, power, products, racks, signs
from ..calc import _num, days_text
from ..model import Device
from .engine import BOX, Card, Context, Heading, Images, Pairs, Plan, Table, Text
from .forms import BY_KEY, DOCUMENTS, LAENDER


def blocks(book, key: str, ctx: Context) -> list:
    return _BLOCKS[key.removeprefix("auto.")](book, ctx)


def missing(book, key: str, run: str = "") -> list[tuple[str, str]]:
    """Offene Pflichtangaben: (Text, Geräte-ID)."""
    k = key.removeprefix("auto.")
    cams = cameras(book)
    if k in _PER_CAMERA:
        if not cams:
            return [("Noch keine Kamera geplant", "")]
        return [(f"{d.name}: {t} fehlt", d.id) for d in cams for t, ok in _PER_CAMERA[k] if not ok(book, d)]
    if k == "plaene" and not book.p.sheets:
        return [("Noch kein Plan geladen", "")]
    if k in ("pruef_kameras", "pruef_system"):
        res = results(book)
        n = sum(1 for t in tests(book) if t.must and t.group == k and not res.get(t.id, {}).get("r"))
        return [(f"{n} Prüfpunkte ohne Ergebnis", "")] if n else []
    if k == "wartung":
        done = _dict(book.values.get(f"{run}/w.ergebnisse"))
        n = sum(1 for r in plan_tasks(book) if not _dict(done.get(r["aufgabe"])).get("r"))
        return [(f"{n} Arbeiten ohne Ergebnis", "")] if n else []
    if k == "unterlagen":
        return []
    if k == "schildpflicht" and signs.duty(book.p) and signs.who(book.p) == signs.WER[2]:
        return [("Ein Schild ist vorgeschrieben, vorgesehen ist keines", "")]
    if k in ("schildpflicht", "schild_aufgabe", "rahmen"):
        return []  # fehlt nur die Nutzung, und die steht schon als eigene Angabe da
    if k == "schild_orte":
        got = signs.signs(book.p)
        return [(f"{d.name}: Standort fehlt", d.id) for d in got if not d.mount.strip()] or ([] if got else [("Noch kein Hinweisschild im Plan", "")])
    return [] if blocks(book, key, Context(run=run)) else [("Angabe fehlt", "")]


_PER_CAMERA = {
    "aufgaben": (("überwachter Bereich", lambda b, d: d.area.strip()), ("Zweck", lambda b, d: d.purpose.strip()), ("Zielstufe", lambda b, d: d.goal)),
    "zwecke": (("Zweck", lambda b, d: d.purpose.strip()),),
    "standorte": (("Montageort", lambda b, d: d.mount.strip()), ("Lichtverhältnisse", lambda b, d: d.light.strip())),
    "interessen": (("Zweck", lambda b, d: d.purpose.strip()), ("Anlass", lambda b, d: d.interest.strip())),
    "aufzeichnung": (("Begründung der Speicherdauer", lambda b, d: calc.retention(b.p, d) <= signs.limit_days(b.p) or d.retention_reason.strip()),),
    "fristen": (("Begründung der Speicherdauer", lambda b, d: calc.retention(b.p, d) <= signs.limit_days(b.p) or d.retention_reason.strip()),),
    "dauer": (), "geraete": (), "vds": (),
}


def _dict(v) -> dict:
    return v if isinstance(v, dict) else {}


def cameras(book) -> list[Device]:
    return sorted((d for d in book.p.devices() if catalog.is_camera(d)), key=lambda d: d.name)


def _title(d: Device) -> str:
    return d.product or catalog.get(d.type).label


def _join(names) -> str:
    return ", ".join(sorted(names))


# --- Projekt ---
def _revisions(book, ctx):
    rows = [[r.index, r.date, r.text, r.author] for r in book.p.revisions]
    return [Table(["Index", "Datum", "Änderung", "Name"], rows, [10, 16, 52, 22])] if rows else []


# --- Betriebsanforderungen ---
def _goal(book, d) -> tuple[str, str]:
    if d.goal is None:
        return "", ""
    lev = catalog.goal_level(book.p.settings.norm, d.goal)
    return lev.name, f"{_num(d.goal)}\u00a0px/m" + (f" in {_num(d.goal_dist)}\u00a0m" if d.goal_dist else "")


def _tasks(book, ctx):
    rows = []
    plan = {d.id: s for s in book.p.sheets for d in s.devices}
    for d in cameras(book):
        name, soll = _goal(book, d)
        got = f"{calc.density_at(plan[d.id], d, d.goal_dist, book.p.settings.target_h):.0f} px/m" if d.goal_dist else ""
        rows.append([d.name, d.area, d.purpose, name, soll, got])
    return [Table(["Kamera", "Überwachter Bereich", "Zweck", "Zielstufe", "Gefordert", "Geplant"], rows, [10, 24, 27, 14, 15, 10])] if rows else []


def _zone_area(r) -> str:
    if not r.area and not r.cut:
        return "ohne Maßstab"
    return f"{_num(r.area)} m²" + (f", ohne {_join(r.cut)}" if r.cut else "")


def _zones(book, ctx):
    rows = []
    for s in book.p.sheets:
        names = {d.id: d.name for d in s.devices}
        for z, r in s.zone_pairs(book.zones(s)):
            if z.kind == "watch":
                lv = catalog.levels(book.p.settings.norm)
                rows.append([z.name, s.place(z, r.floor), lv[min(z.level, len(lv) - 1)].name, _zone_area(r),
                             f"{r.share * 100:.0f} %" if r.area else "",
                             _join(names.get(i, "") for i in r.devices)])
    return [Heading("Überwachungszonen", 3), Table(["Zone", "Plan", "Mindeststufe", "Fläche", "Erfüllt auf", "Kameras"], rows, [20, 17, 16, 19, 11, 17])] if rows else []


def _recording(book, ctx):
    rows = [[d.name, catalog.REC_MODES.get(d.rec_mode, d.rec_mode), f"{d.fps} Bilder/s", days_text(calc.retention(book.p, d)), d.retention_reason]
            for d in cameras(book)]
    long = any(r[4].strip() for r in rows)
    head, widths = ["Kamera", "Betrieb", "Bildrate", "Speicherdauer", "Begründung"], [12, 18, 14, 18, 38]
    if not long:
        rows, head, widths = [r[:4] for r in rows], head[:4], widths[:4]
    return [Table(head, rows, widths)] if rows else []


# --- Begehung ---
def _sites(book, ctx):
    rows = []
    for s in book.p.sheets:
        for d in sorted(s.devices, key=lambda d: d.name):
            if catalog.is_camera(d):
                light = "\n".join(t for t in (d.light, calc.sun_hint(d, s)) if t)
                rows.append([d.name, s.place(d), d.mount, floors.height_text(s, d), light])
    return [Table(["Kamera", "Plan", "Montageort und Untergrund", "Höhe", "Lichtverhältnisse"], rows, [11, 18, 26, 18, 27])] if rows else []


def _photos(book, ctx):
    names = {d.id: d.name for d in book.p.devices()}
    items = [(f.image, ": ".join(t for t in (names.get(f.device, ""), f.caption) if t)) for f in book.p.photos if f.kind == "ort" and f.image]
    return [Images(items)] if items else []


# --- Systemplanung ---
def _plans(book, ctx):
    if not book.p.sheets:
        return []
    rows = [[s.name, str(len(s.devices)), s.scale_source or ("Strecke angelegt" if s.m_per_px else "Kein Maßstab")] for s in book.p.sheets]
    return [Table(["Plan", "Geräte", "Herkunft des Maßstabs"], rows, [50, 15, 35]),
            Text("Die Pläne liegen am Ende dieses Dokuments bei.", muted=True), *(Plan(s, f) for s in book.p.sheets for f in s.views())]


def _plan_notes(book, ctx):
    return _all_notes(book, ctx) if notes.mode(book.p) == notes.LISTE else []


def _all_notes(book, ctx):
    """Für interne Unterlagen: immer, dort gibt es keinen Plan mit dem Text."""
    rows = [[str(x.nr), x.ref, x.place, x.text] for x in notes.items(book.p)]
    return [Table(["Nr.", "Bezug", "Plan", "Notiz"], rows, [7, 18, 23, 52])] if rows else []


def _cards_on(book) -> bool:
    return not book.hidden(BY_KEY["system"], "kameras")


def _devices(book, ctx):
    rows = []
    for s in book.p.sheets:
        for d in sorted(s.devices, key=lambda d: (catalog.get(d.type).group != "video", d.name)):
            serial = "" if catalog.is_camera(d) and _cards_on(book) else d.serial
            rows.append([d.name, catalog.get(d.type).label, d.product, s.place(d), serial])
    head, widths = ["Kennzeichen", "Gerät", "Produkt", "Plan", "Seriennummer"], [12, 22, 27, 22, 17]
    keep = [i for i in range(5) if i < 4 or any(r[i] for r in rows)]
    return [Table([head[i] for i in keep], [[r[i] for i in keep] for r in rows], [widths[i] for i in keep])] if rows else []


def _head_text(d, sheet, cov, i, v, short=False) -> str:
    """Einstellung eines Sensors für den Monteur."""
    tilt = cov.heads[i].tilt if cov and cov.heads and v.tilt_auto else v.tilt
    if short:
        return f"{i + 1}: {_num(v.bearing, 0)}°, Neigung {_num(tilt, 0)}°, Winkel {_num(v.hfov, 0)}°"
    way = calc.compass(v, sheet)
    return (f"{_num(v.bearing)}° im Plan" + (f", {calc.compass_text(way)}" if way is not None else "")
            + f", Neigung {_num(tilt, 0)}°, Bildwinkel {_num(v.hfov)}°, Brennweite {_num(v.focal, 2)} mm")


def _cards(book, ctx):
    out = []
    st = book.p.settings
    pics = {}
    for f in book.p.photos:
        if f.image and f.device and f.kind in ("tag", "nacht"):
            pics.setdefault(f.device, []).append((f.image, f.caption or catalog.PHOTO_KINDS[f.kind]))
    for s in book.p.sheets:
        covs = book.coverages(s)
        for d in sorted(s.devices, key=lambda d: d.name):
            if not catalog.is_camera(d):
                continue
            cov = covs.get(d.id)
            tilt = cov.tilt if cov and d.tilt_auto else d.tilt
            way = calc.compass(d, s)
            rows = [("Überwachter Bereich", "" if ctx.has("anforderungen") else d.area),
                    ("Zweck", "" if ctx.has("anforderungen") else d.purpose),
                    ("Montage", ", ".join(t for t in (s.floor_name(d.floor) if s.floors else "", floors.height_text(s, d), "" if ctx.has("begehung") else d.mount) if t)),
                    *([(f"Sensor {i + 1}", _head_text(d, s, cov, i, v)) for i, v in enumerate(heads.views(d))] if heads.mixed(d) else [
                    ("Blickrichtung", f"{_num(d.bearing)}° im Plan" + (f", {calc.compass_text(way)}" if way is not None else "") + f", Neigung {_num(tilt, 0)}°"),
                    ("Bildwinkel", f"{_num(d.hfov)}°" + (f", je {len(d.heads)} Sensoren" if len(d.heads) > 1 else "") + f", Brennweite {_num(d.focal, 2)} mm")]),
                    ("Auflösung", f"{d.res_w} × {d.res_h}, {d.codec}")]
            if cov and not cov.visible.is_empty:
                rows.append(("Sichtbereich", f"{_num(cov.near)} bis {_num(cov.reach)} m" + (", bei Nacht" if st.night else "")))
            if p := products.find(d.product):
                zoom, when = limits.ZOOMS[p.spec.zoom]
                rows.append(("Verstellbar", f"Zoom {zoom}, {when}" if p.spec.zoom != "fest" else "Festbrennweite, kein optischer Zoom"))
            if cov and cov.below:
                rows.append(("Sieht auch auf", ", ".join(f"{s.floor_name(k)} ({_num(c.near)} bis {_num(c.reach)} m)" for k, c in cov.below.items())))
            rows.append(("Infrarot", "nicht vorhanden" if d.ir_m == 0 else "" if d.ir_m is None else f"bis {_num(d.ir_m)} m"))
            if (p := products.find(d.product)) and (p.traits.ip or p.traits.ik):
                rows.append(("Schutzart", ", ".join([*p.traits.ip, *([f"IK{p.traits.ik:02d}"] if p.traits.ik else [])])))
            if d.lpr:
                x = calc.plate(s, d)
                rows.append(("Kennzeichen", f"{x.px:.0f} px breit in {_num(d.lpr_dist)} m, Winkel {x.angle:.0f}°, Belichtung höchstens 1/{1 / x.shutter:.0f} s bei {_num(d.lpr_speed)} km/h"))
            rows += [("Zubehör", ", ".join(d.accessories)), ("Seriennummer", d.serial), ("Firmware", d.firmware)]
            out.append(Card(d.name, _title(d), [r for r in rows if r[1]], pics.get(d.id, [])))
    return out


def _network(book, ctx):
    p, out = book.p, []
    head, widths = ["Anschluss", "Gerät", "Produkt", "PoE", "IP-Adresse", "MAC-Adresse"], [12, 14, 26, 10, 18, 20]

    def row(d):
        return [str(d.port) if d.port else "", d.name, _title(d), f"{_num(d.poe_w)} W" if d.poe_w else "", d.ip, d.mac]

    def table(ds):
        rows = [row(d) for d in sorted(ds, key=lambda d: (d.port or 999, d.name))]
        keep = [i for i in range(6) if any(r[i] for r in rows)]
        return Table([head[i] for i in keep], [[r[i] for i in keep] for r in rows], [widths[i] for i in keep])
    names = {d.id: d.name for d in p.devices()}
    cabinet = {d.id: names[d.rack] for d in p.devices() if d.rack in names}
    for h in p.devices():
        x = calc.switch_load(p, h) if h.type in ("switch", "nvr") else None
        if x and x.members:
            out.append(Heading(f"{h.name}, {_title(h)}", 3))
            facts = [f"eingebaut in {cabinet[h.id]}" if h.id in cabinet else "", f"PoE {_num(x.poe_w)} W von {_num(h.poe_budget)} W", f"{len(x.members)} von {h.ports} Anschlüssen belegt" if h.ports else "", h.ip]
            out.append(Text(", ".join(f for f in facts if f)))
            out.append(table(x.members))
    rest = [d for d in p.devices() if not d.switch and (d.poe_w or d.ip) and not calc.switch_load(p, d).members]
    if rest:
        if out:
            out.append(Heading("Noch keinem Switch zugeordnet" if any(d.poe_w for d in rest) else "Weitere Netzwerkgeräte", 3))
        out.append(table(rest))
    return out


def _ups(book, ctx):
    p, rows = book.p, []
    for u in p.devices():
        if u.type == "ups":
            m = calc.ups_minutes(p, u)
            rows.append([u.name, u.product, f"{_num(u.ups_wh)} Wh", f"{_num(calc.ups_load_w(p, u))} W", f"{m:.0f} min" if m else "",
                         _join(d.name for d in p.devices() if d.ups == u.id)])
    return [Heading("Notstrom", 3), Table(["USV", "Produkt", "Kapazität", "Last", "Laufzeit", "Versorgt"], rows, [12, 22, 14, 14, 14, 24]),
            Text("Laufzeit gerechnet mit 90 % Wirkungsgrad und neuen Akkus.", muted=True)] if rows else []


def _capacity(p, rec):
    """Abgleich mit dem Rekorder: was in welcher Qualität geht."""
    c = capacity.compare(p, rec)
    rows = [[s.res, s.fps if s.fps != s.res else "", _num(s.mbit), f"{_num(s.tb, 2)} TB", "ja" if s.fits else "nein", "offen" if s.count is None else str(s.count), s.by] for s in c.steps]
    return [Text(" ".join(t for t in (c.verdict, c.live) if t)),
            Table(["Auflösung", "Bildrate", "Mbit/s", "Speicher", "Alle Kameras", "Möglich", "Grenze"], rows, [24, 18, 10, 12, 12, 10, 14], right=(2, 3, 5)),
            Text("Möglich: Zahl der Kameras bei gleicher Mischung der Modelle. " + " ".join(c.notes), muted=True)]


def _storage(book, ctx):
    p, out = book.p, []
    recs = [d for d in p.devices() if d.type == "nvr"]

    def table(ds):
        rows = [[d.name, f"{_num(calc.bitrate_mbit(d))}", f"{_num(calc.storage_tb(p, d), 2)}"] for d in sorted(ds, key=lambda d: d.name)]
        rows.append(["Summe", _num(sum(calc.bitrate_mbit(d) for d in ds)), _num(sum(calc.storage_tb(p, d) for d in ds), 2)])
        return Table(["Kamera", "Mbit/s", "TB"], rows, [50, 25, 25], right=(1, 2), total=True)
    for r in recs:
        x = calc.recorder_load(p, r)
        out.append(Heading(f"{r.name}, {_title(r)}", 3))
        out.append(Pairs([("Festplatten", f"{r.disks} × {_num(r.disk_tb)} TB, {'ohne RAID' if r.raid == 'ohne' else r.raid}, {_num(x.usable_tb)} TB nutzbar"),
                          *([("Kanäle", f"{sum(len(d.heads) for d in x.members)} von {r.channels}")] if r.channels else [])]))
        if x.members:
            out.append(table(x.members))
            out += _capacity(p, r)
    rest = [d for d in cameras(book) if not d.recorder and d.rec_mode != "live"]
    if rest:
        if recs:
            out.append(Heading("Noch keinem Rekorder zugeordnet", 3))
        out.append(table(rest))
    if out:
        out.append(Text("Datenraten sind Richtwerte. Maßgeblich ist die Messung im Betrieb.", muted=True))
    return out


def _cables(book, ctx):
    p, rows = book.p, []
    names = racks.labels(p)
    for s in p.sheets:
        for c in s.cables:
            n = calc.cable_length(s, c, p.settings.cable_reserve)
            rows.append([c.name, catalog.CABLES.get(c.kind, (c.kind,))[0], names.get(c.start, ""), names.get(c.end, ""),
                         f"{_num(n)} m" if n is not None else "", c.route])
    head, widths = ["Kabel", "Art", "Von", "Nach", "Länge", "Verlegung"], [14, 24, 12, 12, 12, 26]
    keep = [i for i in range(6) if i < 5 or any(r[i] for r in rows)]
    return [Table([head[i] for i in keep], [[r[i] for i in keep] for r in rows], [widths[i] for i in keep]),
            Text(f"Längen mit {_num(p.settings.cable_reserve)} % Reserve.", muted=True)] if rows else []


def _power(book, ctx):
    x, out = power.analyse(book.p), []
    feeds = [f for f in x.feeds if f.circuits or f.children]
    if x.circuits:
        out.append(Table([*power.CIRCUIT_HEAD[:-1], "Ergebnis"], [power.circuit_row(c) for c in x.circuits], [21, 9, 9, 11, 12, 17, 10, 11]))
    if feeds:
        out += [Heading("Zentralen und Netzteile", 3), Table([*power.FEED_HEAD[:-1], "Ergebnis"], [power.feed_row(f) for f in feeds], [18, 15, 16, 15, 14, 11, 11])]
    if x.poe:
        out += [Heading("PoE-Leitungen", 3), Table([*power.POE_HEAD[:-1], "Ergebnis"], [power.poe_row(w) for w in x.poe], [12, 12, 11, 9, 10, 25, 10, 11])]
    missing = dict.fromkeys(n for y in (*(c.open_rest + c.open_alarm for c in x.circuits), *(f.open for f in feeds)) for n in y)
    if missing:
        out.append(Text(f"Ohne Herstellerwert: {', '.join(missing)}."))
    if x.circuits or feeds:
        out += [Text(t, muted=True) for t in (power.LAWS[0], power.LAWS[1], power.LAWS[3])]
    elif out:
        out.append(Text("PoE gerechnet nach IEEE 802.3 mit 12,5 Ω je 100 m Schleife.", muted=True))
    return out


def _qty(x) -> str:
    return f"{x.qty:.0f} {x.unit}"


def _bom(book, ctx):
    rows = [[_qty(x), x.name, x.kind if x.kind != x.name else "", _join(x.used)] for x in calc.bom(book.p)]
    return [Table(["Menge", "Artikel", "Art", "Für"], rows, [12, 40, 24, 24])] if rows else []


# --- Prüfung ---
class Test:
    def __init__(self, id, group, head, text, soll, must=True):
        self.id, self.group, self.head, self.text, self.soll, self.must = id, group, head, text, soll, must


def tests(book) -> list[Test]:
    """Prüfpunkte aus der Planung. Die Kennung bleibt gleich, damit Ergebnisse bei Änderungen erhalten bleiben."""
    p, out = book.p, []
    st = p.settings
    plan = {d.id: s for s in p.sheets for d in s.devices}
    seen = {i for s in p.sheets for z, r in s.zone_pairs(book.zones(s)) if z.kind == "private" for i in r.devices}
    masked = any(z.kind == "private" and z.masked for s in p.sheets for z in s.zones)
    for d in cameras(book):
        t = lambda k, text, soll, must=True: out.append(Test(f"{d.id}.{k}", "pruef_kameras", d.name, text, soll, must))
        t("bild", "Bildausschnitt", d.area or "Bereich laut Lageplan")
        name, soll = _goal(book, d)
        t("dichte", "Bildqualität am Ziel", f"{name}, mindestens {soll}" if name else "Zielstufe laut Betriebsanforderungen")
        t("nacht", "Bild bei Dunkelheit", "Ziel erkennbar, keine Überstrahlung")
        if d.id in seen or masked:
            t("maske", "Privatbereiche", "Nicht im Bild oder maskiert")
        if d.rec_mode != "live":
            t("rec", "Aufzeichnung und Wiedergabe", f"{catalog.REC_MODES.get(d.rec_mode, '')}, {d.fps} Bilder/s")
        prod = products.find(d.product)
        if not prod or prod.traits.mic != "-":
            t("ton", "Tonaufnahme", "Eingeschaltet laut Planung" if d.audio else "Abgeschaltet")
        if d.pan_range:
            t("ptz", "Schwenken, Neigen, Zoom", "Alle Positionen erreichbar", False)
        if d.lpr:
            t("lpr", "Kennzeichen lesbar", f"Bei {_num(d.lpr_speed)} km/h, Belichtung höchstens 1/{1 / calc.plate(plan[d.id], d).shutter:.0f} s")
        t("sitz", "Befestigung und Abdichtung", "Fest, Kabeleinführung dicht", False)
        t("schild", "Beschriftung", d.name, False)
    s = lambda k, text, soll, must=True: out.append(Test(f"anlage.{k}", "pruef_system", "", text, soll, must))
    terms = sorted({calc.retention(p, d) for d in cameras(book)} - {0})
    if terms:
        s("loeschen", "Automatische Löschung", "Nach " + " / ".join(days_text(x) for x in terms))
    s("zeit", "Uhrzeit und Sommerzeit", "Mit Zeitserver abgeglichen")
    s("rechte", "Benutzer und Zugriffsrechte", "Laut Betriebsanforderungen")
    s("kennwort", "Kennwörter", "Kein Werkszugang mehr aktiv")
    if terms:
        s("export", "Export einer Aufnahme", "Auf fremdem Rechner abspielbar")
    if signs.planned(p):
        s("hinweis", "Hinweisschilder", "Vor Betreten des Bereichs lesbar, Angaben zutreffend"
          + (". Aufgabe des Betreibers" if signs.who(p) == "Betreiber" else ""), signs.duty(p) is not False)
    s("anlauf", "Wiederanlauf nach Stromausfall", "Selbsttätig, ohne Verlust alter Aufnahmen")
    for u in p.devices():
        if u.type == "ups":
            m = u.ups_min or calc.ups_minutes(p, u)
            s(f"usv.{u.id}", f"Betrieb an {u.name}", f"Mindestens {m:.0f} min" if m else "Anlage läuft ohne Netz weiter")
    for h in p.devices():
        if h.type in ("switch", "nvr") and (x := calc.switch_load(p, h)).members:
            s(f"poe.{h.id}", f"PoE-Last an {h.name}", f"Höchstens {_num(h.poe_budget)} W, geplant {_num(x.poe_w)} W", False)
    s("meldung", "Meldung bei Kamera- oder Plattenausfall", "Kommt beim Empfänger an", False)
    s("fern", "Fernzugriff", str(book.raw("betrieb.fern", "") or "Nur für Berechtigte"), False)
    s("firmware", "Firmware", "Aktueller Stand auf allen Geräten", False)
    s("vde", "Elektrische Prüfung neuer Stromkreise", "Protokoll nach DIN VDE 0100-600 liegt bei", False)
    names = racks.labels(p)
    for sh in p.sheets:
        for c in sh.cables:
            way = " – ".join(names[i] for i in (c.start, c.end) if i in names)
            out.append(Test(f"{c.id}.kabel", "pruef_kabel", "", f"{c.name}" + (f" ({way})" if way else ""),
                            {"power": "Schutzmaßnahmen geprüft", "alarm": "Durchgang, Isolation", "fiber": "Dämpfung im Grenzwert"}.get(c.kind, "Messung der Strecke bestanden"), False))
    return out


RESULT = {"": "", "ok": "In Ordnung", "nok": "Mangel", "na": "Entfällt"}


def results(book) -> dict:
    v = _dict(book.values.get("pruefung.punkte"))
    return {k: x for k, x in v.items() if isinstance(x, dict)}


def _tests(group):
    def make(book, ctx):
        res, hide = results(book), book.layout("pruefung")["aus"]
        rows, groups, last = [], {}, None
        for t in tests(book):
            if t.group != group or not t.must and (t.id in hide or t.id.split(".")[-1] in hide):
                continue
            if t.head and t.head != last:
                groups[len(rows)] = last = t.head
            r = res.get(t.id, {})
            rows.append([t.text, t.soll, str(r.get("w", "")), RESULT.get(r.get("r", ""), ""), str(r.get("n", ""))])
        return [Table(["Prüfpunkt", "Soll", "Ist", "Ergebnis", "Bemerkung"], rows, [27, 31, 12, 13, 17], groups)] if rows else []
    return make


# --- Übergabe und Wartung ---
def handover_docs(book) -> list[str]:
    from .engine import bundle_members
    return [k for k in bundle_members(book) if k != "uebergabe" and (not BY_KEY[k].multi or book.runs(BY_KEY[k]))] \
        + [d.key for d in DOCUMENTS if d.alone and signs.planned(book.p)]


def _papers(book, ctx):
    got = _dict(book.values.get("uebergabe.unterlagen"))
    rows = [[BY_KEY[k].title, BOX.get(_dict(got.get(k)).get("r", ""), "")] for k in handover_docs(book)]
    return [Table(["Unterlage", "Übergeben"], rows, [80, 20])]


def plan_tasks(book) -> list[dict]:
    return [r for r in book.raw("wartung.plan") if str(r.get("aufgabe", "")).strip()]


def _service(book, ctx):
    got = _dict(book.values.get(f"{ctx.run}/w.ergebnisse"))
    rows = [[str(r["aufgabe"]), RESULT.get(_dict(got.get(r["aufgabe"])).get("r", ""), ""), str(_dict(got.get(r["aufgabe"])).get("n", ""))]
            for r in plan_tasks(book)]
    return [Table(["Arbeit", "Ergebnis", "Bemerkung"], rows, [56, 14, 30])] if rows else []


# --- Hinweisschild ---
def _duty(book, ctx):
    p, d = book.p, signs.duty(book.p)
    if d is None:
        return [Pairs([("Art der Nutzung", ""), ("Hinweisschild vorgeschrieben", "")])]
    return [Pairs([("Art der Nutzung", signs.use(p)), *([("Bundesland", signs.land(p))] if signs.land(p) else []),
                   ("Hinweisschild vorgeschrieben", "Ja" if d else "Nein, aber ratsam"), ("Grund", signs.reason(p))])]


def _sign_task(book, ctx):
    p, w = book.p, signs.who(book.p)
    if w == signs.WER[2]:
        return [Pairs([("Aufgabe", "Es ist kein Hinweisschild vereinbart."), ("Grund", signs.reason(p))])]
    after = "Der Betreiber hält Schild und Informationsblatt lesbar und aktuell. Er bleibt nach DSGVO verantwortlich."
    if w == "Errichter":
        return [Pairs([("Aufgabe", "Der Errichter liefert die Hinweisschilder und bringt sie an."), ("Danach", after)])]
    return [Pairs([("Aufgabe", "Der Errichter übergibt die Aufgabe an den Betreiber. Der Betreiber beschafft die Hinweisschilder, bringt sie vor dem überwachten "
                               "Bereich an und legt das Informationsblatt aus."),
                   ("Schild vorgeschrieben", {True: "Ja. ", False: "Nein, aber ratsam. "}.get(signs.duty(p), "") + signs.reason(p)),
                   *([("Vor dem Betrieb", "Die Kameras nehmen erst auf, wenn die Schilder hängen.")] if signs.duty(p) is not False else []), ("Danach", after)]),
            Text("Mit der Unterschrift unter diesem Protokoll übernimmt der Betreiber diese Aufgabe.")]


def _sign_places(book, ctx):
    sheet = {d.id: s for s in book.p.sheets for d in s.devices}
    rows = [[d.name, sheet[d.id].place(d), d.mount, floors.height_text(sheet[d.id], d)] for d in signs.signs(book.p)]
    return [Table(["Schild", "Plan", "Standort", "Höhe"], rows or [[""] * 4 for _ in range(2)], [12, 26, 42, 20])]


def _sign_rules(book, ctx):
    return [Pairs(signs.rules(book.p))]


def _sign_limits(book, ctx):
    rows = signs.limits(book.p)
    return [Pairs(rows)] if rows else []


def _sign_sources(book, ctx):
    return [Text(f"Quellen geprüft am {signs.STAND}. Arbeitshilfe, keine Rechtsberatung.", muted=True),
            Table(["Quelle", "Fundstelle"], [list(r) for r in signs.sources(book.p)], [47, 53])]


def _frame(book, ctx):
    u = signs.use(book.p)
    text = {signs.AMT: "Öffentlich", signs.EIGEN: "Persönlich oder familiär"}.get(u, "Nicht öffentlich") if u else str(book.values.get("vds.rahmen", "") or "")
    return [Pairs([("Rechtsrahmen", text)])]


# --- Datenschutz ---
def _interests(book, ctx):
    short = ctx.has("anforderungen")
    rows = [[d.name, d.purpose, d.interest] for d in cameras(book)]
    if short:
        return [Table(["Kamera", "Anlass und berechtigtes Interesse"], [[r[0], r[2]] for r in rows], [14, 86]),
                Text("Der Zweck jeder Kamera steht in den Betriebsanforderungen.", muted=True)] if rows else []
    return [Table(["Kamera", "Zweck", "Anlass und berechtigtes Interesse"], rows, [12, 34, 54])] if rows else []


def _private(book, ctx):
    rows = []
    for s in book.p.sheets:
        names = {d.id: d.name for d in s.devices}
        for z, r in s.zone_pairs(book.zones(s)):
            if z.kind == "private":
                rows.append([z.name, s.place(z, r.floor), "In den Kameras maskiert" if z.masked else
                             f"Im Bild von {_join(names.get(i, '') for i in r.devices)}, noch zu maskieren" if r.devices else "Nicht im Bild"])
    return [Heading("Geschützte Bereiche", 3), Table(["Bereich", "Plan", "Lösung"], rows, [34, 26, 40])] if rows else []


def _purposes(book, ctx):
    if ctx.has("anforderungen"):
        return [Text("Siehe Betriebsanforderungen, Abschnitt „Aufgaben der Kameras“.", muted=True)]
    got: dict[str, list[str]] = {}
    for d in cameras(book):
        if d.purpose.strip():
            got.setdefault(d.purpose.strip(), []).append(d.name)
    if not got:
        return []
    if ctx.doc and ctx.doc.alone:
        return [Pairs([("Zwecke", "\n".join(got))])]
    return [Table(["Zweck", "Kameras"], [[k, _join(v)] for k, v in got.items()], [66, 34])]


KEEP = "Aufnahmen zu einem Vorfall bleiben gespeichert, bis das Verfahren abgeschlossen ist."


def _terms(book, ctx):
    got: dict[tuple, list[str]] = {}
    for d in cameras(book):
        got.setdefault((calc.retention(book.p, d), d.retention_reason.strip()), []).append(d.name)
    if not got:
        return []
    if ctx.has("anforderungen"):
        return [Text("Siehe Betriebsanforderungen, Abschnitt „Aufzeichnung“. " + KEEP)]
    rows = [[days_text(k[0]), _join(v), k[1]] for k, v in sorted(got.items())]
    keep = 3 if any(r[2] for r in rows) else 2
    return [Table(["Löschung nach", "Kameras", "Begründung"][:keep], [r[:keep] for r in rows], [22, 36, 42][:keep]), Text(KEEP)]


def _duration(book, ctx):
    terms = sorted({calc.retention(book.p, d) for d in cameras(book)})
    if not terms:
        return []
    text = "Keine Speicherung, nur Livebild" if terms[-1] == 0 else ("Höchstens " if len(terms) > 1 else "") + days_text(terms[-1]) + ", danach automatische Löschung"
    return [Pairs([("Speicherdauer", text)])] + ([Text(KEEP)] if terms[-1] and not (ctx.doc and ctx.doc.key == "schild") else [])


def _rights(book, ctx):
    land = book.raw("ds.land", "")
    who, web = LAENDER.get(land, ("die Datenschutzaufsicht des Bundeslandes", ""))
    basis = str(book.raw("ds.rechtsgrundlage", ""))
    rows = [("Auskunft", "Sie können Auskunft über die zu Ihnen gespeicherten Daten verlangen (Art. 15 DSGVO)."),
            ("Berichtigung und Löschung", "Sie können die Berichtigung unrichtiger und die Löschung nicht mehr benötigter Daten verlangen (Art. 16 und 17 DSGVO)."),
            ("Einschränkung", "Sie können verlangen, dass die Verarbeitung eingeschränkt wird (Art. 18 DSGVO).")]
    if "Buchst. a" in basis:
        rows.append(("Widerruf", "Sie können Ihre Einwilligung jederzeit für die Zukunft widerrufen (Art. 7 Abs. 3 DSGVO)."))
        rows.append(("Datenübertragbarkeit", "Sie können die Daten in einem gängigen Format erhalten (Art. 20 DSGVO)."))
    else:
        rows.append(("Widerspruch", "Sie können der Verarbeitung aus Gründen Ihrer besonderen Situation jederzeit widersprechen (Art. 21 DSGVO)."))
    rows.append(("Beschwerde", f"Sie können sich bei einer Aufsichtsbehörde beschweren (Art. 77 DSGVO). Zuständig: {who}" + (f", {web}" if web else "") + "."))
    return [Pairs(rows), Text("Sie sind nicht verpflichtet, Daten bereitzustellen. Wer den überwachten Bereich betritt, wird jedoch erfasst. "
                              "Eine automatisierte Entscheidung nach Art. 22 DSGVO findet nicht statt.")]


def dsfa_result(book) -> tuple[bool | None, str]:
    """(nötig, Text). None, solange Kriterien offen sind."""
    v = _dict(book.values.get("ds.dsfa"))
    got = {k: _dict(x).get("r") for k, x in v.items()}
    from .forms import DSFA
    yes = [k for k, _ in DSFA if got.get(k) == "ja"]
    if "oeffentlich" in yes:
        return True, "Folgenabschätzung nötig: systematische, umfangreiche Überwachung öffentlich zugänglicher Bereiche."
    if len(yes) >= 2:
        return True, f"In der Regel ist eine Folgenabschätzung nötig: {len(yes)} Kriterien treffen zu."
    if any(not got.get(k) for k, _ in DSFA):
        return None, "Noch nicht alle Kriterien bewertet."
    return False, "Nach diesen Kriterien ist keine Folgenabschätzung nötig" + (", ein Kriterium trifft zu." if yes else ".")


def _dsfa(book, ctx):
    need, text = dsfa_result(book)
    return [] if need is None else [Text(text)]


# --- Versicherer ---
def _vds(book, ctx):
    rows = []
    for d in cameras(book):
        rows.append([d.name, d.area, d.purpose, "Ja" if d.ir_m else "Nein" if d.ir_m == 0 else "", "Ja" if d.pan_range else "Nein", "Ja" if d.audio else "Nein",
                     catalog.REC_MODES.get(d.rec_mode, ""), f"{d.fps}", days_text(calc.retention(book.p, d))])
    if ctx.has("anforderungen"):
        rows, head, widths = [[r[0], *r[3:6]] for r in rows], ["Kamera", "Infrarot", "Schwenkbar", "Ton"], [25, 25, 25, 25]
        return [Table(head, rows, widths), Text("Bereich, Zweck und Speicherung stehen in den Betriebsanforderungen.", muted=True)] if rows else []
    return [Table(["Kamera", "Standort", "Zweck", "IR", "PTZ", "Ton", "Aufzeichnung", "Bilder/s", "Dauer"], rows, [9, 18, 21, 6, 6, 6, 13, 9, 12])] if rows else []


# --- Intern ---
def _mounting(book, ctx):
    names = {d.id: d.name for d in book.p.devices()}
    rows = []
    for s in book.p.sheets:
        covs = book.coverages(s)
        for d in sorted(s.devices, key=lambda d: d.name):
            if catalog.is_camera(d):
                cov = covs.get(d.id)
                tilt = cov.tilt if cov and d.tilt_auto else d.tilt
                rows.append([d.name, _title(d), f"{floors.height_text(s, d)}\n{d.mount}".strip(), "\n".join(_head_text(d, s, cov, i, v, True) for i, v in enumerate(heads.views(d))) if heads.mixed(d) else
                             f"{_num(d.bearing, 0)}°, Neigung {_num(tilt, 0)}°\nBildwinkel {_num(d.hfov, 0)}°",
                             "\n".join(d.accessory_texts()), names.get(d.switch, "") + (f" / {d.port}" if d.port else ""), ""])
    return [Table(["Kamera", "Produkt", "Montage", "Ausrichtung", "Zubehör", "Anschluss", "Fertig"], rows, [9, 17, 18, 19, 19, 10, 8])] if rows else []


def _racks(book, ctx):
    names, out = {d.id: d.name for d in book.p.devices()}, []
    for s in book.p.sheets:
        for r in sorted(racks.all_racks(s), key=lambda d: d.name):
            rows = [[d.name, _title(d), names.get(d.switch, "") + (f" / {d.port}" if d.switch and d.port else ""), names.get(d.ups, ""),
                     d.ip, ""] for d in sorted(racks.contents(s, r), key=lambda d: (racks.FITS.index(d.type) if racks.fits(d) else 99, d.name))]
            if rows:
                out += [Heading(f"{r.name}, {_title(r)}", 3), Text(", ".join(t for t in (s.place(r), *r.accessory_texts()) if t)),
                        Table(["Gerät", "Produkt", "Angeschlossen an", "USV", "IP-Adresse", "Fertig"], rows, [13, 29, 19, 12, 17, 10])]
    return out


def money(v: float) -> str:
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def parse(v) -> float:
    try:
        t = str(v).replace(" ", "").replace("€", "").replace("%", "")
        x = float(t.replace(".", "").replace(",", ".") if "," in t else t)
        return x if abs(x) < 1e9 else 0.0
    except ValueError:
        return 0.0


def _priced(book, ctx):
    items = calc.bom(book.p)
    rows = [[_qty(x), x.name, money(x.price) if x.price else "", money(x.total) if x.price else ""] for x in items]
    if not rows:
        return []
    out = [Table(["Menge", "Artikel", "Einzelpreis", "Summe"], rows, [14, 50, 18, 18], right=(2, 3))]
    if n := sum(1 for x in items if not x.price):
        out.append(Text(f"{n} Positionen ohne Preis.", muted=True))
    return out


def _sum(book, ctx):
    mat = sum(x.total for x in calc.bom(book.p))
    work = sum(parse(r.get("menge")) * parse(r.get("preis")) for r in book.raw("intern.arbeit", []) or [])
    up, tax = parse(book.raw("intern.aufschlag", "")), parse(book.raw("intern.mwst", ""))
    if not mat and not work:
        return []
    net = mat * (1 + up / 100) + work
    rows = [["Material", money(mat)], *([[f"Aufschlag {_num(up)} %", money(mat * up / 100)]] if up else []), ["Arbeit und Nebenkosten", money(work)],
            ["Netto", money(net)], [f"Umsatzsteuer {_num(tax)} %", money(net * tax / 100)], ["Brutto", money(net * (1 + tax / 100))]]
    return [Table(["", "Betrag"], rows, [70, 30], right=(1,), total=True)]


def _variants(book, ctx):
    p = book.p
    if not p.variants:
        return []
    sets = [(p.variant, p.sheets)] + [(v.name, v.sheets) for v in p.variants]
    cols = [calc.variant_facts(p, sh, [(z, r) for s in sh for z, r in s.zone_pairs(book.zones(s))]) for _, sh in sets]
    rows = [[cols[0][i][0], *(c[i][1] for c in cols)] for i in range(len(cols[0]))]
    return [Table(["", *(n for n, _ in sets)], rows, [28] + [72 / len(sets)] * len(sets))]


def _open(book, ctx):
    items = calc.check(book.p)
    if not items:
        return [Text("Keine offenen Punkte.")]
    return [Table(["Punkt", "Art"], [[i.text, "Zu klären" if i.must else "Hinweis"] for i in items], [80, 20])]


_BLOCKS = {
    "revisionen": _revisions, "aufgaben": _tasks, "zonen": _zones, "aufzeichnung": _recording, "standorte": _sites, "fotos": _photos,
    "plaene": _plans, "geraete": _devices, "kamerablaetter": _cards, "netz": _network, "usv": _ups, "speicher": _storage, "strom": _power, "kabel": _cables,
    "stueckliste": _bom, "pruef_kameras": _tests("pruef_kameras"), "pruef_system": _tests("pruef_system"), "pruef_kabel": _tests("pruef_kabel"),
    "unterlagen": _papers, "wartung": _service, "interessen": _interests, "privat": _private, "zwecke": _purposes, "fristen": _terms,
    "dauer": _duration, "rechte": _rights, "dsfa": _dsfa, "vds": _vds, "montage": _mounting, "schraenke": _racks, "preise": _priced, "summe": _sum,
    "notizen": _plan_notes, "alle_notizen": _all_notes, "varianten": _variants, "offen": _open, "schildpflicht": _duty, "schild_aufgabe": _sign_task, "schild_orte": _sign_places,
    "schild_regeln": _sign_rules, "schild_grenzen": _sign_limits, "schild_quellen": _sign_sources, "rahmen": _frame,
}
