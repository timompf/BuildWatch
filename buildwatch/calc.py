"""Kennzahlen: Kabel, Datenrate, Speicher, PoE, Rekorder, USV, Kennzeichen, Stückliste und Planungsprüfung."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from . import alarm, catalog, floors, hardware, heads, limits, naming, optics, racks, signs
from .model import Cable, Device, Project, Sheet

# Bit je Pixel und Bild, Richtwerte für bewegte Szenen am Tag. H.265 bei 4 MP und 15 B/s: rund 3 Mbit/s.
CODECS = {"H.264": 0.09, "H.265": 0.05, "H.265+ / Smart": 0.03, "MJPEG": 0.8}


@dataclass
class Summary:
    counts: Counter = field(default_factory=Counter)
    cameras: int = 0
    bitrate: float = 0.0  # Mbit/s
    storage_tb: float = 0.0
    poe_w: float = 0.0
    poe_budget: float = 0.0
    cable_m: dict = field(default_factory=dict)
    price: float = 0.0

    @property
    def poe_ok(self) -> bool:
        return self.poe_w <= self.poe_budget


def cable_length(sheet: Sheet, c: Cable, reserve: float) -> float | None:
    if not sheet.m_per_px:
        return None
    flat = sum(math.dist(a, b) for a, b in zip(c.points, c.points[1:])) * sheet.m_per_px
    return (flat + c.extra_m) * (1 + reserve / 100)


def bitrate_mbit(d: Device) -> float:
    """Für das ganze Gerät, bei Mehrfachkameras über alle Sensoren."""
    if d.bitrate is not None:
        return d.bitrate
    return len(d.heads) * d.res_w * d.res_h * d.fps * CODECS.get(d.codec, 0.05) / 1e6


def retention(p: Project, d: Device) -> float:
    if d.rec_mode == "live":
        return 0.0
    return p.settings.retention_days if d.retention_days is None else d.retention_days


def storage_tb(p: Project, d: Device) -> float:
    return bitrate_mbit(d) / 8 * 86400 * retention(p, d) * d.record_share / 100 / 1e6


def summary(p: Project) -> Summary:
    s = Summary()
    for sheet in p.sheets:
        for d in sheet.devices:
            s.counts[d.type] += 1
            s.poe_w += d.poe_w
            s.poe_budget += d.poe_budget
            s.price += d.price
            if catalog.get(d.type).coverage == "camera":
                s.cameras += 1
                r = bitrate_mbit(d)
                s.bitrate += r
                s.storage_tb += storage_tb(p, d)
        for c in sheet.cables:
            n = cable_length(sheet, c, p.settings.cable_reserve)
            if n is not None:
                s.cable_m[c.kind] = s.cable_m.get(c.kind, 0.0) + n
    return s


# --- Versorgung und Aufzeichnung ---
@dataclass
class Load:
    device: Device
    members: list[Device]
    poe_w: float = 0.0
    mbit: float = 0.0
    need_tb: float = 0.0
    usable_tb: float = 0.0
    problems: list[str] = field(default_factory=list)


def _num(v: float, digits: int = 1) -> str:
    return f"{v:.{digits}f}".replace(".", ",").removesuffix(",0")


def switch_load(p: Project, sw: Device) -> Load:
    ds = [d for d in p.devices() if d.switch == sw.id]
    x = Load(sw, ds, poe_w=sum(d.poe_w for d in ds))
    if x.poe_w > sw.poe_budget:
        x.problems.append(f"PoE-Budget überschritten: {_num(x.poe_w)} W von {_num(sw.poe_budget)} W")
    if sw.ports and len(ds) > sw.ports:
        x.problems.append(f"{len(ds)} Geräte an {sw.ports} Anschlüssen")
    twice = [k for k, n in Counter(d.port for d in ds if d.port).items() if n > 1]
    x.problems += [f"Anschluss {k} ist mehrfach vergeben" for k in sorted(twice)]
    x.problems += [f"Anschluss {d.port} von {d.name} gibt es nicht" for d in ds if sw.ports and d.port > sw.ports]
    return x


def usable_tb(disks: int, tb: float, raid: str) -> float:
    """Nutzbarer Speicher eines Verbunds. 0, wenn es dafür zu wenige Platten sind."""
    if raid == "RAID 1":  # alle Platten tragen dieselben Daten
        return tb if disks >= 2 else 0.0
    if raid == "RAID 5":
        return (disks - 1) * tb if disks >= 3 else 0.0
    if raid == "RAID 6":
        return (disks - 2) * tb if disks >= 4 else 0.0
    if raid == "RAID 10":
        return disks // 2 * tb if disks >= 4 else 0.0
    return disks * tb


def recorder_load(p: Project, rec: Device) -> Load:
    ds = [d for d in p.devices() if d.recorder == rec.id]
    x = Load(rec, ds, mbit=sum(bitrate_mbit(d) for d in ds), need_tb=sum(storage_tb(p, d) for d in ds),
             usable_tb=usable_tb(rec.disks, rec.disk_tb, rec.raid))
    n = sum(len(d.heads) for d in ds)
    if rec.channels and n > rec.channels:
        x.problems.append(f"{n} Videokanäle, möglich sind {rec.channels}")
    if rec.max_mbit and x.mbit > rec.max_mbit:
        x.problems.append(f"Datenrate {_num(x.mbit)} Mbit/s, möglich sind {_num(rec.max_mbit)} Mbit/s")
    if bad := sorted({d.codec for d in ds if not hardware.records(rec.product, d.codec)}):
        names = ", ".join(sorted(d.name for d in ds if d.codec in bad))
        x.problems.append(f"{rec.product} zeichnet laut Datenblatt kein {' und kein '.join(bad)} auf: {names}")
    if rec.disks and not x.usable_tb:
        x.problems.append(f"{rec.raid} braucht mehr Festplatten")
    elif x.need_tb > x.usable_tb:
        x.problems.append(f"Speicher reicht nicht: {_num(x.need_tb, 2)} TB nötig, {_num(x.usable_tb)} TB nutzbar")
    return x


PSU = 0.9  # angenommener Wirkungsgrad der Netzteile und der USV


def ups_load_w(p: Project, u: Device) -> float:
    return sum(d.mains_w + (switch_load(p, d).poe_w / PSU if d.type in ("switch", "nvr") else 0.0)
               for d in p.devices() if d.ups == u.id)


def ups_minutes(p: Project, u: Device) -> float | None:
    w = ups_load_w(p, u)
    return u.ups_wh * PSU / w * 60 if w else None


# --- Standort ---
def compass(d: Device, sheet: Sheet) -> float | None:
    """Himmelsrichtung der Blickachse. None, solange die Nordrichtung des Plans unbekannt ist."""
    north = 0.0 if sheet.north is None and sheet.geo else sheet.north
    return None if north is None else (d.bearing - north) % 360


def compass_text(a: float) -> str:
    return ("Nord", "Nordost", "Ost", "Südost", "Süd", "Südwest", "West", "Nordwest")[round(a / 45) % 8]


def sun_hint(d: Device, sheet: Sheet) -> str:
    """Tiefstehende Sonne in Deutschland: Aufgang 50 bis 130°, Untergang 230 bis 310°, winters mittags im Süden."""
    if compass(d, sheet) is None or d.hfov >= 180 or not catalog.is_camera(d):
        return ""
    looks = [(compass(v, sheet), v.hfov / 2) for v in heads.views(d)]

    def sees(lo, hi):
        mid, w = (lo + hi) / 2, (hi - lo) / 2
        return any(abs((a - mid + 180) % 360 - 180) < half + w - 10 for a, half in looks)  # Streiflicht am Rand zählt nicht
    when = [t for t, lo, hi in (("morgens", 50, 130), ("im Winter mittags", 150, 210), ("abends", 230, 310)) if sees(lo, hi)]
    return "Gegenlicht möglich: " + ", ".join(when) if when else ""


def density_at(sheet: Sheet, d: Device, dist: float, target_h: float) -> float:
    """px/m in waagerechter Entfernung `dist`, bei mehreren Sensoren der beste Wert."""
    return max(optics.density(v.res_w, v.hfov, math.hypot(dist, v.height + floors.depth(sheet, v, dist) - target_h), v.lens) for v in heads.views(d))


# --- Kennzeichen ---
PLATE_W = 0.52  # m, einzeiliges Euro-Kennzeichen
PLATE_W2 = 0.34  # m, zweizeilig (Pkw)
PLATE_H = 0.5  # Höhe des Kennzeichens über der Fahrbahn
BLUR_M = 0.014  # ergibt sich aus der Belichtungstabelle im Axis-Whitepaper „License plate capture“


@dataclass
class Plate:
    px: float
    need: int
    angle_v: float
    angle: float  # Gesamtwinkel zwischen Blick und Fahrtrichtung
    shutter: float  # längste Belichtungszeit in s
    problems: list[str] = field(default_factory=list)


def plate(sheet: Sheet, d: Device) -> Plate:
    """Vorgaben von Axis: 130 px bei einer, 70 px bei zwei Zeilen, höchstens 30° in jede Richtung."""
    d = min(heads.views(d), key=lambda v: v.hfov)  # bei mehreren Sensoren der mit dem engsten Winkel
    dist = max(d.lpr_dist, 0.5)
    drop = d.height + floors.depth(sheet, d, dist) - PLATE_H
    v = math.degrees(math.atan2(abs(drop), dist))
    total = math.degrees(math.acos(min(math.cos(math.radians(v)) * math.cos(math.radians(d.lpr_angle)), 1.0)))
    width = PLATE_W2 if d.lpr_rows == 2 else PLATE_W
    px = optics.density(d.res_w, d.hfov, math.hypot(dist, drop), d.lens) * width * math.cos(math.radians(d.lpr_angle))
    need = 70 if d.lpr_rows == 2 else 130
    side = d.lpr_speed / 3.6 * math.sin(math.radians(max(total, 1.0)))
    x = Plate(px, need, v, total, min(BLUR_M / side if side > 0 else 0.04, 0.04))
    if px < need:
        x.problems.append(f"Kennzeichen nur {px:.0f} px breit, nötig sind {need} px")
    if v > 30:
        x.problems.append(f"Kamera blickt zu steil: {v:.0f}°, höchstens 30°")
    if d.lpr_angle > 30:
        x.problems.append(f"Seitlicher Winkel {d.lpr_angle:.0f}°, höchstens 30°")
    return x


# --- Kabel ---
def usual_cable(sheet: Sheet, a: Device | None, b: Device | None) -> str:
    """Übliche Kabelart zwischen zwei Geräten: Meldeleitung in Brand, Einbruch und Zutritt, sonst Netzwerkkabel."""
    def side(d):
        if d.type == "rack" and any(x.type == "panel" for x in racks.contents(sheet, d)):
            return ""  # passt sich dem anderen Ende an
        return "alarm" if catalog.get(d.type).group in ("fire", "intrusion", "access") else "net"
    ends = {side(d) for d in (a, b) if d}
    return "alarm" if "alarm" in ends and "net" not in ends else "cat7"


def attach_cable(sheet: Sheet, c: Cable, near: float, guess: bool = False) -> None:
    """Enden mit Geräten verbinden, die höchstens `near` Bildpixel entfernt sind, und den Anschluss übernehmen.

    Endet ein Netzwerkkabel an einem Schrank, führt es zu einem Switch darin, eine Meldeleitung zur Zentrale.
    `guess` wählt die Kabelart nach den Geräten.
    """
    def at(q):
        close = [d for d in sheet.devices if not d.rack and math.dist((d.x, d.y), q) <= near]
        return min(close, key=lambda d: (d.floor != c.floor, math.dist((d.x, d.y), q)), default=None)
    a, b = at(c.points[0]), at(c.points[-1])
    if a and b and a.id == b.id:
        b = None
    if guess:
        c.kind = usual_cable(sheet, a, b)
    if c.kind.startswith("alarm"):
        a, b = (next((x for x in racks.contents(sheet, d) if x.type == "panel"), d) if d and d.type == "rack" else d for d in (a, b))
    if c.kind in ("cat7", "cat6a"):
        used = Counter(d.switch for d in sheet.devices if d.switch)
        a, b = (racks.cable_end(sheet, d, other, used) if d and d.type == "rack" else d for d, other in ((a, b), (b, a)))
    c.start, c.end = a.id if a else c.start, b.id if b else c.end
    if not (a and b) or c.kind not in ("cat7", "cat6a"):
        return
    for d, hub in ((a, b), (b, a)):
        if hub.type in ("switch", "nvr") and hub.poe_budget and d.type not in ("switch", "nvr") and not d.switch:
            d.switch = hub.id


# --- Stückliste ---
@dataclass
class Item:
    name: str
    kind: str
    qty: float
    unit: str
    price: float  # je Einheit
    used: list[str] = field(default_factory=list)

    @property
    def total(self) -> float:
        return self.qty * self.price


def bom(p: Project) -> list[Item]:
    items: dict[tuple, Item] = {}

    def add(name, kind, qty, unit, price, used):
        x = items.setdefault((name, kind, price), Item(name, kind, 0, unit, price))
        x.qty += qty
        if used and used not in x.used:
            x.used.append(used)
    for d in p.devices():
        if d.type == "lamp":  # vorhandene Beleuchtung wird nicht beschafft
            continue
        if d.type == "sign" and signs.who(p) != "Errichter":  # beschafft der Betreiber
            continue
        art = alarm.article(d.product)
        add((d.product or catalog.get(d.type).label) + (f", Art.-Nr. {art}" if art and art not in d.product else ""), catalog.get(d.type).label, 1, "Stück", d.price, d.name)
        for a in d.accessories:
            add(a, hardware.accessory_kind(a), 1, "Stück", _price(p, a), d.name)
    for s in p.sheets:
        for c in s.cables:
            n = cable_length(s, c, p.settings.cable_reserve)
            name = catalog.CABLES.get(c.kind, (c.kind,))[0]
            add(name, "Kabel", n or 0.0, "m", _price(p, name), "")
    for x in items.values():
        if x.unit == "m":
            x.qty = float(math.ceil(x.qty))
    order = [t.label for t in catalog.TYPES.values()]
    return sorted(items.values(), key=lambda x: (x.kind == "Kabel", x.kind not in order, order.index(x.kind) if x.kind in order else 0, x.name))


def _price(p: Project, name: str) -> float:
    v = p.prices.get(name, 0)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


# --- Varianten ---
def variant_facts(p: Project, sheets: list[Sheet], zones=None) -> list[tuple[str, str]]:
    from dataclasses import replace
    q = replace(p, sheets=sheets)
    s = summary(q)
    out = [("Kameras", str(s.cameras)), ("Weitere Geräte", str(sum(s.counts.values()) - s.cameras)),
           ("Datenrate", f"{_num(s.bitrate)} Mbit/s"), ("Speicher", f"{_num(s.storage_tb, 2)} TB"),
           ("PoE-Leistung", f"{_num(s.poe_w)} W"), ("Kabel", f"{sum(s.cable_m.values()):.0f} m"),
           ("Material", f"{sum(x.total for x in bom(q)):,.2f} €".translate(str.maketrans(",.", ".,")))]
    if zones is not None:
        watch = [r for z, r in zones if z.kind == "watch"]
        private = [r for z, r in zones if z.kind == "private"]
        out.insert(2, ("Zonen erfüllt", f"{sum(r.ok for r in watch)} von {len(watch)}"))
        out.insert(3, ("Privatbereiche geschützt", f"{sum(r.ok for r in private)} von {len(private)}"))
    return out


# --- Planungsprüfung ---
@dataclass(frozen=True)
class Issue:
    text: str
    device: str = ""  # ID
    must: bool = False  # Pflichtangabe oder Fehler, sonst Hinweis


def check(p: Project) -> list[Issue]:
    out: list[Issue] = []
    add = lambda text, d=None, must=False: out.append(Issue(text, d.id if d else "", must))
    has_sw = any(d.type in ("switch", "nvr") and d.poe_budget for d in p.devices())
    has_rec = any(d.type == "nvr" for d in p.devices())
    for same in naming.doubles(p):
        add(f"Kennzeichen {same[0].name.strip()} ist {len(same)}-mal vergeben", same[1], True)
    ips = Counter(d.ip.strip() for d in p.devices() if d.ip.strip())
    for ip, k in ips.items():
        if k > 1:
            add(f"IP-Adresse {ip} ist {k}-mal vergeben", next(d for d in p.devices() if d.ip.strip() == ip), True)
    for s in p.sheets:
        if not s.m_per_px:
            add(f"Plan „{s.name}“ hat keinen Maßstab", must=True)
        for d in s.devices:
            if not catalog.is_camera(d):
                continue
            if floors.in_building(s, d):
                add(f"{d.name}: steht im Gebäude, aber auf der Ebene „{s.ground}“. Auf einen Innenraum legen", d, True)
            if not d.purpose.strip():
                add(f"{d.name}: Zweck fehlt", d, True)
            if not d.area.strip():
                add(f"{d.name}: überwachter Bereich fehlt", d, True)
            if d.goal is None:
                add(f"{d.name}: Zielstufe fehlt", d, True)
            elif d.goal_dist:
                px = density_at(s, d, d.goal_dist, p.settings.target_h)
                if px < d.goal * 0.999:
                    add(f"{d.name}: in {_num(d.goal_dist)} m nur {px:.0f} px/m, gefordert sind {_num(d.goal)} px/m", d, True)
            else:
                add(f"{d.name}: Abstand zum Ziel fehlt, die Zielstufe ist nicht prüfbar", d)
            if retention(p, d) > signs.limit_days(p) and not d.retention_reason.strip():
                add(f"{d.name}: Speicherdauer über {days_text(signs.limit_days(p))} ohne Begründung", d, True)
            if d.purpose.strip().lower().rstrip(".") in signs.VAGE:
                add(f"{d.name}: Zweck „{d.purpose.strip()}“ ist zu allgemein für Hinweisschild und Nachweis", d)
            for t in limits.deviations(d):
                add(f"{d.name}: {d.product.removeprefix('Axis ')} kann das nicht: {t}", d, True)
            if d.audio:
                add(f"{d.name}: Tonaufnahme ist eingeschaltet. In aller Regel unzulässig (§ 201 StGB)", d, True)
            if has_sw and not d.switch and d.poe_w:
                add(f"{d.name}: keinem Switch zugeordnet", d)
            if has_rec and not d.recorder and d.rec_mode != "live":
                add(f"{d.name}: keinem Rekorder zugeordnet", d)
            if h := sun_hint(d, s):
                add(f"{d.name}: {h}", d)
            if d.lpr:
                for t in plate(s, d).problems:
                    add(f"{d.name}: {t}", d, True)
        for c in s.cables:
            n, limit = cable_length(s, c, p.settings.cable_reserve), catalog.CABLES.get(c.kind, ("", 0))[1]
            if n and limit and n > limit:
                add(f"{c.name}: {_num(n)} m, höchstens {limit:.0f} m", must=True)
            if not (c.start and c.end):
                add(f"{c.name}: Start oder Ziel fehlt")
    if any(catalog.is_camera(d) for d in p.devices()):
        for t, must in signs.problems(p):
            add(t, must=must)
    for d in p.devices():
        if d.type in ("switch", "nvr"):
            for t in switch_load(p, d).problems:
                add(f"{d.name}: {t}", d, True)
        if d.type == "nvr":
            for t in recorder_load(p, d).problems:
                add(f"{d.name}: {t}", d, True)
        if d.type == "ups":
            m = ups_minutes(p, d)
            if m is None:
                add(f"{d.name}: kein Gerät zugeordnet", d)
            elif d.ups_min and m < d.ups_min:
                add(f"{d.name}: hält {m:.0f} min, gefordert sind {d.ups_min:.0f} min", d, True)
    from . import power  # rechnet selbst mit calc
    out += [Issue(*x) for x in power.issues(p)]
    return sorted(out, key=lambda i: not i.must)


def days_text(days: float) -> str:
    if days <= 0:
        return "keine Speicherung"
    return f"{days * 24:.0f} Stunden" if days <= 3 else f"{_num(days)} Tage"
