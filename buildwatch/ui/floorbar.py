"""Leiste über dem Plan: Geschoss wählen, anlegen, übrige ein- und ausblenden."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QHBoxLayout, QMenu, QMessageBox, QSizePolicy, QWidget

from .. import floors
from ..model import floors_of
from .doc import Doc
from .widgets import Trimmed, button, keep_space, label


class _Cells(QWidget):
    """Gleich breite Zellen. Ein neues Geschoss kommt rechts dazu, die übrigen bleiben stehen, solange Platz ist."""
    WIDE, GAP, HIGH = 112, 8, 24

    def __init__(self):
        super().__init__()
        self.items: list[QWidget] = []
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(self.HIGH)

    def fill(self, items: list[QWidget]):
        for b in self.items:
            b.hide()
            b.deleteLater()
        self.items = items
        for b in items:
            b.setParent(self)
            b.show()
        self._place()

    def _place(self):
        n = max(len(self.items), 1)
        w = min(self.WIDE, max((self.width() + self.GAP) // n - self.GAP, 16))
        for i, b in enumerate(self.items):
            b.setGeometry(i * (w + self.GAP), 0, w, self.HIGH)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()


class FloorBar(QWidget):
    others_toggled = Signal(bool)

    def __init__(self, doc: Doc):
        super().__init__()
        self.doc = doc
        self.setObjectName("floors")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(8)
        self.setFixedHeight(40)
        self.title = label("Geschoss", "muted")
        row.addWidget(self.title)
        self.chips = _Cells()
        row.addWidget(self.chips, 1)
        self.add = button("+ Geschoss", self._menu)
        self.add.setProperty("link", True)
        self.add.setToolTip("Innenraum, Etage, Balkon oder Dach auf demselben Plan anlegen")
        self.others = QCheckBox("Andere zeigen")
        self.others.setToolTip("Geräte und Wände der anderen Geschosse blass mitzeichnen")
        keep_space(self.others)
        self.others.setChecked(True)
        self.others.toggled.connect(self.others_toggled)
        row.addWidget(self.others)
        row.addWidget(self.add)
        self.group = QButtonGroup(self)
        self.buttons: dict = {}
        self._state = None
        doc.changed.connect(self.sync)
        doc.replaced.connect(self.sync)
        doc.floor_changed.connect(self.sync)
        self.sync()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.title.setVisible(e.size().width() >= 340)  # im schmalsten Fenster braucht der Knopf den Platz

    def sync(self):
        s = self.doc.sheet
        self.setEnabled(s is not None)  # die Leiste behält ihren Platz auch ohne Plan
        if not s:
            self.chips.fill([])
            self.buttons, self._state = {}, None
            self.others.hide()
            return
        items = [("", s.ground)] + [(f.id, f.name) for f in s.floors]
        if items != self._state:
            self._state = items
            for b in self.buttons.values():
                self.group.removeButton(b)
            self.buttons = {}
            for id_, name in items:
                b = Trimmed(name or "Ohne Namen", lambda id_=id_: self.doc.set_floor(id_))
                b.setToolTip(name)
                b.setProperty("chip", True)
                b.setCheckable(True)
                b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda _, id_=id_, b=b: self._context(id_, b))
                self.group.addButton(b)
                self.buttons[id_] = b
            self.chips.fill(list(self.buttons.values()))
        self.buttons[self.doc.floor].setChecked(True)
        self.others.setVisible(bool(s.floors))

    def preset_menu(self) -> QMenu:
        m = QMenu(self)
        for name, base, indoor in floors.PRESETS:
            m.addAction(name, lambda name=name, base=base, indoor=indoor: self.doc.add_floor(name, base, indoor))
        m.addSeparator()
        m.addAction("Eigenes Geschoss", lambda: self.doc.add_floor("Geschoss", 0.0, True))
        return m

    def _menu(self):
        self.preset_menu().popup(self.add.mapToGlobal(self.add.rect().bottomLeft()))

    def _context(self, id_, b):
        m = QMenu(self)
        actions(m, self, self.doc, id_)
        m.popup(b.mapToGlobal(b.rect().bottomLeft()))


def actions(m: QMenu, parent, doc: Doc, id_: str) -> None:
    """Was sich mit einem Geschoss tun lässt, für diese Leiste und den Baum der Ebenen."""
    fs = [f.id for f in doc.sheet.floors]
    m.addAction("Eigenschaften", lambda: (doc.set_floor(id_), doc.select([]), parent.window().show_properties()))
    m.addSeparator()
    m.addAction("Nach vorn", lambda: doc.move_floor(id_, -1)).setEnabled(id_ in fs[1:])
    m.addAction("Nach hinten", lambda: doc.move_floor(id_, 1)).setEnabled(id_ in fs[:-1])
    m.addAction("Alle nach Höhe ordnen", doc.sort_floors).setEnabled(len(fs) > 1)
    m.addSeparator()
    m.addAction("Geschoss löschen …", lambda: remove(parent, doc, id_)).setEnabled(id_ in fs)


def remove(parent, doc: Doc, id_: str) -> None:
    s = doc.sheet
    if len(doc.free(own := [e for e in s.elements() if floors_of(e) == [id_]])) < len(own):
        return
    n = sum(floors_of(e) == [id_] for e in s.elements())
    if n and QMessageBox.question(parent, "Geschoss löschen", f"„{s.floor_name(id_)}“ mit {n} {'Element' if n == 1 else 'Elementen'} löschen? "
                                  "Rückgängig holt alles zurück.") != QMessageBox.StandardButton.Yes:
        return
    doc.remove_floor(id_)
