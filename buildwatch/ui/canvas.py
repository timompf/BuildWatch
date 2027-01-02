"""Zeichenfläche: Zoomen, Platzieren, Zeichnen, Ausrichten."""
from __future__ import annotations

import math
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QToolTip, QWidget

from .. import calc, catalog, coverage, floors, heads, layers, limits, naming, notes, products, racks, shapes, trees
from ..model import Cable, Note, Obstacle, Zone, floors_of
from . import picking, render
from .doc import Doc
from .theme import LIGHT, MARK, font

POLY_TOOLS = {"wall", "glass", "hedge", "building", "area", "object", "watch", "private", "cable"}
LINE_TOOLS = {"scale", "measure"}
AREA_TOOLS = {"building", "area", "object", "watch", "private"}
HINTS = {
    "scale": "Strecke mit bekannter Länge anklicken: Anfang, dann Ende",
    "measure": "Zwei Punkte anklicken, um die Entfernung zu messen",
    "wall": "Punkte anklicken. Doppelklick oder Eingabetaste beendet die Wand, Umschalt hält den Winkel",
    "glass": "Punkte anklicken. Doppelklick oder Eingabetaste beendet die Glasfläche",
    "hedge": "Punkte anklicken. Doppelklick oder Eingabetaste beendet die Hecke",
    "building": "Ecken des Gebäudes anklicken. Doppelklick schließt den Umriss",
    "area": "Ecken der freien Fläche anklicken, etwa Innenhof oder Balkon. Doppelklick schließt sie",
    "object": "Ecken des Gegenstands anklicken, etwa Container oder Regal. Doppelklick schließt den Umriss",
    "tree": "Baum setzen: Stamm anklicken und bis zum Rand der Krone ziehen. Strg setzt mehrere",
    "watch": "Ecken der Überwachungszone anklicken. Doppelklick schließt die Fläche",
    "private": "Ecken des Privatbereichs anklicken. Doppelklick schließt die Fläche",
    "cable": "Geräte nacheinander anklicken, jedes wird mit dem vorigen verbunden. Klicks daneben setzen Ecken, Doppelklick oder Eingabetaste beendet",
    "note": "Stelle für den Text anklicken",
    "memo": "Stelle für die Notiz anklicken. Eine Notiz zu einer Kamera steht rechts bei ihren Eigenschaften",
}


PAN = {"mitte": ("Mittlere Maustaste", Qt.MouseButton.MiddleButton), "rechts": ("Rechte Maustaste", Qt.MouseButton.RightButton),
       "links": ("Linke Maustaste", Qt.MouseButton.LeftButton), "zurueck": ("Seitentaste „Zurück“", Qt.MouseButton.BackButton),
       "vor": ("Seitentaste „Vor“", Qt.MouseButton.ForwardButton)}  # womit sich der Plan verschieben lässt
SIDE = 48  # Ausgabepunkte, ab dieser Länge bekommt eine Seite ein Plus
ARROWS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}


class Canvas(QWidget):
    tool_changed = Signal(str)
    scale_drawn = Signal(tuple, tuple)
    note_placed = Signal(object)
    status = Signal(str)
    files_dropped = Signal(list)
    image_dropped = Signal(object)
    context = Signal(object)
    zoomed = Signal()
    opened = Signal()  # Doppelklick auf ein Element
    level_clicked = Signal(float)  # Stufe in der Legende, px/m
    level_menu = Signal(float, object)
    legend_toggled = Signal(bool)  # Kopfzeile der Legende angeklickt

    def __init__(self, doc: Doc):
        super().__init__()
        self.doc = doc
        self.tool = "select"
        self.device_template: dict = {}
        self.opt = render.Options()
        self._legend: list[tuple[QRectF, float]] = []  # Zeilen der Legende mit ihrer Stufe
        self._legend_right = 0.0
        self.legend_head = QRectF()  # Kopfzeile, ein Klick klappt die Legende zu oder auf
        self.legend_open = True
        self.typed = ""  # eingetippte Länge in Metern, solange gezeichnet wird
        self.theme = LIGHT
        self.zoom = 1.0  # Ausgabepunkte je Bildpixel
        self.origin = QPointF(0, 0)  # Lage der Bildecke im Fenster
        self.points: list[tuple[float, float]] = []
        self._run: list[str] = []  # IDs der Kabel, die seit dem ersten Klick entstanden sind
        self.cursor_pos: tuple[float, float] | None = None
        self.measures: list = []
        self.highlight = None  # Fundstelle eines Maßstabsvorschlags
        self._drag = None
        self._moving = False
        self._press: list = []  # Treffer beim Drücken, solange daraus noch ein Klick werden kann
        self._held = False  # davon war schon etwas gewählt
        self._last: QPointF | None = None  # Stelle des letzten Klicks
        self._was: set | None = None  # Auswahl, bevor derselbe Klick eine Ebene tiefer ging
        self.here: list = []  # fürs Kontextmenü
        self.here_locked: list = []
        self._target = None  # Schrank, in den das Gezogene beim Loslassen kommt
        self._fit_sheet = None
        self.pan_button = Qt.MouseButton.MiddleButton
        self._fresh: QPointF | None = None  # Klick, unter dem gerade erst ein Plus erschienen sein kann
        self._extend: tuple[str, bool] | None = None  # Linie, die weitergezeichnet wird, und ob an ihrem Anfang
        self.here_side = None  # fürs Kontextmenü: wo ein Klick auf eine Seite einen Punkt einfügte
        self._key: tuple[float, float] | None = None  # Fadenkreuz der Tastatur, in Bildpunkten
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(240, 240)  # breiter ragt die rechte Spalte im kleinsten Fenster hinaus
        self.setAccessibleName("Plan")
        doc.changed.connect(self.update)
        doc.selection_changed.connect(self.update)
        doc.replaced.connect(self._replaced)
        doc.floor_changed.connect(self._floor_changed)
        doc.point_changed.connect(self._point_changed)

    # --- Ansicht ---
    @property
    def u(self) -> float:
        return 1 / self.zoom

    def to_img(self, pos) -> tuple[float, float]:
        return (pos.x() - self.origin.x()) / self.zoom, (pos.y() - self.origin.y()) / self.zoom

    def to_win(self, x, y) -> QPointF:
        return QPointF(x * self.zoom + self.origin.x(), y * self.zoom + self.origin.y())

    def fit(self) -> None:
        s = self.doc.sheet
        if not s or not s.width:
            return
        m = 24
        self.zoom = max(min((self.width() - 2 * m) / s.width, (self.height() - 2 * m) / s.height), 0.01)
        x, y = (self.width() - s.width * self.zoom) / 2, (self.height() - s.height * self.zoom) / 2
        rows, _, w, h = self._legend_size(s) if s.m_per_px else ([], False, 0, 0)
        if rows:  # der freie Rand kommt der Legende unten links zugute
            x += min(max(x - m, 0), max(12 + w + 8 - x, 0))
            y -= min(max(y - m, 0), max(y + s.height * self.zoom + 8 - (self.height() - 12 - h), 0))
        self.origin = QPointF(x, y)
        self._fit_sheet = s.id
        self.zoomed.emit()
        self.update()

    def zoom_at(self, factor: float, pos: QPointF | None = None) -> None:
        pos = pos or QPointF(self.width() / 2, self.height() / 2)
        x, y = self.to_img(pos)
        self.zoom = min(max(self.zoom * factor, 0.02), 40)
        self.origin = QPointF(pos.x() - x * self.zoom, pos.y() - y * self.zoom)
        self.zoomed.emit()
        self.update()

    def reveal(self, id_: str) -> None:
        """Rückt den Plan nur, wenn das Element nicht ganz im Fenster liegt."""
        s = self.doc.sheet
        e = s.find(id_) if s else None
        if not e:
            return
        e = racks.host(s, e) if hasattr(e, "rack") else e
        r = render.polygon(e.points if hasattr(e, "points") else [(e.x, e.y)]).boundingRect()
        a, b = self.to_win(r.left(), r.top()), self.to_win(r.right(), r.bottom())
        room = QRectF(self.rect()).adjusted(20, 20, -20, -20)
        if room.contains(a) and room.contains(b):
            return
        big = max(r.width() * self.zoom / room.width(), r.height() * self.zoom / room.height())
        if big > 1:
            self.zoom = max(self.zoom / big, 0.02)
        self.origin = QPointF(self.width() / 2 - r.center().x() * self.zoom, self.height() / 2 - r.center().y() * self.zoom)
        self.zoomed.emit()
        self.update()

    def _replaced(self) -> None:
        self.points, self._extend, self.typed = [], None, ""
        self._drag = None
        s = self.doc.sheet
        if s and s.id != self._fit_sheet:
            self.measures, self.highlight = [], None
            self.fit()
        self.update()

    def _floor_changed(self) -> None:
        self.points, self._extend, self.typed = [], None, ""
        self.update()

    def resizeEvent(self, e):
        old, new = e.oldSize(), e.size()
        if old.width() <= 0:
            self.fit()
        else:
            self.origin += QPointF((new.width() - old.width()) / 2, (new.height() - old.height()) / 2)

    # --- Werkzeuge ---
    def set_tool(self, tool: str, template: dict | None = None) -> None:
        self.points, self._run, self._extend, self.typed = [], [], None, ""
        self.tool = tool
        self._key = None
        self.device_template = template or {}
        self.setCursor(Qt.CursorShape.ArrowCursor if tool == "select" else Qt.CursorShape.CrossCursor)
        if tool != "select":
            self.doc.select([])
        self.tool_changed.emit(tool)
        self.update()

    def place_device(self, type_key: str, x: float, y: float, template: dict | None = None):
        d = catalog.create(type_key, x, y)
        template = dict(template or {})
        if p := products.find(template.pop("katalog", "")):
            products.apply(p, d)
        if angle := template.pop("winkel", None):
            products.set_hfov(d, angle)
        for k, v in template.items():
            setattr(d, k, v)
        d.name = catalog.next_name(self.doc.project, type_key)
        d.floor = self.doc.floor
        rack = self._rack_at(x, y) if racks.fits(d) else None
        self.doc.sheet.devices.append(d)
        self.doc.drawn(d)
        if rack:
            racks.put(self.doc.sheet, [d], rack)
        self.doc.touch()
        self.doc.commit()
        self.doc.select([d.id])
        return d

    def place_tree(self, x: float, y: float) -> Obstacle:
        s = self.doc.sheet
        r = trees.CROWN_M / 2 / s.m_per_px if s.m_per_px else min(s.width, s.height) * 0.04
        o = Obstacle(kind="tree", points=trees.ring(x, y, r), closed=True, solid=True, height=catalog.OBSTACLE_HEIGHT["tree"], floor=self.doc.floor)
        s.obstacles.append(o)
        self.doc.drawn(o)
        self.doc.touch()
        self.doc.commit()
        self.doc.select([o.id])
        return o

    def finish(self) -> None:
        """Begonnene Linie oder Fläche abschließen."""
        if self.typed and (at := self.typed_point()):  # die gezeigte Länge zählt mit
            self.points.append(at)
        pts, tool, s = self._clean(self.points), self.tool, self.doc.sheet
        if tool in AREA_TOOLS and len(pts) > 3 and math.dist(pts[0], pts[-1]) <= 2 * self.u:  # Umriss bis zum Anfang getippt
            pts.pop()
        self.points, self.typed = [], ""
        if self._extend:
            self._finish_extend(pts)
            return
        if s and len(pts) >= (3 if tool in AREA_TOOLS else 2):
            if tool == "cable":
                e = self._new_cable(pts)
            elif tool in ("watch", "private"):
                n = sum(z.kind == tool for z in s.zones) + 1
                e = Zone(kind=tool, points=pts, floor=self.doc.floor, name=f"{'Zone' if tool == 'watch' else 'Privat'} {n}")
                s.zones.append(e)
            else:
                closed = tool in AREA_TOOLS or (len(pts) > 3 and math.dist(pts[0], pts[-1]) < 10 * self.u)
                if closed and tool not in AREA_TOOLS:
                    pts = pts[:-1]
                e = Obstacle(kind=tool, points=pts, closed=closed, solid=tool in catalog.SOLID,
                             height=catalog.OBSTACLE_HEIGHT[tool], floor=self.doc.floor)
                s.obstacles.append(e)
            self.doc.drawn(e)
            self.doc.touch()
            self.doc.commit()
        if self._run:  # die ganze Kette auswählen: rechts gilt die Kabelart dann für alle
            self.doc.select([c.id for c in s.cables if c.id in self._run])
            self._run = []
        self.update()

    def extend(self) -> None:
        """Gewählte Linie an ihrem Ende weiterzeichnen, am Anfang, wenn dessen Punkt näher liegt."""
        e, spot = self.doc.shape, self.doc.point
        if not e or not shapes.extendable(e):
            self.doc.told.emit("Weiterzeichnen geht bei einer einzelnen offenen Linie: Wand, Glas oder Hecke.")
            return
        start = spot is not None and spot[1] < (len(e.points) - 1) / 2
        self.set_tool(e.kind)
        self._extend = e.id, start
        self.points = [e.points[0 if start else -1]]
        self.setFocus()
        self.update()

    def _finish_extend(self, pts) -> None:
        id_, start = self._extend
        self.set_tool("select")
        if (e := self.doc.sheet.find(id_)) and len(pts) > 1:
            new = pts[:0:-1] + e.points if start else e.points + pts[1:]
            if len(new) > 3 and math.dist(new[0], new[-1]) < 10 * self.u:  # am anderen Ende angekommen
                new.pop(0 if start else -1)
                e.closed = True
            e.points = new
            self.doc.touch()
            self.doc.commit()
        self.doc.select([id_])

    # --- Länge eintippen ---
    def _types(self, text: str) -> bool:
        """Gehört das Zeichen zu einer Länge? Nur beim Zeichnen und mit Maßstab."""
        s = self.doc.sheet
        return bool(self.points and self.tool in POLY_TOOLS and s and s.m_per_px and text and text in "0123456789,."
                    and len(self.typed) < 7 and not (text in ",." and "," in self.typed))

    def typed_point(self) -> tuple[float, float] | None:
        """Punkt in der eingetippten Entfernung vom letzten, in Richtung der Maus."""
        try:
            n = float(self.typed.replace(",", ".")) / self.doc.sheet.m_per_px
        except ValueError:
            return None
        (x, y), to = self.points[-1], self.cursor_pos
        long = math.dist((x, y), to) if to else 0
        return (x + (to[0] - x) / long * n, y + (to[1] - y) / long * n) if long and n else None

    def _set_typed(self) -> None:
        at, self.typed = self.typed_point(), ""
        if at:
            (x, y), n = self.points[-1], math.dist(self.points[-1], at)
            self.points.append(at)
            # Die Maus steht jetzt womöglich hinter dem Punkt. Bis sie sich bewegt, gilt die Richtung weiter.
            self.cursor_pos = at[0] + (at[0] - x) / n * 0.01, at[1] + (at[1] - y) / n * 0.01
            if self._key:
                self._key = self.cursor_pos = at
                self._keep_inside(self.to_win(*at))
        else:
            self.doc.told.emit("Die Länge braucht eine Zahl über 0 und eine Richtung: zuerst die Maus vom letzten Punkt wegbewegen.")
        self.update()

    def _cable_click(self, x: float, y: float) -> None:
        """Am Gerät endet ein Kabel und das nächste beginnt, daneben entsteht eine Ecke."""
        d = self._device_at(x, y)
        start = self.points and self._device_at(*self.points[0])
        self.points.append((d.x, d.y) if d else (x, y))
        if d and len(self.points) > 1 and d is not start:
            self.doc.drawn(self._new_cable(self._clean(self.points)))
            self.doc.touch()
            self.doc.commit()
            self.points = [(d.x, d.y)]

    def _new_cable(self, pts) -> Cable:
        used = {c.name for t in self.doc.project.sheets for c in t.cables}
        c = Cable(points=pts, floor=self.doc.floor, name=next(n for n in (f"W{i:02d}" for i in range(1, 10000)) if n not in used))
        calc.attach_cable(self.doc.sheet, c, 22 * self.u, guess=True)
        self.doc.sheet.cables.append(c)
        self._run.append(c.id)
        return c

    def _device_at(self, x: float, y: float):
        """Gerät unter dieser Stelle, an dem ein Kabel enden kann."""
        s = layers.visible(self.doc.sheet, self.doc.floor)
        near = [d for d in s.devices if not d.rack and (self.opt.others or d.floor == self.doc.floor) and render._shown(d, self.opt)
                and math.dist((d.x, d.y), (x, y)) <= render.SYMBOL * 0.62 * self.u]
        return min(near, key=lambda d: math.dist((d.x, d.y), (x, y)), default=None)

    def _clean(self, pts):
        out = []
        for q in pts:
            if not out or math.dist(out[-1], q) > 2 * self.u:
                out.append(q)
        return out

    def _snap(self, pos, mods) -> tuple[float, float]:
        x, y = self.to_img(pos)
        if self.points and mods & Qt.KeyboardModifier.ShiftModifier:  # Raster von 45°
            return _straight(self.points[-1], x, y)
        if self.tool == "cable" and self.doc.sheet and (d := self._device_at(x, y)):
            return d.x, d.y
        if self.tool in POLY_TOOLS and self.doc.sheet:  # an vorhandene Ecken heften
            best = self._corner(x, y)
            if self.points and math.dist(self.points[0], (x, y)) < (math.dist(best, (x, y)) if best else 9 * self.u):
                best = self.points[0]
            if best:
                return tuple(best)
        return x, y

    def _corner(self, x: float, y: float, without: str = ""):
        """Nächste vorhandene Ecke, an die sich ein Punkt heftet. `without`: ID der Form, die sich gerade ändert."""
        seen = layers.visible(self.doc.sheet, self.doc.floor)
        near = [q for o in [*seen.obstacles, *seen.zones] if o.id != without for q in o.points if math.dist(q, (x, y)) < 9 * self.u]
        return min(near, key=lambda q: math.dist(q, (x, y)), default=None)

    def _drag_point(self, e, spot, x: float, y: float, mods) -> None:
        """Zieht einen Punkt. Er heftet sich an fremde Ecken, Kabelenden an Geräte, mit Umschalt rastet der Winkel zum Nachbarn ein."""
        at = None
        if mods & Qt.KeyboardModifier.ShiftModifier and (near := shapes.neighbours(e, spot)):
            at = _straight(near[0], x, y)
        elif isinstance(e, Cable):
            if spot[1] in (0, len(e.points) - 1) and (d := self._device_at(x, y)):
                at = d.x, d.y
        else:
            at = self._corner(x, y, e.id)
        shapes.move(e, spot, tuple(at) if at else (x, y))

    # --- Treffer ---
    def _rack_at(self, x: float, y: float):
        """Netzwerkschrank an dieser Stelle, in den sich ein Gerät ablegen lässt."""
        near = [r for r in racks.all_racks(layers.visible(self.doc.sheet, self.doc.floor)) if (self.opt.others or r.floor == self.doc.floor) and render._shown(r, self.opt)
                and math.dist((r.x, r.y), (x, y)) <= render.SYMBOL * 0.62 * self.u]
        return min(near, key=lambda r: math.dist((r.x, r.y), (x, y)), default=None)

    def _drop_rack(self, pos):
        """Schrank unter dem Mauszeiger, wenn gerade nur einbaubare Geräte gezogen werden."""
        if not self._drag or self._drag[0] != "move" or not self._moving:
            return None
        sel = self.doc.selected()
        if not sel or not all(hasattr(d, "rack") and racks.fits(d) and not d.rack for d in sel):
            return None
        return self._rack_at(*self.to_img(pos))

    def _handles(self):
        """Griffe der einzelnen ausgewählten Sache: (Art, Fensterposition, Zusatz)."""
        sel = self.doc.selected()
        if len(sel) != 1:
            return []
        e = sel[0]
        s = self.doc.sheet
        if layers.is_locked(s, e) or layers.visible(s, self.doc.floor).find(e.id) is None:
            return []
        if trees.is_ring(e):
            return [("crown", self.to_win(*e.points[0]), None)]
        if hasattr(e, "points"):
            return self._point_handles(e)
        if not hasattr(e, "bearing") or catalog.get(e.type).coverage == "none":
            return []
        c = self.to_win(e.x, e.y)
        cov = self.doc.coverages().get(e.id)
        mpp = self.doc.sheet.m_per_px
        multi = self._multi(e)
        eye = heads.targets(e, self.doc.head)[0] if multi else e  # ohne gewählten Sensor stellt der erste den Winkel für alle
        if cov and cov.heads:
            cov = cov.heads[self.doc.head or 0]
        reach = max(cov.reach / mpp * self.zoom, 76 if multi else 46) if cov and mpp else 90
        dx, dy = coverage.direction(e.bearing if self.doc.head is None else eye.bearing)
        out = [("aim", QPointF(c.x() + dx * reach, c.y() + dy * reach), None)]
        if eye.hfov < 360:
            r = max(reach * 0.55, 72 if multi else 40)
            for side in (-1, 1):
                ax, ay = coverage.direction(eye.bearing + side * eye.hfov / 2)
                out.append(("angle", QPointF(c.x() + ax * r, c.y() + ay * r), side))
        return self._head_marks(e, c) + out if multi else out

    def _multi(self, e) -> bool:
        """Mehrere Sensoren? Vergisst dabei einen gewählten Sensor, den es nicht mehr gibt, etwa nach Rückgängig."""
        n = len(e.heads) if catalog.get(e.type).coverage == "camera" else 1
        if self.doc.head is not None and self.doc.head >= n:
            self.doc.head = None
        return n > 1

    def _head_marks(self, e, c) -> list:
        """Nummern der Sensoren rund um das Symbol. Blicken zwei in dieselbe Richtung, stehen sie hintereinander."""
        out = []
        for i, v in enumerate(heads.views(e)):
            dx, dy = coverage.direction(v.bearing)
            r = 46
            while any((q - QPointF(c.x() + dx * r, c.y() + dy * r)).manhattanLength() < 20 for _, q, _ in out):
                r += 20
            out.append(("head", QPointF(c.x() + dx * r, c.y() + dy * r), i))
        return out

    def _point_handles(self, e) -> list:
        """Griffe der Punkte im Fenster, dazu ein Plus auf jeder Seite, die lang genug ist."""
        room = QRectF(self.rect()).adjusted(-8, -8, 8, 8)
        out = [("vertex", q, (r, i)) for r, pts in shapes.rings(e) for i, v in enumerate(pts) if room.contains(q := self.to_win(*v))]
        if len(out) > shapes.MANY:
            return []
        plus = [("side", q, spot) for spot, a, b in shapes.sides(e)
                if math.dist(a, b) * self.zoom >= SIDE and room.contains(q := self.to_win(*shapes.middle(a, b)))]
        return out + plus if len(out) + len(plus) <= shapes.MANY else out

    def _handle_at(self, pos):
        """Der nächste Griff unter dem Mauszeiger. Das Plus ist kleiner, damit die Linie daneben greifbar bleibt."""
        near = [(h[0] == "side", (h[1] - pos).manhattanLength(), n, h) for n, h in enumerate(self._handles())]
        near = [v for v in near if v[1] <= (12 if v[0] else 13)]
        return min(near)[3] if near else None

    def _point_changed(self) -> None:
        """Hält den gewählten Punkt im Fenster und nennt ihn Hilfsmitteln."""
        text = self.point_text()
        self.setAccessibleDescription(text)
        e, spot = self.doc.shape, self.doc.point
        if text and not self._drag:
            at = self.to_win(*shapes.ring(e, spot[0])[spot[1]])
            self.origin += QPointF(min(max(at.x(), 24), self.width() - 24), min(max(at.y(), 24), self.height() - 24)) - at
        self.update()

    def point_text(self) -> str:
        e, spot = self.doc.shape, self.doc.point
        return f"Punkt {shapes.spots(e).index(spot) + 1} von {len(shapes.spots(e))}" if e and shapes.has(e, spot) else ""

    def hits(self, pos, locked: bool = False) -> list:
        """Alles Greifbare unter `pos`, oberstes zuerst. `locked`: stattdessen das Gesperrte."""
        s = self.doc.sheet
        return picking.hits(s, self.doc.floor, self.opt, self._note_mode(), *self.to_img(pos), self.u, locked) if s else []

    def _hit(self, pos):
        return next(iter(self.hits(pos)), None)

    def _holds(self, found: list, pos) -> bool:
        """Gilt ein Griff an dieser Stelle dem schon Gewählten? Ein Gerät über einer gewählten Fläche geht vor, außer nach dem Durchklicken."""
        chosen = [h.id in self.doc.selection for h in found]
        through = self._last is not None and (pos - self._last).manhattanLength() <= 4
        return any(chosen) and (chosen[0] or through or picking.inside(found[0], *self.to_img(pos), self.u))

    def look(self, pos) -> None:
        """Merkt sich für das Kontextmenü, was an dieser Stelle liegt, und wählt das oberste."""
        self.here, self.here_locked = self.hits(pos), self.hits(pos, locked=True)
        if self.here and not self._holds(self.here, pos):
            self.doc.select([self.here[0].id])
        self.here_side = None
        if e := self.doc.shape:
            h = self._handle_at(pos)
            self.doc.set_point(h[2] if h and h[0] == "vertex" else None)
            side = shapes.nearest(e, *self.to_img(pos))
            if not self.doc.point and side and side[2] <= picking.NEAR * self.u:
                self.here_side = side[:2]

    # --- Maus ---
    _double = False  # Drücken aus einem Doppelklick

    def mousePressEvent(self, e):
        self.setFocus()
        pos = e.position()
        self._key = None
        left, right = e.button() == Qt.MouseButton.LeftButton, e.button() == Qt.MouseButton.RightButton
        if left and self._space or not left and not right and e.button() == self.pan_button:
            self._start_pan(pos)
            return
        s = self.doc.sheet
        if not s:
            return
        if self._on_head(pos):
            if left:
                self.legend_toggled.emit(not self.legend_open)
            return
        if (px := self.legend_level(pos)) is not None:
            if e.button() == Qt.MouseButton.LeftButton:
                self.level_clicked.emit(px)
            elif e.button() == Qt.MouseButton.RightButton:
                self.level_menu.emit(px, e.globalPosition().toPoint())
            return
        if right:
            at = e.globalPosition().toPoint()
            if self.pan_button == e.button():  # erst beim Loslassen steht fest, ob es ein Klick war
                self._start_pan(pos, lambda: self._right_click(pos, at))
            else:
                self._right_click(pos, at)
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if self.tool == "select":
            self._press_select(e, pos)
            return
        self._use_tool(pos, e.modifiers())

    def _start_pan(self, pos, click=None) -> None:
        """Verschieben ab `pos`. `click` läuft, wenn die Taste ohne Bewegung losgelassen wird."""
        self._drag = ("pan", pos, QPointF(self.origin))
        self._click, self._panned = click, click is None
        if self._panned:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def _right_click(self, pos, at) -> None:
        if self.points:
            self.finish()
        elif self.tool != "select":
            self.set_tool("select")
        else:
            self.look(pos)
            self.context.emit(at)

    def _use_tool(self, pos, mods) -> None:
        """Ein Klick mit dem gewählten Werkzeug."""
        self.typed = ""
        x, y = self._snap(pos, mods)
        if self.tool.startswith("device:"):
            self.place_device(self.tool[7:], x, y, self.device_template)
            if not mods & Qt.KeyboardModifier.ControlModifier:  # Strg: mehrere nacheinander
                keep = set(self.doc.selection)
                self.set_tool("select")
                self.doc.select(keep)
                self._drag = ("aim", pos, None)  # gleich weiterziehen richtet aus
        elif self.tool == "tree":
            self.place_tree(x, y)
            if not mods & Qt.KeyboardModifier.ControlModifier:
                keep = set(self.doc.selection)
                self.set_tool("select")
                self.doc.select(keep)
                self._drag = ("crown", pos, None)
        elif self.tool in ("note", "memo"):
            n = Note(x=x, y=y, floor=self.doc.floor, numbered=self.tool == "memo")
            self.set_tool("select")
            self.note_placed.emit(n)
        elif self.tool in LINE_TOOLS:
            self.points.append((x, y))
            if len(self.points) == 2:
                a, b = self.points
                self.points = []
                if math.dist(a, b) > 3 * self.u:
                    if self.tool == "scale":
                        self.set_tool("select")
                        self.scale_drawn.emit(a, b)
                    else:
                        self.measures.append((a, b))
        elif self.tool == "cable":
            self._cable_click(x, y)
        else:
            self.points.append((x, y))
            if len(self.points) > 3 and self.points[-1] == self.points[0]:
                if self.tool in AREA_TOOLS:
                    self.points.pop()
                self.finish()
        self.update()

    def _press_select(self, e, pos):
        if h := self._handle_at(pos):
            kind, _, extra = h
            self._drag = (kind, pos, extra)
            if kind == "vertex":
                self.doc.set_point(extra)
            elif kind == "head":
                self._again = self.doc.head == extra
                self.doc.pick_head(extra)
            elif kind == "side":
                self.doc.set_point(None)
                if self._fresh is not None:  # das Plus erschien erst mit dem Klick davor: ein weiterer gilt der Form
                    self._press, self._held = self.hits(pos), True
            return
        self.doc.set_point(None)
        found = self.hits(pos)
        multi = e.modifiers() & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier)
        if not found:
            if not multi:
                self.doc.select([])
            self._drag_empty(pos, multi)
            return
        top = found[0]
        if multi:
            self.doc.select(self.doc.selection ^ {top.id})
        else:
            self._press, self._held = found, self._holds(found, pos)
            if not self._held:
                if picking.inside(top, *self.to_img(pos), self.u):  # erst Gewähltes lässt sich in der Fläche ziehen
                    self._drag_empty(pos)
                    return
                self.doc.select([top.id])
        start = [(d, _pos_of(d)) for d in self.doc.selected() if not layers.is_locked(self.doc.sheet, d)]
        self._drag = ("move", pos, start)

    def _drag_empty(self, pos, frame: bool = False) -> None:
        """Ziehen auf freier Fläche: Auswahlrahmen, oder Verschieben, wenn die linke Taste dafür eingestellt ist."""
        if self.pan_button == Qt.MouseButton.LeftButton and not frame:
            self._start_pan(pos, lambda: None)
        else:
            self._drag = ("rubber", pos, None)

    def _clicked(self, pos) -> None:
        """Klick ohne Ziehen: das oberste wählen, bei Wiederholung an derselben Stelle das nächste darunter."""
        found, again = self._press, self._held and self._last is not None and (pos - self._last).manhattanLength() <= 4
        at = next((i for i, h in enumerate(found) if h.id in self.doc.selection), -1) if again else -1
        self._was = set(self.doc.selection) if again else None
        self._last = self._fresh = QPointF(pos)
        self.doc.select([found[(at + 1) % len(found)].id])

    def mouseMoveEvent(self, e):
        pos = e.position()
        self._key = None
        self.cursor_pos = self._snap(pos, e.modifiers()) if self.doc.sheet else None
        self._emit_status()
        if self._fresh is not None and (pos - self._fresh).manhattanLength() > 4:
            self._fresh = None
        if not self._drag:
            if self._on_head(pos) or self.legend_level(pos) is not None:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            elif self.points or self.tool != "select":
                if self.cursor().shape() == Qt.CursorShape.PointingHandCursor:
                    self.setCursor(Qt.CursorShape.CrossCursor)
                self.update()
            elif self.doc.sheet and not self._space:
                over = self._handle_at(pos)
                h = self._hit(pos)
                grip = h and (h.id in self.doc.selection or not picking.inside(h, *self.to_img(pos), self.u))
                self.setCursor(Qt.CursorShape.PointingHandCursor if over or grip else Qt.CursorShape.ArrowCursor)
            return
        kind, start, extra = self._drag
        if kind == "pan":
            if not self._panned:
                if (pos - start).manhattanLength() < 5:
                    return
                self._panned = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.origin = extra + (pos - start)
            self.update()
            return
        if kind == "rubber":
            self.update()
            return
        if (pos - start).manhattanLength() < 4 and not self._moving:
            return
        self._moving = True
        x, y = self.to_img(pos)
        if kind == "move":
            dx, dy = (pos.x() - start.x()) / self.zoom, (pos.y() - start.y()) / self.zoom
            for el, p0 in extra:
                _move_to(el, p0, dx, dy)
            self._target = self._drop_rack(pos)
        else:
            sel = self.doc.selected()
            if len(sel) != 1:
                return
            el = sel[0]
            if kind == "side":  # erst mit dem Ziehen entsteht der Punkt
                self._press = []
                kind = "vertex"
                self._drag = kind, start, extra
                shapes.insert(el, extra, (x, y))
                self.doc.set_point(extra)
            if kind == "vertex":
                self._drag_point(el, extra, x, y, e.modifiers())
            elif kind == "crown":
                trees.resize(el, max(math.dist(trees.trunk(el), (x, y)), 4 * self.u))
            elif math.dist((x, y), (el.x, el.y)) > 4 * self.u:
                a = math.degrees(math.atan2(x - el.x, -(y - el.y))) % 360
                many = self._multi(el)
                aims = heads.targets(el, self.doc.head) if many else [el]
                if kind in ("aim", "head"):
                    if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                        a = round(a / 15) * 15 % 360
                    if not many or self.doc.head is None:
                        el.bearing = round(a, 1)
                    elif "bearing" not in limits.head_locks(el):
                        aims[0].bearing = round(a, 1)
                elif many:
                    if self.doc.head is None or "hfov" not in limits.head_locks(el):
                        wide = 2 * abs((a - aims[0].bearing + 180) % 360 - 180)
                        for h in aims:
                            h.hfov = min(max(wide, 2), 359)
                elif not el.hfov >= 360:
                    diff = abs((a - el.bearing + 180) % 360 - 180)
                    a = min(max(2 * diff, 2), 359)
                    products.set_hfov(el, a) if catalog.get(el.type).coverage == "camera" else setattr(el, "hfov", round(a))
        self.doc.touch()

    def mouseReleaseEvent(self, e):
        double, self._double = self._double, False
        if not self._drag:
            return
        kind, start, extra = self._drag
        if kind == "pan" and not self._panned and not self._press:
            self._drag = None
            self._click()
            return
        rack = self._target  # der Schrank, der zuletzt hervorgehoben war
        still = bool(self._press) and not self._moving and (e.position() - start).manhattanLength() < 5
        self._drag = self._target = None
        moved, self._moving = self._moving, False
        if still:
            self._clicked(e.position())
        self._press = []
        if still:
            pass
        elif kind == "side":
            if not double and (el := self.doc.shape):
                self.doc.insert_point(extra, shapes.middle(*next(s[1:] for s in shapes.sides(el) if s[0] == extra)))
        elif kind == "vertex":
            if moved and (el := self.doc.shape):
                if isinstance(el, Cable) and self._device_at(*el.points[extra[1]]):
                    self.doc.end_moved(el, extra, render.SYMBOL * 0.62 * self.u)
                self.doc.commit()
                self.doc.warn_crossed(el)
        elif kind == "head" and not moved:
            if self._again:  # noch einmal auf dieselbe Nummer: wieder alle
                self.doc.pick_head(None)
        elif kind == "pan":
            self.setCursor(Qt.CursorShape.OpenHandCursor if self._space else
                           Qt.CursorShape.ArrowCursor if self.tool == "select" else Qt.CursorShape.CrossCursor)
        elif kind == "rubber":
            r = QRectF(QPointF(*self.to_img(start)), QPointF(*self.to_img(e.position()))).normalized()
            if r.width() * self.zoom > 5 or r.height() * self.zoom > 5:
                s = self.doc.sheet
                ids = {d.id for d in layers.visible(s, self.doc.floor).elements()
                       if not layers.is_locked(s, d) and self.doc.floor in floors_of(d) and not getattr(d, "rack", "") and all(r.contains(QPointF(*q)) for q in (d.points if hasattr(d, "points") else [(d.x, d.y)]))}
                self.doc.select(ids | (self.doc.selection if e.modifiers() else set()))
        else:
            if rack:
                self.doc.put_in_rack(self.doc.selected(), rack, {el.id: p for el, p in extra})
            self.doc.commit()
        self.update()

    def mouseDoubleClickEvent(self, e):
        if self.tool in POLY_TOOLS and e.button() == Qt.MouseButton.LeftButton:
            self.finish()
            return
        if self.tool == "select":
            if self._was is not None:  # der erste Klick davon war kein Weiterschalten
                self.doc.select(self._was)
                self._was = None
            h = self._hit(e.position())
            if e.button() == Qt.MouseButton.LeftButton and h:
                if isinstance(h, Note):
                    self.note_placed.emit(h)
                    return
                self.opened.emit()
        self._double = True  # der zweite Klick setzt keinen Punkt mehr
        self.mousePressEvent(e)
        self._press = []

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        if dy:
            self.zoom_at(1.0015 ** dy, e.position())
            e.accept()

    def leaveEvent(self, e):
        if not self._key:
            self.cursor_pos = None
        self.status.emit("")
        self.update()

    # --- Tastatur ---
    _space = False

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Space and not e.isAutoRepeat():
            self._space = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        elif self._types(e.text()) and not e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            self.typed += e.text().replace(".", ",")
            self.update()
        elif self.typed and k in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace):
            self.typed = self.typed[:-1] if k == Qt.Key.Key_Backspace else ""
            self.update()
        elif self.typed and k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._set_typed()
        elif k == Qt.Key.Key_Escape:
            if self._extend:
                id_ = self._extend[0]
                self.set_tool("select")
                self.doc.select([id_])
            elif self.points:
                self.points, self._run = [], []
            elif self.tool != "select":
                self.set_tool("select")
            elif self.doc.point:
                self.doc.set_point(None)
            else:
                self.measures = []
                self.doc.select([])
            self.update()
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._key:
            self._key_click(e.modifiers())
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.points:
            self.finish()
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.tool == "select" and self.doc.shape:
            self.doc.step_point(-1 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
        elif k in ARROWS and self.doc.sheet and self.tool != "select":
            self._move_key(*ARROWS[k], 40 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 5)
        elif k in ARROWS and self.doc.sheet and not self.doc.selection:
            dx, dy = ARROWS[k]
            self.origin -= QPointF(80 * dx, 80 * dy)
            self.update()
        elif k == Qt.Key.Key_Backspace and len(self.points) > bool(self._extend):
            self.points.pop()
            self.update()
        elif k in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down) and self.doc.selection:
            n = (10 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1) * self.u
            dx = {Qt.Key.Key_Left: -n, Qt.Key.Key_Right: n}.get(k, 0)
            dy = {Qt.Key.Key_Up: -n, Qt.Key.Key_Down: n}.get(k, 0)
            if (el := self.doc.shape) and shapes.has(el, self.doc.point):
                x, y = shapes.ring(el, self.doc.point[0])[self.doc.point[1]]
                shapes.move(el, self.doc.point, (x + dx, y + dy))
                self._point_changed()  # bleibt im Fenster
            else:
                for el in self.doc.free(self.doc.selected()):
                    _move_to(el, _pos_of(el), dx, dy)
            self.doc.touch()
        elif k in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown) and self.doc.sheet:  # kein Menükürzel, sonst rollen Listen nicht mehr
            s = self.doc.sheet
            on = sorted(["", *(f.id for f in s.floors)], key=lambda f: floors.base(s, f))  # nach Höhe, „Außen“ liegt auf Gelände
            i = on.index(self.doc.floor) + (1 if k == Qt.Key.Key_PageUp else -1)
            self.doc.set_floor(on[min(max(i, 0), len(on) - 1)])
        else:
            super().keyPressEvent(e)

    def _move_key(self, dx: int, dy: int, step: int) -> None:
        """Bewegt das Fadenkreuz. Es beginnt in der Mitte und schiebt den Plan am Rand mit."""
        at = self.to_win(*self._key) if self._key else QPointF(self.width() / 2, self.height() / 2)
        at += QPointF(dx * step, dy * step)
        self._key = self.to_img(at)
        inside = self._keep_inside(at)
        self.cursor_pos = self._snap(inside, Qt.KeyboardModifier.NoModifier)
        self._emit_status()
        self.update()

    def _keep_inside(self, at: QPointF) -> QPointF:
        """Schiebt den Plan mit, wenn `at` am Rand oder außerhalb liegt. Liefert die neue Stelle im Fenster."""
        inside = QPointF(min(max(at.x(), 24), self.width() - 24), min(max(at.y(), 24), self.height() - 24))
        self.origin += inside - at
        return inside

    def _key_click(self, mods) -> None:
        """Eingabetaste am Fadenkreuz: setzt einen Punkt, noch einmal an derselben Stelle beendet."""
        at = self.to_win(*self._key)
        if self.points and math.dist(self.points[-1], self._snap(at, Qt.KeyboardModifier.NoModifier)) < 2 * self.u:
            self.finish()
            return
        self._use_tool(at, mods & Qt.KeyboardModifier.ControlModifier)
        self._drag = None  # nichts wird gezogen
        if self.tool == "select":
            self._key = None

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key.Key_Space and not e.isAutoRepeat():
            self._space = False
            self.setCursor(Qt.CursorShape.ArrowCursor if self.tool == "select" else Qt.CursorShape.CrossCursor)
        else:
            super().keyReleaseEvent(e)

    def focusOutEvent(self, e):
        self._space = False
        super().focusOutEvent(e)

    # --- Ziehen und Ablegen ---
    def dragEnterEvent(self, e):
        m = e.mimeData()
        if m.hasUrls() or m.hasImage() or m.hasFormat("application/x-buildwatch-device"):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        e.acceptProposedAction()

    def dropEvent(self, e):
        m = e.mimeData()
        if m.hasFormat("application/x-buildwatch-device"):
            if self.doc.sheet:
                import json
                d = json.loads(bytes(m.data("application/x-buildwatch-device").data()))
                x, y = self.to_img(e.position())
                self.set_tool("select")
                self.place_device(d["type"], x, y, d.get("template"))
        elif m.hasUrls() and any(q.isLocalFile() for q in m.urls()):
            self.files_dropped.emit([q.toLocalFile() for q in m.urls() if q.isLocalFile()])
        elif m.hasImage():
            self.image_dropped.emit(m.imageData())
        e.acceptProposedAction()

    # --- Zeichnen ---
    def paintEvent(self, _):
        p = QPainter(self)
        try:
            self._paint(p)
        finally:  # ein offener QPainter reißt nach einem Fehler das ganze Programm mit
            p.end()

    def _paint(self, p):
        p.fillRect(self.rect(), QColor(self.theme["desk"]))
        s = self.doc.sheet
        if not s:
            return
        p.save()
        p.translate(self.origin)
        p.scale(self.zoom, self.zoom)
        view = QRectF(QPointF(*self.to_img(QPointF(0, 0))), QPointF(*self.to_img(QPointF(self.width(), self.height()))))
        sel = self.doc.selected()
        # Bei einer gewählten Kamera stehen dort die Entfernungen
        opt = replace(self.opt, alert=frozenset(d.id for g in naming.doubles(self.doc.project) for d in g), zone_labels=not (len(sel) == 1 and hasattr(sel[0], "bearing")),
                      floor=self.doc.floor)
        render.paint_sheet(p, s, self.doc.project.settings, self.doc.coverages(), self.u, self.doc.background(s),
                           opt, self._marked(s, sel), self.doc.zone_results, view, (self._note_mode(), notes.numbers(self.doc.project)))
        p.restore()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_selection(p, s)
        self._paint_tool(p, s)
        self._legend, self._legend_right, self.legend_head = [], 0, QRectF()
        if s.m_per_px:
            self._paint_legend(p, s)
        if s.shown_attribution:
            p.setFont(font(11))
            w = p.fontMetrics().horizontalAdvance(s.shown_attribution) + 14
            r = QRectF(self.width() - w - 8, self.height() - 28, w, 20)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 215))
            p.drawRoundedRect(r, 3, 3)
            p.setPen(QColor("#1A2A37"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, s.shown_attribution)
        hint = HINTS.get(self.tool)
        if self.tool == "select" and (n := self.point_text()):
            hint = f"{n}: ziehen oder Pfeiltasten. Entf löscht, Einfg fügt ein, Eingabetaste: nächster"
        if self.tool.startswith("device:"):
            hint = f"{catalog.get(self.tool[7:]).label} setzen: anklicken und in Blickrichtung ziehen. Strg setzt mehrere"
        if self.points and self.tool in POLY_TOOLS and s.m_per_px:
            hint = (f"{self.typed} m: Eingabetaste setzt den Punkt, Rücktaste kürzt" if self.typed else
                    "Nächsten Punkt anklicken oder Länge in Metern tippen. Umschalt hält den Winkel, Doppelklick oder Eingabetaste beendet")
        if hint:
            left = self._legend_right if self.width() - self._legend_right >= 300 else 0  # neben die Legende, solange dort Platz ist
            text = _wrapped(QFontMetricsF(font(13)), hint, self.width() - left - 40)
            render.plate(p, (left + self.width()) / 2, self.height() - 74 - 16 * text.count("\n"), text, 1, bg="#1A2A37", fg="#FFFFFF", px=13)

    def _marked(self, s, sel) -> set[str]:
        """Hervorgehoben: die Auswahl, bei Eingebautem dessen Schrank, beim Ziehen der Schrank unter dem Mauszeiger."""
        return self.doc.selection | {racks.host(s, e).id for e in sel if getattr(e, "rack", "")} | ({self._target.id} if self._target else set())

    def _note_mode(self) -> str:
        """Beim Planen bleiben Notizen sichtbar, auch wenn die Ausgabe sie weglässt."""
        m = notes.mode(self.doc.project)
        return notes.LISTE if m == notes.AUS else m

    def shown(self) -> render.Options:
        """Was die Ansicht zeigt, für die Ausgabe als Bild: ohne Blässe, wenn alle Geschosse sichtbar sind."""
        return replace(self.opt, floor=None if self.opt.others else self.doc.floor)

    HEAD = 24  # Höhe der Kopfzeile

    def _legend_size(self, s):
        """Stufen in der Legende, ob sie beschrieben sind, Breite und Höhe der Karte. Zugeklappt bleiben Kopfzeile und Maßstab."""
        cams = self.opt.legend and self.opt.coverage and any(
            d.show_area and catalog.get(d.type).coverage == "camera" for d in s.devices)
        rows = list(reversed(catalog.levels(self.doc.project.settings.norm))) if cams else []
        w, _ = render.scale_bar(130, s.m_per_px * self.u)
        fm, small = QFontMetricsF(font(12)), QFontMetricsF(font(11))
        width = math.ceil(max([w] + [fm.horizontalAdvance(v.name.split(" (")[0]) + 18 for v in rows]) + 20)
        if not rows or not self.legend_open:
            return rows, False, max(width, 130) if rows else width, 34 + self.HEAD * bool(rows)
        full = max([width] + [math.ceil(small.horizontalAdvance(v.hint)) + 38 for v in rows])
        described = self.width() - full >= 312 and self.height() >= 2 * (42 + self.HEAD + len(rows) * 32)
        return rows, described, full if described else width, 42 + self.HEAD + len(rows) * (32 if described else 18)

    def set_legend(self, on: bool) -> None:
        self.legend_open = on
        self.update()

    def _on_head(self, pos) -> bool:
        return not self.points and self.legend_head.contains(QPointF(pos))

    def _paint_legend(self, p, s):
        """Maßstabsleiste und darüber die Farben der Qualitätsstufen, die nächste zuerst. Ausgeblendete behalten ihre Zeile.

        Unter dem Namen steht, was in der Zone zu erkennen ist, solange daneben genug vom Plan frei bleibt.
        """
        rows, described, width, h = self._legend_size(s)
        row = 32 if described else 18
        x, y = 12, self.height() - h - 12
        self._legend_right = x + width
        card = QColor(self.theme["panel"])
        card.setAlpha(240)
        p.setPen(QPen(QColor(self.theme["line"]), 1))
        p.setBrush(card)
        p.drawRoundedRect(QRectF(x, y, width, h), 6, 6)
        if rows:
            self.legend_head = QRectF(x, y, width, self.HEAD)
            p.setPen(QColor(self.theme["text"]))
            p.setFont(font(12, QFont.Weight.DemiBold))
            p.drawText(QRectF(x + 10, y + 3, width, 20), Qt.AlignmentFlag.AlignVCenter, "Legende")
            c, turn = QPointF(x + width - 15, y + 13), 1 if self.legend_open else -1
            p.setPen(QPen(QColor(self.theme["muted"]), 1.6, c=Qt.PenCapStyle.RoundCap, j=Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([c + QPointF(-4, -2 * turn), c + QPointF(0, 2 * turn), c + QPointF(4, -2 * turn)])
        for i, lev in enumerate(rows if self.legend_open else []):
            top = y + self.HEAD + 3 + i * row
            off = lev.px_m in self.doc.project.settings.hidden_levels
            self._legend.append((QRectF(x, top, width, row), lev.px_m))
            p.setPen(QPen(QColor(lev.color), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush if off else QColor(lev.color))
            p.drawRoundedRect(QRectF(x + 10.5, top + 3.5, 10, 10), 2, 2)
            p.setPen(QColor(self.theme["muted" if off else "text"]))
            f = font(12)
            f.setStrikeOut(off)
            p.setFont(f)
            p.drawText(QRectF(x + 28, top, width, 18), Qt.AlignmentFlag.AlignVCenter, lev.name.split(" (")[0])
            if described:
                p.setFont(font(11))
                p.setPen(QColor(self.theme["muted"]))
                p.drawText(QRectF(x + 28, top + 14, width, 16), Qt.AlignmentFlag.AlignVCenter, lev.hint)
        p.setFont(font(12))
        render.draw_scale_bar(p, x + 10, y + h - 8, 130, s.m_per_px * self.u, fg=self.theme["text"], bg=self.theme["panel"])

    def legend_level(self, pos) -> float | None:
        """Stufe der Legendenzeile unter `pos`. Während des Zeichnens gehört der Klick dem Plan."""
        return None if self.points else next((px for r, px in self._legend if r.contains(QPointF(pos))), None)

    def legend_tip(self, px: float | None) -> str:
        """Hinweis zu einer Zeile der Legende: was die Zone zeigt und was ein Klick bewirkt."""
        lev = next((v for v in catalog.levels(self.doc.project.settings.norm) if v.px_m == px), None)
        return f"{render.level_text(lev)}\n{lev.more}\n\nKlick: Zone aus- oder einblenden\nRechtsklick: alles ab dieser Zone" if lev else ""

    def event(self, e):
        if e.type() == e.Type.ShortcutOverride and e.key() in (
                Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space, Qt.Key.Key_Backspace):
            e.accept()
            return True
        if e.type() == e.Type.ToolTip:
            QToolTip.showText(e.globalPos(), ("Legende zuklappen" if self.legend_open else "Legende aufklappen") if self._on_head(e.pos())
                              else self.legend_tip(self.legend_level(e.pos())), self)
            return True
        return super().event(e)

    def _paint_selection(self, p, s):
        sel = self.doc.selected()
        if len(sel) == 1 and hasattr(sel[0], "bearing"):
            d = sel[0]
            cov = self.doc.coverages().get(d.id)
            if cov and catalog.get(d.type).coverage == "camera" and s.m_per_px and self.opt.coverage and d.show_area:
                c, r = self.to_win(d.x, d.y), render.SYMBOL
                p.setFont(font(12))
                fm = p.fontMetrics()
                # Symbol, Kennzeichen und Griff bleiben frei, Schilder überdecken sich nicht
                taken = [QRectF(c.x() - r, c.y() - r / 2, 2 * r, r * 1.9)]
                taken += [QRectF(q.x() - 9, q.y() - 9, 18, 18) for kind, q, _ in self._handles() if kind == "aim"]
                pairs = [(d, cov)]
                if self._multi(d) and cov.heads:
                    pairs = list(zip(heads.views(d), cov.heads))
                    pairs = [pairs[self.doc.head or 0]] if self.doc.head is not None or not heads.mixed(d) else pairs
                    taken += [QRectF(q.x() - 9, q.y() - 9, 18, 18) for kind, q, _ in self._handles() if kind == "head"]
                for lev, g, x, y in (m for v, c in pairs for m in reversed(render.level_marks(v, c, self.doc.project.settings, s.m_per_px))):
                    q = self.to_win(x, y)
                    text = f"{lev.name.split(' (')[0]} {render.num(g)} m"
                    w = fm.horizontalAdvance(text) + 14
                    box = QRectF(q.x() - w / 2, q.y() - 9, w, 18)
                    if 0 <= x <= s.width and 0 <= y <= s.height and not any(box.intersects(t) for t in taken):
                        render.plate(p, q.x(), q.y() - 9, text, 1, fg="#1A2A37", px=12)
                        taken.append(box)
        if self._drag and self._drag[0] == "rubber":
            pos = self.mapFromGlobal(self.cursor().pos())
            p.setPen(QPen(QColor(MARK), 1, Qt.PenStyle.DashLine))
            p.setBrush(QColor(224, 33, 138, 22))
            p.drawRect(QRectF(self._drag[1], QPointF(pos)).normalized())
        if self.tool == "select":
            self._paint_sides(p, s)
            for kind, q, extra in self._handles():
                p.setPen(QPen(QColor(MARK), 2))
                p.setBrush(QColor("white"))
                if kind == "head":
                    on = self.doc.head == extra
                    p.setBrush(QColor(MARK if on else "white"))
                    p.drawEllipse(q, 9, 9)
                    p.setPen(QColor("white" if on else "#1A2A37"))
                    p.setFont(font(12))
                    p.drawText(QRectF(q.x() - 9, q.y() - 9, 18, 18), Qt.AlignmentFlag.AlignCenter, str(extra + 1))
                elif kind == "aim":
                    p.drawEllipse(q, 7, 7)
                    p.setBrush(QColor(MARK))
                    p.drawEllipse(q, 2.5, 2.5)
                elif kind == "angle":
                    p.drawPolygon(QPolygonF([q + QPointF(0, -6), q + QPointF(6, 0), q + QPointF(0, 6), q + QPointF(-6, 0)]))
                elif kind == "side":
                    p.setPen(QPen(QColor(MARK), 1.4))
                    p.drawEllipse(q, 6, 6)
                    p.drawLine(q - QPointF(3, 0), q + QPointF(3, 0))
                    p.drawLine(q - QPointF(0, 3), q + QPointF(0, 3))
                elif extra is not None and extra == self.doc.point:  # größer und gefüllt, nicht nur andere Farbe
                    p.setPen(QPen(QColor("white"), 2))
                    p.setBrush(QColor(MARK))
                    p.drawRect(QRectF(q.x() - 7, q.y() - 7, 14, 14))
                else:
                    p.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))

    def _paint_sides(self, p, s) -> None:
        """Längen der Seiten am gewählten Punkt."""
        e, spot = self.doc.shape, self.doc.point
        if not s.m_per_px or not e or not shapes.has(e, spot):
            return
        pts = shapes.ring(e, spot[0])
        at, inner = pts[spot[1]], self.to_win(*(sum(v) / len(pts) for v in zip(*pts)))
        for q in shapes.neighbours(e, spot):
            a, b = self.to_win(*at), self.to_win(*q)
            long = math.hypot(b.x() - a.x(), b.y() - a.y())
            if long < SIDE:
                continue
            m, out = (a + b) / 2, QPointF(a.y() - b.y(), b.x() - a.x()) / long
            if QPointF.dotProduct(out, m - inner) < 0:  # außen neben die Seite, dort verdeckt es weder Griffe noch Form
                out = -out
            text = f"{render.num(math.dist(at, q) * s.m_per_px, 2)} m"
            w, h = render.plate_size(p, text)
            c = m + out * (10 + abs(out.x()) * w / 2 + abs(out.y()) * h / 2)
            render.plate(p, c.x(), c.y() - h / 2, text, 1)

    def _paint_tool(self, p, s):
        for a, b in self.measures:
            self._measure(p, a, b, s)
        if self.highlight:
            x0, y0, x1, y1 = self.highlight
            a, b = self.to_win(x0, y0), self.to_win(x1, y1)
            p.setPen(QPen(QColor(MARK), 3))
            p.drawLine(a, b)
            p.setBrush(QColor(224, 33, 138, 40))
            p.drawRect(QRectF(a, b).normalized().adjusted(-12, -12, 12, 12))
        pts = list(self.points)
        if self.cursor_pos and pts:
            pts.append(self.typed and self.typed_point() or self.cursor_pos)
        if len(pts) >= 2:
            if self.tool in LINE_TOOLS:
                self._measure(p, pts[0], pts[1], s)
            else:
                q = [self.to_win(*v) for v in pts]
                p.setPen(QPen(QColor(MARK), 2.2))
                if self.tool in AREA_TOOLS:
                    p.setBrush(QColor(224, 33, 138, 28))
                    p.drawPolygon(QPolygonF(q))
                else:
                    p.drawPolyline(QPolygonF(q))
                if s.m_per_px:
                    seg = math.dist(pts[-1], pts[-2]) * s.m_per_px
                    total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) * s.m_per_px
                    text = f"{render.num(seg, 2)} m" + (f", gesamt {render.num(total, 2)} m" if len(pts) > 2 else "")
                    render.plate(p, q[-1].x() + 14, q[-1].y() + 12, f"{self.typed} m" if self.typed else text, 1, center=False)
        pulled = self.doc.shape if self._moving and self._drag and self._drag[0] == "vertex" else None
        if (self.tool == "cable" or isinstance(pulled, Cable) and self._drag[2][1] in (0, len(pulled.points) - 1)) \
                and self.cursor_pos and (d := self._device_at(*self.cursor_pos)):  # hier endet das Kabel
            p.setPen(QPen(QColor(MARK), 2.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            r = render.SYMBOL * 0.72
            p.drawEllipse(self.to_win(d.x, d.y), r, r)
        if self._key and self.tool != "select":
            c = self.to_win(*(self.cursor_pos or self._key))
            for color, w in (("white", 4), (MARK, 2)):
                p.setPen(QPen(QColor(color), w))
                p.drawLine(c + QPointF(-14, 0), c + QPointF(14, 0))
                p.drawLine(c + QPointF(0, -14), c + QPointF(0, 14))
        for v in self.points:
            p.setPen(QPen(QColor(MARK), 2))
            p.setBrush(QColor("white"))
            p.drawEllipse(self.to_win(*v), 3.5, 3.5)

    def _measure(self, p, a, b, s):
        qa, qb = self.to_win(*a), self.to_win(*b)
        p.setPen(QPen(QColor("white"), 5))
        p.drawLine(qa, qb)
        p.setPen(QPen(QColor(MARK), 2))
        p.drawLine(qa, qb)
        n = math.dist(a, b)
        m = (qa + qb) / 2
        render.plate(p, m.x(), m.y() + 6, f"{render.num(n * s.m_per_px, 2)} m" if s.m_per_px else f"{n:.0f} Pixel", 1)

    def _emit_status(self):
        s = self.doc.sheet
        if s and self.cursor_pos:
            x, y = self.cursor_pos
            if s.m_per_px:
                self.status.emit(f"x {render.num(x * s.m_per_px, 2)} m   y {render.num(y * s.m_per_px, 2)} m")
            else:
                self.status.emit(f"x {x:.0f}   y {y:.0f} Pixel")


def _wrapped(fm: QFontMetricsF, text: str, width: float) -> str:
    """Bricht `text` an Wörtern um, damit er in schmalen Fenstern ganz zu lesen ist."""
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if lines[-1] and fm.horizontalAdvance(longer) > width:
            lines.append(word)
        else:
            lines[-1] = longer
    return "\n".join(lines)


def _straight(near, x, y) -> tuple[float, float]:
    """Stelle auf dem nächsten Vielfachen von 45° um `near`."""
    px, py = near
    r, a = math.hypot(x - px, y - py), math.atan2(y - py, x - px)
    a = round(a / (math.pi / 4)) * math.pi / 4
    return px + r * math.cos(a), py + r * math.sin(a)


def _pos_of(e):
    if hasattr(e, "points"):
        return list(e.points), [list(h) for h in getattr(e, "holes", [])]
    return e.x, e.y


def _move_to(e, start, dx, dy):
    if hasattr(e, "points"):
        e.points = [(x + dx, y + dy) for x, y in start[0]]
        if start[1]:
            e.holes = [[(x + dx, y + dy) for x, y in h] for h in start[1]]
    else:
        e.x, e.y = start[0] + dx, start[1] + dy
