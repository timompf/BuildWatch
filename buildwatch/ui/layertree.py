"""Reiter „Ebenen“: Geschoss, Ebene, Element. Auge blendet aus, Schloss sperrt."""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QIcon, QPalette
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QLineEdit, QMenu, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from .. import calc, catalog, floors, layers, racks
from ..model import Cable, Device, Note, Zone, floors_of
from ..notes import _key as natural
from . import floorbar, icons, picking
from .doc import Doc
from .render import num
from .widgets import button, fixed_scroll

KEY, FLOOR, MORE, FAINT = (Qt.ItemDataRole.UserRole + i for i in range(4))
NAME, INFO, EYE, LOCK = range(4)
SWITCH = {EYE: "hidden", LOCK: "locked"}
MANY = 12  # größere Ebenen sind anfangs zu
OPTION = {"notes": "notes", "texts": "labels", "cables": "cables", "walls": "obstacles", "areas": "obstacles", "buildings": "obstacles",
          "zones": "zones", "private": "zones", "intrusion": "other", "fire": "other", "access": "other"}


class _Row(QStyledItemDelegate):
    """Name mit gedämpftem Zusatz, Angabe rechtsbündig, Symbole mittig."""

    def sizeHint(self, o, i):
        return QSize(20, 28)

    def paint(self, p, o, i):
        o = QStyleOptionViewItem(o)
        self.initStyleOption(o, i)
        text, icon = o.text, i.data(Qt.ItemDataRole.DecorationRole)
        o.text, o.icon = "", QIcon()
        o.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, o, p, o.widget)
        muted, r = o.palette.color(QPalette.ColorRole.PlaceholderText), o.rect
        if i.column() in SWITCH:
            icon.paint(p, QRect(r.center().x() - 8, r.center().y() - 8, 17, 17))
            return
        p.save()
        p.setFont(o.font)
        if i.column() == INFO:
            p.setPen(muted)
            p.drawText(r.adjusted(0, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, text)
        else:
            r = r.adjusted(4, 0, -4, 0)
            if icon:
                icon.paint(p, QRect(r.left(), r.center().y() - 9, 19, 19))
                r.setLeft(r.left() + 26)
            fm = p.fontMetrics()
            text = fm.elidedText(text, Qt.TextElideMode.ElideRight, r.width())
            p.setPen(muted if i.data(FAINT) else o.palette.color(QPalette.ColorRole.Text))
            p.drawText(r, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
            r.setLeft(r.left() + fm.horizontalAdvance(text) + 8)
            if (more := i.data(MORE)) and r.width() > 24:
                p.setPen(muted)
                p.drawText(r, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, fm.elidedText(more, Qt.TextElideMode.ElideRight, r.width()))
        p.restore()


class _View(QTreeWidget):
    switched = Signal(object, int, bool)  # Zeile, Spalte, auf allen Geschossen
    dropped = Signal(str)  # Geschoss

    def mousePressEvent(self, e):
        it, column = self.itemAt(e.position().toPoint()), self.columnAt(int(e.position().x()))
        if it and column in SWITCH and e.button() == Qt.MouseButton.LeftButton:  # wählt die Zeile nicht
            self.switched.emit(it, column, bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier))
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if self.columnAt(int(e.position().x())) in SWITCH:
            self.mousePressEvent(e)
        else:
            super().mouseDoubleClickEvent(e)

    def dragMoveEvent(self, e):
        super().dragMoveEvent(e)
        e.setAccepted(e.source() is self and self.itemAt(e.position().toPoint()) is not None)

    def dropEvent(self, e):
        it = self.itemAt(e.position().toPoint())
        e.setDropAction(Qt.DropAction.IgnoreAction)  # Qt soll die Zeilen nicht selbst umhängen
        e.accept()
        if it and e.source() is self:
            self.dropped.emit(it.data(NAME, FLOOR))


class LayerTree(QWidget):
    revealed = Signal(str)  # Element im Plan zeigen
    note_opened = Signal(object)
    show_all = Signal()

    def __init__(self, doc: Doc, opt):
        """`opt`: Schalter der Ansicht. Was dort aus ist, steht hier gedämpft."""
        super().__init__()
        self.doc, self.opt = doc, opt
        self.setObjectName("side")
        self.items: dict[tuple[str, str], QTreeWidgetItem] = {}  # (Schlüssel, Geschoss)
        self._state = None
        self._open: dict[str, bool] = {}
        self._text = ""
        self._icons: dict = {}
        self._busy = False
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 12, 0, 0)
        box.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 12, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Suchen, z. B. K01 oder Zone")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Ebenen durchsuchen")
        self.search.textChanged.connect(self.find)
        self.all_btn = button("Alles zeigen", self.show_all.emit)
        self.all_btn.setToolTip("Alles Ausgeblendete wieder zeigen, auch über „Ebenen“ in der Leiste")
        head.addWidget(self.search, 1)
        head.addWidget(self.all_btn)
        box.addLayout(head)
        v = self.view = _View()
        v.setColumnCount(4)
        v.setHeaderHidden(True)
        v.setIndentation(14)
        v.setItemDelegate(_Row(v))
        v.setAccessibleName("Ebenen")
        v.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        v.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        v.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        v.setExpandsOnDoubleClick(False)
        v.setAllColumnsShowFocus(True)
        v.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        h = v.header()
        h.setMinimumSectionSize(20)
        h.setStretchLastSection(False)
        h.setSectionResizeMode(NAME, QHeaderView.ResizeMode.Stretch)
        for c, w in ((INFO, 78), (EYE, 28), (LOCK, 28)):
            h.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
            v.setColumnWidth(c, w)
        fixed_scroll(v)
        box.addWidget(v, 1)
        v.switched.connect(self._switched)
        v.dropped.connect(lambda f: QTimer.singleShot(0, lambda: self.drop([i.data(NAME, KEY) for i in v.selectedItems()], f)))
        v.itemSelectionChanged.connect(self._picked)
        v.itemClicked.connect(self._clicked)
        v.itemDoubleClicked.connect(self._double)
        v.itemChanged.connect(self._edited)
        v.itemExpanded.connect(lambda it: self._opened(it, True))
        v.itemCollapsed.connect(lambda it: self._opened(it, False))
        v.customContextMenuRequested.connect(self._context)

    def set_theme(self, t: dict) -> None:
        self._icons = {(n, faint): icons.tool_icon(n, t["disabled" if faint else "muted" if n in ("eye", "unlock") else "text"], t["accent"], t["disabled"])
                       for n in ("eye", "eye_off", "lock", "unlock") for faint in (False, True)}
        self._refresh()

    # --- Aufbau ---
    def _plan(self) -> list[tuple]:
        """Zeilen als (Tiefe, Schlüssel, Geschoss, Name, Art des Geräts, Anzahl)."""
        s = self.doc.sheet
        if not s:
            return []
        out, names = [], picking.titles(s)
        order = sorted(["", *(f.id for f in s.floors)], key=lambda f: (floors.base(s, f), bool(f)), reverse=True)  # oben das Dach
        for f in order:
            here = [e for e in s.elements() if f in floors_of(e)]
            deep = 0
            if s.floors:
                out.append((0, layers.key(f), f, s.floor_name(f) or "Ohne Namen", "", len(here)))
                deep = 1
            groups: dict[str, list] = {}
            for e in here:
                rack = next((r for r in here if r.id == e.rack), None) if getattr(e, "rack", "") else None
                if not rack:
                    groups.setdefault(layers.of(e), []).append(e)
            for k, title in layers.LAYERS:
                if k not in groups:
                    continue
                inside = [d for r in groups[k] if getattr(r, "type", "") == "rack" for d in racks.contents(s, r)]
                out.append((deep, layers.key(f, k), f, title, "", len(groups[k]) + len(inside)))
                for e in sorted(groups[k], key=lambda e: natural(names[e.id])):
                    out.append((deep + 1, e.id, f, names[e.id], getattr(e, "type", ""), 0))
                    if getattr(e, "type", "") == "rack":
                        out += [(deep + 2, d.id, f, names[d.id], d.type, 0) for d in sorted(racks.contents(s, e), key=lambda d: natural(d.name))]
        return out

    def sync(self) -> None:
        plan = self._plan()
        if plan != self._state:
            self._state = plan
            self._build(plan)
        self._refresh()
        self._mark()

    def _build(self, plan) -> None:
        self._busy = True
        at = self.view.verticalScrollBar().value()
        self.view.clear()
        self.items = {}
        above: list[QTreeWidgetItem] = []
        for deep, key, f, name, kind, n in plan:
            it = QTreeWidgetItem([name])
            it.setData(NAME, KEY, key)
            it.setData(NAME, FLOOR, f)
            group = key.startswith("@")
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsDropEnabled
            if not group:
                flags |= Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled
            if "/" not in key:
                flags |= Qt.ItemFlag.ItemIsEditable
            it.setFlags(flags)
            if kind:
                it.setIcon(NAME, icons.device_icon(kind))
            if group:
                it.setText(INFO, str(n))
            if deep == 0:
                font = it.font(NAME)
                font.setWeight(QFont.Weight.DemiBold)
                it.setFont(NAME, font)
            above[deep:] = [it]
            above[deep - 1].addChild(it) if deep else self.view.addTopLevelItem(it)
            self.items[key, f] = it
        self._expand()
        self._filter()
        self.view.verticalScrollBar().setValue(at)
        self._busy = False

    def _expand(self) -> None:
        was, self._busy = self._busy, True
        for (key, _), it in self.items.items():
            if it.childCount():
                small = "/" not in key or it.childCount() <= MANY
                it.setExpanded(bool(self._text) or self._open.get(key, small))
        self._busy = was

    def _refresh(self) -> None:
        """Angaben, Symbole und Hinweise. Die Zeilen bleiben stehen."""
        s = self.doc.sheet
        self.all_btn.setEnabled(bool(s) and bool(s.hidden or not all(getattr(self.opt, o) for o in {*OPTION.values(), "coverage", "gaps", "legend"})))
        if not s or not self._icons:
            return
        was, self._busy = self._busy, True
        found = {e.id: e for e in s.elements()}
        covs = self.doc.coverages()
        area = {}
        for r in self.doc.zone_results:
            area.setdefault(r.id, r.area)
        for (key, f), it in self.items.items():
            e = found.get(key)
            layer = layers.of(e) if e else key.partition("/")[2]
            off = layer in OPTION and not getattr(self.opt, OPTION[layer])
            if e:
                it.setText(INFO, self._info(s, e, covs, area))
                more = (e.product or catalog.get(e.type).label) if isinstance(e, Device) else ""
                it.setData(NAME, MORE, more)
                also = [s.floor_name(i) for i in floors_of(e) if i != f]
                it.setToolTip(NAME, "\n".join(filter(None, (it.text(NAME) + (f", {more}" if more else ""), f"Gilt auch für {', '.join(also)}" if also else "",
                                                             f"Im Schrank {racks.host(s, e).name}" if getattr(e, "rack", "") else ""))))
            hidden = off
            for column, attr, (on, no) in ((EYE, "hidden", ("eye_off", "eye")), (LOCK, "locked", ("lock", "unlock"))):
                keys = getattr(s, attr)
                own, up = key in keys, self._held_above(keys, key, f, layer)
                faint = bool(up or column == EYE and off)
                it.setIcon(column, self._icons[on if own or faint else no, faint])
                if column == EYE:
                    hidden = hidden or own or up
                    tip = "Über „Ebenen“ in der Leiste ausgeblendet" if off else f"Mit „{up}“ ausgeblendet" if up else "Einblenden" if own else "Ausblenden"
                else:
                    tip = f"Mit „{up}“ gesperrt" if up else "Entsperren" if own else "Sperren"
                it.setToolTip(column, tip + ("" if off and column == EYE or up or e or not s.floors else "\nStrg+Klick: auf allen Geschossen" if layer else ""))
            it.setData(NAME, FAINT, hidden)
        self._busy = was

    def _held_above(self, keys, key: str, f: str, layer: str) -> str:
        """Name der Stufe darüber, die diese Zeile mit ausblendet oder sperrt."""
        if key.startswith("@") and "/" not in key:
            return ""
        if layers.key(f) in keys:
            return self.doc.sheet.floor_name(f) or "Geschoss"
        return layers.NAMES.get(layer, "") if not key.startswith("@") and layers.key(f, layer) in keys else ""

    def _info(self, s, e, covs, area) -> str:
        if isinstance(e, Device):
            return f"{num(covs[e.id].far)} m" if covs.get(e.id) else ""
        if isinstance(e, Zone):
            return f"{num(area[e.id], 0)} m²" if area.get(e.id) else ""
        if isinstance(e, Cable):
            n = calc.cable_length(s, e, 0)
            return f"{num(n)} m" if n is not None else ""
        a = layers.area(e)
        return f"{num(a * s.m_per_px ** 2, 0)} m²" if a and s.m_per_px else ""

    # --- Zeilen ---
    def rows(self) -> list[tuple[int, str, str]]:
        """Sichtbare Zeilen: Tiefe, Text, Schlüssel."""
        out = []

        def walk(it, deep):
            if it.isHidden():
                return
            out.append((deep, it.text(NAME), it.data(NAME, KEY)))
            if it.isExpanded():
                for i in range(it.childCount()):
                    walk(it.child(i), deep + 1)
        for i in range(self.view.topLevelItemCount()):
            walk(self.view.topLevelItem(i), 0)
        return out

    def row(self, key: str) -> QTreeWidgetItem:
        """Zeile eines Schlüssels. Gilt ein Element für mehrere Geschosse, die auf dem gewählten."""
        return self.items.get((key, self.doc.floor)) or next(it for (k, _), it in self.items.items() if k == key)

    def find(self, text: str) -> None:
        self._text = text.strip().lower()
        self._filter()
        self._expand()

    def _filter(self) -> None:
        words = self._text.split()

        def walk(it, above) -> bool:
            own = f"{above} {it.text(NAME)} {it.data(NAME, MORE) or ''}".lower()
            below = [walk(it.child(i), own) for i in range(it.childCount())]
            hit = any(below) or not it.data(NAME, KEY).startswith("@") and all(w in own for w in words)
            it.setHidden(bool(words) and not hit)
            return hit
        for i in range(self.view.topLevelItemCount()):
            walk(self.view.topLevelItem(i), "")

    def _opened(self, it, on: bool) -> None:
        if not self._busy and not self._text:
            self._open[it.data(NAME, KEY)] = on

    # --- Auswahl ---
    def _mark(self) -> None:
        """Übernimmt die Auswahl des Plans."""
        was, self._busy = self._busy, True
        first = None
        for (key, f), it in self.items.items():
            on = key in self.doc.selection
            if it.isSelected() != on:
                it.setSelected(on)
                if on and (first is None or f == self.doc.floor):
                    first = it
        if first:
            self.view.scrollToItem(first)
        for (key, f), it in self.items.items():
            if key == layers.key(f):
                it.setData(NAME, MORE, "gewählt" if f == self.doc.floor else "")
        self._busy = was

    def _picked(self) -> None:
        if self._busy:
            return
        items = self.view.selectedItems()
        self.doc.select({i.data(NAME, KEY) for i in items})
        if len(items) == 1:
            self.doc.set_floor(items[0].data(NAME, FLOOR))
            self.revealed.emit(items[0].data(NAME, KEY))

    def _clicked(self, it, column) -> None:
        key = it.data(NAME, KEY)
        if key.startswith("@") and column not in SWITCH:
            self.doc.set_floor(it.data(NAME, FLOOR))

    # --- Bearbeiten ---
    def toggle(self, key: str, what: str, everywhere: bool = False) -> None:
        """`what`: hidden oder locked. `everywhere`: dieselbe Ebene auf allen Geschossen."""
        s = self.doc.sheet
        on = key not in getattr(s, what)
        layer = key.partition("/")[2]
        keys = [layers.key(f, layer) for f in ("", *(f.id for f in s.floors))] if everywhere and layer else [key]
        (self.doc.set_hidden if what == "hidden" else self.doc.set_locked)(keys, on)

    def _switched(self, it, column, everywhere) -> None:
        key, f, what = it.data(NAME, KEY), it.data(NAME, FLOOR), SWITCH[column]
        e = self.doc.sheet.find(key)
        up = self._held_above(getattr(self.doc.sheet, what), key, f, layers.of(e) if e else key.partition("/")[2])
        if up:
            self.doc.told.emit(f"„{up}“ ist als Ganzes {'ausgeblendet' if column == EYE else 'gesperrt'}. Dort umschalten")
            return
        self.toggle(key, what, everywhere)

    def _double(self, it, column) -> None:
        if column in SWITCH:
            return
        e = self.doc.sheet.find(it.data(NAME, KEY))
        if isinstance(e, Note):
            self.note_opened.emit(e)
        elif it.flags() & Qt.ItemFlag.ItemIsEditable:
            self.view.editItem(it, NAME)

    def _edited(self, it, column) -> None:
        if not self._busy and column == NAME:
            key, text = it.data(NAME, KEY), it.text(NAME)
            QTimer.singleShot(0, lambda: self.rename(key, text))  # erst das Eingabefeld schließen

    def rename(self, key: str, name: str) -> None:
        s, name = self.doc.sheet, name.strip()
        e = s.find(key)
        if e and name != picking.titles(s)[key] and not isinstance(e, Note):
            e.name = name
        elif key.startswith("@") and "/" not in key and name:
            f = s.floor(key[1:])
            setattr(*((f, "name") if f else (s, "ground")), name)
        self._state = None  # auch eine verworfene Eingabe zurücksetzen
        self.doc.touch()
        self.doc.commit()

    def drop(self, ids: list[str], floor: str) -> None:
        """Elemente auf ein anderes Geschoss. Eingebaute Geräte folgen ihrem Schrank."""
        s = self.doc.sheet
        items = self.doc.free([e for e in s.elements() if e.id in ids and not getattr(e, "rack", "") and e.floor != floor])
        if items:
            self.doc.move_to_floor(items, floor)

    def only(self, key: str) -> None:
        """Alles andere im Plan ausblenden."""
        s = self.doc.sheet
        fs = ["", *(f.id for f in s.floors)]
        if not key.startswith("@"):
            keep = {key, getattr(s.find(key), "rack", "")}  # Eingebautes ist nur über seinen Schrank zu sehen
            gone = [e.id for e in s.elements() if e.id not in keep]
        elif "/" in key:
            gone = [k for f in fs for n in layers.NAMES if (k := layers.key(f, n)) != key]
        else:
            gone = [k for f in fs if (k := layers.key(f)) != key]
        s.hidden = gone
        self.doc.touch()
        self.doc.commit()

    def menu(self, it) -> QMenu:
        m, s = QMenu(self), self.doc.sheet
        key, f = it.data(NAME, KEY), it.data(NAME, FLOOR)
        e = s.find(key)
        if e:
            m.addAction("Im Plan zeigen", lambda: self.revealed.emit(key))
        if isinstance(e, Note):
            m.addAction("Text ändern …", lambda: self.note_opened.emit(e))
        elif it.flags() & Qt.ItemFlag.ItemIsEditable:
            m.addAction("Umbenennen", lambda: self.view.editItem(self.row(key), NAME))
        m.addSeparator()
        sel = self.doc.selection if e else set()
        many = [e2.id for e2 in s.elements() if e2.id in sel] or [key]
        m.addAction("Nur dies zeigen", lambda: self.only(key)).setEnabled(len(many) == 1)
        for what, on, off in (("hidden", "Ausblenden", "Einblenden"), ("locked", "Sperren", "Entsperren")):
            is_on = key in getattr(s, what)
            m.addAction(off if is_on else on, lambda what=what, is_on=is_on: (self.doc.set_hidden if what == "hidden" else self.doc.set_locked)(many, not is_on))
        m.addSeparator()
        if e:
            sub = m.addMenu("Auf Geschoss verschieben")
            for id_ in ("", *(g.id for g in s.floors)):
                sub.addAction(s.floor_name(id_) or "Ohne Namen", lambda id_=id_: self.drop(many, id_)).setEnabled(id_ != e.floor)
            sub.setEnabled(bool(s.floors) and not getattr(e, "rack", ""))
            m.addAction("Duplizieren", lambda: self.doc.duplicate(self.doc.selected(), 24))
            m.addAction("Löschen", lambda: self.window().delete())
        elif "/" not in key:
            floorbar.actions(m, self, self.doc, f)
        else:
            m.addAction("Alle davon auswählen", lambda: self.doc.select(e.id for e in s.elements() if f in floors_of(e) and layers.key(f, layers.of(e)) == key))
        return m

    def _context(self, pos) -> None:
        if it := self.view.itemAt(pos):
            if not it.isSelected() and not it.data(NAME, KEY).startswith("@"):
                self.doc.select([it.data(NAME, KEY)])
                it = self.row(it.data(NAME, KEY))
            self.menu(it).popup(self.view.viewport().mapToGlobal(pos))
