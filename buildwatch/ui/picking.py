"""Was im Plan unter dem Mauszeiger liegt, oberstes zuerst."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt

from .. import catalog, layers, notes
from ..model import Cable, Device, Note, Sheet, Zone
from . import render

NEAR = 7  # Ausgabepunkte, so weit neben einer Linie zählt noch


def _line_dist(pts, x, y) -> float:
    best = math.inf
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        lx, ly = bx - ax, by - ay
        n = lx * lx + ly * ly
        t = min(max(((x - ax) * lx + (y - ay) * ly) / n, 0), 1) if n else 0
        best = min(best, math.hypot(ax + t * lx - x, ay + t * ly - y))
    return best


def _on_edge(e, x, y, u) -> bool:
    ring = e.points + e.points[:1] if isinstance(e, Zone) or getattr(e, "closed", False) else e.points
    return _line_dist(ring, x, y) <= NEAR * u


def _within(e, x, y) -> bool:
    if not layers.area(e):
        return False
    q, fill = QPointF(x, y), Qt.FillRule.OddEvenFill
    return render.polygon(e.points).containsPoint(q, fill) and not any(render.polygon(h).containsPoint(q, fill) for h in getattr(e, "holes", ()))


def inside(e, x: float, y: float, u: float) -> bool:
    """Die Stelle liegt in der Fläche und nicht an ihrem Rand."""
    return _within(e, x, y) and not _on_edge(e, x, y, u)


def _on_text(n: Note, x, y, u) -> bool:
    text = notes.wrapped(n.text) if n.numbered else n.text
    lines = (text or "Text").split("\n")
    return 0 <= (x - n.x) / u <= 14 + 8 * max(map(len, lines)) and 0 <= (y - n.y) / u <= 20 * len(lines)


def hits(sheet: Sheet, floor: str, opt, how: str, x: float, y: float, u: float, locked: bool = False) -> list:
    """Elemente an dieser Stelle. `how`: Art der Notizen, `u`: Ausgabepunkt in Bildpixeln, `locked`: nur Gesperrtes."""
    seen = layers.visible(sheet, floor)
    mine = seen.on_floor(floor) if sheet.floors else seen
    place = sheet.order.get

    def devices(items):
        near = [d for d in items if render._shown(d, opt) and math.dist((d.x, d.y), (x, y)) <= render.SYMBOL * 0.62 * u]
        return sorted(near, key=lambda d: (-place(d.id, 0), math.dist((d.x, d.y), (x, y))))

    def top_down(items):
        return reversed(layers.stacked(sheet, items))
    out = devices(mine.devices)
    if opt.others:  # von anderen Geschossen sind nur die Geräte greifbar, sonst läge das Gebäude über seinem Innenraum
        out += devices(seen.devices)
    if opt.notes and how == notes.LISTE:
        out += [n for n in top_down(mine.notes) if n.numbered and math.dist((n.x, n.y), (x, y)) <= render.BADGE * 0.7 * u]
    out += [n for n in top_down(mine.notes) if (opt.notes and how == notes.PLAN if n.numbered else opt.labels) and _on_text(n, x, y, u)]
    if opt.cables:
        out += [c for c in top_down(mine.cables) if _on_edge(c, x, y, u)]
    areas = (mine.obstacles if opt.obstacles else []) + (mine.zones if opt.zones else [])
    out += [e for e in top_down(areas) if _on_edge(e, x, y, u)]
    out += sorted((e for e in areas if _within(e, x, y)), key=lambda e: (-place(e.id, 0), layers.area(e)))
    real = {e.id: e for e in sheet.elements()}  # `visible` liefert für manche Elemente Kopien
    return [real[i] for i in dict.fromkeys(e.id for e in out) if layers.is_locked(sheet, real[i]) == locked]


def titles(sheet: Sheet) -> dict[str, str]:
    """Namen aller Elemente für Menüs und Listen, Gebäude gezählt wie in `floors.buildings_in`."""
    houses = {o.id: i for i, o in enumerate((o for o in sheet.obstacles if o.kind == "building"), 1)}
    return {e.id: _title(e, houses) for e in sheet.elements()}


def title(sheet: Sheet, e) -> str:
    return titles(sheet)[e.id]


def _title(e, houses: dict[str, int]) -> str:
    if isinstance(e, Note):
        text = " ".join(e.text.split())
        return (text[:40] + "…" if len(text) > 40 else text) or ("Notiz" if e.numbered else "Text")
    if e.name.strip():
        return e.name
    if isinstance(e, Device):
        return catalog.get(e.type).label
    if isinstance(e, Zone):
        return "Privatbereich" if e.kind == "private" else "Zone"
    if isinstance(e, Cable):
        return "Kabel"
    return f"Gebäude {houses[e.id]}" if e.kind == "building" else catalog.OBSTACLES.get(e.kind, "Hindernis")
