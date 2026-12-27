"""Leiste über dem Plan: Geschoss wählen, anlegen, übrige ein- und ausblenden."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QHBoxLayout, QMenu, QMessageBox, QWidget

from .. import floors
from .doc import Doc
from .widgets import button, label


class FloorBar(QWidget):
    others_toggled = Signal(bool)

    def __init__(self, doc: Doc):
        super().__init__()
        self.doc = doc
        self.setObjectName("floors")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 5, 12, 5)
        row.setSpacing(6)
        row.addWidget(label("Geschoss", "muted"))
        self.chips = QHBoxLayout()
        self.chips.setSpacing(6)
        row.addLayout(self.chips)
        self.add = button("+ Geschoss", self._menu)
        self.add.setProperty("link", True)
        self.add.setToolTip("Innenraum, Etage, Balkon oder Dach auf demselben Plan anlegen")
        row.addWidget(self.add)
        row.addStretch()
        self.others = QCheckBox("Andere Geschosse zeigen")
        self.others.setChecked(True)
        self.others.toggled.connect(self.others_toggled)
        row.addWidget(self.others)
        self.group = QButtonGroup(self)
        self.buttons: dict = {}
        self._state = None
        doc.changed.connect(self.sync)
        doc.replaced.connect(self.sync)
        doc.floor_changed.connect(self.sync)
        self.sync()

    def sync(self):
        s = self.doc.sheet
        self.setVisible(s is not None)
        if not s:
            return
        items = [("", s.ground)] + [(f.id, f.name) for f in s.floors]
        if items != self._state:
            self._state = items
            for b in self.buttons.values():
                self.group.removeButton(b)
                self.chips.removeWidget(b)
                b.hide()
                b.deleteLater()
            self.buttons = {}
            for id_, name in items:
                b = button(name or "Ohne Namen", lambda id_=id_: self.doc.set_floor(id_))
                b.setProperty("chip", True)
                b.setCheckable(True)
                b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda _, id_=id_, b=b: self._context(id_, b))
                self.group.addButton(b)
                self.chips.addWidget(b)
                self.buttons[id_] = b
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
        m.addAction("Eigenschaften", lambda: (self.doc.set_floor(id_), self.doc.select([])))
        if id_:
            m.addAction("Geschoss löschen …", lambda: remove(self, self.doc, id_))
        m.popup(b.mapToGlobal(b.rect().bottomLeft()))


def remove(parent, doc: Doc, id_: str) -> None:
    s = doc.sheet
    n = sum(e.floor == id_ for e in s.elements())
    if n and QMessageBox.question(parent, "Geschoss löschen", f"„{s.floor_name(id_)}“ mit {n} {'Element' if n == 1 else 'Elementen'} löschen? "
                                  "Rückgängig holt alles zurück.") != QMessageBox.StandardButton.Yes:
        return
    doc.remove_floor(id_)
