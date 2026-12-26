"""Kennzahlen: Kabel, Datenrate, Speicher, PoE."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from . import catalog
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
                s.storage_tb += r / 8 * 86400 * p.settings.retention_days * d.record_share / 100 / 1e6
        for c in sheet.cables:
            n = cable_length(sheet, c, p.settings.cable_reserve)
            if n is not None:
                s.cable_m[c.kind] = s.cable_m.get(c.kind, 0.0) + n
    return s
