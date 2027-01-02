"""Axis-Rekorder, Switches und Zubehör. Kameras stehen in products.py."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache

from . import products
from .model import Device
from .products import DATA


def _rows(file: str):
    for line in (DATA / file).read_text("utf-8").splitlines():
        if line and not line.startswith("#"):
            yield line.split("|")


@dataclass(frozen=True)
class Hardware:
    kind: str  # nvr | switch
    name: str
    channels: int
    max_mbit: float
    disks: int
    disk_tb: float
    raid: str
    ports: int
    poe_budget: float
    mains_w: float | None
    raid_options: tuple[str, ...]


@cache
def all_hardware() -> tuple[Hardware, ...]:
    return tuple(Hardware(k, n, int(ch), float(mb), int(ds), float(tb), raid, int(po), float(bu),
                          None if w == "?" else float(w), tuple(opts.split(",")) if opts else ())
                 for k, n, ch, mb, ds, tb, raid, po, bu, w, opts in _rows("axis-technik.txt"))


def find(name: str) -> Hardware | None:
    return next((h for h in all_hardware() if h.name == name), None)


def apply(h: Hardware, d: Device) -> Device:
    d.product, d.ports, d.poe_budget = h.name, h.ports, h.poe_budget
    if h.mains_w is not None:
        d.mains_w = h.mains_w
    if h.kind == "nvr":
        d.channels, d.max_mbit, d.disks, d.disk_tb, d.raid = h.channels, h.max_mbit, h.disks, h.disk_tb, h.raid
    return d


def template(h: Hardware) -> dict:
    """Werte des Modells für ein neues Gerät."""
    from . import catalog
    plain, d = catalog.create(h.kind, 0, 0), catalog.create(h.kind, 0, 0)
    apply(h, d)
    return {k: v for k, v in vars(d).items() if k != "id" and v != getattr(plain, k)}


@dataclass(frozen=True)
class Layout:
    """Anzeige am Monitorausgang des Rekorders."""
    count: int  # Bilder zugleich
    res: tuple[int, int]
    fps: int
    single: bool  # nur auf einem von zwei Monitoren


@dataclass(frozen=True)
class Recorder:
    codecs: tuple[str, ...]  # leer = das Datenblatt nennt keine Einschränkung
    layouts: tuple[Layout, ...]  # leer = kein Monitorausgang
    url: str


@cache
def _recorders() -> dict[str, Recorder]:
    out = {}
    for name, codecs, shows, page in _rows("axis-rekorder.txt"):
        layouts = []
        for s in shows.split(",") if shows != "-" else ():
            n, res, fps = s.split(":")
            layouts.append(Layout(int(n), tuple(int(v) for v in res.split("x")), int(fps.rstrip("*")), fps.endswith("*")))
        out[name] = Recorder(() if codecs == "?" else tuple(codecs.split(",")), tuple(layouts), f"https://www.axis.com/de-de/products/{page}")
    return out


def recorder(product: str) -> Recorder | None:
    """Aufnahme und Anzeige laut Datenblatt. Die Plattengröße im Namen („8 TB“) spielt keine Rolle."""
    return _recorders().get(re.sub(r" \d+ TB$", "", product))


def records(product: str, codec: str) -> bool:
    """Kann der Rekorder diesen Codec aufzeichnen? Ohne Angabe gilt ja."""
    r = recorder(product)
    return not r or not r.codecs or codec.split("+")[0] in r.codecs


@dataclass(frozen=True)
class Rates:
    """Höchste Bildrate laut Datenblatt bei 50 Hz: (mit WDR, ohne WDR)."""
    full: tuple[float, float]
    modes: tuple[tuple[int, tuple[float, float]], ...]  # (Bildpunkte, Bildraten) für kleinere Auflösungen

    def at(self, px: float) -> tuple[float, float]:
        fit = [self.full, *(r for size, r in self.modes if px <= size)]
        return max(r[0] for r in fit), max(r[1] for r in fit)


@cache
def _rates() -> dict[tuple[str, str], Rates]:
    out = {}
    for model, variant, wdr, top, modes in _rows("axis-bildraten.txt"):
        more = []
        for m in modes.split(",") if modes else ():
            res, fps = m.split(":")
            w, h = res.split("x")
            a, b = fps.split("/")
            more.append((int(w) * int(h), (float(a), float(b))))
        out[model, variant] = Rates((float(wdr), float(top)), tuple(more))
    return out


def rates(product: str) -> Rates | None:
    p = products.find(product)
    return p and (_rates().get((p.model, p.variant)) or _rates().get((p.model, "")))


@dataclass(frozen=True)
class Accessory:
    name: str
    kind: str
    needs_more: bool  # braucht laut Axis weiteres Zubehör
    fit: str  # dabei | empfohlen | passt


@cache
def _accessories() -> tuple:
    return tuple((n, k, more == "+", *(frozenset(x.split(",")) if x else frozenset() for x in (a, b, c)))
                 for n, k, more, a, b, c in _rows("axis-zubehoer.txt"))


def accessories(model: str) -> list[Accessory]:
    """Zubehör zu einem Modell ohne Hersteller, beigelegtes und empfohlenes zuerst."""
    model = re.sub(r"\s+[\d.,–-]+ ?mm$", "", model)  # Objektivvarianten haben dasselbe Zubehör
    out = [Accessory(n, k, more, "dabei" if model in a else "empfohlen" if model in b else "passt")
           for n, k, more, a, b, c in _accessories() if model in a or model in b or model in c]
    return sorted(out, key=lambda x: (("dabei", "empfohlen", "passt").index(x.fit), x.kind, x.name))


def accessory_kind(name: str) -> str:
    return next((k for n, k, *_ in _accessories() if n == name), "Zubehör")
