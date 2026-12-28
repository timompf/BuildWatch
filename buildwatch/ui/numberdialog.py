"""Fenster „Geräte neu nummerieren“: Umfang und Reihenfolge wählen, Vorschau alt und neu."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QHeaderView, QTableWidget, QTableWidgetItem, QVBoxLayout

from .. import catalog, naming
from ..model import Device
from . import icons, theme
from .doc import Doc
from .widgets import Combo, Form, IntSpin, Slot, fixed_scroll

HEAD = ["Gerät", "Plan", "Bisher", "Neu"]


class NumberDialog(QDialog):
    def __init__(self, parent, doc: Doc, only_doubles: bool = False):
        super().__init__(parent)
        self.doc = doc
        self.changes: list[naming.Change] = []
        self.setWindowTitle("Geräte neu nummerieren")
        self.resize(720, 640)
        self.setMinimumSize(560, 480)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        f = Form(lambda: None)
        self.what = self._combo(f, "Ändern", [(False, "Alle fortlaufend neu nummerieren"), (True, "Nur doppelte und leere Kennzeichen")])
        self.scope = self._combo(f, "Umfang", self._scopes())
        self.kind = self._combo(f, "Geräte", self._kinds())
        self.order = self._combo(f, "Reihenfolge", list(naming.ORDERS.items()))
        self.start = IntSpin()
        self.start.setRange(1, 9999)
        self.start.setAccessibleName("Beginnen mit")
        self.start.valueChanged.connect(lambda _: self.refresh())
        f.row("Beginnen mit", self.start)
        self.own = QCheckBox("Auch eigene Namen wie „Einfahrt“ ersetzen")
        self.own.toggled.connect(lambda _: self.refresh())
        f.addRow(self.own)
        box.addLayout(f)
        self.table = QTableWidget(0, len(HEAD))
        self.table.setObjectName("grid")
        self.table.setAccessibleName("Vorschau")
        self.table.setHorizontalHeaderLabels(HEAD)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setIconSize(QSize(18, 18))
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setTabKeyNavigation(False)
        fixed_scroll(self.table)
        for i, w in enumerate((0, 0, 130, 130)):
            self.table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.Fixed if w else QHeaderView.ResizeMode.Stretch)
            if w:
                self.table.setColumnWidth(i, w)
        box.addWidget(self.table, 1)
        self.info = Slot(2)
        box.addWidget(self.info)
        B = QDialogButtonBox.StandardButton
        bb = QDialogButtonBox(B.Ok | B.Cancel)
        self.ok = bb.button(B.Ok)
        self.ok.setText("Übernehmen")
        self.ok.setProperty("primary", True)
        bb.button(B.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept), bb.rejected.connect(self.reject)
        box.addWidget(bb)
        self.what.setCurrentIndex(int(only_doubles))
        if sum(isinstance(e, Device) for e in doc.selected()) > 1:
            self.scope.setCurrentIndex(self.scope.findData("auswahl"))
        self.refresh()

    def _combo(self, form: Form, title: str, options: list[tuple]) -> Combo:
        w = Combo()
        w.setSizeAdjustPolicy(Combo.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)  # lange Namen verbreitern das Fenster nicht
        for value, text in options:
            w.addItem(text, value)
        w.setAccessibleName(title)
        w.currentIndexChanged.connect(lambda _: self.refresh())
        form.row(title, w)
        return w

    def _scopes(self) -> list[tuple[str, str]]:
        s = self.doc.sheet
        out = [("projekt", "Ganzes Projekt")]
        if s:
            out.append(("plan", f"Plan „{s.name}“"))
            if s.floors:
                out.append(("geschoss", f"Geschoss „{s.floor_name(self.doc.floor)}“"))
        if n := len(naming.with_racks(self.doc.project, self.doc.selected())):
            out.append(("auswahl", f"Auswahl ({n} {'Gerät' if n == 1 else 'Geräte'})"))
        return out

    def _kinds(self) -> list[tuple[str, str]]:
        """Je Kürzel ein Eintrag, denn Geräte mit gleichem Kürzel teilen sich die Nummern."""
        kinds: dict[str, list[str]] = {}
        for t in [*catalog.TYPES.values(), catalog.UNKNOWN]:
            if any(catalog.get(d.type) is t for d in self.doc.project.devices()):
                kinds.setdefault(t.prefix, []).append(t.label)
        return [("", "Alle Geräte")] + [(k, f"{'Kameras' if k == 'K' else ' / '.join(names)} ({k})") for k, names in kinds.items()]

    def ids(self) -> set[str]:
        s, scope, kind = self.doc.sheet, self.scope.currentData(), self.kind.currentData()
        got = {"projekt": lambda: list(self.doc.project.devices()), "plan": lambda: s.devices,
               "geschoss": lambda: [d for d in s.devices if d.floor == self.doc.floor],
               "auswahl": lambda: [d for d in s.devices if d.id in naming.with_racks(self.doc.project, self.doc.selected())]}[scope]()
        return {d.id for d in got if not kind or catalog.get(d.type).prefix == kind}

    def refresh(self) -> None:
        if not hasattr(self, "ok"):  # noch im Aufbau
            return
        p, only = self.doc.project, self.what.currentData()
        for w in (self.scope, self.kind, self.order, self.start, self.own):
            w.setEnabled(not only)
        self.changes = naming.repair(p) if only else naming.renumber(p, self.ids(), self.order.currentData(), self.start.value(), self.own.isChecked())
        where = {d.id: s.place(d) for s in p.sheets for d in s.devices}
        bold = theme.font(14, theme.QFont.Weight.DemiBold)
        muted = self.palette().placeholderText()
        self.table.setRowCount(len(self.changes))
        for r, c in enumerate(self.changes):
            d = c.device
            title = d.product or catalog.get(d.type).label
            for i, text in enumerate((title, where[d.id], d.name or "ohne", c.new if c.differs else "bleibt")):
                it = QTableWidgetItem(text)
                it.setToolTip(text)
                if i == 0:
                    it.setIcon(icons.device_icon(d.type))
                if i == 3 and c.differs:
                    it.setFont(bold)
                elif i == 3:
                    it.setForeground(muted)
                self.table.setItem(r, i, it)
        n = sum(c.differs for c in self.changes)
        self.ok.setEnabled(n > 0)
        if only:
            self.info.setText(f"{n} {'Gerät bekommt' if n == 1 else 'Geräte bekommen'} die nächste freie Nummer. Das jeweils erste behält sein Kennzeichen." if n else
                              "Kein Kennzeichen ist doppelt oder leer.")
        else:
            self.info.setText(f"{n} von {len(self.changes)} Kennzeichen ändern sich. Nummern der übrigen Geräte werden übersprungen.\n"
                              "Bereits ausgegebene Pläne und Dokumente danach neu ausgeben." if self.changes else "Hier gibt es keine Geräte.")
