"""Linke Seite: allgemeine Geräte und Herstellerkataloge mit gemeinsamer Suche. Dazu die Dialoge zur Modellwahl."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHBoxLayout, QLineEdit, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from .. import alarm, catalog, hardware, products
from . import icons, theme
from .catalogview import CatalogView, facts  # noqa: F401
from .filterlist import ROLE, start_drag
from .makerview import AXIS, side_catalogs, type_catalogs
from .widgets import Grip, Slot, Tabs, button, fixed_scroll, keep_space, label


def used_models(project) -> list[tuple[str, str, dict]]:
    """Jedes Katalogmodell des Projekts einmal: Name, Geräteart und Werte für ein weiteres Gerät."""
    out = {}
    for d in project.devices():
        if not d.product or (d.product, d.type) in out:
            continue
        if products.find(d.product):
            out[d.product, d.type] = {"katalog": d.product}
        elif m := alarm.find(d.product):
            out[d.product, d.type] = m.template
        elif h := hardware.find(d.product):
            out[d.product, d.type] = hardware.template(h)
    return [(name, key, tpl) for (name, key), tpl in sorted(out.items())]


class Palette(QTreeWidget):
    """Eigene Vorlagen und allgemeine Geräte aller Gewerke. Die Modelle der Hersteller stehen in den Katalogen."""
    chosen = Signal(str, dict)

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setIndentation(12)
        self.setDragEnabled(True)
        self.setIconSize(QSize(24, 24))
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setAccessibleName("Allgemeine Geräte")
        self._open: dict[str, bool] = {}  # auf- oder zugeklappte Gruppen, bleibt beim Neuaufbau
        self.itemClicked.connect(self._pick)
        self.itemActivated.connect(self._pick)

    def fill(self, templates: list[dict], text: str = "", used: list[tuple] = ()) -> int:
        """Baut die Liste neu und liefert die Zahl der Treffer. `used`: Modelle des Projekts als (Name, Art, Werte)."""
        if not self._found:  # beim Suchen klappt alles auf, das zählt nicht
            self._open |= {g.text(0): g.isExpanded() for g in map(self.topLevelItem, range(self.topLevelItemCount()))}
        at = self.verticalScrollBar().value()
        self.clear()
        words = text.lower().split()
        self._found = bool(words)
        count = 0

        def group(title, entries, open_):
            nonlocal count
            hits = []
            for name, key, tpl in entries:
                if all(w in f"{name} {title}".lower() for w in words):
                    hits.append((name, key, tpl))
            if not hits:
                return
            count += len(hits)
            g = QTreeWidgetItem([title])
            g.setFlags(Qt.ItemFlag.ItemIsEnabled)
            f = g.font(0)
            f.setWeight(QFont.Weight.DemiBold)
            g.setFont(0, f)
            self.addTopLevelItem(g)
            for name, key, tpl in hits:
                it = QTreeWidgetItem([name])
                it.setIcon(0, icons.device_icon(key))
                it.setData(0, ROLE, (key, tpl))
                it.setToolTip(0, name)
                g.addChild(it)
            g.setExpanded(self._open.get(title, open_) or bool(words))
        group("Im Projekt verwendet", used, True)
        group("Eigene Vorlagen", [(t["name"], t["type"], t["werte"]) for t in templates], True)
        for key, title in catalog.GROUPS.items():
            group(title, [(t.label, t.key, {}) for t in catalog.TYPES.values() if t.group == key], key in ("video", "net"))
        self.verticalScrollBar().setValue(at)
        return count

    _found = False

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
    KEY = "ansicht/katalogbreite"
    PLAN = 320  # so viel Breite behält der Plan mindestens

    def __init__(self, templates: list[dict]):
        super().__init__()
        self.setObjectName("side")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.templates = templates
        self.used: list[tuple[str, str, dict]] = []
        self.search = QLineEdit(placeholderText="Suchen, z. B. Dome 4K, BUS-1", clearButtonEnabled=True)
        self.search.setAccessibleName("Geräte und Kataloge durchsuchen")
        self.palette = Palette()
        self.catalogs = side_catalogs()
        self.catalog = self.catalogs.views[AXIS]
        self.tabs = QTabWidget()
        self.tabs.setTabBar(Tabs(" (00)", " (000)"))  # die Trefferzahl darf die Reiter nicht verschieben
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabBar().setAccessibleName("Geräte und Kataloge")
        fixed_scroll(self.palette)
        self.tabs.addTab(self.palette, "Allgemein")
        self.tabs.addTab(self.catalogs, "Kataloge")
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 12, Grip.WIDTH, 4)
        box.setSpacing(4)
        box.addWidget(self.search)
        box.addWidget(self.tabs, 1)
        self.search.textChanged.connect(self.find)
        self.catalogs.reset.connect(self.search.clear)
        self.palette.chosen.connect(self.chosen)
        self.catalogs.picked.connect(lambda p: self.chosen.emit(p.type_key, self.catalogs.view.template(p)))
        self.palette.fill(templates)
        try:
            self.wanted = int(QSettings().value(self.KEY, theme.LEFT_W))
        except (ValueError, TypeError):
            self.wanted = theme.LEFT_W
        self.grip = Grip(self, "Breite der Geräteleiste", theme.LEFT_W)
        self.grip.asked.connect(self.set_width)
        self.grip.done.connect(lambda: QSettings().setValue(self.KEY, self.wanted))

    # --- Breite ---
    def widest(self) -> int:
        """Größte Breite, bei der rechts davon noch Platz für Plan und Eigenschaften bleibt."""
        return max(self.window().width() - theme.RIGHT_W - self.PLAN, theme.LEFT_W) if self.window() is not self else 10000

    def set_width(self, width: int):
        self.wanted = min(max(width, theme.LEFT_MIN), self.widest())
        self.fit_width()

    def fit_width(self):
        """Gewünschte Breite, in kleinen Fenstern so viel davon, wie geht. Der Wunsch bleibt für größere Fenster erhalten."""
        self.setFixedWidth(max(min(self.wanted, self.widest()), theme.LEFT_MIN))
        self.grip.setAccessibleDescription(f"{self.width()} Pixel. {Grip.HOW}")

    def follow(self, window: QWidget):
        """Mit der Größe des Fensters `window` mitgehen."""
        window.installEventFilter(self)
        self.fit_width()

    def eventFilter(self, o, e):
        if e.type() == QEvent.Type.Resize and o is self.window():
            self.fit_width()
        return False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.grip.setGeometry(self.width() - Grip.WIDTH, 0, Grip.WIDTH, self.height())
        self.grip.raise_()

    # --- Suche ---
    def show_catalog(self, maker: str):
        self.tabs.setCurrentWidget(self.catalogs)
        self.catalogs.show_maker(maker)

    def find(self, text: str = "") -> None:
        a = self.palette.fill(self.templates, text, self.used)
        b = self.catalogs.set_text(text)
        found = bool(text.strip())
        self.tabs.setTabText(0, f"Allgemein ({a})" if found else "Allgemein")
        self.tabs.setTabText(1, f"Kataloge ({b})" if found else "Kataloge")
        if found and bool(a) != bool(b):  # zeigen, wo es Treffer gibt
            self.tabs.setCurrentIndex(0 if a else 1)

    def show_used(self, project) -> None:
        """Modelle, die das Projekt schon verwendet, stehen oben griffbereit."""
        if (now := used_models(project)) != self.used:
            self.used = now
            a = self.palette.fill(self.templates, self.search.text(), now)
            if self.search.text().strip():
                self.tabs.setTabText(0, f"Allgemein ({a})")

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


class MakerDialog(QDialog):
    """Modell für ein Gerät der Brand- oder Einbruchmeldetechnik, nur aus derselben Bauart."""

    def __init__(self, parent, type_key: str, current: str = ""):
        super().__init__(parent)
        self.setWindowTitle(f"Modell wählen: {catalog.get(type_key).label}")
        self.resize(1040, 760)
        self.search = QLineEdit(placeholderText="Modell, Artikelnummer, VdS-Nummer oder Schlagwort", clearButtonEnabled=True)
        self.search.setAccessibleName("Kataloge durchsuchen")
        self.catalogs = type_catalogs(type_key)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok = bb.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText("Modell übernehmen")
        self.ok.setProperty("primary", True)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        for v in self.catalogs.views.values():
            v.list.itemDoubleClicked.connect(lambda _: self.accept())
            v.list.currentItemChanged.connect(lambda *_: self._sync())
        self.catalogs.stack.currentChanged.connect(lambda _: self._sync())
        self.catalogs.reset.connect(self.search.clear)
        self.search.textChanged.connect(self._find)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        box.addWidget(self.search)
        box.addWidget(self.catalogs, 1)
        box.addWidget(label("Lieferbarkeit und Anerkennung vor der Bestellung beim Hersteller prüfen.", "muted", True))
        box.addWidget(bb)
        if m := alarm.find(current):
            if m.maker in self.catalogs.views and m.type_key == type_key:
                self.catalogs.show_maker(m.maker)
                self.catalogs.view.select(current)
        self._sync()

    def _find(self, text: str):
        if self.catalogs.set_text(text) and not self.product():
            self.catalogs.view.select()

    def _sync(self):
        self.ok.setEnabled(self.product() is not None)

    def product(self):
        return self.catalogs.view.product()
