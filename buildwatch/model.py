"""Datenmodell. Positionen in Bildpixeln, Höhen und Längen in Metern."""
from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field, fields, replace

Point = tuple[float, float]


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def _num(v) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) < 1e9:  # auch NaN fällt durch
        raise ValueError(f"keine Zahl: {v!r}")
    return v


def _path(v) -> list[Point]:
    return [(float(_num(x)), float(_num(y))) for x, y in v]


def _checked(name: str, v, kind: str):
    """Wert aus einer Datei gegen den Feldtyp prüfen."""
    if v is None and "None" in kind:
        return None
    if name == "points":
        return _path(v)
    if name == "holes":
        return [_path(h) for h in v]
    if kind == "list[str]":
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise ValueError(f"{name}: {v!r}")
        return list(v)
    if kind == "dict":
        if not isinstance(v, dict):
            raise ValueError(f"{name}: {v!r}")
        return copy.deepcopy(v)
    if kind == "list[float | None]":
        return [None if x is None else _num(x) for x in v]
    if kind.startswith("list"):
        return [_num(x) for x in v]
    if kind.startswith("float"):
        return _num(v)
    if kind == "int":
        return int(_num(v))
    if kind in ("str", "bool") and type(v).__name__ != kind:
        raise ValueError(f"{name}: {v!r}")
    return v


class _Base:
    _skip: tuple[str, ...] = ()
    _lists: dict[str, type] = {}
    _soft: tuple[str, ...] = ()  # Einstellungen, bei denen ein unlesbarer Wert auf die Vorgabe fällt

    def to_dict(self) -> dict:
        out = {}
        for f in fields(self):
            if f.name in self._skip:
                continue
            v = getattr(self, f.name)
            if f.name in self._lists:
                v = [e.to_dict() for e in v]
            elif f.name == "points":
                v = [[round(x, 3), round(y, 3)] for x, y in v]
            elif isinstance(v, (dict, list)):
                v = copy.deepcopy(v)
            elif hasattr(v, "to_dict"):
                v = v.to_dict()
            out[f.name] = v
        return out

    @classmethod
    def from_dict(cls, d: dict):
        known = {f.name for f in fields(cls)} - set(cls._skip)
        types = {f.name: f.type for f in fields(cls)}
        kw = {}
        for k, v in d.items():
            if k not in known:  # Felder neuerer Versionen überlesen
                continue
            if k in cls._lists:
                v = [cls._lists[k].from_dict(e) for e in v]
            else:
                try:
                    v = _checked(k, v, types[k])
                except (ValueError, TypeError):
                    if k in cls._soft:
                        continue
                    raise
            kw[k] = v
        out = cls(**kw)
        out.check()
        return out

    def check(self) -> None:
        """Wirft ValueError bei Werten, mit denen sich nicht rechnen lässt."""


@dataclass
class Device(_Base):
    type: str = "cam_bullet"
    x: float = 0.0
    y: float = 0.0
    name: str = ""
    id: str = field(default_factory=new_id)
    height: float = 3.0
    bearing: float = 90.0  # Grad im Uhrzeigersinn, 0 = nach oben
    product: str = ""
    note: str = ""
    price: float = 0.0
    show_area: bool = True
    # Kamera
    res_w: int = 2688
    res_h: int = 1520
    sensor: str = '1/2.8"'
    focal: float = 2.8
    hfov: float = 90.0
    fov_locked: bool = False  # Winkel laut Datenblatt, nicht aus der Brennweite
    lens: str = "rect"
    tilt: float = 25.0
    tilt_auto: bool = True
    range_m: float | None = None  # None = bis zur niedrigsten Qualitätsstufe
    ir_m: float | None = 30.0  # 0 = keine Beleuchtung, None = Hersteller nennt keinen Wert
    zoom: list | None = None  # laut Datenblatt: [Brennweite min, max, Winkel weit, tele]
    vzoom: list | None = None  # senkrechter Winkel laut Datenblatt: [weit, tele], None = aus dem Seitenverhältnis
    heads: list = field(default_factory=lambda: [0.0])  # Blickrichtungen je Kopf, bezogen auf bearing
    head_hfov: list = field(default_factory=list)  # Öffnungswinkel je Kopf, leer = alle wie hfov. hfov ist dann der des ersten
    head_tilt: list[float | None] = field(default_factory=list)  # Neigung je Kopf, None = automatisch, leer = alle wie tilt und tilt_auto
    pan_range: float = 0.0  # Schwenkbereich, 0 = feststehend
    fps: int = 15
    codec: str = "H.265"
    bitrate: float | None = None  # Mbit/s, None = Schätzung
    record_share: float = 100.0  # % der Zeit
    # Technik
    poe_w: float = 0.0
    poe_budget: float = 0.0
    mains_w: float = 0.0  # Aufnahme am Stromnetz ohne die gespeisten PoE-Geräte
    ports: int = 0  # Anschlüsse eines Switches oder Rekorders, 0 = keine Angabe
    switch: str = ""  # ID des Geräts, an dem dieses angeschlossen ist
    port: int = 0
    recorder: str = ""  # ID des Rekorders
    ups: str = ""  # ID der USV
    # Rekorder und USV
    channels: int = 0
    disk_tb: float = 0.0  # je Festplatte
    disks: int = 0
    raid: str = "ohne"
    max_mbit: float = 0.0
    ups_wh: float = 0.0
    ups_min: float = 0.0  # geforderte Laufzeit
    # Aufgabe der Kamera
    area: str = ""  # Überwachter Bereich
    purpose: str = ""
    interest: str = ""  # Anlass, berechtigtes Interesse
    goal: float | None = None  # geforderte px/m
    goal_dist: float = 0.0  # Abstand, in dem sie gelten, 0 = nicht festgelegt
    rec_mode: str = "dauer"  # dauer | ereignis | live
    retention_days: float | None = None  # None = Vorgabe des Projekts
    retention_reason: str = ""
    audio: bool = False
    light: str = ""  # Lichtverhältnisse am Standort
    # Kennzeichenerfassung
    lpr: bool = False
    lpr_dist: float = 10.0
    lpr_angle: float = 10.0  # Winkel zwischen Blickrichtung und Fahrtrichtung
    lpr_speed: float = 30.0  # km/h
    lpr_rows: int = 1  # Zeilen des Kennzeichens
    # Ausführung
    mount: str = ""  # Montageort und Untergrund
    mounting: str = ""  # decke | wand, bestimmt bei Domes den Neigebereich
    accessories: list[str] = field(default_factory=list)
    accessory_notes: dict = field(default_factory=dict)  # Bemerkungen: Bezeichnung des Zubehörs -> Text
    serial: str = ""
    ip: str = ""
    mac: str = ""
    firmware: str = ""
    floor: str = ""  # ID des Geschosses, leer = Außen
    # Strom und Leitung, None oder leer = Angabe des Herstellers
    bus: str = ""  # System aus power.SYSTEMS
    i_rest: float | None = None  # mA, bei Zentralen und Netzteilen der Eigenverbrauch
    i_alarm: float | None = None  # mA
    psu_ma: float | None = None  # Dauerstrom für externe Geräte
    battery_ah: float | None = None
    rack: str = ""  # ID des Netzwerkschranks, in dem es steckt. Ort und Geschoss kommen dann von dort

    def accessory_texts(self) -> list[str]:
        """Zubehör mit Bemerkung in Klammern, für die Oberfläche und interne Unterlagen."""
        return [f"{a} ({n})" if (n := self.accessory_notes.get(a)) else a for a in self.accessories]

    @property
    def resolution(self) -> tuple[int, int]:
        return self.res_w, self.res_h

    @resolution.setter
    def resolution(self, v: tuple[int, int]) -> None:
        self.res_w, self.res_h = v

    def check(self) -> None:
        if not (0 < self.res_w < 1e5 and 0 < self.res_h < 1e5 and 0 < self.hfov <= 360 and self.focal > 0 and self.heads
                and (self.zoom is None or len(self.zoom) == 4)
                and (self.vzoom is None or len(self.vzoom) == 2 and all(0 < v <= 360 for v in self.vzoom)) and self.pan_range >= 0
                and (self.range_m is None or 0 <= self.range_m < 1e5)):
            raise ValueError("Gerät mit unmöglichen Werten")
        if len(self.head_hfov) != len(self.heads) or not all(0 < v <= 360 for v in self.head_hfov):
            self.head_hfov = []
        if len(self.head_tilt) != len(self.heads):
            self.head_tilt = []
        self.accessory_notes = {k: v for k, v in self.accessory_notes.items() if isinstance(k, str) and isinstance(v, str)}


@dataclass
class Obstacle(_Base):
    kind: str = "wall"  # wall | glass | hedge | building | area (freie Fläche: Innenhof, Balkon) | tree | object
    points: list[Point] = field(default_factory=list)
    height: float = 2.5
    closed: bool = False
    solid: bool = False  # gefüllte Fläche (Gebäude, Baum, Gegenstand, erkannte Mauer), nicht nur Umriss
    holes: list = field(default_factory=list)  # Räume innerhalb einer Mauerfläche
    name: str = ""
    id: str = field(default_factory=new_id)
    floor: str = ""  # ID des Geschosses, leer = Außen
    also: list[str] = field(default_factory=list)  # weitere Geschosse, auf denen dasselbe Element gilt


@dataclass
class Zone(_Base):
    kind: str = "watch"  # watch | private
    name: str = ""
    points: list[Point] = field(default_factory=list)
    level: int = 1  # Stelle in der Stufenliste, 0 = niedrigste
    need: float | None = None  # geforderte px/m, solange die Norm gewechselt wird
    masked: bool = False
    cut: list[str] = field(default_factory=list)  # IDs der Gebäude, deren Grundfläche nicht zur Zone zählt
    id: str = field(default_factory=new_id)
    floor: str = ""  # ID des Geschosses, leer = Außen
    also: list[str] = field(default_factory=list)  # weitere Geschosse, auf denen dasselbe Element gilt


@dataclass
class Cable(_Base):
    kind: str = "cat7"
    name: str = ""
    points: list[Point] = field(default_factory=list)
    extra_m: float = 0.0  # Höhenunterschiede, Einführungen
    start: str = ""  # ID des Geräts am Anfang
    end: str = ""
    cores: int = 1  # Adern je Pol der Versorgung
    route: str = ""  # Verlegeart, Brandabschnitte
    id: str = field(default_factory=new_id)
    floor: str = ""  # ID des Geschosses, leer = Außen


@dataclass
class Note(_Base):
    text: str = ""
    x: float = 0.0
    y: float = 0.0
    numbered: bool = False  # Notiz mit Nummer für die Notizliste, sonst Beschriftung im Plan
    id: str = field(default_factory=new_id)
    floor: str = ""  # ID des Geschosses, leer = Außen
    also: list[str] = field(default_factory=list)  # weitere Geschosse, auf denen dasselbe Element gilt


@dataclass
class Floor(_Base):
    """Weitere Ebene auf demselben Plan. Höhen darauf zählen ab ihrem Fußboden."""
    name: str = "Geschoss"
    base: float = 0.0  # Fußboden über Grund, m
    indoor: bool = True  # Innenraum: Gebäude umschließen ihn. Sonst Balkon, Terrasse, Dach
    id: str = field(default_factory=new_id)


def floors_of(e) -> list[str]:
    """Alle Geschosse, auf denen ein Element gilt. Das erste ist das, auf dem es gezeichnet wurde."""
    return [e.floor, *getattr(e, "also", ())]


@dataclass
class Sheet(_Base):
    name: str = "Plan"
    id: str = field(default_factory=new_id)
    image: bytes | None = None
    image_ext: str = "png"
    width: int = 0
    height: int = 0
    m_per_px: float | None = None
    scale_source: str = ""
    attribution: str = ""  # Quellenangabe der Karte, steht auch im Ausdruck
    geo: list | None = None  # [x, y, Mercator-Meter je Pixel] bei Karten
    alt_image: bytes | None = None  # dieselbe Fläche in der anderen Ansicht, Karte oder Luftbild. Lässt sich neu laden
    alt_ext: str = ""
    alt_attribution: str = ""
    alt: bool = False  # andere Ansicht zeigen
    dim: float = 0.0  # Plan abblenden, 0..0.9
    gray: bool = False
    north: float | None = None  # Richtung von Norden im Plan, Grad im Uhrzeigersinn von oben. Karten sind genordet
    ground: str = "Außen"  # Name der untersten Ebene
    floors: list[Floor] = field(default_factory=list)
    devices: list[Device] = field(default_factory=list)
    obstacles: list[Obstacle] = field(default_factory=list)
    zones: list[Zone] = field(default_factory=list)
    cables: list[Cable] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    hidden: list[str] = field(default_factory=list)  # nicht gezeichnet, Schlüssel siehe layers.py
    locked: list[str] = field(default_factory=list)  # im Plan nicht greifbar
    order: dict = field(default_factory=dict)  # Element-ID: Platz innerhalb seiner Ebene, sonst 0

    _skip = ("image", "alt_image")
    _parts = ("devices", "obstacles", "zones", "cables", "notes")
    _soft = ("hidden", "locked", "order")
    _lists = {"floors": Floor, "devices": Device, "obstacles": Obstacle, "zones": Zone, "cables": Cable, "notes": Note}

    def check(self) -> None:
        if (self.m_per_px is not None and self.m_per_px <= 0) or self.width < 0 or self.height < 0 \
                or (self.geo is not None and len(self.geo) != 3):
            raise ValueError("Plan mit unmöglichen Werten")
        known = {f.id for f in self.floors}
        for e in self.elements():
            if e.floor not in known:
                e.floor = ""
            if getattr(e, "also", None):
                e.also = [i for i in dict.fromkeys(e.also) if i != e.floor and (i == "" or i in known)]
        self.prune()
        self.settle()

    @property
    def shows_alt(self) -> bool:
        return self.alt and self.alt_image is not None

    @property
    def shown_image(self) -> bytes | None:
        return self.alt_image if self.shows_alt else self.image

    @property
    def shown_attribution(self) -> str:
        return self.alt_attribution if self.shows_alt else self.attribution

    def prune(self) -> None:
        """Einstellungen zu Elementen, Geschossen und Ebenen wegwerfen, die es nicht mehr gibt."""
        if not (self.hidden or self.locked or self.order):
            return
        from . import layers
        ids = {e.id for e in self.elements()}
        known = ids | {layers.key(f, k) for f in ("", *(f.id for f in self.floors)) for k in ("", *layers.NAMES)}
        self.hidden, self.locked = ([k for k in dict.fromkeys(v) if k in known] for v in (self.hidden, self.locked))
        self.order = {k: v for k, v in self.order.items() if k in ids and type(v) is int and v}

    def settle(self) -> None:
        """Eingebaute Geräte stehen dort, wo ihr Schrank steht. Ohne Schrank kommen sie daneben in den Plan."""
        racks = {d.id: d for d in self.devices if d.type == "rack"}
        for d in self.devices:
            if d.rack:
                r = racks.get(d.rack) if d.type != "rack" else None
                if r:
                    d.x, d.y, d.floor = r.x, r.y, r.floor
                else:
                    d.rack = ""
                    d.x, d.y = self.free_spot(d.x, d.y)

    def free_spot(self, x: float, y: float) -> Point:
        """Nächster Platz neben (x, y), an dem noch kein Gerät steht."""
        step = max(self.width, self.height, 800) / 25
        side = -1 if self.width and x > self.width * 0.6 else 1
        for n in range(1, 200):
            q = x + side * step * ((n - 1) % 5 + 1), y + step * ((n - 1) // 5)
            if not any(abs(d.x - q[0]) < step * 0.7 and abs(d.y - q[1]) < step * 0.7 for d in self.devices if not d.rack):
                return q
        return x, y

    def elements(self):
        for name in self._parts:
            yield from getattr(self, name)

    def floor(self, id_: str) -> Floor | None:
        return next((f for f in self.floors if f.id == id_), None)

    def on_floor(self, id_: str) -> Sheet:
        """Derselbe Plan nur mit den Elementen eines Geschosses."""
        return replace(self, **{n: [e for e in getattr(self, n) if id_ in floors_of(e)] for n in self._parts})

    def floor_name(self, id_: str) -> str:
        f = self.floor(id_)
        return f.name if f else self.ground

    def views(self, empty: bool = False) -> list[str | None]:
        """Blätter für die Ausgabe: Übersicht (None), dann jedes belegte Geschoss für sich. `empty`: auch die leeren."""
        if not self.floors:
            return [None]
        if empty:
            return [None, "", *(f.id for f in self.floors)]
        used = {f for e in self.elements() if getattr(e, "kind", "") != "building" for f in floors_of(e)}
        used = [f for f in ("", *(f.id for f in self.floors)) if f in used]
        return [None] + (used if len(used) > 1 else [])

    def title(self, floor: str | None) -> str:
        return self.name if not self.floors else f"{self.name}, {'alle Geschosse' if floor is None else self.floor_name(floor)}"

    def place(self, e, floor: str | None = None) -> str:
        """Plan und Geschoss eines Elements für Listen. Ohne `floor` alle Geschosse, auf denen es gilt."""
        on = floors_of(e) if floor is None else [floor]
        rack = next((d.name for d in self.devices if d.id == e.rack), "") if getattr(e, "rack", "") else ""
        return (f"{self.name}, {' + '.join(map(self.floor_name, on))}" if self.floors else self.name) + (f", Schrank {rack}" if rack else "")

    def zone_pairs(self, results) -> list[tuple[Zone, object]]:
        """Zonen mit ihren Ergebnissen. Eine Zone für mehrere Geschosse kommt je Geschoss einmal vor."""
        by = {z.id: z for z in self.zones}
        return [(by[r.id], r) for r in results if r.id in by]

    def find(self, id_: str):
        return next((e for e in self.elements() if e.id == id_), None)

    def remove(self, ids: set[str]) -> None:
        for name in self._parts:
            setattr(self, name, [e for e in getattr(self, name) if e.id not in ids])
        self.prune()
        self.settle()


@dataclass
class Settings(_Base):
    norm: str = "iec"
    target_h: float = 1.6
    night: bool = False
    retention_days: float = 3.0
    cable_reserve: float = 10.0  # %
    fire_hours: float = 72.0  # Überbrückung bei Netzausfall
    fire_alarm_min: float = 30.0
    intrusion_hours: float = 60.0
    intrusion_alarm_min: float = 1.0
    hidden_levels: list = field(default_factory=list)  # nicht gezeichnete Qualitätsstufen, als px/m


@dataclass
class Photo(_Base):
    """Foto oder Referenzbild. Ohne Gerät gehört es zur Begehung."""
    id: str = field(default_factory=new_id)
    device: str = ""
    kind: str = "ort"  # tag | nacht | ort
    caption: str = ""
    image: bytes | None = None
    image_ext: str = "jpg"

    _skip = ("image",)


@dataclass
class Revision(_Base):
    index: str = "A"
    date: str = ""
    text: str = ""
    author: str = ""


@dataclass
class Variant(_Base):
    """Abgelegter Planungsstand. Planbilder werden über die Plan-ID geteilt."""
    id: str = field(default_factory=new_id)
    name: str = "Variante"
    sheets: list[Sheet] = field(default_factory=list)

    _lists = {"sheets": Sheet}


@dataclass
class PrintSet(_Base):
    """Auswahl für die PDF-Ausgabe. Zulässige Werte stehen in plansets.py."""
    _soft = ("pages", "paper", "orient", "ratio", "toc", "lists", "ghost", "hidden", "out", "symbols")
    pages: dict = field(default_factory=dict)  # "<Plan>/<Geschoss>" -> Planarten, ohne Eintrag ["all"]
    paper: str = "A3"
    orient: str = "auto"  # auto | quer | hoch
    ratio: int = 0  # 1:n, 0 = so groß wie möglich
    toc: bool = True
    lists: list[str] = field(default_factory=lambda: ["notes", "devices", "cables", "tech"])
    ghost: bool = False  # andere Geschosse blass dazu
    hidden: bool = False  # Ausgeblendetes mitdrucken
    out: str = "pdf"  # pdf | pdfs | pngs
    symbols: str = "mittel"  # Größe der Gerätesymbole, gilt auch für die Dokumente

    def check(self) -> None:
        from . import plansets
        for name, known, default in (("paper", plansets.PAPERS, "A3"), ("orient", plansets.ORIENTS, "auto"),
                                     ("ratio", (0, *plansets.RATIOS), 0), ("out", plansets.OUTS, "pdf"), ("symbols", plansets.SYMBOLS, "mittel")):
            if getattr(self, name) not in known:
                setattr(self, name, default)
        self.lists = [k for k in plansets.LISTS if k in self.lists]
        self.pages = {k: [n for n in plansets.KINDS if n in v] for k, v in self.pages.items() if isinstance(v, list)}


@dataclass
class Project(_Base):
    name: str = "Neues Projekt"
    customer: str = ""
    address: str = ""
    author: str = ""
    note: str = ""
    number: str = ""
    settings: Settings = field(default_factory=Settings)
    sheets: list[Sheet] = field(default_factory=list)
    photos: list[Photo] = field(default_factory=list)
    revisions: list[Revision] = field(default_factory=list)
    variant: str = "Variante A"  # Name des aktuellen Stands
    variants: list[Variant] = field(default_factory=list)
    prices: dict = field(default_factory=dict)  # Zubehör und Kabel: Bezeichnung -> €
    docs: dict = field(default_factory=dict)  # Angaben und Aufbau der Dokumente, siehe docs/
    prints: PrintSet = field(default_factory=PrintSet)

    _lists = {"sheets": Sheet, "photos": Photo, "revisions": Revision, "variants": Variant}

    def devices(self):
        for s in self.sheets:
            yield from s.devices

    def device(self, id_: str) -> Device | None:
        return next((d for d in self.devices() if d.id == id_), None) if id_ else None

    def images(self) -> dict[str, tuple[bytes | None, str]]:
        """Alle Bilder: Pfad in der Projektdatei -> (Daten, Objekt-ID)."""
        out = {}
        for s in [*self.sheets, *(s for v in self.variants for s in v.sheets)]:
            if s.image or s.id not in {i for _, i in out.values()}:
                out[f"plan/{s.id}.{s.image_ext}"] = s.image, s.id
            if s.alt_ext and (s.alt_image or f"{s.id}-alt" not in {i for _, i in out.values()}):
                out[f"plan/{s.id}-alt.{s.alt_ext}"] = s.alt_image, f"{s.id}-alt"
        for f in self.photos:
            out[f"foto/{f.id}.{f.image_ext}"] = f.image, f.id
        return out

    def attach(self, get) -> None:
        """Bilddaten einsetzen. `get(pfad, id)` liefert sie oder None."""
        for s in [*self.sheets, *(s for v in self.variants for s in v.sheets)]:
            s.image = get(f"plan/{s.id}.{s.image_ext}", s.id)
            s.alt_image = get(f"plan/{s.id}-alt.{s.alt_ext}", f"{s.id}-alt") if s.alt_ext else None
        for f in self.photos:
            f.image = get(f"foto/{f.id}.{f.image_ext}", f.id)

    @classmethod
    def from_dict(cls, d: dict):
        p = super().from_dict(d)
        if not isinstance(p.settings, Settings):
            p.settings = Settings.from_dict(p.settings)
        if not isinstance(p.prints, PrintSet):
            p.prints = PrintSet.from_dict(p.prints) if isinstance(p.prints, dict) else PrintSet()
        there = {f"{s.id}/{f}" for s in p.sheets for f in ("*", "", *(g.id for g in s.floors))}
        there |= {f"{s.id}/{f}" for v in p.variants for s in v.sheets for f in ("*", "", *(g.id for g in s.floors))}
        p.prints.pages = {k: v for k, v in p.prints.pages.items() if k in there}
        return p
