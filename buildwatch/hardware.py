"""Axis-Rekorder, Switches und Zubehör. Kameras stehen in products.py."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache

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
