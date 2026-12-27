"""Linke Seite: allgemeine Geräte und Axis-Katalog mit gemeinsamer Suche. Dazu der Dialog zum Modellwechsel."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHBoxLayout, QLineEdit, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from .. import alarm, catalog
from . import icons
from .catalogview import ROLE, CatalogView, facts, start_drag  # noqa: F401
from .widgets import Slot, Tabs, button, fixed_scroll, keep_space, label


class Palette(QTreeWidget):
    """Eigene Vorlagen und allgemeine Geräte aller Gewerke. Unter Brand und Einbruch stehen je Bauart die Modelle der Hersteller."""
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
            hits = []
            for name, key, tpl in entries:
                own = all(w in f"{name} {title}".lower() for w in words)
                found = [] if tpl else [m for m in alarm.models(key) if own or alarm.fits(m, words)]
                if own or found:
                    hits.append((name, key, tpl, found, own))
                    count += own + (len(found) if words else 0)
            if not hits:
                return
            g = QTreeWidgetItem([title])
            g.setFlags(Qt.ItemFlag.ItemIsEnabled)
            f = g.font(0)
            f.setWeight(QFont.Weight.DemiBold)
            g.setFont(0, f)
            self.addTopLevelItem(g)
            for name, key, tpl, found, own in hits:
                it = QTreeWidgetItem([name])
                it.setIcon(0, icons.device_icon(key))
                it.setData(0, ROLE, (key, tpl))
                it.setToolTip(0, name + (f"\n{len(found)} Modelle zum Aufklappen" if len(found) > 1 else "\n1 Modell zum Aufklappen" if found else ""))
                g.addChild(it)
                for m in found:
                    sub = QTreeWidgetItem([f"{m.model}, {m.maker}"])  # das Modell vorn, sonst schneidet die schmale Spalte es ab
                    sub.setData(0, ROLE, (key, m.template))
                    sub.setToolTip(0, "\n".join(t for t in (m.name, m.text, m.facts) if t))
                    it.addChild(sub)
                it.setExpanded(bool(words) and not own)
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
        self.tabs.setTabBar(Tabs(" (000)"))  # die Trefferzahl darf die Reiter nicht verschieben
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        fixed_scroll(self.palette)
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
        self.catalog.picked.connect(lambda p: self.chosen.emit(p.type_key, self.catalog.template(p)))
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
    def __init__(self, parent, current: str = "", norm: str = "iec", planned: str = ""):
        """`planned`: im Plan nur grob gesetzte Kameraart, siehe `products.planned_type`."""
        super().__init__(parent)
        self.setWindowTitle("Axis-Modell wählen")
        self.resize(1040, 760)
        self.search = QLineEdit(placeholderText="Modell oder Schlagwort, z. B. P32, Kuppel, 4K, außen, Vandalismus", clearButtonEnabled=True)
        self.search.setAccessibleName("Axis-Katalog durchsuchen")
        self.view = CatalogView("modellwechsel", norm, beside=True)
        self.plan_note = Slot(1, align=Qt.AlignmentFlag.AlignVCenter)  # Zeile steht immer, auch ohne geplante Art
        self.saved_btn = button("Gespeicherte Filter dazunehmen", self._add_saved)
        self.saved_btn.setParent(self)
        self.saved_btn.setProperty("link", True)
        self.saved_btn.setAutoDefault(False)
        keep_space(self.saved_btn)
        self._suggest(planned)
        self.missing = Slot(2, align=Qt.AlignmentFlag.AlignVCenter)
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
        row = QHBoxLayout()
        row.addWidget(self.plan_note, 1)
        row.addWidget(self.saved_btn)
        box.addLayout(row)
        box.addWidget(self.view, 1)
        box.addWidget(label("Daten: Axis-Produktvergleichstabellen DACH, Q4 2026. Vor der Bestellung im Datenblatt prüfen.", "muted", True))
        foot = QHBoxLayout()
        foot.addWidget(self.missing, 1)
        foot.addWidget(bb)
        box.addLayout(foot)
        self.current = current
        self.view.filled.connect(self._note)
        self._note()
        self.view.reset.connect(self._plan_text)
        no_match = bool(planned) and self.view.suggested is None
        if no_match or current and self.missing.text():  # nicht heimlich ein anderes Modell vorschlagen
            self.ok.setEnabled(False)
        elif self.view.list.count():
            self.view.select(current)
        else:
            self.ok.setEnabled(False)

    def _suggest(self, planned: str):
        """Modelle der geplanten Art vorschlagen und sagen, was mit den gespeicherten Filtern ist."""
        self.planned = catalog.get(planned).label if planned else ""
        if planned:
            self.view.suggest(planned)
        self._plan_text()

    def _plan_text(self):
        found = self.view.suggested is not None
        saved = found and self.view.has_saved()
        self.plan_note.setText("" if not self.planned else f"Für „{self.planned}“ hat der Katalog keine Modelle." if not found else
                               f"Geplant ist „{self.planned}“." + (" Gespeicherte Filter sind aus." if saved else ""))
        self.saved_btn.setVisible(saved)

    def _add_saved(self):
        self.view.add_saved()
        self.plan_note.setText(f"Geplant ist „{self.planned}“. Gespeicherte Filter sind dazugenommen.")
        self.saved_btn.hide()
        if self.view.list.count() and not self.view.product():
            self.view.select()

    def _note(self):
        """Sagt, warum das bisherige Modell nicht in der Liste steht."""
        rows = range(self.view.list.count())
        gone = bool(self.current) and not self.view.text and all(self.view.list.item(i).data(ROLE).name != self.current for i in rows)
        self.missing.setText(f"{self.current} passt nicht zu den eingestellten Filtern und steht deshalb nicht in der Liste." if gone else "")

    def _find(self, text: str):
        if self.view.set_text(text) and not self.view.product():
            self.view.select()

    def product(self):
        return self.view.product()

    def angle(self) -> float | None:
        return self.view.aim(self.view.product()) if self.view.product() else None
