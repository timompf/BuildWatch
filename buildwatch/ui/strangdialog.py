"""Fenster „Strangschema“: Blätter ansehen, als PDF und als Datei für das Prüfbuch ausgeben."""
from __future__ import annotations

import json
from datetime import date

from PySide6.QtCore import QByteArray, QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPageLayout, QPageSize, QPainter, QPdfWriter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from .. import APP_NAME, __version__, blockbild, strang
from ..docs.engine import Book
from . import docwindow, icons
from .widgets import Combo, Slot, button, label

FIRM = "errichter.firma"


def head(p) -> dict:
    """Angaben für das Schriftfeld."""
    firm = Book(p).values.get(FIRM) or (docwindow.profile().get("werte") or {}).get(FIRM) or ""
    return {"kunde": p.customer, "objekt": p.name, "objektAdresse": p.address, "auftragsNr": p.number, "name": p.author,
            "datum": date.today().strftime("%d.%m.%Y"), "firma": str(firm)}


def renderer(sheet: dict) -> QSvgRenderer:
    return QSvgRenderer(QByteArray(icons.svg_plain(sheet["svg"]).encode()))


def write_pdf(sheets: list[dict], path: str, title: str) -> None:
    w = QPdfWriter(path)
    w.setResolution(300)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape, QMarginsF(0, 0, 0, 0)))
    w.setTitle(title)
    w.setCreator(f"{APP_NAME} {__version__}")
    p = QPainter()
    if not p.begin(w):
        raise OSError("Die PDF lässt sich an dieser Stelle nicht speichern.")
    try:
        for i, s in enumerate(sheets):
            if i:
                w.newPage()
            renderer(s).render(p, QRectF(0, 0, w.width(), w.height()))
    finally:
        p.end()


class SheetView(QWidget):
    """Ein Blatt, eingepasst. Mausrad zoomt, Ziehen verschiebt, Doppelklick zeigt es wieder ganz."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(640, 460)
        self.setAccessibleName("Vorschau")
        self.setToolTip("Mausrad zoomt, Ziehen verschiebt, Doppelklick zeigt das ganze Blatt")
        self.svg: QSvgRenderer | None = None
        self.reset()

    def show_sheet(self, svg: QSvgRenderer | None) -> None:
        self.svg = svg
        self.reset()

    def reset(self) -> None:
        self.zoom, self.shift, self._grab = 1.0, QPointF(0, 0), None
        self.update()

    def area(self) -> QRectF:
        k = min(self.width() / blockbild.B, self.height() / blockbild.H) * self.zoom
        w, h = blockbild.B * k, blockbild.H * k
        return QRectF((self.width() - w) / 2 + self.shift.x(), (self.height() - h) / 2 + self.shift.y(), w, h)

    def wheelEvent(self, e):
        old = self.zoom
        self.zoom = min(max(old * 1.0015 ** e.angleDelta().y(), 1.0), 8.0)
        if self.zoom == 1.0:
            self.shift = QPointF(0, 0)
        else:  # die Stelle unter dem Zeiger bleibt stehen
            at = e.position() - QPointF(self.width() / 2, self.height() / 2)
            self.shift = at - (at - self.shift) * (self.zoom / old)
        self.update()
        e.accept()

    def mousePressEvent(self, e):
        self._grab = e.position() - self.shift

    def mouseMoveEvent(self, e):
        if self._grab is not None and self.zoom > 1:
            self.shift = e.position() - self._grab
            self.update()

    def mouseReleaseEvent(self, _):
        self._grab = None

    def mouseDoubleClickEvent(self, _):
        self.reset()

    def paintEvent(self, _):
        p = QPainter(self)
        try:
            if self.svg:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.fillRect(self.area(), QColor("white"))
                self.svg.render(p, self.area())
        finally:
            p.end()


class SchemaDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win, self.project = win, win.doc.project
        self.sheets: list[dict] = []
        self.at = 0
        self.setWindowTitle("Strangschema")

        have = strang.build(self.project).scopes
        self.scope = Combo()
        self.scope.setAccessibleName("Anlage")
        for k in ["", *have]:
            self.scope.addItem(strang.SCOPES[k], k)
        self.scope.setEnabled(len(have) > 1)
        self.scope.setMinimumWidth(220)
        self.scope.currentIndexChanged.connect(self.rebuild)
        self.back, self.next = button("‹", lambda: self.step(-1)), button("›", lambda: self.step(1))
        for b, name in ((self.back, "Vorheriges Blatt"), (self.next, "Nächstes Blatt")):
            b.setAccessibleName(name)
            b.setToolTip(name)
            b.setFixedWidth(40)
        self.where = Slot(1, "muted", Qt.AlignmentFlag.AlignCenter)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Anlage", "muted"))
        top.addWidget(self.scope)
        top.addWidget(self.back)
        top.addWidget(self.where, 1)
        top.addWidget(self.next)

        self.view = SheetView()
        self.hint = Slot(2)
        self.pdf = button("Als PDF speichern …", self.save_pdf)
        self.file = button("Für das Prüfbuch speichern …", self.save_file)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addWidget(self.hint, 1)
        for b in (self.file, self.pdf, button("Schließen", self.reject)):
            foot.addWidget(b)
        for b in self.findChildren(type(self.pdf)):
            b.setAutoDefault(False)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(12)
        box.addLayout(top)
        box.addWidget(self.view, 1)
        box.addLayout(foot)
        self.resize(1120, 860)
        self.rebuild()

    def rebuild(self) -> None:
        self.schema = strang.build(self.project, self.scope.currentData())
        self.sheets = [] if self.schema.empty else blockbild.blaetter(self.schema.bild, head(self.project))
        self.at = 0
        self.pdf.setEnabled(bool(self.sheets))
        self.file.setEnabled(bool(self.sheets))
        self.hint.setText(self._hints())
        self.step(0)

    def _hints(self) -> str:
        if not self.sheets:
            return "Noch keine Kabel zwischen Geräten. Werkzeug „Kabel“ (K) wählen und die Geräte nacheinander anklicken."
        out = []
        for names, one, many in ((self.schema.loose, "Gerät ohne Kabel fehlt", "Geräte ohne Kabel fehlen"),
                                 (self.schema.open_ends, "Kabel mit offenem Ende fehlt", "Kabel mit offenem Ende fehlen")):
            if names:
                out.append(f"{len(names)} {one if len(names) == 1 else many}: {', '.join(names)}")
        return "\n".join(out) or "Alle Geräte sind angeschlossen."

    def step(self, by: int) -> None:
        n = len(self.sheets)
        self.at = max(min(self.at + by, n - 1), 0)
        self.where.setText(f"Blatt {self.at + 1} von {n}: {self.sheets[self.at]['titel']}" if n else "Kein Blatt")
        self.back.setEnabled(self.at > 0)
        self.next.setEnabled(self.at < n - 1)
        self.view.show_sheet(renderer(self.sheets[self.at]) if n else None)

    def _name(self) -> str:
        part = f" {self.scope.currentText()}" if self.scope.currentData() else ""
        return f"{self.project.name} Strangschema{part}"

    def save_pdf(self) -> None:
        if f := self.win._ask_file("Strangschema als PDF speichern", self._name() + ".pdf", "PDF (*.pdf)", ".pdf"):
            self.win._output("Strangschema", lambda: write_pdf(self.sheets, f, self._name()), f)

    def save_file(self) -> None:
        def write():
            with open(f, "w", encoding="utf-8") as out:
                json.dump(self.schema.export(), out, ensure_ascii=False, indent=1)
        if f := self.win._ask_file("Strangschema für das Prüfbuch speichern", self._name() + ".json", "Blockschaltbild (*.json)", ".json"):
            self.win._output("Strangschema", write, f)
