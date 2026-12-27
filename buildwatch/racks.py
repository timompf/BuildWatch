"""Geräte im Netzwerkschrank. Im Plan steht nur der Schrank, das Eingebaute bleibt ein vollwertiges Gerät (`Device.rack`)."""
from __future__ import annotations

import math

from . import catalog
from .model import Cable, Device, Project, Sheet

FITS = ("switch", "nvr", "ups", "patch", "monitor", "panel")  # Reihenfolge der Menüs


def fits(d: Device) -> bool:
    return d.type in FITS


def all_racks(s: Sheet) -> list[Device]:
    return [d for d in s.devices if d.type == "rack"]


def contents(s: Sheet, rack: Device) -> list[Device]:
    return [d for d in s.devices if d.rack == rack.id]


def with_contents(s: Sheet, items: list) -> list:
    """Dazu alles, was in den Schränken unter `items` steckt."""
    ids = {e.id for e in items}
    return items + [d for d in s.devices if d.rack in ids and d.id not in ids]


def host(s: Sheet, d: Device) -> Device:
    """Das Gerät, das im Plan zu sehen ist: der Schrank oder das Gerät selbst."""
    return next((r for r in s.devices if r.id == d.rack), d) if d.rack else d


def labels(p: Project) -> dict[str, str]:
    """Kennzeichen je Geräte-ID, bei Eingebautem mit Schrank: „SW01 (NS01)“."""
    names = {d.id: d.name for d in p.devices()}
    return {d.id: f"{d.name} ({names[d.rack]})" if names.get(d.rack) else d.name for d in p.devices()}


def _shift_ends(s: Sheet, d: Device, olds, new, near: float) -> None:
    """Kabel, die am Gerät enden, enden danach an der neuen Stelle. Von Hand zugeordnete weit weg bleiben liegen."""
    for c in s.cables:
        for i, id_ in ((0, c.start), (-1, c.end)):
            if id_ == d.id and any(math.dist(c.points[i], o) <= near for o in olds):
                pts = list(c.points)
                pts[i] = new
                c.points = pts


def put(s: Sheet, items: list[Device], rack: Device, was: dict | None = None) -> list[Cable]:
    """Geräte einbauen. Kabel mit beiden Enden in diesem Schrank entfallen im Plan und werden zurückgegeben.

    `was`: Platz je Geräte-ID vor dem Ziehen, dort enden die Kabel noch.
    """
    near = max(s.width, s.height) * 0.03
    before = {d.id for d in contents(s, rack)}
    for d in items:
        if fits(d) and d.rack != rack.id:
            _shift_ends(s, d, [(d.x, d.y), (was or {}).get(d.id, (d.x, d.y))], (rack.x, rack.y), near)
            d.rack = rack.id
    s.settle()
    inside = {rack.id, *(d.id for d in contents(s, rack))}
    new = inside - before - {rack.id}
    gone = [c for c in s.cables if c.start in inside and c.end in inside and {c.start, c.end} & new]
    s.remove({c.id for c in gone})
    return gone


def take_out(s: Sheet, items: list[Device]) -> None:
    """Geräte einzeln neben den Schrank in den Plan stellen."""
    for d in items:
        if d.rack:
            old = d.x, d.y
            d.rack = ""
            d.x, d.y = s.free_spot(*old)
            _shift_ends(s, d, [old], (d.x, d.y), 1e-3)


def add(p: Project, s: Sheet, rack: Device, key: str) -> Device:
    d = catalog.create(key, rack.x, rack.y)
    d.name = catalog.next_name(p, key)
    s.devices.append(d)
    put(s, [d], rack)
    return d


def cable_end(s: Sheet, rack: Device, other: Device | None, used: dict[str, int]) -> Device:
    """Wo ein Netzwerkkabel im Schrank endet: am Switch des anderen Geräts, sonst am ersten mit freiem Anschluss.

    `used`: belegte Anschlüsse je Geräte-ID.
    """
    hubs = sorted((d for d in contents(s, rack) if d.type in ("switch", "nvr") and (d.ports or d.poe_budget)), key=lambda d: d.type != "switch")
    if other and (own := next((h for h in hubs if h.id == other.switch), None)):
        return own
    return next((h for h in hubs if not h.ports or used.get(h.id, 0) < h.ports), hubs[0] if hubs else rack)
