"""Offenes Projekt: aktueller Plan, Auswahl, Rückgängig, berechnete Sichtbereiche."""
from __future__ import annotations

import copy
import json

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QImage

from .. import calc, coverage, layers, racks, shapes
from ..model import Floor, Project, Sheet, floors_of
from .render import Background


# Nur diese Angaben bestimmen den Sichtbereich. Texte dürfen keine Neuberechnung auslösen
GEOMETRY = ("type", "x", "y", "height", "bearing", "res_w", "res_h", "hfov", "lens", "tilt", "tilt_auto", "range_m",
            "ir_m", "heads", "head_hfov", "head_tilt", "pan_range", "zoom", "vzoom", "focal", "mounting", "product", "floor")


class Doc(QObject):
    changed = Signal()  # Inhalt geändert
    replaced = Signal()  # anderes Projekt, anderer Plan oder Rückgängig
    selection_changed = Signal()
    floor_changed = Signal()
    point_changed = Signal()  # anderer Punkt der gewählten Form
    told = Signal(str)  # Hinweis für die Statuszeile

    def __init__(self):
        super().__init__()
        self._idle = QTimer(self, singleShot=True, interval=500)
        self._idle.timeout.connect(self.commit)
        self._later = QTimer(self, singleShot=True, interval=120)
        self._later.timeout.connect(self._analyse)
        self.point: shapes.Spot | None = None
        for changed in (self.selection_changed, self.replaced):  # vor allen anderen, sie sehen dann schon den neuen Stand
            changed.connect(lambda: self.set_point(None))
        self.reset(Project())

    # --- Projekt ---
    def reset(self, project: Project, path: str | None = None) -> None:
        self.project, self.path = project, path
        self.index = 0
        self._floors: dict[str, str] = {}  # Plan-ID: gewähltes Geschoss
        self.selection: set[str] = set()
        self.head: int | None = None  # Sensor der gewählten Kamera, den Eingaben betreffen, None = alle
        self._images: dict[str, bytes] = {i: d for d, i in project.images().values()}
        self._bg: dict = {}
        self._cov: dict = {}
        self.zone_results: list = []
        self._undo, self._redo = [], []
        self._state = self._snapshot()
        self._saved = self._state
        self._analyse(emit=False)
        self.replaced.emit()
        self.selection_changed.emit()

    @property
    def sheet(self) -> Sheet | None:
        s = self.project.sheets
        return s[min(self.index, len(s) - 1)] if s else None

    def set_index(self, i: int) -> None:
        if 0 <= i < len(self.project.sheets) and i != self.index:
            self.commit()
            self.index = i
            self.selection = set()
            self._analyse(emit=False)
            self.replaced.emit()
            self.selection_changed.emit()

    def add_sheet(self, sheet: Sheet) -> None:
        self.project.sheets.append(sheet)
        self._images[sheet.id] = sheet.image
        self.index = len(self.project.sheets) - 1
        self.selection = set()
        self.commit()
        self._analyse(emit=False)
        self.replaced.emit()
        self.selection_changed.emit()

    def show_alt(self, on: bool) -> None:
        """Zwischen Karte und Luftbild wechseln."""
        self.sheet.alt = on
        self.touch()
        self.commit()

    def add_alt(self, sheet: Sheet, image: bytes, ext: str, attribution: str) -> None:
        sheet.alt_image, sheet.alt_ext, sheet.alt_attribution, sheet.alt = image, ext, attribution, True
        self._images[f"{sheet.id}-alt"] = image
        self.touch()
        self.commit()

    def add_photo(self, photo) -> None:
        self.project.photos.append(photo)
        self._images[photo.id] = photo.image
        self.touch()
        self.commit()

    # --- Varianten ---
    def store_variant(self, name: str) -> None:
        """Aktuellen Stand ablegen und unter neuem Namen weiterarbeiten."""
        from ..model import Variant
        p = self.project
        p.variants.append(Variant(name=p.variant, sheets=copy.deepcopy(p.sheets)))
        p.variant = name
        self.commit()
        self.changed.emit()

    def use_variant(self, id_: str) -> None:
        """Mit einer abgelegten Variante tauschen."""
        p = self.project
        v = next(v for v in p.variants if v.id == id_)
        p.sheets, v.sheets = v.sheets, p.sheets
        p.variant, v.name = v.name, p.variant
        self.index = max(0, min(self.index, len(p.sheets) - 1))
        self.selection = set()
        self._cov = {}
        self.commit()
        self._analyse(emit=False)
        self.replaced.emit()
        self.selection_changed.emit()

    def remove_sheet(self, i: int) -> None:
        del self.project.sheets[i]
        self.index -= i < self.index
        self.index = max(0, min(self.index, len(self.project.sheets) - 1))
        self.selection = set()
        self.commit()
        self._analyse(emit=False)
        self.replaced.emit()
        self.selection_changed.emit()

    def background(self, sheet: Sheet) -> Background | None:
        key = (sheet.id, sheet.gray, sheet.shows_alt)
        if key not in self._bg:
            for k in [k for k in self._bg if k[0] == sheet.id]:
                del self._bg[k]
            img = QImage.fromData(sheet.shown_image) if sheet.shown_image else QImage()
            self._bg[key] = None if img.isNull() else Background(img, sheet.gray)
        return self._bg[key]

    # --- Geschosse ---
    @property
    def floor(self) -> str:
        """Geschoss, auf dem gezeichnet wird. Leer ist die unterste Ebene."""
        s = self.sheet
        id_ = self._floors.get(s.id, "") if s else ""
        return id_ if id_ and s.floor(id_) else ""

    def set_floor(self, id_: str) -> None:
        if self.sheet and id_ != self.floor:
            self._floors[self.sheet.id] = id_
            self.selection = {e.id for e in self.selected() if id_ in floors_of(e)}
            self.floor_changed.emit()
            self.selection_changed.emit()

    def add_floor(self, name: str, base: float, indoor: bool) -> Floor:
        s = self.sheet
        used, n = {s.ground, *(f.name for f in s.floors)}, 2
        title = name
        while title in used:
            title, n = f"{name} {n}", n + 1
        f = Floor(name=title, base=base, indoor=indoor)
        # nach Höhe einreihen, danach gilt die Reihenfolge von Hand
        s.floors.insert(next((i for i, g in enumerate(s.floors) if g.base > base), len(s.floors)), f)
        self.touch()
        self.commit()
        self.set_floor(f.id)
        return f

    def remove_floor(self, id_: str) -> None:
        """Geschoss mit allem, was nur darauf steht. Was auch für andere gilt, bleibt dort."""
        s = self.sheet
        self.set_floor("")
        s.remove({e.id for e in s.elements() if floors_of(e) == [id_]})
        for e in s.elements():
            if id_ in floors_of(e):
                e.floor, *e.also = [f for f in floors_of(e) if f != id_]
        s.floors = [f for f in s.floors if f.id != id_]
        s.prune()
        self.touch()
        self.commit()
        self.floor_changed.emit()

    def move_floor(self, id_: str, step: int) -> None:
        """Geschoss in Leiste und Ausgabe um `step` Plätze verschieben."""
        fs = self.sheet.floors
        i = next(i for i, f in enumerate(fs) if f.id == id_)
        fs.insert(min(max(i + step, 0), len(fs) - 1), fs.pop(i))
        self.touch()
        self.commit()

    def sort_floors(self) -> None:
        self.sheet.floors.sort(key=lambda f: f.base)
        self.touch()
        self.commit()

    def move_to_floor(self, items: list, id_: str) -> None:
        for e in items:
            e.floor = id_
            if hasattr(e, "also"):
                e.also = [f for f in e.also if f != id_]
        ids = {e.id for e in items}
        self.touch()
        self.commit()
        self.selection = set()
        self.set_floor(id_)
        self.select(ids)

    def spread(self, items: list, id_: str, on: bool) -> None:
        """Elemente auch für das Geschoss `id_` gelten lassen oder nicht mehr."""
        for e in items:
            if id_ != e.floor:
                e.also = [f for f in e.also if f != id_] + [id_] * on
        self.touch()
        self.commit()
        if not any(self.floor in floors_of(e) for e in items):  # sonst wäre die Auswahl nicht mehr zu sehen
            self.set_floor_of(items[0])

    def set_floor_of(self, e) -> None:
        self._floors[self.sheet.id] = e.floor
        self.floor_changed.emit()

    # --- Ebenen ---
    def arrange(self, items: list, front: bool) -> None:
        """Elemente innerhalb ihrer Ebene ganz nach oben oder unten."""
        s = self.sheet
        for e in items:
            rest = [s.order.get(o.id, 0) for o in s.elements() if layers.of(o) == layers.of(e) and o.id != e.id]
            s.order[e.id] = max(rest, default=0) + 1 if front else min(rest, default=0) - 1
        s.prune()
        self.touch()
        self.commit()

    def free(self, items: list) -> list:
        """Nur, was sich verschieben und löschen lässt. Gesperrtes nennt die Statuszeile."""
        held = [e for e in items if layers.is_locked(self.sheet, e)]
        if held:
            names = [getattr(e, "name", "") or layers.NAMES[layers.of(e)] for e in held]
            self.told.emit("Gesperrt: " + ", ".join(dict.fromkeys(names)))
        return [e for e in items if e not in held]

    def _switch(self, attr: str, keys: list[str], on: bool) -> None:
        s = self.sheet
        setattr(s, attr, [k for k in getattr(s, attr) if k not in keys] + list(keys) * on)
        self.touch()
        self.commit()

    def set_locked(self, keys: list[str], on: bool) -> None:
        self._switch("locked", keys, on)

    def set_hidden(self, keys: list[str], on: bool) -> None:
        self._switch("hidden", keys, on)

    def unlock_all(self) -> None:
        self._switch("locked", list(self.sheet.locked), False)

    def show_all(self) -> None:
        self._switch("hidden", list(self.sheet.hidden), False)

    @staticmethod
    def _keys_of(e) -> list[str]:
        """Alle Schlüssel, die ein Element betreffen: sein eigener, die seiner Ebene und seiner Geschosse."""
        return [e.id, *(k for f in floors_of(e) for k in (layers.key(f), layers.key(f, layers.of(e))))]

    def unlock(self, e) -> None:
        self.set_locked(self._keys_of(e), False)

    def drawn(self, e) -> None:
        """Neu Gezeichnetes darf nicht in einer ausgeblendeten Ebene verschwinden."""
        gone = self._keys_of(e)
        self.sheet.hidden = [k for k in self.sheet.hidden if k not in gone]
        if layers.is_locked(self.sheet, e):
            self.told.emit(f"Neues auf der Ebene „{layers.NAMES[layers.of(e)]}“ ist gleich gesperrt. Entsperren: Rechtsklick darauf oder Strg+Umschalt+L.")

    # --- Netzwerkschrank ---
    def put_in_rack(self, items: list, rack, was: dict | None = None) -> None:
        if not (items := self.free(items)):
            return
        gone = racks.put(self.sheet, items, rack, was)
        self.touch()
        self.commit()
        self.selection_changed.emit()  # Eigenschaften zeigen den neuen Ort
        if gone:
            self.told.emit(f"{', '.join(c.name for c in gone)} entfernt: Beide Enden liegen jetzt im Schrank {rack.name}")

    def take_out(self, items: list) -> None:
        if not (items := self.free(items)):
            return
        racks.take_out(self.sheet, items)
        self.touch()
        self.commit()
        self.selection_changed.emit()

    # --- Auswahl ---
    def select(self, ids) -> None:
        ids = set(ids)
        if ids and self.sheet and self.sheet.floors:  # das Geschoss folgt der Auswahl
            on = [f for e in self.sheet.elements() if e.id in ids for f in floors_of(e)]
            if on and self.floor not in on:
                self._floors[self.sheet.id] = on[0]
                self.floor_changed.emit()
        if ids != self.selection:
            self.selection = ids
            self.head = None
            self.selection_changed.emit()

    def pick_head(self, i: int | None) -> None:
        """Einen Sensor der gewählten Kamera zum Einstellen wählen, None = alle gemeinsam."""
        if i != self.head:
            self.head = i
            self.selection_changed.emit()

    def selected(self) -> list:
        return [e for e in self.sheet.elements() if e.id in self.selection] if self.sheet else []

    # --- Punkte einer Form ---
    @property
    def shape(self):
        """Das einzeln Gewählte, wenn sich seine Punkte ändern lassen."""
        sel = self.selected()
        return sel[0] if len(sel) == 1 and shapes.editable(sel[0]) and not layers.is_locked(self.sheet, sel[0]) else None

    def set_point(self, spot: shapes.Spot | None) -> None:
        if spot != self.point:
            self.point = spot
            self.point_changed.emit()

    def step_point(self, step: int = 1) -> None:
        """Wählt den nächsten Punkt der Form, zu Beginn den ersten."""
        e = self._shape_or_tell()
        if e and (all_ := shapes.spots(e)):
            self.set_point(all_[(all_.index(self.point) + step) % len(all_)] if self.point in all_ else all_[0 if step > 0 else -1])

    def insert_point(self, spot: shapes.Spot | None = None, at=None) -> None:
        """Neuer Punkt an der Stelle `spot`, sonst mitten in der Seite nach dem gewählten Punkt."""
        if e := self._shape_or_tell():
            new = shapes.insert(e, spot, at) if spot else shapes.split(e, self.point)
            self.touch()
            self.commit()
            self.set_point(new)

    def remove_point(self) -> None:
        e = self._shape_or_tell()
        if not e:
            return
        if not shapes.has(e, self.point):
            self.told.emit("Zuerst einen Punkt der Form anklicken oder mit der Eingabetaste wählen.")
            return
        r, i = self.point
        if not shapes.remove(e, self.point):
            self.told.emit(f"Der Punkt bleibt: {'Ein Umriss' if shapes.closed(e, r) else 'Eine Linie'} braucht mindestens {shapes.least(e, r)} Punkte.")
            return
        self.set_point((r, max(i - 1, 0)))  # ohne gewählten Punkt löschte ein weiterer Druck auf Entf die ganze Form
        self.point_changed.emit()
        self.touch()
        self.commit()
        self.warn_crossed(e)

    def end_moved(self, c, spot: shapes.Spot, near: float) -> None:
        """Ein auf ein Gerät gezogenes Kabelende führt dorthin. Das andere Ende bleibt, wie es war."""
        first = spot[1] == 0
        if not first and spot[1] != len(c.points) - 1:
            return
        kept = c.end if first else c.start
        calc.attach_cable(self.sheet, c, near)
        if first:
            c.end = kept
        else:
            c.start = kept

    def warn_crossed(self, e) -> None:
        if shapes.crossed(e):
            self.told.emit("Der Umriss überschneidet sich selbst, seine Fläche wird dann falsch gerechnet. Einen Punkt verschieben oder löschen.")

    def _shape_or_tell(self):
        if not (e := self.shape):
            self.told.emit("Gesperrt. Entsperren mit Strg+L." if self.sheet and any(layers.is_locked(self.sheet, s) for s in self.selected()) else
                           "Zuerst eine einzelne Form wählen, etwa ein Gebäude, eine Wand, eine Zone oder ein Kabel.")
        return e

    # --- Änderungen ---
    def touch(self) -> None:
        """Nach jeder Änderung. Mehrere kurz hintereinander werden ein Rückgängig-Schritt."""
        if self.sheet:
            self.sheet.settle()
        self._idle.start()
        self._later.start()
        self.changed.emit()

    def _snapshot(self) -> str:
        return json.dumps(self.project.to_dict(), ensure_ascii=False)

    def commit(self) -> None:
        self._idle.stop()
        now = self._snapshot()
        if now != self._state:
            self._undo.append(self._state)
            del self._undo[:-200]
            self._redo.clear()
            self._state = now
            self.changed.emit()

    def _restore(self, state: str) -> None:
        self._state = state
        self.project = Project.from_dict(json.loads(state))
        self.project.attach(lambda _, i: self._images.get(i))
        self.index = max(0, min(self.index, len(self.project.sheets) - 1))
        ids = {e.id for e in self.sheet.elements()} if self.sheet else set()
        self.selection &= ids
        self._analyse(emit=False)
        self.replaced.emit()
        self.selection_changed.emit()

    def undo(self) -> None:
        self.commit()
        if self._undo:
            self._redo.append(self._state)
            self._restore(self._undo.pop())

    def redo(self) -> None:
        self.commit()
        if self._redo:
            self._undo.append(self._state)
            self._restore(self._redo.pop())

    @property
    def can_undo(self) -> bool:
        return bool(self._undo) or self._idle.isActive()

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def dirty(self) -> bool:
        return self._snapshot() != self._saved

    def mark_saved(self, path: str) -> None:
        self.commit()
        self.path = path
        self._saved = self._state
        self.changed.emit()

    # --- Sichtbereiche ---
    def coverages(self, sheet: Sheet | None = None) -> dict:
        sheet = sheet or self.sheet
        if not sheet:
            return {}
        st = self.project.settings
        env = (sheet.m_per_px, st.norm, st.target_h, st.night,
               repr([(o.kind, o.points, o.height, o.closed, o.solid, floors_of(o)) for o in sheet.obstacles]),
               repr([(f.id, f.base, f.indoor) for f in sheet.floors]),
               repr([(z.points, floors_of(z)) for z in sheet.zones if z.kind == "private" and z.masked]),
               repr([(d.x, d.y, d.height, d.hfov, d.bearing, d.range_m, d.floor) for d in sheet.devices if d.type == "lamp"]) if st.night else "")
        old = self._cov.get(sheet.id, {})
        new = {}
        for d in sheet.devices:
            key = (env, tuple(repr(v) if isinstance(v := getattr(d, k), list) else v for k in GEOMETRY))
            hit = old.get(d.id)
            new[d.id] = hit if hit and hit[0] == key else (key, coverage.compute(sheet, d, st))
        self._cov[sheet.id] = new
        return {k: v[1] for k, v in new.items()}

    def analyse(self, sheet: Sheet) -> list:
        return coverage.analyse_zones(sheet, self.coverages(sheet), self.project.settings)

    def _analyse(self, emit: bool = True) -> None:
        self.zone_results = self.analyse(self.sheet) if self.sheet else []
        if emit:
            self.changed.emit()

    def duplicate(self, items: list, shift: float, racks_too: bool = True) -> set[str]:
        """`racks_too`: Inhalt kopierter Schränke dazunehmen. Beim Einfügen steckt er schon in der Zwischenablage."""
        from ..model import Cable, Device, Note, Obstacle, Zone, new_id
        from ..catalog import next_name
        lists = {Device: "devices", Obstacle: "obstacles", Zone: "zones", Cable: "cables", Note: "notes"}
        ids = set()
        if racks_too:
            items = racks.with_contents(self.sheet, items)
        fresh = {e.id: new_id() for e in items}
        for e in items:
            c = copy.deepcopy(e)
            c.id = fresh[e.id]
            if getattr(c, "rack", ""):  # mit seinem Schrank kopiert, sonst im selben Schrank oder einzeln im Plan
                if c.rack in fresh:
                    for k in ("switch", "recorder", "ups"):
                        setattr(c, k, fresh.get(getattr(c, k), getattr(c, k)))
                elif not self.sheet.find(c.rack):
                    c.rack = ""
                c.rack = fresh.get(c.rack, c.rack)
            if self.floor not in floors_of(c):
                c.floor = self.floor
                if hasattr(c, "also"):
                    c.also = []
            elif getattr(c, "also", None):
                c.also = [f for f in c.also if not f or self.sheet.floor(f)]
                c.floor = c.floor if not c.floor or self.sheet.floor(c.floor) else self.floor
            if hasattr(c, "points"):
                c.points = [(x + shift, y + shift) for x, y in c.points]
                if getattr(c, "holes", None):
                    c.holes = [[(x + shift, y + shift) for x, y in h] for h in c.holes]
            else:
                c.x, c.y = c.x + shift, c.y + shift
            if isinstance(c, Device):
                c.name = next_name(self.project, c.type)
            getattr(self.sheet, lists[type(c)]).append(c)
            self.drawn(c)
            if not (getattr(c, "rack", "") in fresh.values()):
                ids.add(c.id)
        self.touch()
        self.commit()
        self.select(ids)
        return ids
