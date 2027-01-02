"""Zeichnet einen Plan. Derselbe Code für Bildschirm, PNG und PDF.

Der Painter arbeitet in Bildpixeln des Plans. `u` ist die Größe eines Ausgabepunkts in
Bildpixeln, damit Symbole und Schrift bei jeder Vergrößerung gleich groß bleiben.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from shapely.geometry import Point
from shapely.ops import unary_union

from .. import catalog, coverage, floors, layers, notes, optics, racks, trees
from ..model import Settings, Sheet, floors_of
from . import icons
from .theme import CABLE_COLORS, MARK, OBSTACLE_COLORS, font

SYMBOL = 30  # Durchmesser eines Gerätesymbols in Ausgabepunkten
BADGE = 17  # Nummer einer Notiz
BADGE_AT = 13  # Abstand der Nummer zur Mitte des Geräts
NOTE = "#FFDD57"


@dataclass
class Options:
    coverage: bool = True
    labels: bool = True
    notes: bool = True
    zones: bool = True
    zone_labels: bool = True
    cables: bool = True
    obstacles: bool = True
    gaps: bool = True
    legend: bool = True
    other: bool = True  # Geräte außerhalb der Videotechnik
    hidden_ids: set = field(default_factory=set)
    floor: str | None = None  # gewähltes Geschoss, None = alle gleichwertig
    others: bool = True  # die übrigen Geschosse blass dazu
    hidden: bool = True  # im Plan Ausgeblendetes weglassen
    groups: frozenset | None = None  # nur Geräte dieser Gewerke, None = alle
    alert: frozenset = frozenset()  # Geräte mit doppeltem Kennzeichen, nur in der Ansicht
    symbol: float = 1.0  # Größe der Gerätesymbole, im Ausdruck kleiner


def to_path(geom, mpp: float) -> QPainterPath:
    """Fläche in Metern als Pfad in Bildpixeln."""
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.OddEvenFill)
    for g in getattr(geom, "geoms", [geom]):
        if g.geom_type == "GeometryCollection":
            path.addPath(to_path(g, mpp))
        elif g.geom_type == "Polygon" and not g.is_empty:
            for ring in (g.exterior, *g.interiors):
                path.addPolygon(QPolygonF([QPointF(x / mpp, y / mpp) for x, y in ring.coords]))
                path.closeSubpath()
    return path


class Background:
    """Planbild mit verkleinerten Fassungen für flüssiges Zoomen."""

    def __init__(self, image: QImage, gray: bool = False):
        if gray:
            image = image.convertToFormat(QImage.Format.Format_Grayscale8)
        self.levels = [QPixmap.fromImage(image)]
        while max(self.levels[-1].width(), self.levels[-1].height()) > 1200:
            last = self.levels[-1]
            self.levels.append(last.scaled(max(last.width() // 2, 1), max(last.height() // 2, 1),
                                           Qt.AspectRatioMode.IgnoreAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation))

    def paint(self, p: QPainter, w: int, h: int, u: float, clip: QRectF | None):
        i = min(max(int(math.log2(max(u, 1e-9))), 0), len(self.levels) - 1)
        pm = self.levels[i]
        full = QRectF(0, 0, w, h)
        target = full if clip is None else full.intersected(clip.adjusted(-u, -u, u, u))
        if target.isEmpty():
            return
        fx, fy = pm.width() / w, pm.height() / h
        src = QRectF(target.x() * fx, target.y() * fy, target.width() * fx, target.height() * fy)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, u > 0.34)
        p.drawPixmap(target, pm, src)


def polygon(points) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in points])


def _pen(color, width, style=Qt.PenStyle.SolidLine) -> QPen:
    return QPen(QColor(color), width, style, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def plate_size(p: QPainter, text: str, px=12) -> tuple[float, float]:
    p.setFont(font(px))
    r = p.fontMetrics().boundingRect(QRectF(0, 0, 900, 9000).toRect(), Qt.AlignmentFlag.AlignLeft, text)
    return r.width() + 10, r.height() + 3


def plate(p: QPainter, x: float, y: float, text: str, u: float, bg="#FFFFFF", fg="#1A2A37", px=12, center=True):
    """Beschriftung auf einem Schildchen, in Ausgabegröße."""
    p.save()
    p.translate(x, y)
    p.scale(u, u)
    w, h = plate_size(p, text, px)
    box = QRectF(-w / 2 if center else 0, 0, w, h)
    c = QColor(bg)
    c.setAlpha(225)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawRoundedRect(box, 3, 3)
    p.setPen(QColor(fg))
    p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
    p.restore()


def num(v: float, digits: int = 1) -> str:
    return f"{v:.{digits}f}".replace(".", ",")


def level_text(lev: catalog.Level) -> str:
    return f"{lev.name}, ab {num(lev.px_m, 0 if lev.px_m % 1 == 0 else 1)} px/m"


def paint_sheet(p: QPainter, sheet: Sheet, st: Settings, covs: dict, u: float, bg: Background | None = None,
                opt: Options | None = None, selection=frozenset(), zones=None, clip: QRectF | None = None, marks: tuple[str, dict] = (notes.AUS, {})) -> None:
    """`marks`: Art der Notizen und ihre Nummern."""
    opt = opt or Options()
    mpp = sheet.m_per_px
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    full = QRectF(0, 0, sheet.width, sheet.height)
    p.fillRect(full, QColor("white"))
    if bg:
        bg.paint(p, sheet.width, sheet.height, u, clip)
    if sheet.dim > 0:
        p.fillRect(full, QColor(255, 255, 255, int(sheet.dim * 255)))
    if st.night:
        p.fillRect(full, QColor(12, 22, 48, 130))

    show_notes = opt.notes and marks[0] != notes.AUS
    whole = sheet  # Namen und Zählung bleiben, auch wenn etwas ausgeblendet ist
    if opt.hidden:
        sheet = layers.visible(whole, opt.floor)
    if not sheet.floors:
        _layer(p, whole, sheet, sheet, "", st, covs, u, opt, selection, zones, full)
        if show_notes:
            _notes(p, sheet, u, opt, selection, marks)
        return
    outside = sheet.on_floor("")
    if opt.hidden and opt.floor:  # Außenwände gehören zu jedem Geschoss, auch wenn „Außen“ als Ganzes ausgeblendet ist
        outside = layers.visible(replace(whole, hidden=[k for k in whole.hidden if k != layers.key("")]), opt.floor).on_floor("")
    inner = opt.floor not in (None, "")
    if opt.obstacles:  # zuunterst, damit die Flächen im Gebäude sichtbar bleiben
        for o in outside.obstacles:
            if o.kind == "building":
                _obstacle(p, o, u, o.id in selection, mpp, faint=True)
    order = ["", *(f.id for f in sheet.floors)]
    home = {e.id: next((f for f in (opt.floor, *order) if f in floors_of(e)), None) for e in sheet.elements()}  # jedes Element nur einmal zeichnen
    parts = {f: replace(s := sheet.on_floor(f), **{n: [e for e in getattr(s, n) if home[e.id] == f] for n in s._parts}) for f in order}
    if opt.floor is not None:
        order = [f for f in order if f != opt.floor and opt.others] + [opt.floor]
    for f in order:
        p.save()
        if opt.floor is not None and f != opt.floor:
            p.setOpacity(0.45)
        _layer(p, whole, sheet, parts[f], f, st, covs, u, opt, selection, zones, full)
        p.restore()
    if inner and opt.obstacles:  # Außenwände des Gebäudes begrenzen auch dieses Geschoss
        for o in outside.obstacles:
            if o.kind == "building":
                _obstacle(p, o, u, o.id in selection, mpp, faint=True, fill=False)
    for f in order if show_notes else ():
        p.save()
        if opt.floor is not None and f != opt.floor:
            p.setOpacity(0.45)
        _notes(p, parts[f], u, opt, selection, marks)
        p.restore()


def _layer(p, whole: Sheet, view: Sheet, sheet: Sheet, floor: str, st, covs, u, opt, selection, zones, full):
    """Alles, was auf einem Geschoss steht, von unten nach oben wie in `layers.LAYERS`.

    `whole` ist der ganze Plan, `view` sein sichtbarer Teil und `sheet` davon das Geschoss.
    """
    mpp = sheet.m_per_px
    res = {}  # Ergebnisse je Zone: auf dem gewählten Geschoss nur seines, sonst alle
    for z, r in sheet.zone_pairs(zones or []):
        if r.floor in floors_of(z) and (r.floor == opt.floor or opt.floor not in floors_of(z)):
            res.setdefault(z.id, []).append(r)
    obstacles = [o for o in layers.stacked(whole, sheet.obstacles)
                 if not whole.floors or o.kind != "building" or "" not in floors_of(o)] if opt.obstacles else []
    for o in obstacles:
        if o.kind in ("building", "area"):
            _obstacle(p, o, u, o.id in selection, mpp)
    if opt.zones:
        for z in layers.stacked(whole, sheet.zones):
            r = next((r for r in res.get(z.id, []) if r.cut), None)
            _zone(p, z, st, u, z.id in selection, to_path(r.rest, mpp) if r and mpp else None)
    above = []
    if opt.coverage and mpp:
        seen = [(d, covs[d.id]) for d in sheet.devices if d.show_area and covs.get(d.id) and _shown(d, opt)]
        if opt.floor is None and floor and not any(o.kind == "area" and floor in floors_of(o) for o in whole.obstacles):
            seen = [(d, c) for d, c in seen if not c.below]  # ohne eigenen Boden zählt in der Übersicht, was sie unten sehen
        above = [(d, covs[d.id].below[floor]) for d in view.devices
                 if d.show_area and covs.get(d.id) and floor in covs[d.id].below and _shown(d, opt)]
        seen += above
        focus = any(d.id in selection for d, _ in seen)  # die übrigen treten dann zurück
        p.save()
        p.setClipRect(full, Qt.ClipOperation.IntersectClip)
        for d, cov in sorted(seen, key=lambda s: s[0].id in selection):
            _coverage(p, d, cov, st, mpp, u, d.id in selection, focus and d.id not in selection)
        p.restore()
    if opt.gaps and opt.zones and zones and mpp:
        for rs in res.values():
            gap = coverage.merge([r.gap for r in rs])
            if not gap.is_empty:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_hatch("#D9402B", u))
                p.drawPath(to_path(gap, mpp))
    for o in obstacles:
        if o.kind not in ("building", "area"):
            _obstacle(p, o, u, o.id in selection, mpp)
    if opt.cables:
        for c in layers.stacked(whole, sheet.cables):
            pts = polygon(c.points)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(_pen("#FFFFFF", 5 * u))
            p.drawPolyline(pts)
            p.setPen(_pen(MARK if c.id in selection else CABLE_COLORS.get(c.kind, "#C05A00"), 2.4 * u,
                          Qt.PenStyle.DashLine if c.kind == "fiber" else Qt.PenStyle.SolidLine))
            p.drawPolyline(pts)
    if floor == opt.floor and not opt.others:  # wer von oben hereinsieht, bleibt blass erkennbar
        p.save()
        p.setOpacity(0.45)
        for d, _ in above:
            _device(p, d, u, opt, selection)
        p.restore()
    for d in layers.stacked(whole, sheet.devices):
        if _shown(d, opt):
            _device(p, d, u, opt, selection)
    if opt.zones and opt.labels and opt.zone_labels:
        for z in sheet.zones:
            if len(z.points) < 3:
                continue
            text, rs = z.name or ("Privatbereich" if z.kind == "private" else "Zone"), res.get(z.id, [])
            r = next(iter(rs), None)
            x, y = _label_point(z.points)
            if z.cut or z.id in selection:
                inside = floors.buildings_in(whole, z, r.floor if r else z.floor)
                if inside and r and r.area:  # neben die Gebäude, soweit dort Platz ist
                    free = r.rest.difference(unary_union([part for _, _, part in inside]))
                    q = (r.rest if free.is_empty else free).representative_point()
                    x, y = q.x / mpp, q.y / mpp
                there = {o.id for o in view.obstacles}
                for o, name, part in inside:  # Namen wie in den Eigenschaften und im Ausdruck
                    if o.id in there and (o.id in z.cut or z.id in selection):
                        q = part.representative_point()
                        plate(p, q.x / mpp, q.y / mpp, name, u)
            for q in rs:
                where = f", {whole.floor_name(q.floor)}" if len(rs) > 1 else ""
                if q.area and z.kind == "watch":
                    text += f"\n{q.share * 100:.0f} % gedeckt{where}"
                elif q.area and not q.ok:
                    text += f"\nim Kamerabild{where}"
            plate(p, x, y, text, u, fg="#1A2A37" if all(q.ok for q in rs) else "#B3261E")
    if opt.labels:
        for o in obstacles:
            if o.kind in ("tree", "object") and o.name and len(o.points) > 2:
                x, y = _label_point(o.points)
                plate(p, x, y + (6 * u if o.kind == "tree" else 0), o.name, u)
        for n in layers.stacked(whole, sheet.notes):
            if n.numbered:
                continue
            plate(p, n.x, n.y, n.text or "Text", u, bg="#FFF6CC", px=13, center=False,
                  fg=MARK if n.id in selection else "#1A2A37")


def _device(p, d, u, opt, selection):
    p.save()
    p.translate(d.x, d.y)
    p.scale(u, u)
    icons.draw_device(p, d.type, SYMBOL * opt.symbol, d.bearing, MARK if d.id in selection else None)
    p.restore()
    if opt.labels and d.name:
        plate(p, d.x, d.y + SYMBOL * opt.symbol * 0.62 * u, d.name, u, *(("#B3261E", "#FFFFFF") if d.id in opt.alert else ()))


def _notes(p, sheet: Sheet, u, opt, selection, marks):
    """Notizen liegen über allem anderen, damit kein Bezug verdeckt ist."""
    how, nr = marks
    at = max(BADGE_AT * opt.symbol, 9)  # die Nummer verdeckt auch ein kleines Symbol nicht ganz
    spots, count = [], {}
    for d in sheet.devices:  # Notizen am Eingebauten stehen nebeneinander am Schrank
        h = racks.host(sheet, d)
        if d.id in nr and _shown(h, opt):
            n = count[h.id] = count.get(h.id, -1) + 1
            spots.append((d, d.x + (at + n * (BADGE + 3)) * u, d.y - at * u, f"{d.name}: {d.note}" if d.rack else d.note))
    spots += [(n, n.x, n.y, n.text) for n in sheet.notes if n.numbered]
    half, low = SYMBOL * opt.symbol * 0.6, SYMBOL * opt.symbol * 0.62 + (17 if opt.labels else 0)
    taken = [QRectF(d.x - half * u, d.y - half * u, 2 * half * u, (half + low) * u) for d in sheet.devices if _shown(d, opt)]

    def size(t):
        p.save()
        w, h = plate_size(p, t)
        p.restore()
        return w * u, h * u
    if how == notes.PLAN:  # freie Notizen bleiben, wo sie gesetzt sind
        taken += [QRectF(n.x, n.y, *size(notes.wrapped(n.text or "Notiz") if n.numbered else n.text)) for n in sheet.notes if n.numbered or opt.labels]
    for e, x, y, text in spots:
        sel = e.id in selection
        if how == notes.PLAN:
            t = notes.wrapped(text or "Notiz")
            if hasattr(e, "bearing"):  # am Gerät, ohne andere Geräte und Notizen zu verdecken
                w, h = size(t)
                gap = (half + 4) * u
                places = [QRectF(e.x - w / 2, e.y + low * u, w, h), QRectF(e.x - w / 2, e.y - gap - h, w, h),
                          QRectF(e.x + gap, e.y - h / 2, w, h), QRectF(e.x - gap - w, e.y - h / 2, w, h),
                          *(QRectF(e.x - w / 2 + dx * w / 2, e.y + low * u if down else e.y - gap - h, w, h) for down in (True, False) for dx in (-1, 1))]
                inside = QRectF(0, 0, sheet.width, sheet.height)
                box = min(places, key=lambda r: sum(_overlap(r, o) for o in taken) + _overlap(r, r) - _overlap(r, inside))
                taken.append(box)
                x, y = box.x(), box.y()
            plate(p, x, y, t, u, bg=NOTE, center=False, fg=MARK if sel else "#1A2A37")
        elif how == notes.LISTE:
            badge(p, x, y, str(nr.get(e.id, "?")), u, sel)


def _overlap(a: QRectF, b: QRectF) -> float:
    r = a.intersected(b)
    return max(r.width(), 0) * max(r.height(), 0)


def badge(p: QPainter, x: float, y: float, text: str, u: float, sel: bool = False):
    p.save()
    p.translate(x, y)
    p.scale(u, u)
    w = BADGE + 7 * max(len(text) - 1, 0)
    r = QRectF(-w / 2, -BADGE / 2, w, BADGE)
    p.setPen(QPen(QColor(MARK if sel else "#1A2A37"), 1.8 if sel else 1.1))
    p.setBrush(QColor(NOTE))
    p.drawRoundedRect(r, BADGE / 2, BADGE / 2)
    p.setFont(font(11, QFont.Weight.DemiBold))
    p.setPen(QColor("#1A2A37"))
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
    p.restore()


def _label_point(points):
    from shapely.geometry import Polygon
    try:
        q = Polygon(points).buffer(0).representative_point()
        return q.x, q.y
    except Exception:
        return points[0]


def _shown(d, opt) -> bool:
    """Steht das Gerät selbst im Plan? Im Schrank eingebaute Geräte nicht."""
    group = catalog.get(d.type).group
    return not d.rack and d.id not in opt.hidden_ids and (opt.other or group in ("video", "net")) and (opt.groups is None or group in opt.groups)


def _hatch(color: str, u: float) -> QBrush:
    b = QBrush(QColor(color), Qt.BrushStyle.BDiagPattern)
    from PySide6.QtGui import QTransform
    b.setTransform(QTransform.fromScale(u, u))
    return b


def _zone(p, z, st, u, sel, rest=None):
    """Zone zeichnen. rest: Pfad ohne abgezogene Gebäude, nur er wird gefüllt."""
    if z.kind == "private":
        p.setBrush(_hatch("#5A6670", u) if not z.masked else QColor(40, 48, 56, 150))
        p.setPen(_pen(MARK if sel else "#36424B", (2.6 if sel else 1.6) * u, Qt.PenStyle.DashLine))
    else:
        lv = catalog.levels(st.norm)
        c = QColor(lv[min(z.level, len(lv) - 1)].color)
        p.setPen(_pen(MARK if sel else c, (3 if sel else 2.2) * u))
        c.setAlpha(26)
        if rest is not None:
            p.fillPath(rest, c)
            p.setBrush(Qt.BrushStyle.NoBrush)
        else:
            p.setBrush(c)
    p.drawPolygon(polygon(z.points))


def _obstacle(p, o, u, sel, mpp, faint=False, fill=True):
    color = MARK if sel else OBSTACLE_COLORS.get(o.kind, "#22313D")
    width = max(3.2 * u, 0.12 / mpp) if mpp else 3.2 * u
    if o.kind == "area":
        c = QColor(color)
        c.setAlpha(26)
        p.setBrush(c)
        p.setPen(_pen(color, 1.8 * u, Qt.PenStyle.DashLine))
        p.drawPolygon(polygon(o.points))
        return
    if o.solid:
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.OddEvenFill)
        for ring in [o.points, *o.holes]:
            path.addPolygon(polygon(ring))
            path.closeSubpath()
        c = QColor(color)
        c.setAlpha(0 if not fill else 40 if faint else 120)
        p.setBrush(c)
        p.setPen(_pen(color, (2.4 if faint else 1.4) * u))
        p.drawPath(path)
        if o.kind == "tree":
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(*trees.trunk(o)), 2.5 * u, 2.5 * u)
        return
    p.setBrush(Qt.BrushStyle.NoBrush)
    pen = _pen(color, width if o.kind == "wall" else 3 * u, Qt.PenStyle.DotLine if o.kind == "hedge" else Qt.PenStyle.SolidLine)
    if o.kind == "hedge":
        pen.setWidthF(4.5 * u)
    p.setPen(pen)
    (p.drawPolygon if o.closed else p.drawPolyline)(polygon(o.points))


def _coverage(p, d, cov, st, mpp, u, sel, back=False):
    lv = catalog.levels(st.norm)
    gone = tuple(i for i, v in enumerate(lv) if v.px_m in st.hidden_levels) if cov.bands else ()
    visible, swivel = cov.without(gone)
    if back:
        p.setPen(_pen(QColor(34, 49, 61, 130), 1 * u))
        p.setBrush(QColor(80, 110, 140, 34))
        p.drawPath(to_path(visible, mpp))
        return
    kind = catalog.get(d.type).coverage
    if not swivel.is_empty:
        p.setPen(_pen("#1D4F91", 1.2 * u, Qt.PenStyle.DashLine))
        p.setBrush(QColor(29, 79, 145, 18))
        p.drawPath(to_path(swivel, mpp))
    if kind == "sector":
        p.setPen(_pen("#7A3FA0", 1.2 * u))
        p.setBrush(QColor(122, 63, 160, 60))
        p.drawPath(to_path(cov.visible, mpp))
        return
    if not cov.weak.is_empty and 0 not in gone:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(110, 120, 128, 60))
        p.drawPath(to_path(cov.weak, mpp))
    for i, (lev, band) in enumerate(zip(lv, cov.bands)):
        if band.is_empty or i in gone:
            continue
        c = QColor(lev.color)
        p.setPen(_pen(c, 1.1 * u))
        c.setAlpha(112 if sel else 72)
        p.setBrush(c)
        p.drawPath(to_path(band, mpp))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(_pen(MARK if sel else "#22313D", (2 if sel else 1) * u))
    p.drawPath(to_path(visible, mpp))


def level_marks(d, cov, st, mpp):
    """Entfernung je gezeichneter Stufe auf der Blickachse: (Stufe, Meter, x, y) in Bildpixeln."""
    out = []
    dx, dy = coverage.direction(d.bearing)
    for lev in catalog.levels(st.norm):
        if lev.px_m in st.hidden_levels:
            continue
        g = coverage.ground(optics.distance_for(lev.px_m, d.res_w, d.hfov, d.lens), d.height - st.target_h)
        x, y = d.x * mpp + dx * g, d.y * mpp + dy * g
        if cov.near < g <= cov.reach + 0.01 and cov.visible.distance(Point(x, y)) < 0.4:
            out.append((lev, g, x / mpp, y / mpp))
    return out


def scale_bar(max_px: float, m_per_out: float) -> tuple[float, str]:
    """Runde Länge, die in max_px passt: (Pixel, Text)."""
    m = max_px * m_per_out * (1 + 1e-9)  # sonst fände sich knapp unter einer Zehnerpotenz keine Länge, log10 rundet dort auf
    e = 10 ** math.floor(math.log10(m))
    v = next(k * e for k in (5, 2, 1) if k * e <= m)
    return v / m_per_out, (f"{v / 1000:g} km" if v >= 1000 else f"{v:g} m" if v >= 1 else f"{v * 100:g} cm").replace(".", ",")


def draw_scale_bar(p: QPainter, x: float, y: float, max_px: float, m_per_out: float, fg="#1A2A37", s: float = 1.0, bg="white"):
    """(x, y) linke untere Ecke in Ausgabepunkten, s Skalierung der Strichstärke und Schrift."""
    w, text = scale_bar(max_px, m_per_out)
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(4):
        p.setBrush(QColor(fg) if i % 2 == 0 else QColor(bg))
        p.drawRect(QRectF(x + i * w / 4, y - 5 * s, w / 4, 5 * s))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(fg), s))
    p.drawRect(QRectF(x, y - 5 * s, w, 5 * s))
    p.setFont(font(12 * s))
    p.drawText(QPointF(x, y - 9 * s), text)
    return w
