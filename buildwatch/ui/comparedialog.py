"""Ähnliche Modelle zu einem Katalogmodell anzeigen und nebeneinander vergleichen."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QListWidget, QListWidgetItem,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import alarm, catalog, limits, products
from ..similar import similar
from . import datasheet, icons, theme
from .filterlist import ROLE, TwoLines
from .render import num
from .widgets import Slot, button, fixed_scroll, label

MOST = 3  # so viele Modelle stehen höchstens neben dem Ausgangsmodell
OPEN = "nicht genannt"
Rows = list[tuple[str, list[tuple[str, list[str]]]]]  # Abschnitt, darin Beschriftung und ein Wert je Modell


def _span(v: tuple[float, float], unit: str) -> str:
    a, b = (f"{x:g}".replace(".", ",") for x in v)
    return f"{a}{unit}" if a == b else f"{a} bis {b}{unit}"


def _camera(p: products.Product, norm: str) -> dict[str, dict[str, str]]:
    s, t = p.spec, p.traits
    heads = f"{p.heads} × " if p.heads > 1 else ""
    reach = {}
    for v in reversed(catalog.levels(norm)):
        near, far = (datasheet._far(products.reach(p, v.px_m, a)) for a in p.hfov)
        reach[v.name] = near if p.hfov[0] == p.hfov[1] else f"weit {near}, eng {far}"
    return {
        "Bild": {
            "Bauform": products.FORMS[p.form],
            "Auflösung": f"{heads}{p.res[0]} × {p.res[1]} ({p.megapixels} MP)",
            "Sensor": p.sensor.replace('"', " Zoll").replace(".", ","),
            "Winkel waagerecht": _span(p.hfov, "°"),
            "Winkel senkrecht": _span(s.vfov, "°") if s.vfov else OPEN,
            "Brennweite": _span(p.focal, " mm"),
            "Infrarot": "nein" if p.ir == 0 else "ja, Reichweite nicht genannt" if p.ir is None else f"bis {num(p.ir, 0)} m",
            "Bildrate": f"bis {s.fps} Bilder/s" if s.fps else OPEN,
            "Kompression": ", ".join(s.codecs) or OPEN,
        },
        "Reichweite am Boden": reach,
        "Einstellen": {axis: value for axis, value, _ in limits.abilities(p)}
        | {"Aus der Ferne": {"ptrz": "Ausrichten und Zoom", "ptr": "Ausrichten, ohne Zoom", "pt": "Schwenken und Neigen"}.get(t.remote, "nur Motorzoom" if t.motor_zoom else "nein")},
        "Gerät": {
            "Einsatz": "außen" if p.outdoor else "innen",
            "Schutzart": ", ".join(t.ip) or OPEN,
            "Schlagfestigkeit": f"IK{t.ik:02d}" if t.ik else OPEN,
            "Temperatur": f"{t.temp[0]} bis {t.temp[1]} °C".replace("-", "−") if t.temp else OPEN,
            "Mikrofon": {"ja": "eingebaut", "optional": "als Variante", "akustik": "nur Akustiksensor"}.get(t.mic, "nein"),
            "Strom": (f"PoE-Klasse {p.poe_class}" if p.poe_class else "eigenes Netzteil") + (f", höchstens {_span((s.max_w, s.max_w), ' W')}" if s.max_w else ""),
            "Gewicht": f"{num(s.weight_g / 1000)} kg" if s.weight_g else OPEN,
            "Produktlinie": f"{p.line}, {products.LINES[p.line][0]}",
            **{name: "ja" if f in t.flags else "nein" for f, name in datasheet.FLAGS.items()},
        },
    }


def _detector(m: alarm.Model) -> dict[str, dict[str, str]]:
    own = alarm.marks(m)
    return {
        "Gerät": {
            "Hersteller": m.maker,
            "Beschreibung": m.text or OPEN,
            **{group: ", ".join(name for k, name, *_ in marks if k in own) or OPEN for group, marks in alarm.MARKS},
            "Reichweite": _span((m.range_m, m.range_m), " m") if m.range_m else OPEN,
            "Winkel": _span((m.hfov, m.hfov), "°") if m.hfov else OPEN,
        },
        "Bestellung und Anerkennung": {
            "Artikelnummer": m.article or OPEN,
            "VdS-Anerkennung": m.vds or OPEN,
            **({"VdS-Klasse": m.vds_class or OPEN} if alarm.MAKERS[m.maker][0] == "intrusion" else {}),
            "Vermerk": {"unsicher": "Angaben nicht bestätigt", "eingestellt": "nicht mehr lieferbar"}.get(m.remark, "keiner"),
        },
    }


def rows(items: list, norm: str) -> Rows:
    """Werte aller Modelle nebeneinander. Was für keines genannt ist und Ausstattung, die keines hat, fällt weg."""
    data = [_camera(p, norm) if isinstance(p, products.Product) else _detector(p) for p in items]
    out = []
    for title in data[0]:
        names = list(dict.fromkeys(k for d in data for k in d[title]))
        lines = [(k, [d[title].get(k, "entfällt") for d in data]) for k in names]
        extra = set(datasheet.FLAGS.values())
        lines = [(k, v) for k, v in lines if set(v) != {OPEN} and not (k in extra and set(v) == {"nein"})]
        out.append((title, lines))
    return [r for r in out if r[1]]


class CompareDialog(QDialog):
    """Links die ähnlichen Modelle zum Ankreuzen, rechts der Vergleich mit dem Ausgangsmodell.

    `action` beschriftet den Knopf zum Übernehmen. `placed`: Das Ausgangsmodell steckt schon im Gerät, übernehmen lässt sich nur ein anderes.
    """

    def __init__(self, parent, item, norm: str = "iec", action: str = "Übernehmen", placed: bool = False):
        super().__init__(parent)
        self.item, self.norm, self.action, self.placed = item, norm, action, placed
        self.taken = None
        self.matches = similar(item)
        self.setWindowTitle(f"Ähnliche Modelle zu {item.name}")
        self.resize(1160, 760)
        self.list = QListWidget()
        self.list.setAccessibleName(f"Ähnliche Modelle zu {item.name}")
        self.list.setItemDelegate(TwoLines(self.list))
        self.list.setUniformItemSizes(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        fixed_scroll(self.list)
        for i, m in enumerate(self.matches):
            it = QListWidgetItem(icons.device_icon(m.item.type_key), self._short(m.item))
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if i < 2 else Qt.CheckState.Unchecked)
            it.setData(ROLE, m)
            differs = "Anders: " + ", ".join(m.differs) if m.differs else "Keine Abweichung bekannt"
            it.setData(ROLE + 1, differs.removeprefix("Anders: "))
            it.setToolTip(f"{m.item.name}\n{differs}")
            it.setData(Qt.ItemDataRole.AccessibleTextRole, f"{m.item.name}. {differs}")
            self.list.addItem(it)
        self.list.itemChanged.connect(self._ticked)
        self.note = Slot(2)
        self.only = QCheckBox("Nur Unterschiede")
        self.only.setToolTip("Zeilen ausblenden, in denen alle Modelle gleich sind")
        self.only.toggled.connect(lambda _: self.fill())
        self.table = QTableWidget()
        self.table.setObjectName("grid")
        self.table.setAccessibleName("Vergleich")
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setTabKeyNavigation(False)
        self.table.setWordWrap(True)
        self.table.verticalHeader().hide()
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.horizontalHeader().setSectionsClickable(False)
        fixed_scroll(self.table)
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(label("Ähnlichstes zuerst", "section"))
        left.addWidget(self.list, 1)
        left.addWidget(self.note)
        side = QWidget()
        side.setFixedWidth(320)
        left.setContentsMargins(0, 0, 0, 0)
        side.setLayout(left)
        head = QHBoxLayout()
        head.addWidget(label("Vergleich", "section"))
        head.addStretch(1)
        head.addWidget(self.only)
        right = QVBoxLayout()
        right.setSpacing(8)
        right.addLayout(head)
        right.addWidget(self.table, 1)
        right.addWidget(label(f"Hinterlegt ist, was von {item.name} abweicht." + (" Reichweite nach Pixeldichte bei üblicher Montagehöhe."
                              if isinstance(item, products.Product) else " Ob ein Modell an der Zentrale läuft, beim Hersteller prüfen."), "muted", True))
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(side)
        body.addLayout(right, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
        bb.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 8, 16, 16)
        box.setSpacing(8)
        box.addLayout(body, 1)
        box.addWidget(bb)
        self._ticked()

    def _short(self, item) -> str:
        """Der Hersteller steht nur dabei, wenn es ein anderer ist."""
        return item.name if item.maker != self.item.maker else item.name.removeprefix(f"{item.maker} ")

    # --- Auswahl ---
    def _ticks(self) -> list[QListWidgetItem]:
        every = (self.list.item(i) for i in range(self.list.count()))
        return [it for it in every if it.checkState() == Qt.CheckState.Checked]

    def chosen(self) -> list:
        """Modelle im Vergleich, das Ausgangsmodell zuerst."""
        return [self.item, *(it.data(ROLE).item for it in self._ticks())]

    def _ticked(self, *_):
        ticks = self._ticks()
        self.list.blockSignals(True)
        for i in range(self.list.count()):
            it = self.list.item(i)
            free = len(ticks) < MOST or it in ticks
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | (Qt.ItemFlag.ItemIsUserCheckable if free else Qt.ItemFlag.NoItemFlags))
        self.list.blockSignals(False)
        self.list.viewport().update()
        self.note.setText(f"Mehr als {MOST} passen nicht nebeneinander. Erst ein anderes abwählen." if len(ticks) >= MOST else
                          f"Bis zu {MOST} Modelle ankreuzen, sie stehen dann im Vergleich.")
        self.fill()

    # --- Vergleich ---
    def fill(self):
        items, t = self.chosen(), self.table
        dark = self.palette().color(QPalette.ColorRole.Window).lightness() < 128
        colors = theme.DARK if dark else theme.LIGHT
        at = t.verticalScrollBar().value()
        t.clear()
        t.setRowCount(0)
        t.setColumnCount(len(items) + 1)
        t.setHorizontalHeaderLabels(["", *(self._short(p) for p in items)])
        for c, p in enumerate(items, 1):
            t.horizontalHeaderItem(c).setToolTip(p.name)
        t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        t.setColumnWidth(0, 150)
        t.insertRow(0)
        t.setItem(0, 0, QTableWidgetItem())
        for c, p in enumerate(items, 1):
            t.setCellWidget(0, c, self._buttons(p, c == 1))
        bold = QFont(self.font())
        bold.setWeight(QFont.Weight.DemiBold)
        for title, lines in rows(items, self.norm):
            if self.only.isChecked():
                lines = [(k, v) for k, v in lines if len(set(v)) > 1]
            if not lines:
                continue
            r = t.rowCount()
            t.insertRow(r)
            head = QTableWidgetItem(title)
            head.setFont(bold)
            t.setItem(r, 0, head)
            t.setSpan(r, 0, 1, len(items) + 1)
            for name, values in lines:
                r = t.rowCount()
                t.insertRow(r)
                cell = QTableWidgetItem(name)
                cell.setForeground(QColor(colors["muted"]))
                t.setItem(r, 0, cell)
                for c, (p, v) in enumerate(zip(items, values), 1):
                    cell = QTableWidgetItem(v)
                    other = v != values[0]
                    if other:
                        cell.setBackground(QColor(colors["soft"]))
                    cell.setToolTip(f"{p.name}\n{name}: {v}")
                    cell.setData(Qt.ItemDataRole.AccessibleTextRole, f"{p.name}, {name}: {v}" + (", weicht ab" if other else ""))
                    t.setItem(r, c, cell)
        self._fit_rows()
        t.verticalScrollBar().setValue(at)

    def _buttons(self, p, first: bool) -> QWidget:
        w = QWidget()
        box = QVBoxLayout(w)
        box.setContentsMargins(6, 6, 6, 6)
        box.setSpacing(4)
        used = first and self.placed
        take = button("Im Gerät gewählt" if used else self.action, lambda: self.take(p), primary=not first)
        take.setEnabled(not used)
        sheet = button("Datenblatt", lambda: datasheet.show(self, p, self.norm))
        for b in (take, sheet):
            b.setAutoDefault(False)
            b.setProperty("small", True)
            b.setAccessibleName(f"{b.text()}: {p.name}")
            box.addWidget(b)
        return w

    def _fit_rows(self):
        """Zeilen so hoch, wie der umbrochene Text braucht."""
        self.table.resizeRowsToContents()
        for r in range(self.table.rowCount()):
            self.table.setRowHeight(r, max(self.table.rowHeight(r) + 6, 30))
        self.table.setRowHeight(0, 84)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_rows()

    def showEvent(self, e):
        super().showEvent(e)
        self._fit_rows()

    def take(self, p):
        self.taken = p
        self.accept()

    def sizeHint(self):
        return QSize(1160, 760)


def choose(parent, item, norm: str, action: str, placed: bool = False):
    """Zeigt den Vergleich und liefert das übernommene Modell oder None."""
    dlg = CompareDialog(parent, item, norm, action, placed)
    dlg.exec()
    dlg.deleteLater()
    return dlg.taken
