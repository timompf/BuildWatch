"""Ebenen eines Plans: Reihenfolge, Sperren, Ausblenden.

`Sheet.hidden` und `Sheet.locked` enthalten Schlüssel: die ID eines Elements, "@<Geschoss>" für ein ganzes Geschoss
oder "@<Geschoss>/<Ebene>". Das unterste Geschoss hat die leere ID. Beides ändert nie die Berechnung.
"""
from __future__ import annotations

from dataclasses import replace

from . import catalog
from .model import Cable, Device, Note, Obstacle, Sheet, Zone, floors_of

# Von oben nach unten: so wird gezeichnet, angeklickt und aufgelistet. Sichtbereiche liegen unter den Wänden.
LAYERS = (("notes", "Notizen"), ("texts", "Texte"), ("video", "Kameras und Schilder"), ("net", "Netzwerk und Technik"),
          ("intrusion", "Einbruch"), ("fire", "Brand"), ("access", "Zutritt"), ("cables", "Kabel"),
          ("walls", "Wände und Hindernisse"), ("private", "Privatbereiche"), ("zones", "Überwachungszonen"),
          ("areas", "Freie Flächen"), ("buildings", "Gebäude"))
NAMES = dict(LAYERS)
_DEPTH = {k: -i for i, (k, _) in enumerate(LAYERS)}


def of(e) -> str:
    """Ebene eines Elements."""
    if isinstance(e, Device):
        return catalog.get(e.type).group
    if isinstance(e, Zone):
        return "private" if e.kind == "private" else "zones"
    if isinstance(e, Cable):
        return "cables"
    if isinstance(e, Note):
        return "notes" if e.numbered else "texts"
    return {"building": "buildings", "area": "areas"}.get(e.kind, "walls")


def key(floor: str, layer: str = "") -> str:
    return f"@{floor}/{layer}" if layer else f"@{floor}"


def has(keys: list[str], e, floor: str) -> bool:
    """Steht das Element, seine Ebene oder sein Geschoss in `keys`?"""
    return bool(keys) and (e.id in keys or key(floor) in keys or key(floor, of(e)) in keys)


def is_locked(sheet: Sheet, e) -> bool:
    return any(has(sheet.locked, e, f) for f in floors_of(e))


def visible(sheet: Sheet, floor: str | None) -> Sheet:
    """Der Plan ohne Ausgeblendetes. Das gewählte Geschoss selbst bleibt immer sichtbar.

    Gilt ein Element noch auf anderen Geschossen, trägt seine Kopie nur diese.
    """
    keys = [k for k in sheet.hidden if floor is None or k != key(floor)]
    if not keys:
        return sheet

    def left(items):
        for e in items:
            on = floors_of(e)
            seen = [f for f in on if not has(keys, e, f)]
            if seen == on:
                yield e
            elif seen:
                yield replace(e, floor=seen[0], also=seen[1:])
    return replace(sheet, **{n: list(left(getattr(sheet, n))) for n in sheet._parts})


def _ring(points) -> float:
    return abs(sum(ax * by - bx * ay for (ax, ay), (bx, by) in zip(points, [*points[1:], *points[:1]]))) / 2


def area(e) -> float:
    """Grundfläche in Bildpixeln, bei Linien und Geräten 0."""
    if isinstance(e, Zone) or isinstance(e, Obstacle) and (e.solid or e.kind == "area"):
        return max(_ring(e.points) - sum(map(_ring, getattr(e, "holes", ()))), 0.0)
    return 0.0


def stacked(sheet: Sheet, items: list) -> list:
    """Von unten nach oben: Ebene, Reihenfolge von Hand, große Flächen vor kleinen."""
    return sorted(items, key=lambda e: (_DEPTH.get(of(e), 0), sheet.order.get(e.id, 0), -area(e)))
