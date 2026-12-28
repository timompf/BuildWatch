"""Punkte gezeichneter Elemente bearbeiten: Umrisse, Linien, Kabel und Aussparungen in Mauerflächen.

Ein Punkt ist ein Paar (Ring, Stelle). Ring -1 ist der Umriss oder die Linie, ab 0 zählen die Aussparungen (`holes`).
"""
from __future__ import annotations

import math

from . import trees
from .model import Obstacle, Point, Zone

Spot = tuple[int, int]
MANY = 200  # mehr Griffe auf einmal zeigt der Plan nicht, sie wären nicht zu treffen


def editable(e) -> bool:
    """Hat das Element Punkte, die sich einzeln ändern lassen? Bäume ändern nur ihre Krone."""
    return hasattr(e, "points") and not trees.is_ring(e)


def closed(e, ring: int = -1) -> bool:
    return ring >= 0 or isinstance(e, Zone) or isinstance(e, Obstacle) and (e.closed or e.solid or e.kind == "area")


def rings(e) -> list[tuple[int, list[Point]]]:
    return [(-1, e.points), *enumerate(getattr(e, "holes", ()))]


def ring(e, r: int) -> list[Point]:
    return e.points if r < 0 else e.holes[r]


def _put(e, r: int, pts: list[Point]) -> None:
    """Neue Listen statt Änderungen an Ort und Stelle, denn Kopien des Elements teilen sich die alten."""
    if r < 0:
        e.points = pts
    else:
        e.holes = [pts if i == r else h for i, h in enumerate(e.holes)]


def has(e, spot: Spot | None) -> bool:
    if spot is None or not editable(e):
        return False
    r, i = spot
    return -1 <= r < len(getattr(e, "holes", ())) and 0 <= i < len(ring(e, r))


def spots(e) -> list[Spot]:
    return [(r, i) for r, pts in rings(e) for i in range(len(pts))]


def neighbours(e, spot: Spot) -> list[Point]:
    """Die Punkte davor und danach. Am Ende einer Linie gibt es nur einen."""
    r, i = spot
    pts = ring(e, r)
    if closed(e, r):
        return [pts[i - 1], pts[(i + 1) % len(pts)]] if len(pts) > 1 else []
    return pts[max(i - 1, 0):i] + pts[i + 1:i + 2]


def sides(e) -> list[tuple[Spot, Point, Point]]:
    """Alle Seiten: Stelle, an der ein neuer Punkt dazwischen käme, und beide Enden."""
    out = []
    for r, pts in rings(e):
        ends = pts[1:] + pts[:1] if closed(e, r) and len(pts) > 2 else pts[1:]
        out += [((r, i), a, b) for i, (a, b) in enumerate(zip(pts, ends), 1)]
    return out


def middle(a: Point, b: Point) -> Point:
    return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2


def nearest(e, x: float, y: float) -> tuple[Spot, Point, float] | None:
    """Nächste Stelle auf einer Seite: wo der Punkt einzufügen wäre, wo er läge und wie weit das weg ist."""
    best = None
    for spot, (ax, ay), (bx, by) in sides(e):
        lx, ly = bx - ax, by - ay
        n = lx * lx + ly * ly
        t = min(max(((x - ax) * lx + (y - ay) * ly) / n, 0), 1) if n else 0
        q = ax + t * lx, ay + t * ly
        d = math.dist(q, (x, y))
        if best is None or d < best[2]:
            best = spot, q, d
    return best


def move(e, spot: Spot, q: Point) -> None:
    r, i = spot
    pts = list(ring(e, r))
    pts[i] = float(q[0]), float(q[1])
    _put(e, r, pts)


def insert(e, spot: Spot, q: Point) -> Spot:
    r, i = spot
    pts = list(ring(e, r))
    pts.insert(i, (float(q[0]), float(q[1])))
    _put(e, r, pts)
    return spot


def split(e, after: Spot | None = None) -> Spot | None:
    """Neuer Punkt mitten in der Seite nach `after`, sonst mitten in der längsten."""
    all_ = sides(e)
    if not all_:
        return None
    side = None
    if after is not None:
        side = next((s for s in all_ if s[0] == (after[0], after[1] + 1)), None)  # am Ende einer Linie: die Seite davor
        side = side or next((s for s in all_ if s[0] == after), None)
    spot, a, b = side or max(all_, key=lambda s: math.dist(s[1], s[2]))
    return insert(e, spot, middle(a, b))


def least(e, r: int = -1) -> int:
    """So viele Punkte braucht der Umriss oder die Linie mindestens."""
    return 3 if closed(e, r) else 2


def can_remove(e, spot: Spot | None) -> bool:
    return has(e, spot) and len(ring(e, spot[0])) > least(e, spot[0])


def remove(e, spot: Spot) -> bool:
    if not can_remove(e, spot):
        return False
    r, i = spot
    _put(e, r, ring(e, r)[:i] + ring(e, r)[i + 1:])
    return True


def crossed(e) -> bool:
    """Überschneidet sich der Umriss selbst? Dann zählt nur ein Teil seiner Fläche."""
    from shapely.geometry import Polygon
    return any(closed(e, r) and len(pts) > 2 and not Polygon(pts).is_valid for r, pts in rings(e))


def extendable(e) -> bool:
    """Offene Linien lassen sich am Ende weiterzeichnen. Kabel enden an Geräten."""
    return isinstance(e, Obstacle) and e.kind in ("wall", "glass", "hedge") and not closed(e)
