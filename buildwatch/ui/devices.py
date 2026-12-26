"""Linke Seite: allgemeine Geräte und Axis-Katalog mit gemeinsamer Suche. Dazu der Dialog zum Modellwechsel."""
from __future__ import annotations

import json

from PySide6.QtCore import QMimeData, QRect, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QFont, QIcon, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTabWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import catalog, products
from . import icons
from .widgets import Combo, button, label

MIME = "application/x-buildwatch-device"
ROLE = Qt.ItemDataRole.UserRole
# Beschriftung, Suchwort, Erklärung
CHIPS = [("Außen", "außen", "Für den Außenbereich"), ("Innen", "innen", "Nur für innen"), ("Mit IR", "ir", "Eingebaute Infrarot-Beleuchtung"),
         ("4K", "4k", "3840 × 2160"), ("PTZ", "ptz", "Schwenkt, neigt und zoomt im laufenden Betrieb"),
         ("PTRZ", "ptrz", "Bildausschnitt bei der Montage aus der Ferne einstellen: schwenken, neigen, drehen, meist auch zoomen")]
MORE = [
    ("Bild", [("Weitwinkel", "weitwinkel", "Ab 100° waagerecht"), ("Tele", "tele", "Bis 35° oder enger"),
              ("Motorzoom", "motorzoom", "Brennweite aus der Ferne verstellbar"),
              ("Bildstabilisierung", "bildstabilisierung", "Gegen Schwingungen, etwa am Mast")]),
    ("Erkennung und Licht", [("Kennzeichen", "kennzeichen", "Für AXIS License Plate Verifier oder Kennzeichenerfassung geeignet"),
                             ("Weißlicht", "weisslicht", "Eingebautes weißes Licht für Farbe bei Nacht"),
                             ("Radar", "radar", "Kamera und Radar in einem Gerät"),
                             ("KI im Gerät", "ki", "Recheneinheit für lernende Verfahren (DLPU)")]),
    ("Ton", [("Mikrofon", "mikrofon", "Eingebaut oder als Variante lieferbar"),
             ("Ohne Mikrofon", "ohnemikrofon", "Kein eingebautes Mikrofon und kein Akustiksensor, mindestens in einer Variante")]),
    ("Gehäuse und Einsatz", [("Schlagfest IK10", "ik10", "Gehäuse IK10 oder besser"), ("Frost bis −40 °C", "frost", "Betrieb bis mindestens −40 °C"),
                             ("Edelstahl", "edelstahl", "Für Küste, Lebensmittel und Industrie"),
                             ("Fahrzeug", "fahrzeug", "Für Busse und Bahnen")]),
]
LIMITS = [("Auflösung", "min_mp", [("beliebig", 0), ("ab 4 MP", 4), ("ab 5 MP", 5), ("ab 8 MP", 8), ("ab 12 MP", 12)]),
          ("IR-Reichweite", "min_ir", [("beliebig", 0), ("ab 20 m", 20), ("ab 30 m", 30), ("ab 40 m", 40), ("ab 50 m", 50), ("ab 100 m", 100)]),
          ("PoE", "max_poe", [("beliebig", 0), ("bis Klasse 3 (12,95 W)", 3), ("bis Klasse 4 (25,5 W)", 4)])]
EITHER = [{"außen", "innen"}, {"mikrofon", "ohnemikrofon"}]  # schließen einander aus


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
    if p.traits.remote in ("ptrz", "ptr"):
        out.append("PTRZ")
    if p.heads > 1:
        out[1] = f"{p.heads} × {out[1]}"
    if long:
        out[0] = products.FORMS[p.form]
        out[1] = f"{f'{p.heads} × ' if p.heads > 1 else ''}{w} × {h}"
        out += ["außen" if p.outdoor else "innen", f"PoE-Klasse {p.poe_class}"]
    return ", ".join(out)


def details(p: products.Product) -> str:
    """Merkmale für den Hinweis: Montage, Gehäuse, Ton, Erkennung."""
    t = p.traits
    out = [{"ptrz": "PTRZ: Ausrichten und Zoom aus der Ferne", "ptr": "PTRZ ohne Zoom: Ausrichten aus der Ferne",
            "pt": "Schwenken und Neigen aus der Ferne"}.get(t.remote), "Motorzoom" if t.motor_zoom else None,
           ", ".join([*t.ip, *([f"IK{t.ik:02d}"] if t.ik else [])]) or None,
           f"{t.temp[0]} bis {t.temp[1]} °C".replace("-", "−") if t.temp else None,
           {"ja": "Mikrofon eingebaut", "optional": "Mikrofon als Variante", "akustik": "Akustiksensor"}.get(t.mic)]
    names = {"kennzeichen": "Kennzeichen", "radar": "Radar", "weisslicht": "Weißlicht", "edelstahl": "Edelstahl",
             "fahrzeug": "für Fahrzeuge", "eis": "Bildstabilisierung", "ki": "KI im Gerät"}
    return "\n".join([v for v in out if v] + ([", ".join(names[f] for f in names if f in t.flags)] if t.flags else []))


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
        for i, (name, word, tip) in enumerate(CHIPS):
            grid.addWidget(self._make_chip(name, word, tip), i // columns, i % columns)
        self.limits: dict[str, Combo] = {}
        self.more = self._more_filters()
        self.more_btn = QPushButton("Weitere Filter")
        self.more_btn.setAutoDefault(False)
        self.more_btn.setProperty("chip", True)
        self.more_btn.clicked.connect(self._show_more)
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
        box.addWidget(self.more_btn)
        box.addLayout(head)
        box.addWidget(self.list, 1)
        box.addWidget(self.none, 1)
        self.fill()

    def _make_chip(self, name: str, word: str, tip: str) -> QPushButton:
        b = QPushButton(name, checkable=True)
        b.setProperty("chip", True)
        b.setAutoDefault(False)
        b.setToolTip(tip)
        b.toggled.connect(lambda on: self._chip(word, on))
        self.chips[word] = b
        return b

    def _more_filters(self) -> QFrame:
        """Aufklappfläche neben der Liste. Sie bleibt offen, während die Treffer mitlaufen."""
        w = QFrame(self, Qt.WindowType.Popup)
        w.setObjectName("popup")
        box = QVBoxLayout(w)
        box.setContentsMargins(16, 12, 16, 16)
        box.setSpacing(8)
        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setColumnStretch(1, 1)
        for r, (title, key, options) in enumerate(LIMITS):
            c = Combo()
            c.setAccessibleName(title)
            for name, value in options:
                c.addItem(name, value)
            c.currentIndexChanged.connect(lambda _: self.fill())
            self.limits[key] = c
            form.addWidget(label(title), r, 0)
            form.addWidget(c, r, 1)
        box.addLayout(form)
        for title, chips in MORE:
            box.addWidget(label(title, "section"))
            grid = QGridLayout()
            grid.setSpacing(4)
            for i, chip in enumerate(chips):
                grid.addWidget(self._make_chip(*chip), i // 2, i % 2)
            box.addLayout(grid)
        self.more_count = label("", "muted")
        box.addSpacing(4)
        box.addWidget(self.more_count)
        w.setFixedWidth(320)
        return w

    def _show_more(self):
        self.more.adjustSize()
        at = self.more_btn.mapToGlobal(self.more_btn.rect().topRight())
        area = self.screen().availableGeometry()
        x = min(at.x() + 12, area.right() - self.more.width())
        y = max(min(at.y() - 40, area.bottom() - self.more.height()), area.top())
        self.more.move(x, y)
        self.more.show()

    def _chip(self, word: str, on: bool):
        for pair in EITHER:
            if on and word in pair:
                other = self.chips[next(iter(pair - {word}))]
                other.blockSignals(True)
                other.setChecked(False)
                other.blockSignals(False)
        self.fill()

    def clear(self):
        for w in (self.form, *self.limits.values(), *self.chips.values()):
            w.blockSignals(True)
            w.setChecked(False) if isinstance(w, QPushButton) else w.setCurrentIndex(0)
            w.blockSignals(False)
        self.text = ""
        self.fill()
        self.reset.emit()

    def _hits(self, words) -> list:
        form = self.form.currentData()
        limits = {k: c.currentData() for k, c in self.limits.items()}
        return [p for p in products.search(" ".join([self.text, *words]), **limits) if not form or p.form == form]

    def _update_chips(self, words: list[str], hits: list):
        """Filter ohne Treffer sperren, damit niemand in eine leere Liste läuft."""
        for w, b in self.chips.items():
            if b.isChecked():
                b.setEnabled(True)
                continue
            other = next((pair - {w} for pair in EITHER if w in pair), set())
            keep = [v for v in words if v not in other]
            base = hits if len(keep) == len(words) else self._hits(keep)
            b.setEnabled(any(products.fits(p, w) for p in base))
        first = {w for _, w, _ in CHIPS}
        n = sum(w not in first for w in words) + sum(c.currentIndex() > 0 for c in self.limits.values())
        self.more_btn.setText(f"Weitere Filter ({n})" if n else "Weitere Filter")
        self.more_btn.setProperty("active", bool(n))
        self.more_btn.style().unpolish(self.more_btn)
        self.more_btn.style().polish(self.more_btn)

    def set_text(self, text: str) -> int:
        self.text = text
        return self.fill()

    def fill(self) -> int:
        current = self.product()
        words = [w for w, b in self.chips.items() if b.isChecked()]
        hits = self._hits(words)
        self._update_chips(words, hits)
        self.list.clear()
        for p in hits:
            it = QListWidgetItem(icons.device_icon(p.type_key), p.name)
            it.setData(ROLE, p)
            it.setToolTip(f"{p.name}\n{facts(p, True)}\n{details(p)}")
            self.list.addItem(it)
            if p == current:
                self.list.setCurrentItem(it)
        self.count.setText("1 Modell" if len(hits) == 1 else f"{len(hits)} Modelle")
        self.more_count.setText(self.count.text())
        self.clear_btn.setVisible(bool(words or self.text or any(c.currentIndex() for c in (self.form, *self.limits.values()))))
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
