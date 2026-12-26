"""Linke Seite: allgemeine Geräte und Axis-Katalog mit gemeinsamer Suche. Dazu der Dialog zum Modellwechsel."""
from __future__ import annotations

import json

from PySide6.QtCore import QMimeData, QRect, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QFont, QIcon, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTabWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import catalog, products
from . import icons
from .widgets import Combo, button, label

MIME = "application/x-buildwatch-device"
ROLE = Qt.ItemDataRole.UserRole
CHIPS = [("Außen", "außen"), ("Innen", "innen"), ("Mit IR", "ir"), ("4K", "4k"), ("Weitwinkel", "weitwinkel"), ("Tele", "tele")]


def start_drag(source: QWidget, key: str, template: dict, icon) -> None:
    m = QMimeData()
    m.setData(MIME, json.dumps({"type": key, "template": template}).encode())
    d = QDrag(source)
    d.setMimeData(m)
    d.setPixmap(icon.pixmap(32, 32))
    d.setHotSpot(d.pixmap().rect().center())
    d.exec(Qt.DropAction.CopyAction)


class Palette(QTreeWidget):
    """Eigene Vorlagen und allgemeine Geräte aller Gewerke."""
    chosen = Signal(str, dict)

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setIndentation(12)
        self.setDragEnabled(True)
        self.setIconSize(QSize(24, 24))
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setAccessibleName("Allgemeine Geräte")
        self.itemClicked.connect(self._pick)
        self.itemActivated.connect(self._pick)

    def fill(self, templates: list[dict], text: str = "") -> int:
        """Baut die Liste neu und liefert die Zahl der Treffer."""
        self.clear()
        words = text.lower().split()
        count = 0

        def group(title, entries, open_):
            nonlocal count
            entries = [e for e in entries if all(w in f"{e[0]} {title}".lower() for w in words)]
            count += len(entries)
            if not entries:
                return
            g = QTreeWidgetItem([title])
            g.setFlags(Qt.ItemFlag.ItemIsEnabled)
            f = g.font(0)
            f.setWeight(QFont.Weight.DemiBold)
            g.setFont(0, f)
            self.addTopLevelItem(g)
            for name, key, tpl in entries:
                it = QTreeWidgetItem([name])
                it.setIcon(0, icons.device_icon(key))
                it.setData(0, ROLE, (key, tpl))
                it.setToolTip(0, name)
                g.addChild(it)
            g.setExpanded(open_ or bool(words))
        group("Eigene Vorlagen", [(t["name"], t["type"], t["werte"]) for t in templates], True)
        for key, title in catalog.GROUPS.items():
            group(title, [(t.label, t.key, {}) for t in catalog.TYPES.values() if t.group == key], key in ("video", "net"))
        return count

    def _pick(self, item, _=0):
        v = item.data(0, ROLE)
        if v:
            self.chosen.emit(v[0], v[1])
        elif item.childCount():
            item.setExpanded(not item.isExpanded())

    def startDrag(self, _):
        it = self.currentItem()
        v = it and it.data(0, ROLE)
        if v:
            start_drag(self, v[0], v[1], it.icon(0))


def facts(p: products.Product, long: bool = False) -> str:
    """Eckdaten in einer Zeile, das Wichtigste zuerst."""
    w, h = p.res
    a, b = p.hfov
    out = [products.FORMS[p.form].split(" ")[0], "4K" if p.res == (3840, 2160) else f"{round(w * h / 1e6)} MP",
           f"{a:.0f}°" if a == b else f"{a:.0f}–{b:.0f}°"]
    if p.ir != 0:
        out.append(f"IR {p.ir:g} m" if p.ir else "IR")
    if p.heads > 1:
        out[1] = f"{p.heads} × {out[1]}"
    if long:
        out[0] = products.FORMS[p.form]
        out[1] = f"{f'{p.heads} × ' if p.heads > 1 else ''}{w} × {h}"
        out += ["außen" if p.outdoor else "innen", f"PoE-Klasse {p.poe_class}"]
    return ", ".join(out)


class _Row(QStyledItemDelegate):
    """Zwei Zeilen: Modell, darunter die Eckdaten."""

    def sizeHint(self, o, i):
        return QSize(120, 46)

    def paint(self, p, o, i):
        o = QStyleOptionViewItem(o)
        self.initStyleOption(o, i)
        prod, icon = i.data(ROLE), i.data(Qt.ItemDataRole.DecorationRole)
        o.text, o.icon = "", QIcon()
        o.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, o, p, o.widget)
        r = o.rect.adjusted(10, 4, -8, -4)
        icon.paint(p, QRect(r.left(), r.center().y() - 12, 24, 24))
        r.setLeft(r.left() + 34)
        f = QFont(o.font)
        f.setWeight(QFont.Weight.DemiBold)
        half = r.height() // 2
        for text, font, role, top in ((prod.name.removeprefix("Axis "), f, QPalette.ColorRole.Text, 0),
                                      (facts(prod, r.width() > 380), o.font, QPalette.ColorRole.PlaceholderText, half)):
            p.setFont(font)
            p.setPen(o.palette.color(role))
            line = QRect(r.left(), r.top() + top, r.width(), half)
            p.drawText(line, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, line.width()))


class _List(QListWidget):
    def startDrag(self, _):
        if it := self.currentItem():
            p = it.data(ROLE)
            start_drag(self, p.type_key, {"katalog": p.name}, it.icon())


class CatalogView(QWidget):
    """Herstellerkatalog mit Bauform, Schnellfiltern und Trefferliste."""
    picked = Signal(object)
    reset = Signal()

    def __init__(self, columns: int = 3):
        super().__init__()
        self.text = ""
        self.form = Combo()
        self.form.setAccessibleName("Bauform")
        self.form.addItem("Alle Bauformen", "")
        for k, v in products.FORMS.items():
            self.form.addItem(v, k)
        self.form.currentIndexChanged.connect(lambda _: self.fill())
        self.chips: dict[str, QPushButton] = {}
        grid = QGridLayout()
        grid.setSpacing(4)
        for i, (name, word) in enumerate(CHIPS):
            b = QPushButton(name, checkable=True)
            b.setProperty("chip", True)
            b.setAutoDefault(False)
            b.toggled.connect(lambda on, w=word: self._chip(w, on))
            self.chips[word] = b
            grid.addWidget(b, i // columns, i % columns)
        self.count = label("", "muted")
        self.clear_btn = button("Zurücksetzen", self.clear)
        self.clear_btn.setProperty("link", True)
        self.clear_btn.setAutoDefault(False)
        head = QHBoxLayout()
        head.addWidget(self.count, 1)
        head.addWidget(self.clear_btn)
        self.none = label("Kein Modell passt. Möglich sind Modell, Bauform und Schlagwörter wie "
                          "„4K“, „außen“, „IR“, „8 MP“, „schwenkbar“ oder „Vandalismus“.", "muted", True)
        self.none.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.list = _List()
        self.list.setItemDelegate(_Row(self.list))
        self.list.setUniformItemSizes(True)
        self.list.setDragEnabled(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setAccessibleName("Axis-Modelle")
        self.list.itemClicked.connect(lambda i: self.picked.emit(i.data(ROLE)))
        self.list.itemActivated.connect(lambda i: self.picked.emit(i.data(ROLE)))
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 8, 0, 0)
        box.setSpacing(8)
        box.addWidget(self.form)
        box.addLayout(grid)
        box.addLayout(head)
        box.addWidget(self.list, 1)
        box.addWidget(self.none, 1)
        self.fill()

    def _chip(self, word: str, on: bool):
        other = {"außen": "innen", "innen": "außen", "weitwinkel": "tele", "tele": "weitwinkel"}.get(word)
        if on and other and self.chips[other].isChecked():
            self.chips[other].blockSignals(True)
            self.chips[other].setChecked(False)
            self.chips[other].blockSignals(False)
        self.fill()

    def clear(self):
        for w in (self.form, *self.chips.values()):
            w.blockSignals(True)
            w.setCurrentIndex(0) if w is self.form else w.setChecked(False)
            w.blockSignals(False)
        self.text = ""
        self.fill()
        self.reset.emit()

    def set_text(self, text: str) -> int:
        self.text = text
        return self.fill()

    def fill(self) -> int:
        current = self.product()
        words = [w for w, b in self.chips.items() if b.isChecked()]
        form = self.form.currentData()
        hits = [p for p in products.search(" ".join([self.text, *words])) if not form or p.form == form]
        self.list.clear()
        for p in hits:
            it = QListWidgetItem(icons.device_icon(p.type_key), p.name)
            it.setData(ROLE, p)
            it.setToolTip(f"{p.name}\n{facts(p, True)}")
            self.list.addItem(it)
            if p == current:
                self.list.setCurrentItem(it)
        self.count.setText("1 Modell" if len(hits) == 1 else f"{len(hits)} Modelle")
        self.clear_btn.setVisible(bool(words or form or self.text))
        self.list.setVisible(bool(hits))
        self.none.setVisible(not hits)
        return len(hits)

    def select(self, name: str = ""):
        """Modell markieren, sonst das erste."""
        rows = range(self.list.count())
        i = next((r for r in rows if self.list.item(r).data(ROLE).name == name), 0)
        self.list.setCurrentRow(i)
        self.list.scrollToItem(self.list.currentItem(), QAbstractItemView.ScrollHint.PositionAtCenter)

    def product(self) -> products.Product | None:
        it = self.list.currentItem()
        return it.data(ROLE) if it else None


class DevicePanel(QWidget):
    chosen = Signal(str, dict)

    def __init__(self, templates: list[dict]):
        super().__init__()
        self.setObjectName("side")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.templates = templates
        self.search = QLineEdit(placeholderText="Suchen, z. B. Dome 4K außen", clearButtonEnabled=True)
        self.search.setAccessibleName("Geräte und Katalog durchsuchen")
        self.palette = Palette()
        self.catalog = CatalogView()
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.addTab(self.palette, "Allgemein")
        self.tabs.addTab(self.catalog, "Axis-Katalog")
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 12, 8, 4)
        box.setSpacing(4)
        box.addWidget(self.search)
        box.addWidget(self.tabs, 1)
        self.search.textChanged.connect(self.find)
        self.catalog.reset.connect(self.search.clear)
        self.palette.chosen.connect(self.chosen)
        self.catalog.picked.connect(lambda p: self.chosen.emit(p.type_key, {"katalog": p.name}))
        self.palette.fill(templates)

    def find(self, text: str = "") -> None:
        a = self.palette.fill(self.templates, text)
        b = self.catalog.set_text(text)
        found = bool(text.strip())
        self.tabs.setTabText(0, f"Allgemein ({a})" if found else "Allgemein")
        self.tabs.setTabText(1, f"Axis-Katalog ({b})" if found else "Axis-Katalog")
        if found and bool(a) != bool(b):  # zeigen, wo es Treffer gibt
            self.tabs.setCurrentIndex(0 if a else 1)

    def set_templates(self, templates: list[dict]) -> None:
        self.templates = templates
        self.find(self.search.text())


class ProductDialog(QDialog):
    def __init__(self, parent, current: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Axis-Modell wählen")
        self.resize(640, 660)
        self.search = QLineEdit(placeholderText="Modell oder Schlagwort, z. B. P32, Kuppel, 4K, außen, Vandalismus", clearButtonEnabled=True)
        self.search.setAccessibleName("Axis-Katalog durchsuchen")
        self.view = CatalogView(len(CHIPS))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok = bb.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText("Modell übernehmen")
        self.ok.setProperty("primary", True)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.view.list.itemDoubleClicked.connect(lambda _: self.accept())
        self.view.list.currentItemChanged.connect(lambda i, _: self.ok.setEnabled(i is not None))
        self.view.reset.connect(self.search.clear)
        self.search.textChanged.connect(self._find)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        box.addWidget(self.search)
        box.addWidget(self.view, 1)
        box.addWidget(label("Daten: Axis-Produktvergleichstabellen DACH, Q4 2026. Vor der Bestellung im Datenblatt prüfen.", "muted", True))
        box.addWidget(bb)
        self.view.select(current)

    def _find(self, text: str):
        if self.view.set_text(text) and not self.view.product():
            self.view.select()

    def product(self):
        return self.view.product()
