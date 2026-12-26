"""Datenmodell. Positionen in Bildpixeln, Höhen und Längen in Metern."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field, fields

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
                v = _checked(k, v, types[k])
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
    heads: list = field(default_factory=lambda: [0.0])  # Blickrichtungen je Kopf, bezogen auf bearing
    pan_range: float = 0.0  # Schwenkbereich, 0 = feststehend
    fps: int = 15
    codec: str = "H.265"
    bitrate: float | None = None  # Mbit/s, None = Schätzung
    record_share: float = 100.0  # % der Zeit
    # Technik
    poe_w: float = 0.0
    poe_budget: float = 0.0

    @property
    def resolution(self) -> tuple[int, int]:
        return self.res_w, self.res_h

    @resolution.setter
    def resolution(self, v: tuple[int, int]) -> None:
        self.res_w, self.res_h = v

    def check(self) -> None:
        if not (0 < self.res_w < 1e5 and 0 < self.res_h < 1e5 and 0 < self.hfov <= 360 and self.focal > 0 and self.heads
                and (self.zoom is None or len(self.zoom) == 4) and self.pan_range >= 0
                and (self.range_m is None or 0 <= self.range_m < 1e5)):
            raise ValueError("Gerät mit unmöglichen Werten")


@dataclass
class Obstacle(_Base):
    kind: str = "wall"  # wall | glass | hedge | building
    points: list[Point] = field(default_factory=list)
    height: float = 2.5
    closed: bool = False
    solid: bool = False  # gefüllte Fläche (Gebäude, erkannte Mauer), nicht nur Umriss
    holes: list = field(default_factory=list)  # Räume innerhalb einer Mauerfläche
    id: str = field(default_factory=new_id)


@dataclass
class Zone(_Base):
    kind: str = "watch"  # watch | private
    name: str = ""
    points: list[Point] = field(default_factory=list)
    level: int = 1  # Stelle in der Stufenliste, 0 = niedrigste
    need: float | None = None  # geforderte px/m, solange die Norm gewechselt wird
    masked: bool = False
    id: str = field(default_factory=new_id)


@dataclass
class Cable(_Base):
    kind: str = "cat7"
    name: str = ""
    points: list[Point] = field(default_factory=list)
    extra_m: float = 0.0  # Höhenunterschiede, Einführungen
    id: str = field(default_factory=new_id)


@dataclass
class Note(_Base):
    text: str = ""
    x: float = 0.0
    y: float = 0.0
    id: str = field(default_factory=new_id)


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
    dim: float = 0.0  # Plan abblenden, 0..0.9
    gray: bool = False
    devices: list[Device] = field(default_factory=list)
    obstacles: list[Obstacle] = field(default_factory=list)
    zones: list[Zone] = field(default_factory=list)
    cables: list[Cable] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)

    _skip = ("image",)
    _lists = {"devices": Device, "obstacles": Obstacle, "zones": Zone, "cables": Cable, "notes": Note}

    def check(self) -> None:
        if (self.m_per_px is not None and self.m_per_px <= 0) or self.width < 0 or self.height < 0 \
                or (self.geo is not None and len(self.geo) != 3):
            raise ValueError("Plan mit unmöglichen Werten")

    def elements(self):
        for name in self._lists:
            yield from getattr(self, name)

    def find(self, id_: str):
        return next((e for e in self.elements() if e.id == id_), None)

    def remove(self, ids: set[str]) -> None:
        for name in self._lists:
            setattr(self, name, [e for e in getattr(self, name) if e.id not in ids])


@dataclass
class Settings(_Base):
    norm: str = "en"
    target_h: float = 1.6
    night: bool = False
    retention_days: float = 3.0
    cable_reserve: float = 10.0  # %


@dataclass
class Project(_Base):
    name: str = "Neues Projekt"
    customer: str = ""
    address: str = ""
    author: str = ""
    note: str = ""
    settings: Settings = field(default_factory=Settings)
    sheets: list[Sheet] = field(default_factory=list)

    _lists = {"sheets": Sheet}

    @classmethod
    def from_dict(cls, d: dict):
        p = super().from_dict(d)
        if not isinstance(p.settings, Settings):
            p.settings = Settings.from_dict(p.settings)
        return p
