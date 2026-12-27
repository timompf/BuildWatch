"""Fenster „Ausgeben“: welche Geschosse und Planarten auf Blätter kommen, mit Vorschau."""
from __future__ import annotations

import copy

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .. import notes, plansets
from ..docs.engine import Book
from ..model import PrintSet
from . import report
from .doc import Doc
from .widgets import Combo, Slot, Trimmed, button, cells, fixed_scroll, label

SHORT = {"all": "Gesamt", "video": "Kameras", "zones": "Zonen", "cables": "Kabel", "mount": "Montage", "alarm": "Alarm"}
VIEW_W, VIEW_H, CELL = 420, 270, 66


class PrintDialog(QDialog):
    """Arbeitet auf einer Kopie. Erst „Ausgeben“ legt die Auswahl im Projekt ab."""

    def __init__(self, parent, doc: Doc, opt):
        super().__init__(parent)
        self.doc, self.opt = doc, opt
        self.pr = PrintSet.from_dict(copy.deepcopy(doc.project.prints.to_dict()))
        self.at, self.shots = 0, []
        self.checks: dict[tuple[str, str], QCheckBox] = {}
        self.setWindowTitle("PDF ausgeben")
        self._wait = QTimer(self, singleShot=True, interval=150)
        self._wait.timeout.connect(self.refresh)

        left = QVBoxLayout()
        left.setSpacing(8)
        left.addLayout(cells(button("Alle Geschosse", lambda: self.pick("all")), button("Alles mit Inhalt", lambda: self.pick("filled")),
                             button("Keine", lambda: self.pick("none"))))
        left.addWidget(self._table(), 1)
        left.addWidget(label("Gedämpfte Felder haben keinen Inhalt. Zeilen und Spalten lassen sich am Namen umschalten.", "muted", True))
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addLayout(left, 1)
        body.addWidget(self._side())

        self.count = Slot()
        self.ok = button("Ausgeben …", self.accept, True)
        self.ok.setDefault(True)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addWidget(self.count, 1)
        foot.addWidget(button("Abbrechen", self.reject))
        foot.addWidget(self.ok)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(12)
        box.addLayout(body, 1)
        box.addLayout(foot)
        self.resize(1120, 660)
        self._changed()

    # --- Aufbau ---
    def _table(self) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        fixed_scroll(area)
        area.setObjectName("sheets")
        inner = QWidget(objectName="sheetsIn")
        g = QGridLayout(inner)
        g.setContentsMargins(8, 8, 8, 8)
        g.setSpacing(4)
        g.setColumnStretch(0, 1)
        chosen = {(plansets.row(x.sheet, x.floor), x.kind) for x in plansets.leaves(self.doc.project, self.pr)}
        for c, kind in enumerate(plansets.KINDS, 1):
            b = self._head(button, SHORT[kind], lambda k=kind: self._flip([w for (_, n), w in self.checks.items() if n == k]))
            b.setToolTip(f"{plansets.KINDS[kind]}: für alle umschalten")
            b.setFixedWidth(CELL)
            g.addWidget(b, 0, c)
        y = 1
        for s in self.doc.project.sheets:
            if s.floors:
                title = Slot(1, "sheetName")
                title.setText(s.name)
                g.addWidget(title, y, 0, 1, len(plansets.KINDS) + 1)
                y += 1
            for f in s.views(True):
                key = plansets.row(s, f)
                name = s.name if not s.floors else "Alle Geschosse" if f is None else s.floor_name(f)
                b = self._head(Trimmed, name, lambda k=key: self._flip([w for (r, _), w in self.checks.items() if r == k]))
                b.setToolTip(f"{name}: alle Planarten umschalten")
                b.setStyleSheet("text-align: left;")
                b.setMinimumWidth(60)
                g.addWidget(b, y, 0)
                for c, kind in enumerate(plansets.KINDS, 1):
                    w = QCheckBox()
                    full = plansets.filled(s, f, kind)
                    w.setProperty("full", full)
                    w.setProperty("empty", not full)
                    w.setAccessibleName(f"{name}, {plansets.KINDS[kind]}")
                    w.setToolTip(f"{name}, {plansets.KINDS[kind]}{'' if full else ': leer'}")
                    w.setChecked((key, kind) in chosen)
                    w.toggled.connect(lambda on, k=(key, kind): self._changed(k if on else None))
                    self.checks[key, kind] = w
                    g.addWidget(w, y, c, Qt.AlignmentFlag.AlignCenter)
                y += 1
        g.setRowStretch(y, 1)
        area.setWidget(inner)
        return area

    @staticmethod
    def _head(make, text: str, slot) -> QPushButton:
        b = make(text, slot)
        b.setProperty("link", True)
        b.setAutoDefault(False)
        return b

    def _side(self) -> QWidget:
        w = QWidget()
        w.setFixedWidth(VIEW_W)
        box = QVBoxLayout(w)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        self.view = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.view.setFixedSize(VIEW_W, VIEW_H)
        self.view.setAccessibleName("Vorschau")
        box.addWidget(self.view)
        self.back, self.next = button("‹", lambda: self.step(-1)), button("›", lambda: self.step(1))
        self.where = Slot(1, "muted", Qt.AlignmentFlag.AlignCenter)
        nav = QHBoxLayout()
        nav.setSpacing(8)
        for b, name in ((self.back, "Vorheriges Blatt"), (self.next, "Nächstes Blatt")):
            b.setAccessibleName(name)
            b.setToolTip(name)
            b.setAutoDefault(False)
            b.setFixedWidth(40)
        nav.addWidget(self.back)
        nav.addWidget(self.where, 1)
        nav.addWidget(self.next)
        box.addLayout(nav)

        project = self.doc.project
        self.paper = self._combo("Papier", {p: p for p in plansets.PAPERS}, self.pr.paper)
        self.orient = self._combo("Lage", dict(plansets.ORIENTS), self.pr.orient)
        self.ratio = self._combo("Maßstab", {0: "Automatisch", **{r: f"1:{r}" for r in plansets.RATIOS}}, self.pr.ratio)
        self.ratio.setEnabled(any(s.m_per_px for s in project.sheets))
        self.ratio.setToolTip("Automatisch füllt das Blatt. Ein fester Maßstab verteilt große Pläne auf mehrere Blätter.")
        self.notes = self._combo("Notizen", {m: m for m in notes.MODES}, notes.mode(project))
        self.notes.setEnabled(self.opt.notes and bool(notes.items(project)))
        self.out = self._combo("Ausgabe", dict(plansets.OUTS), self.pr.out)
        self.symbols = self._combo("Symbole", {k: v[0] for k, v in plansets.SYMBOLS.items()}, self.pr.symbols)
        self.symbols.setToolTip("Größe der Gerätesymbole auf dem Papier, auch in den Dokumenten")
        g = QGridLayout()
        g.setSpacing(4)
        for c, row, col, span in ((self.paper, 0, 0, 2), (self.orient, 0, 2, 2), (self.ratio, 0, 4, 2), (self.symbols, 2, 0, 2), (self.out, 2, 2, 4), (self.notes, 4, 0, 6)):
            c.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            g.addWidget(label(c.accessibleName(), "muted"), row, col, 1, span)
            g.addWidget(c, row + 1, col, 1, span)
        for c in range(6):
            g.setColumnStretch(c, 1)
            g.setColumnMinimumWidth(c, 1)
        box.addLayout(g)

        def check(text, on, tip=""):
            c = QCheckBox(text)
            c.setChecked(on)
            c.setToolTip(tip)
            c.toggled.connect(lambda _: self._changed())
            return c
        self.toc = check("Blattverzeichnis", self.pr.toc, "Erstes Blatt mit allen Plänen, ab zwei Plänen")
        self.lists = {k: check(v, k in self.pr.lists) for k, v in plansets.LISTS.items()}
        self.ghost = check("Andere Geschosse blass", self.pr.ghost)
        self.ghost.setEnabled(any(s.floors for s in project.sheets))
        self.hidden = check("Ausgeblendetes drucken", self.pr.hidden)
        self.hidden.setEnabled(any(s.hidden for s in project.sheets))
        g = QGridLayout()
        g.setSpacing(4)
        for i, c in enumerate((self.toc, *self.lists.values(), self.ghost, self.hidden)):
            g.addWidget(c, i // 2, i % 2)
        box.addLayout(g)
        box.addStretch(1)
        return w

    def _combo(self, name: str, items: dict, now) -> Combo:
        c = Combo()
        c.setAccessibleName(name)
        for k, v in items.items():
            c.addItem(v, k)
        c.setCurrentIndex(max(c.findData(now), 0))
        c.currentIndexChanged.connect(lambda _: self._changed())
        return c

    # --- Auswahl ---
    def pick(self, which: str):
        """`all`: jede Zeile als Gesamtplan, `filled`: jede Planart mit Inhalt, `none`: nichts."""
        self._set({k: which == "all" and k[1] == "all" or which == "filled" and w.property("full") for k, w in self.checks.items()})

    def _flip(self, boxes: list[QCheckBox]):
        on = not all(b.isChecked() for b in boxes)
        self._set({k: on for k, w in self.checks.items() if w in boxes})

    def _set(self, wanted: dict):
        for k, on in wanted.items():
            self.checks[k].blockSignals(True)
            self.checks[k].setChecked(bool(on))
            self.checks[k].blockSignals(False)
        self._changed()

    def _read(self):
        pr = self.pr
        for key in dict.fromkeys(r for r, _ in self.checks):
            kinds = [k for k in plansets.KINDS if self.checks[key, k].isChecked()]
            if kinds == ["all"]:
                pr.pages.pop(key, None)
            else:
                pr.pages[key] = kinds
        pr.paper, pr.orient, pr.ratio, pr.out, pr.symbols = (c.currentData() for c in (self.paper, self.orient, self.ratio, self.out, self.symbols))
        pr.toc, pr.ghost, pr.hidden = self.toc.isChecked(), self.ghost.isChecked(), self.hidden.isChecked()
        pr.lists = [k for k, c in self.lists.items() if c.isChecked()]

    def _changed(self, cell: tuple[str, str] | None = None):
        """`cell`: gerade angehakt, die Vorschau springt dorthin."""
        self._read()
        whole = self.pr.out == "pdf"
        for c in (self.toc, *self.lists.values()):
            c.setEnabled(whole)
        try:
            self.shots, fault = report.shots(self.doc.project, self.pr), ""
        except OSError as e:
            self.shots, fault = [], str(e)
        n = len(self.shots)
        if cell:
            self.at = next((i for i, s in enumerate(self.shots) if (plansets.row(s.leaf.sheet, s.leaf.floor), s.leaf.kind) == cell), self.at)
        self.at = max(min(self.at, n - 1), 0)
        parts = [f"{n} {'Planblatt' if n == 1 else 'Planblätter'}"]
        if whole:
            parts += ["Blattverzeichnis"] * (self.pr.toc and len(plansets.leaves(self.doc.project, self.pr)) > 1) + ["Listen"] * self._listed()
        else:
            parts += [f"{n} {'Datei' if n == 1 else 'Dateien'}", "ohne Listen" + (", Notizen als Text im Plan" if self.pr.out == "pngs" else "")]
        self.count.setText(fault or (", ".join(parts) if n else "Kein Blatt gewählt"))
        self.ok.setEnabled(n > 0)
        self._label()
        self._wait.start()

    def _listed(self) -> bool:
        """Kommt mindestens eine Liste heraus?"""
        p, on = self.doc.project, self.pr.lists
        things, lines = any(s.devices for s in p.sheets), any(s.cables for s in p.sheets)
        return ("devices" in on and things or "cables" in on and lines or "tech" in on and (things or lines)
                or "notes" in on and self.notes.currentData() == notes.LISTE and self.opt.notes and bool(notes.items(p)))

    def step(self, by: int):
        self.at = max(min(self.at + by, len(self.shots) - 1), 0)
        self._label()
        self._wait.start()

    def _label(self):
        n = len(self.shots)
        self.where.setText(f"Blatt {self.at + 1} von {n}: {self.shots[self.at].short}" if n else "Keine Vorschau")
        self.back.setEnabled(self.at > 0)
        self.next.setEnabled(self.at < n - 1)

    def refresh(self):
        """Zeichnet die Vorschau."""
        self._wait.stop()
        if not self.shots:
            self.view.setPixmap(QPixmap())
            return
        s, ratio = self.shots[self.at], self.devicePixelRatioF()
        w, h = report.paper_size(self.pr.paper, s.wide)
        k = min(VIEW_W / w, VIEW_H / h) * ratio
        how = self.notes.currentData()
        if self.pr.out == "pngs":
            how = report.image_mode(self.doc.project, how)
        img = report.shot_image(self.doc, s, self.opt, self.pr, k, self.at + 1, len(self.shots), how)
        img.setDevicePixelRatio(ratio)
        self.view.setPixmap(QPixmap.fromImage(img))

    def accept(self):
        if not self.shots:
            return
        project = self.doc.project
        project.prints = self.pr
        if self.notes.currentData() != notes.mode(project):
            Book(project).values["plan.notizen"] = self.notes.currentData()
        self.doc.touch()
        self.doc.commit()
        super().accept()
