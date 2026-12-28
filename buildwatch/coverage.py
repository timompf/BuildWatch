"""Sichtbereiche in Metern (x nach rechts, y nach unten), einschließlich Verdeckung."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from . import catalog, floors, heads, limits, optics
from .model import Device, Obstacle, Settings, Sheet, floors_of

EMPTY = Polygon()


def solid(g):
    """Nur die Flächen einer Geometrie.

    Berühren sich Umrisse oder bleibt ein hauchdünner Rest, liefert GEOS auch Linien und Punkte. Zieht man so ein
    Gemisch von einer leeren Fläche ab, wirft GEOS eine Ausnahme. Flächen daher nur mit den drei Funktionen hier verrechnen.
    """
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    parts = [p for p in shapely.get_parts(shapely.get_parts(g)) if p.geom_type == "Polygon" and not p.is_empty]
    return shapely.multipolygons(parts) if parts else EMPTY


def merge(areas):
    return solid(unary_union(areas))


def common(a, b):
    return solid(a.intersection(b))


def minus(a, b):
    return solid(a.difference(b))


@dataclass
class Coverage:
    visible: object = EMPTY
    bands: list = field(default_factory=list)  # je Stufe die Fläche mit genau dieser Stufe
    weak: object = EMPTY  # im Bild, aber unter der niedrigsten Stufe
    swivel: object = EMPTY  # durch Schwenken erreichbar
    near: float = 0.0
    reach: float = 0.0
    tilt: float = 0.0
    at: object = EMPTY  # Standort in Metern
    below: dict = field(default_factory=dict)  # Geschoss-ID: Sichtbereich auf einem tieferen Geschoss
    heads: list = field(default_factory=list)  # bei mehreren Sensoren der Sichtbereich je Sensor
    _without: dict = field(default_factory=dict, repr=False, compare=False)

    @property
    def far(self) -> float:
        """Reichweite für Listen. Sieht die Kamera auf ihrem Geschoss nichts, zählt das tiefste darunter."""
        return next(iter(self.below.values())).reach if self.below and self.visible.is_empty else self.reach

    def without(self, gone: tuple[int, ...]):
        """Fläche und Schwenkbereich ohne die Stufen `gone`, für die Zeichnung. Zur niedrigsten Stufe zählt auch, was darunter liegt."""
        if not gone or not self.bands:
            return self.visible, self.swivel
        if gone not in self._without:
            parts = [b for i, b in enumerate(self.bands) if i not in gone]
            area = merge(parts if 0 in gone else [*parts, self.weak])
            swivel = self.swivel
            if not swivel.is_empty:
                far = 0.0 if area.is_empty else shapely.hausdorff_distance(self.at, area)
                swivel = common(swivel, self.at.buffer(far, quad_segs=48)) if far else EMPTY
            self._without[gone] = area, swivel
        return self._without[gone]

    def at_least(self, level: int):
        return merge(self.bands[level:]) if self.bands else self.visible


@dataclass
class ZoneResult:
    """Ergebnis einer Zone auf einem Geschoss."""
    id: str
    ok: bool
    area: float
    share: float = 0.0  # Anteil mit geforderter Stufe
    share_any: float = 0.0
    area_seen: float = 0.0
    gap: object = EMPTY
    rest: object = EMPTY  # Fläche der Zone ohne abgezogene Gebäude
    cut_area: float = 0.0
    cut: list[str] = field(default_factory=list)  # Namen der abgezogenen Gebäude
    devices: list[str] = field(default_factory=list)
    floor: str = ""


def direction(bearing: float) -> tuple[float, float]:
    b = math.radians(bearing)
    return math.sin(b), -math.cos(b)


def sector(x, y, bearing, angle, near, far) -> Polygon:
    """Kreisringausschnitt."""
    if far <= near or far <= 0:
        return EMPTY
    if angle >= 360:
        p = Point(x, y).buffer(far, quad_segs=48)
        return minus(p, Point(x, y).buffer(near, quad_segs=48)) if near > 0 else p
    n = max(int(angle / 1.5), 2)
    a = np.radians(np.linspace(bearing - angle / 2, bearing + angle / 2, n + 1))
    dx, dy = np.sin(a), -np.cos(a)
    outer = np.column_stack([x + far * dx, y + far * dy])
    inner = np.column_stack([x + near * dx, y + near * dy])[::-1] if near > 0 else np.array([[x, y]])
    return Polygon(np.vstack([outer, inner]))


def ground(slant: float, dh: float) -> float:
    return math.sqrt(slant * slant - dh * dh) if slant > abs(dh) else 0.0


def polygon(points, mpp: float, holes=()):
    """Gültige Fläche in Metern, auch bei sich kreuzenden Linien."""
    if len(points) < 3:
        return EMPTY
    p = Polygon([(a * mpp, b * mpp) for a, b in points],
                [[(a * mpp, b * mpp) for a, b in h] for h in holes if len(h) >= 3])
    if not p.is_valid:
        p = shapely.make_valid(p)
        p = merge([g for g in getattr(p, "geoms", [p]) if g.area > 0])
    return p


def _rings(o: Obstacle, mpp: float) -> list[np.ndarray]:
    rings = []
    for pts, closed in [(o.points, o.closed)] + [(h, True) for h in o.holes]:
        if len(pts) < 2:
            continue
        a = np.asarray(pts, float) * mpp
        if closed and len(a) > 2:
            a = np.vstack([a, a[:1]])
        rings.append(a)
    return rings


def _origin(sheet: Sheet, d: Device, blockers: list[Obstacle], mpp: float) -> tuple[float, float]:
    """Montagepunkt vor der Wand: wer auf einer Wand sitzt, schaut in Blickrichtung frei."""
    x, y = d.x * mpp, d.y * mpp
    ux, uy = direction(d.bearing)
    # Rundumkameras sehen auf beide Seiten, für sie zählt die nächste Wandseite statt der Blickrichtung
    around = len(d.heads) > 1 or max(d.hfov, d.pan_range) >= 180
    here = Point(x, y)
    solids = [polygon(o.points, mpp, o.holes) for o in blockers if o.solid]
    solids = [p for p in solids if p.distance(here) < 0.02]
    if solids:
        best = math.inf
        for turn in range(0, 360, 10):
            vx, vy = direction(d.bearing + turn)
            extra = (0.05 if around else 0.5) * (1 - math.cos(math.radians(turn)))
            for i in range(25):  # höchstens 1,2 m Mauerstärke
                if i * 0.05 + extra >= best:
                    break
                q = Point(x + vx * i * 0.05, y + vy * i * 0.05)
                if all(p.distance(q) > 0.01 for p in solids):
                    best, here = i * 0.05 + extra, q
                    break
        x, y = here.x, here.y
    lines = [LineString(r) for o in blockers if not o.solid for r in _rings(o, mpp)]
    ahead = 0.02 if around else 0.15
    probe = LineString([(x - ux * 0.02, y - uy * 0.02), (x + ux * ahead, y + uy * ahead)])
    hit = [q.distance(Point(x, y)) for ln in lines if ln.intersects(probe)
           for q in [shapely.intersection(ln, probe)]]
    if hit:
        s = max(hit) + 0.02
        x, y = x + ux * s, y + uy * s
    return x, y


def _shadows(x, y, h, t, reach, blockers, mpp):
    """Flächen, die ein Hindernis aus Sicht von (x, y) verdeckt. `base`: Unterkante, falls es nicht am Boden steht."""
    o = np.array([x, y])
    far = 4 * reach + 1
    out = []
    for ob in blockers:
        hh = ob.height
        base = getattr(ob, "base", 0.0)
        k1, k2 = 1.0, math.inf
        if h > t:
            if hh <= t or base >= h:
                continue
            if base > t:  # schwebt über der Zielhöhe, der Schatten beginnt weiter draußen
                k1 = (h - t) / (h - base)
            if hh < h:
                k2 = (h - t) / (h - hh)
        elif hh <= h:
            continue
        elif hh < t:
            k1 = (t - h) / (hh - h)
        for ring in _rings(ob, mpp) if hh > base else ():
            a, b = ring[:-1] - o, ring[1:] - o
            cross = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
            length = np.hypot(*(b - a).T)
            ok = np.abs(cross) > 1e-9 + 1e-6 * length  # Strecken genau in Blickrichtung verdecken nichts
            a, b, length = a[ok], b[ok], length[ok]
            if not len(a):
                continue
            along = np.clip(-(a * (b - a)).sum(1) / length**2, 0, 1)[:, None]
            near = np.hypot(*(a + along * (b - a)).T) <= reach
            a, b = a[near], b[near]
            if not len(a):
                continue
            if math.isinf(k2):
                ua = a / np.hypot(*a.T)[:, None]
                ub = b / np.hypot(*b.T)[:, None]
                m = ua + ub
                m /= np.maximum(np.hypot(*m.T), 1e-12)[:, None]
                quad = np.stack([a * k1, ua * np.maximum(far, k1 * np.hypot(*a.T))[:, None], m * far * 1.5,
                                 ub * np.maximum(far, k1 * np.hypot(*b.T))[:, None], b * k1], axis=1)
            else:
                quad = np.stack([a * k1, a * k2, b * k2, b * k1], axis=1)
            polys = shapely.polygons(quad + o)
            bad = ~shapely.is_valid(polys)
            if bad.any():
                polys[bad] = shapely.convex_hull(polys[bad])
            out.extend(polys)
        if ob.solid:  # auch die Mauer selbst ist nicht einsehbar
            body = polygon(ob.points, mpp, ob.holes)
            out.append(body if k1 == 1 or h <= t else affinity.scale(body, k1, k1, origin=(x, y)))
    return out


def _blockers(sheet: Sheet, st: Settings) -> list[Obstacle]:
    return [o for o in sheet.obstacles if o.kind != "glass" or st.night]


def compute(sheet: Sheet, d: Device, st: Settings) -> Coverage | None:
    sc, d = floors.settle(floors.scene(sheet, d.floor), sheet, d)
    cov = _device(sc.sheet, d, st, sc.clip)
    if cov and catalog.get(d.type).coverage == "camera" and (lower := floors.downward(sheet, d.floor)):
        at = _origin(sc.sheet, d, _blockers(sc.sheet, st), sheet.m_per_px)
        masks = [z for z in sc.sheet.zones if z.kind == "private" and z.masked]
        for floor, drop, low in lower:
            # dieselbe Kamera in derselben Neigung, nur höher über dem Boden
            down = replace(d, height=d.height + drop, tilt=cov.tilt, tilt_auto=False, head_tilt=[c.tilt for c in cov.heads])
            # was auf dem eigenen Geschoss maskiert ist, deckt im Bild auch zu, was dahinter tiefer liegt
            level = drop + st.target_h
            low.sheet.obstacles += [floors.Raised(points=z.points, closed=True, solid=True, height=level, base=level) for z in masks]
            c = _device(low.sheet, down, st, low.clip, at)
            if c and not c.visible.is_empty:
                cov.below[floor] = c
    return cov


def _device(sheet: Sheet, d: Device, st: Settings, clip, at=None) -> Coverage | None:
    if len(d.heads) <= 1 or catalog.get(d.type).coverage != "camera":
        return _compute(sheet, d, st, at, clip)
    if not sheet.m_per_px:
        return None
    at = at or _origin(sheet, d, _blockers(sheet, st), sheet.m_per_px)  # alle Köpfe sitzen an derselben Stelle
    parts = [_compute(sheet, v, st, at, clip) for v in heads.views(d)]
    # Überlappen sich Köpfe, zählt die bessere Stufe
    bands, better = [], EMPTY
    for i in reversed(range(len(parts[0].bands))):
        level = merge([p.bands[i] for p in parts])
        bands.insert(0, minus(level, better))
        better = merge([better, level])
    weak = minus(merge([p.weak for p in parts]), better)
    seen = [p for p in parts if not p.visible.is_empty] or parts[:1]
    return Coverage(visible=merge([p.visible for p in parts]), bands=bands, weak=weak,
                    near=min(p.near for p in seen), reach=max(p.reach for p in seen), tilt=parts[0].tilt,
                    at=Point(*at), heads=parts)


def _lit(sheet: Sheet, st: Settings):
    """Von eingezeichneten Leuchten erhellte Fläche."""
    return merge([c.visible for d in sheet.devices if d.type == "lamp" and (c := _compute(sheet, d, st))] or [EMPTY])


def _tilted(h, t, v, span, near, reach, full) -> tuple[float, float]:
    """Entfernungen, die eine PTZ-Kamera durch Neigen erreicht. Ohne bekannten Neigebereich die der jetzigen Neigung."""
    if not span:
        return near, reach
    ends = [x for x in (optics.vertical_limits(h, t, a, v) for a in span) if x]
    # Dazwischen erfasst die Kamera alles: am nächsten steil nach unten, am weitesten flach
    top = optics.auto_tilt(h, t, v, full)
    far = full if span[0] <= top <= span[1] else max([reach, *(min(x[1], full) for x in ends)])
    return min([near, *(x[0] for x in ends)]), far


def _compute(sheet: Sheet, d: Device, st: Settings, at: tuple[float, float] | None = None, clip=None) -> Coverage | None:
    mpp = sheet.m_per_px
    kind = catalog.get(d.type).coverage
    if not mpp or kind == "none":
        return None
    lv = catalog.levels(st.norm)
    h, t = d.height, st.target_h
    dh = h - t
    if kind == "sector":
        near, reach, tilt, radii = 0.0, d.range_m or 0.0, 0.0, []
        blockers = list(sheet.obstacles)
        h = max(h, t + 0.01)
    else:
        slant = optics.distance_for(lv[0].px_m, d.res_w, d.hfov, d.lens)
        reach = d.range_m or ground(slant, dh)
        v = optics.device_vfov(d)
        span = limits.tilt(d)
        tilt = d.tilt
        if d.hfov >= 360:
            seen = (0.0, math.inf)
        else:
            if d.tilt_auto:
                tilt = optics.auto_tilt(h, t, v, reach)
                if span:  # weiter lässt sich der Kamerakopf nicht neigen
                    tilt = min(max(tilt, span[0]), span[1])
            seen = optics.vertical_limits(h, t, tilt, v)
        lamps = _lit(sheet, st) if st.night and d.ir_m is not None else None
        if st.night and d.ir_m is not None:  # erst nach der Neigung, die Kamera bewegt sich nachts nicht
            ir = min(reach, ground(d.ir_m, dh))
            if lamps is None or lamps.is_empty:
                reach, lamps = ir, None
        if seen is None or reach <= 0:
            return Coverage(bands=[EMPTY] * len(lv), tilt=tilt)
        full = reach
        near, reach = seen[0], min(seen[1], reach)
        radii = [ground(optics.distance_for(l.px_m, d.res_w, d.hfov, d.lens), dh) for l in lv]
        blockers = _blockers(sheet, st)

    x, y = at or _origin(sheet, d, blockers, mpp)
    sweep = _tilted(h, t, v, span, near, reach, full) if kind == "camera" and d.pan_range > 0 else (near, reach)
    shade = _shadows(x, y, h, t, max(reach, sweep[1]), blockers, mpp)
    if kind == "camera":
        shade += [polygon(z.points, mpp) for z in sheet.zones if z.kind == "private" and z.masked]
    shade = merge(shade) if shade else None

    def lit(p):
        if clip is not None:
            p = common(p, clip)
        return minus(p, shade) if shade is not None and not p.is_empty else p

    dark = None  # nachts zählt, was IR oder eine Leuchte erhellt
    if kind == "camera" and lamps is not None:
        dark = merge([lamps, Point(x, y).buffer(ir, quad_segs=48)]) if ir > 0 else lamps

    visible = lit(sector(x, y, d.bearing, d.hfov, near, reach))
    if dark is not None:
        visible = common(visible, dark)
    if dark is not None or clip is not None:
        far = shapely.hausdorff_distance(Point(x, y), visible) if not visible.is_empty else 0.0
        reach = min(reach, float(far))
        sweep = sweep[0], min(sweep[1], reach) if dark is not None else sweep[1]
    cov = Coverage(visible=visible, near=near, reach=reach, tilt=tilt, at=Point(x, y))
    if kind == "camera":
        discs = [Point(x, y).buffer(r, quad_segs=48) if r > 0 else EMPTY for r in radii] + [EMPTY]
        cov.bands = [minus(common(visible, discs[i]), discs[i + 1]) for i in range(len(lv))]
        cov.weak = minus(visible, discs[0]) if reach > radii[0] + 0.01 else EMPTY
        if d.pan_range > 0:
            cov.swivel = lit(sector(x, y, d.bearing, min(d.pan_range + d.hfov, 360), *sweep))
    return cov


def analyse_zones(sheet: Sheet, coverages: dict[str, Coverage | None], st: Settings) -> list[ZoneResult]:
    mpp = sheet.m_per_px
    top = len(catalog.levels(st.norm)) - 1
    cams = {d.id: coverages.get(d.id) for d in sheet.devices if catalog.get(d.type).coverage == "camera"}
    cams = {k: v for k, v in cams.items() if v and (v.below or not v.visible.is_empty)}
    level = {d.id: d.floor for d in sheet.devices}
    out = []
    for z, floor in ((z, f) for z in sheet.zones for f in floors_of(z)):
        area = polygon(z.points, mpp) if mpp else EMPTY
        whole, gone = area.area, [(name, part) for o, name, part in (floors.buildings_in(sheet, z, floor) if z.cut else []) if o.id in z.cut]
        if gone:
            area = minus(area, merge([part for _, part in gone]))
        cut = {"cut": [name for name, _ in gone], "cut_area": whole - area.area}
        if area.is_empty or area.area <= 0.01 * bool(gone):
            out.append(ZoneResult(z.id, ok=bool(gone), area=0.0, floor=floor, **cut))
            continue
        here = {k: v if level[k] == floor else v.below.get(floor) for k, v in cams.items()}  # auch Kameras höherer Geschosse
        here = {k: v for k, v in here.items() if v}
        parts = {k: common(area, v.visible) for k, v in here.items()}
        seen_by = [k for k, p in parts.items() if p.area > 0.01]
        seen = merge(list(parts.values())) if parts else EMPTY
        r = ZoneResult(z.id, ok=False, area=area.area, area_seen=seen.area, devices=seen_by,
                       share_any=seen.area / area.area, rest=area, floor=floor, **cut)
        if z.kind == "private":
            r.ok = z.masked or not seen_by
        else:
            good = merge([common(area, v.at_least(min(z.level, top))) for v in here.values()] or [EMPTY])
            r.share = good.area / area.area
            r.gap = minus(area, good)
            r.ok = r.share >= 0.95
        out.append(r)
    return out
