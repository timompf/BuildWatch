"""Bäume: Hindernisse der Art „tree“, gespeichert als gleichmäßiger Ring um den Stamm."""
from __future__ import annotations

import math

from .model import Obstacle, Point

SIDES = 16  # genauso in app/web/model.js
CROWN_M = 5.0  # Kronendurchmesser eines neuen Baums


def ring(x: float, y: float, r: float) -> list[Point]:
    return [(x + r * math.cos(2 * math.pi * i / SIDES), y + r * math.sin(2 * math.pi * i / SIDES)) for i in range(SIDES)]


def trunk(o: Obstacle) -> Point:
    return sum(x for x, _ in o.points) / len(o.points), sum(y for _, y in o.points) / len(o.points)


def radius(o: Obstacle) -> float:
    c = trunk(o)
    return sum(math.dist(c, q) for q in o.points) / len(o.points)


def is_ring(o) -> bool:
    """Hat das Element eine Krone, die sich über den Durchmesser ändern lässt?"""
    if getattr(o, "kind", "") != "tree" or len(o.points) != SIDES:
        return False
    c, r = trunk(o), radius(o)
    return r > 0 and all(abs(math.dist(c, q) - r) < 0.02 * r for q in o.points)


def resize(o: Obstacle, r: float) -> None:
    o.points = ring(*trunk(o), r)


class Crown:
    """Kronendurchmesser in Metern als Feld für Formulare."""

    def __init__(self, o: Obstacle, mpp: float):
        self.o, self.mpp = o, mpp

    @property
    def diameter(self) -> float:
        return round(2 * radius(self.o) * self.mpp, 2)

    @diameter.setter
    def diameter(self, v: float) -> None:
        resize(self.o, v / 2 / self.mpp)
