"""Gezeichnete Symbole: Geräte auf dem Plan, in der Liste und in der Legende, dazu Werkzeuge."""
from __future__ import annotations

import math
import re
from functools import lru_cache

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer

from .. import catalog
from ..blockbild import symbols
from .theme import GROUP_COLORS, font

DIRECTED = {"bullet", "dome", "ptz", "pano", "door", "pir"}


def _poly(*pts):
    return QPolygonF([QPointF(x, y) for x, y in pts])


def svg_plain(svg: str) -> str:
    """SVG des Prüfbuchs für Qt: `currentColor` eingesetzt, ohne Trefferflächen und Hinweistexte."""
    svg = re.sub(r'<title>.*?</title>|<path class="treffer"[^>]*/>|<rect[^>]*fill="transparent"[^>]*/>|<!--.*?-->', "", svg, flags=re.S)
    colors, out = ["#111"], []
    for part in re.split(r"(<[^>]+>)", svg):
        if part.startswith("<g"):
            own = re.search(r'\scolor="([^"]+)"', part)
            colors.append(own[1] if own else colors[-1])
        out.append(part.replace("currentColor", colors[-1]))
        if part.startswith("</g"):
            colors.pop()
    return "".join(out)


def _drawing(key: str) -> str:
    """Zeichen nach BHE, ohne eigenes ein beschrifteter Kasten wie beim Anzeigetableau."""
    return symbols()[key]["svg"] if key in symbols() else symbols()["FAT"]["svg"].replace("FAT", key)


@lru_cache(maxsize=256)
def _symbol(key: str, color: str) -> QSvgRenderer:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g color="{color}">{_drawing(key)}</g></svg>'
    return QSvgRenderer(QByteArray(svg_plain(svg).encode()))


def _draw_symbol(p: QPainter, key: str, color: QColor, selected: str | None) -> None:
    """Zeichen nach BHE auf weißem Grund, dieselben wie im Strangschema."""
    framed = _drawing(key).startswith('<rect x="2" y="2"')  # bringt seinen Rahmen mit
    p.setPen(QPen(QColor(selected), 3.4) if selected else QPen(QColor("white") if framed else color, 1.4))
    p.setBrush(QColor("white"))
    p.drawRoundedRect(QRectF(-14.5, -14.5, 29, 29), 3, 3)
    _symbol(key, color.name()).render(p, QRectF(-15, -15, 30, 30) if framed else QRectF(-13, -13, 26, 26))


def draw_device(p: QPainter, type_key: str, size: float, bearing: float = 90.0, selected: str | None = None) -> None:
    """Symbol um den Ursprung, Durchmesser `size`. Kameras zeigen in Blickrichtung."""
    t = catalog.get(type_key)
    color = QColor(GROUP_COLORS.get(t.group, "#4E5D68"))
    square = t.group in ("fire", "intrusion") and t.symbol
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 32, size / 32)
    if t.icon in DIRECTED:  # Nase in Blickrichtung
        p.save()
        p.rotate(bearing)
        p.setPen(QPen(QColor("white"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(color)
        nose = _poly((-7, -11), (0, -21), (7, -11)).translated(0, -5 if square else 0)
        p.drawPolygon(nose)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(nose)
        p.restore()
    if square:
        _draw_symbol(p, t.symbol, color, selected)
        p.restore()
        return
    p.setPen(QPen(QColor(selected) if selected else QColor("white"), 3.4 if selected else 2.2))
    p.setBrush(color)
    p.drawEllipse(QPointF(0, 0), 14.5, 14.5)
    p.setPen(QPen(QColor("white"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    _glyph(p, t.icon, bearing)
    p.restore()


def _glyph(p: QPainter, icon: str, bearing: float) -> None:
    R = QRectF
    white = QColor("white")
    if icon == "bullet":
        p.rotate(bearing)
        p.setBrush(white)
        p.drawRoundedRect(R(-3.5, -7.5, 7, 12), 1.5, 1.5)
        p.drawLine(QPointF(0, 5), QPointF(0, 8))
        p.drawLine(QPointF(-5, 8.5), QPointF(5, 8.5))
    elif icon == "dome":
        p.drawEllipse(QPointF(0, 0), 7, 7)
        p.setBrush(white)
        p.rotate(bearing)
        p.drawEllipse(QPointF(0, -2.5), 2.4, 2.4)
    elif icon == "ptz":
        p.setBrush(white)
        p.drawEllipse(QPointF(0, 0), 3, 3)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(R(-7.5, -7.5, 15, 15), 30 * 16, 120 * 16)
        p.drawArc(R(-7.5, -7.5, 15, 15), 210 * 16, 120 * 16)
    elif icon == "fisheye":
        p.drawEllipse(QPointF(0, 0), 7.5, 7.5)
        p.drawEllipse(QPointF(0, 0), 3.5, 3.5)
    elif icon == "multi":
        p.rotate(bearing)
        for a in range(4):
            p.drawEllipse(QPointF(0, -5.5), 2.2, 2.2)
            p.rotate(90)
    elif icon == "pano":
        p.rotate(bearing)
        p.drawChord(R(-8, -8, 16, 16), 0, 180 * 16)
    elif icon == "door":
        p.drawRoundedRect(R(-4.5, -8, 9, 16), 1.5, 1.5)
        p.drawEllipse(QPointF(0, -3), 1.8, 1.8)
        p.drawPoint(QPointF(0, 4))
    elif icon == "nvr":
        for y in (-6, 1):
            p.drawRoundedRect(R(-8, y, 16, 5), 1, 1)
        p.drawPoint(QPointF(5, -3.5))
        p.drawPoint(QPointF(5, 3.5))
    elif icon == "switch":
        p.drawRoundedRect(R(-8.5, -4, 17, 8), 1, 1)
        for x in (-5, -1.7, 1.7, 5):
            p.drawPoint(QPointF(x, 0.5))
    elif icon == "monitor":
        p.drawRoundedRect(R(-8, -7, 16, 10.5), 1, 1)
        p.drawLine(QPointF(-4, 7), QPointF(4, 7))
        p.drawLine(QPointF(0, 4), QPointF(0, 7))
    elif icon == "ap":
        for r in (4, 8):
            p.drawArc(R(-r, 4 - r, 2 * r, 2 * r), 45 * 16, 90 * 16)
        p.drawPoint(QPointF(0, 5))
    elif icon == "panel":
        p.drawPolygon(_poly((0, -8), (7, -5), (6, 3), (0, 8), (-6, 3), (-7, -5)))
    elif icon == "pir":
        p.rotate(bearing)
        for dx in (-5, 0, 5):
            p.drawLine(QPointF(0, 6), QPointF(dx, -6))
    elif icon == "contact":
        p.drawRect(R(-7, -5, 5, 10))
        p.drawRect(R(2.5, -5, 5, 10))
    elif icon == "glassbreak":
        p.drawPolyline(_poly((-2, -8), (1, -2), (-3, 1), (2, 8)))
        p.drawLine(QPointF(1, -2), QPointF(7, -4))
        p.drawLine(QPointF(-3, 1), QPointF(-8, 3))
    elif icon == "siren":
        p.drawPolygon(_poly((-7, -3), (-3, -3), (2, -7), (2, 7), (-3, 3), (-7, 3)))
        p.drawArc(R(-1, -5, 9, 10), -60 * 16, 120 * 16)
    elif icon == "keypad":
        for x in (-5, 0, 5):
            for y in (-5, 0, 5):
                p.drawPoint(QPointF(x, y))
    elif icon == "ups":
        p.drawRoundedRect(R(-8, -5, 14, 10), 1.5, 1.5)
        p.drawLine(QPointF(8.5, -1.5), QPointF(8.5, 1.5))
        p.drawPolyline(_poly((0, -3), (-2.5, 0.5), (0.5, 0.5), (-2, 3.5)))
    elif icon == "rack":
        p.drawRect(R(-6, -8, 12, 16))
        for y in (-4, 0, 4):
            p.drawLine(QPointF(-3, y), QPointF(3, y))
    elif icon == "patch":
        p.drawRoundedRect(R(-8.5, -4.5, 17, 9), 1, 1)
        for x in (-4.5, 0, 4.5):
            p.drawRect(R(x - 1, -1, 2, 2))
    elif icon == "sign":
        p.drawRoundedRect(R(-8, -8, 16, 16), 2, 2)
        p.setBrush(white)
        p.drawRoundedRect(R(-5, -3.5, 6.5, 5), 1, 1)
        p.drawPolygon(_poly((2.5, -1), (5, -3), (5, 1)))
        p.drawLine(QPointF(-4, 5), QPointF(4, 5))
    elif icon == "lamp":
        p.drawEllipse(QPointF(0, 0), 3.5, 3.5)
        for a in range(8):
            p.drawLine(QPointF(0, -6), QPointF(0, -8.5))
            p.rotate(45)
    else:  # Kürzel
        text = {"reader": "ZK", "lock": "TO", "unknown": "?"}.get(icon, icon)
        p.setFont(font({1: 13, 2: 13, 3: 10}.get(len(text), 8), QFont.Weight.DemiBold))
        p.drawText(R(-14, -11, 28, 22), Qt.AlignmentFlag.AlignCenter, text)


def device_icon(type_key: str, size: int = 26) -> QIcon:
    pm = QPixmap(size * 3, size * 3)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.translate(size * 1.5, size * 1.5)
    draw_device(p, type_key, size * 2.3, 45)
    p.end()
    return QIcon(pm)


def tool_icon(name: str, color: str, active: str, disabled: str) -> QIcon:
    ic = QIcon()
    for mode, state, c in ((QIcon.Mode.Normal, QIcon.State.Off, color), (QIcon.Mode.Normal, QIcon.State.On, active),
                           (QIcon.Mode.Disabled, QIcon.State.Off, disabled), (QIcon.Mode.Disabled, QIcon.State.On, disabled)):
        pm = QPixmap(72, 72)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(3, 3)
        p.setPen(QPen(QColor(c), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        _tool(p, name, QColor(c))
        p.end()
        ic.addPixmap(pm, mode, state)
    return ic


def _tool(p: QPainter, name: str, c: QColor) -> None:
    L = lambda *v: p.drawLine(QPointF(v[0], v[1]), QPointF(v[2], v[3]))
    R = QRectF
    if name == "select":
        p.drawPolygon(_poly((6, 3), (6, 19), (10, 15), (13, 21), (15.5, 20), (12.8, 14), (18, 14)))
    elif name == "scale":
        L(3, 17, 21, 17), L(3, 13, 3, 21), L(21, 13, 21, 21), L(12, 15, 12, 19)
        p.setFont(font(9, QFont.Weight.DemiBold))
        p.drawText(R(0, 1, 24, 11), Qt.AlignmentFlag.AlignCenter, "1:x")
    elif name == "measure":
        p.save(), p.translate(12, 12), p.rotate(-40)
        p.drawRect(R(-10, -3.5, 20, 7))
        for x in (-6, -2, 2, 6):
            L(x, -3.5, x, -0.5)
        p.restore()
    elif name == "wall":
        p.drawRect(R(3, 6, 18, 12)), L(3, 12, 21, 12), L(9, 6, 9, 12), L(15, 12, 15, 18)
    elif name == "glass":
        p.drawRect(R(4, 4, 16, 16)), L(8, 13, 13, 8), L(11, 16, 16, 11)
    elif name == "hedge":
        for x in (5, 10, 15, 20):
            L(x - 1, 20, x - 1, 7)
            L(x - 1, 7, x - 2.5, 9.5), L(x - 1, 7, x + 0.5, 9.5)
        L(3, 14, 21, 14)
    elif name == "building":
        p.drawPolygon(_poly((4, 11), (12, 4), (20, 11), (20, 20), (4, 20))), L(10, 20, 10, 14), L(14, 20, 14, 14), L(10, 14, 14, 14)
    elif name == "object":
        p.drawPolygon(_poly((12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5)))
        L(4, 7.5, 12, 12), L(20, 7.5, 12, 12), L(12, 12, 12, 21)
    elif name == "tree":
        p.drawEllipse(QPointF(12, 9), 6.5, 6.5), L(12, 9, 12, 21), L(12, 13, 15, 10.5), L(8, 21, 16, 21)
    elif name == "area":
        p.drawPolygon(_poly((3, 20), (3, 4), (21, 4), (21, 20)))
        p.drawPolygon(_poly((8, 15), (8, 9), (16, 9), (16, 15)))
    elif name in ("watch", "private"):
        p.drawPolygon(_poly((4, 7), (17, 4), (21, 15), (9, 20)))
        if name == "watch":
            L(9, 12, 12, 15), L(12, 15, 16, 9)
        else:
            L(9, 9, 16, 15), L(16, 9, 9, 15)
    elif name == "cable":
        path = QPainterPath(QPointF(4, 19))
        path.cubicTo(4, 8, 20, 16, 20, 5)
        p.drawPath(path)
        p.setBrush(c)
        p.drawEllipse(QPointF(4, 19), 2, 2), p.drawEllipse(QPointF(20, 5), 2, 2)
    elif name == "note":
        p.drawPolygon(_poly((4, 4), (20, 4), (20, 16), (12, 16), (8, 20), (8, 16), (4, 16))), L(8, 8, 16, 8), L(8, 12, 13, 12)
    elif name == "memo":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawPolyline(_poly((9.8, 9.6), (12.4, 7.8), (12.4, 16)))
    elif name == "night":
        path = QPainterPath()
        path.addEllipse(QPointF(12, 12), 8.5, 8.5)
        cut = QPainterPath()
        cut.addEllipse(QPointF(16, 9), 7.5, 7.5)
        p.drawPath(path.subtracted(cut))
    elif name == "map":
        p.drawPolygon(_poly((3, 6), (9, 4), (15, 6), (21, 4), (21, 18), (15, 20), (9, 18), (3, 20))), L(9, 4, 9, 18), L(15, 6, 15, 20)
    elif name == "aerial":  # Dächer und Straße von oben
        p.drawRect(R(3, 4, 18, 16)), L(3, 14, 21, 10)
        p.drawRect(R(6, 7, 5, 3.5)), p.drawRect(R(13, 14.5, 5, 3))
    elif name == "open":
        p.drawPolygon(_poly((3, 19), (3, 5), (9, 5), (11, 8), (20, 8), (20, 19)))
    elif name == "save":
        p.drawPolygon(_poly((4, 4), (17, 4), (20, 7), (20, 20), (4, 20))), p.drawRect(R(8, 13, 8, 7)), L(8, 4, 8, 8), L(8, 8, 15, 8), L(15, 8, 15, 4)
    elif name == "image":
        p.drawRect(R(3, 5, 18, 14)), p.drawPolyline(_poly((3, 17), (9, 11), (13, 15), (16, 12), (21, 17)))
        p.drawEllipse(QPointF(16, 8.5), 1.3, 1.3)
    elif name == "pdf":
        p.drawPolygon(_poly((5, 3), (14, 3), (19, 8), (19, 21), (5, 21)))
        L(12, 10, 12, 17), L(9, 14, 12, 17), L(15, 14, 12, 17)
    elif name == "docs":
        p.drawPolygon(_poly((8, 3), (16, 3), (20, 7), (20, 17), (8, 17)))
        p.drawPolyline(_poly((4, 7), (4, 21), (16, 21))), L(11, 9, 17, 9), L(11, 13, 17, 13)
    elif name in ("undo", "redo"):
        if name == "redo":
            p.translate(24, 0), p.scale(-1, 1)
        path = QPainterPath(QPointF(5, 9))
        path.lineTo(14, 9)
        path.arcTo(R(9, 9, 10, 10), 90, -180)
        path.lineTo(9, 19)
        p.drawPath(path), L(5, 9, 9, 5), L(5, 9, 9, 13)
    elif name == "project":
        p.drawRoundedRect(R(4, 7, 16, 13), 1.5, 1.5), p.drawPolyline(_poly((9, 7), (9, 4), (15, 4), (15, 7))), L(8, 12, 16, 12), L(8, 16, 13, 16)
    elif name == "search":
        p.drawEllipse(R(4, 4, 12, 12)), L(14.3, 14.3, 20, 20)
    elif name == "layers":
        p.drawPolygon(_poly((12, 3), (21, 8), (12, 13), (3, 8)))
        p.drawPolyline(_poly((3, 12), (12, 17), (21, 12))), p.drawPolyline(_poly((3, 16), (12, 21), (21, 16)))
    elif name in ("eye", "eye_off"):
        path = QPainterPath(QPointF(2.5, 12))
        path.quadTo(12, 1.5, 21.5, 12)
        path.quadTo(12, 22.5, 2.5, 12)
        p.drawPath(path), p.drawEllipse(QPointF(12, 12), 3, 3)
        if name == "eye_off":
            L(4, 20, 20, 4)
    elif name in ("lock", "unlock"):
        if name == "lock":
            p.setBrush(c)
        p.drawRoundedRect(R(5, 11, 14, 9.5), 1.5, 1.5)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(8, 11))
        path.lineTo(8, 8)
        path.arcTo(R(8, 4, 8, 8), 180, -180 if name == "lock" else -150)
        if name == "lock":
            path.lineTo(16, 11)
        p.drawPath(path)
    elif name == "fit":
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            x, y = 12 - 8 * sx, 12 - 8 * sy
            L(x, y, x + 5 * sx, y), L(x, y, x, y + 5 * sy)


def app_icon() -> QIcon:
    from ..ui.theme import DATA
    return QIcon(str(DATA / "icon.svg"))
