"""Geschosse: was eine Kamera auf ihrer Ebene umgibt.

Außen ("") steht alles auf Grundniveau. Jedes weitere Geschoss hat eigene Geräte, Hindernisse und Zonen.
Höhen zählen dort ab dem Fußboden. Von außen wirken nur die Gebäude hinein: im Innenraum als Außenwand,
auf Balkon und Dach als Block mit der Höhe, die über dem Fußboden übrig bleibt.
Kameras auf Balkon, Terrasse und Dach sehen auch auf die tieferen offenen Geschosse und nach außen (`downward`).
Dabei verdecken Gebäude, Wände und Brüstungen in ihrer wirklichen Höhe und gezeichnete Flächen als Boden.
Innenräume sind durch Wände und Decken abgeschlossen.
Ein Element kann für weitere Geschosse gelten (`also`). Seine Höhe zählt dann auf jedem ab dessen Fußboden.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from shapely.geometry import Point
from shapely.ops import nearest_points, unary_union

from .model import Device, Obstacle, Sheet, Zone, floors_of

WALL = 1.2  # m, so weit darf ein Symbol neben der Gebäudekante sitzen
CEILING = 1000.0  # m, Außenwände reichen im Innenraum bis zur Decke

PRESETS = [("Innenraum EG", 0.0, True), ("Innenraum 1. Etage", 3.0, True), ("Balkon 1. Etage", 3.0, False),
           ("Dach", 6.0, False), ("Keller", -2.6, True)]


@dataclass
class Scene:
    sheet: Sheet  # nur die Elemente dieses Geschosses, dazu die Gebäude von außen
    clip: object = None  # Fläche in Metern, auf der es überhaupt einen Boden gibt. None = überall


@dataclass
class Raised(Obstacle):
    """Hindernis, das erst über dem Boden beginnt. Oberkante gleich Unterkante: eine Bodenplatte."""
    base: float = 0.0


def _shape(o: Obstacle):
    from .coverage import polygon
    return polygon(o.points, 1, o.holes)


def _parts(shape, like: Obstacle, **kw) -> list[Obstacle]:
    return [replace(like, points=list(g.exterior.coords)[:-1], holes=[list(r.coords)[:-1] for r in g.interiors], **kw)
            for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon" and g.area > 0]


def _cut(buildings: list[Obstacle], areas) -> list[Obstacle]:
    """Gebäude ohne die gezeichneten freien Flächen, etwa Innenhof oder Loggia."""
    if areas.is_empty:
        return buildings
    out = []
    for b in buildings:
        shape = _shape(b)
        out += _parts(shape.difference(areas), b) if shape.intersects(areas) else [b]
    return out


def surroundings(sheet: Sheet, floor: str) -> tuple[list[Obstacle], object]:
    """Gebäude, wie sie auf diesem Geschoss stehen, und die gezeichneten Flächen in Bildpixeln."""
    areas = unary_union([_shape(o) for o in sheet.obstacles if o.kind == "area" and floor in floors_of(o) and len(o.points) > 2])
    buildings = [o for o in sheet.obstacles if o.kind == "building" and "" in floors_of(o) and len(o.points) > 2]
    f = sheet.floor(floor)
    if f and f.indoor:
        return [replace(b, solid=False, closed=True, height=CEILING) for b in buildings], areas
    base = f.base if f else 0.0
    return [replace(b, height=b.height - base) for b in _cut(buildings, areas) if b.height > base], areas


def scene(sheet: Sheet, floor: str) -> Scene:
    if not sheet.floors and not any(o.kind == "area" for o in sheet.obstacles):
        return Scene(sheet)
    from shapely import affinity
    buildings, areas = surroundings(sheet, floor)
    own = [o for o in sheet.obstacles if floor in floors_of(o) and o.kind != "area" and (o.kind != "building" or "" not in floors_of(o))]
    clip = None
    if floor and not areas.is_empty and sheet.m_per_px:
        clip = affinity.scale(areas, sheet.m_per_px, sheet.m_per_px, origin=(0, 0))
    return Scene(replace(sheet.on_floor(floor), obstacles=own + buildings), clip)


def downward(sheet: Sheet, floor: str) -> list[tuple[str, float, Scene]]:
    """Tiefere Geschosse, auf die man von `floor` hinabsieht: ID, Höhenunterschied und Umgebung.

    Alle Höhen der Umgebung zählen ab dem Boden des tieferen Geschosses.
    """
    f = sheet.floor(floor)
    if not f or f.indoor or not sheet.m_per_px:
        return []
    open_ = sorted([("", 0.0), *((g.id, g.base) for g in sheet.floors if not g.indoor)], key=lambda g: g[1])
    ground = {g: unary_union([_shape(o) for o in sheet.obstacles if o.kind == "area" and g in floors_of(o) and len(o.points) > 2]) for g, _ in open_}
    out = []
    for low, zero in open_:
        if zero >= f.base:
            break
        obs = []

        def add(shape, like, base, top):
            if top - zero > 0:
                obs.extend(Raised(kind=like.kind, points=p.points, holes=p.holes, closed=True, solid=True, height=top - zero, base=base - zero)
                           for p in _parts(shape, like))
        for o in sheet.obstacles:
            if o.kind == "building" and "" in floors_of(o) and len(o.points) > 2:
                rest = _shape(o).difference(ground[""])
                for g, base in open_:  # Balkon oder Terrasse im Umriss: darüber ist das Gebäude offen
                    if g and base < o.height and not ground[g].is_empty:
                        add(rest.intersection(ground[g]), o, 0.0, base)
                        rest = rest.difference(ground[g])
                add(rest, o, 0.0, o.height)
            elif o.kind != "area":
                for g, base in open_:
                    if g in floors_of(o):  # ohne gezeichneten Boden reicht eine Brüstung bis nach unten
                        under = base if g and not ground[g].is_empty else 0.0
                        obs.append(Raised(kind=o.kind, points=o.points, holes=o.holes, closed=o.closed, solid=o.solid,
                                          height=base + o.height - zero, base=under - zero))
        for g, base in open_:
            if g and base > zero:
                add(ground[g], Obstacle(), base, base)
        out.append((low, f.base - zero, Scene(replace(sheet.on_floor(low), obstacles=obs), scene(sheet, low).clip)))
    return out


def settle(sc: Scene, sheet: Sheet, d: Device) -> tuple[Scene, Device]:
    """Gerät an der Gebäudekante auf die Seite seines Geschosses rücken."""
    f = sheet.floor(d.floor)
    if not f or not sheet.m_per_px:
        return sc, d
    here = Point(d.x, d.y)
    if not f.indoor:
        # Gebäude, in denen das Gerät tief drinsteht, sind hier kein Block: Dachterrasse oder Balkon ohne eigene Fläche
        deep = [o for o in sc.sheet.obstacles if o.kind == "building" and o.solid and (s := _shape(o)).contains(here)
                and s.boundary.distance(here) * sheet.m_per_px > WALL]
        if deep:
            obs = [replace(o, solid=False, closed=True) if any(o is b for b in deep) else o for o in sc.sheet.obstacles]
            sc = Scene(replace(sc.sheet, obstacles=obs), sc.clip)
        return sc, d
    shapes = [_shape(o) for o in sc.sheet.obstacles if o.kind == "building" and o.height == CEILING]
    if not shapes:
        return sc, d
    gap = 0.05 / sheet.m_per_px
    inner = [s for s in (q.buffer(-gap) for q in shapes) if not s.is_empty]
    best = min(inner, key=here.distance, default=None)
    if best is not None and 0 < best.distance(here) * sheet.m_per_px <= WALL:
        q = nearest_points(best, here)[0]
        d = replace(d, x=q.x, y=q.y)
    return sc, d


def buildings_in(sheet: Sheet, z: Zone, floor: str | None = None) -> list[tuple[Obstacle, str, object]]:
    """Gebäude in einer Überwachungszone: Hindernis, Name im Plan und gemeinsame Fläche in m².

    Ohne `floor` jedes Gebäude, das auf einem der Geschosse der Zone steht.
    Innenhöfe („Freie Fläche“ auf der Ebene der Gebäude) zählen nicht zur Grundfläche.
    """
    from .coverage import common, merge, minus, polygon
    if floor is None:
        found = {o.id: (o, name, part) for f in floors_of(z) for o, name, part in buildings_in(sheet, z, f)}
        return [found[o.id] for o in sheet.obstacles if o.id in found]
    mpp, f = sheet.m_per_px, sheet.floor(floor)
    if not mpp or z.kind != "watch" or (f and f.indoor):  # im Innenraum ist das Gebäude selbst der Raum
        return []
    zone, out, n = polygon(z.points, mpp), [], 0
    for o in sheet.obstacles:
        if o.kind != "building":
            continue
        n += 1
        if not {"", floor} & set(floors_of(o)):
            continue
        shape = polygon(o.points, mpp, o.holes)
        yards = [polygon(a.points, mpp) for a in sheet.obstacles if a.kind == "area" and o.floor in floors_of(a)]
        part = common(minus(shape, merge(yards)), zone)
        if part.area > 0.05:
            out.append((o, o.name or f"Gebäude {n}", part))
    return out


def levels(sheet: Sheet, e) -> list[str]:
    """Geschosse, ab deren Boden die Höhe eines Elements zählt. Gebäude der untersten Ebene stehen nur dort."""
    on = floors_of(e)
    return [""] if getattr(e, "kind", "") == "building" and "" in on else on


def base(sheet: Sheet, floor: str) -> float:
    """Fußboden eines Geschosses über Gelände."""
    f = sheet.floor(floor)
    return f.base if f else 0.0


def ground_text(h: float) -> str:
    return f"{abs(h):.2f}".replace(".", ",") + (" m über Gelände" if h > -0.005 else " m unter Gelände")


def height_text(sheet: Sheet, d: Device) -> str:
    """Montagehöhe mit ihrem Bezug, für Dokumente."""
    if not sheet.floors:
        return f"{d.height:.2f}".replace(".", ",") + " m über Boden"
    own = "" if not sheet.floor(d.floor) else f"{d.height:.2f}".replace(".", ",") + " m über Fußboden, "
    return own + ground_text(base(sheet, d.floor) + d.height)


def depth(sheet: Sheet, d: Device, dist: float) -> float:
    """Wie viel tiefer als der eigene Fußboden ein Ziel in `dist` Metern steht: jenseits von Balkon oder Dachfläche auf dem Gelände."""
    f = sheet.floor(d.floor)
    if not f or f.indoor or f.base <= 0 or not sheet.m_per_px:
        return 0.0
    ground = [_shape(o) for o in sheet.obstacles if o.kind == "area" and f.id in floors_of(o) and len(o.points) > 2]
    b, far = math.radians(d.bearing), dist / sheet.m_per_px
    at = Point(d.x + far * math.sin(b), d.y - far * math.cos(b))
    return f.base if ground and not any(g.covers(at) for g in ground) else 0.0


def in_building(sheet: Sheet, d: Device) -> bool:
    """Steht ein Gerät von „Außen“ mitten in einem Gebäude, sieht es nichts."""
    if d.floor or not sheet.m_per_px:
        return False
    here = Point(d.x, d.y)
    return any((s := _shape(o)).contains(here) and s.boundary.distance(here) * sheet.m_per_px > WALL
               for o in surroundings(sheet, "")[0])
