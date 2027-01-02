"""Fenster „Kameras und Rekorder abgleichen“: wie viele Kameras in welcher Qualität laufen."""
from __future__ import annotations

from html import escape as esc

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHBoxLayout, QTextBrowser, QVBoxLayout

from .. import capacity, hardware
from ..calc import _num
from . import theme
from .widgets import Combo, button, fixed_scroll, label


def _table(head: list[str], rows: list[list[str]], c: dict, right: tuple[int, ...] = ()) -> str:
    """Zellen sind fertiges HTML."""
    side = lambda i: "right" if i in right else "left"
    top = "".join(f'<th align="{side(i)}" style="color:{c["muted"]};font-weight:normal;padding:3px 8px 3px 0">{h}</th>' for i, h in enumerate(head))
    body = "".join("<tr>" + "".join(f'<td align="{side(i)}" style="padding:3px 8px 3px 0">{v}</td>' for i, v in enumerate(r)) + "</tr>" for r in rows)
    return f'<table width="100%" cellspacing="0"><tr>{top}</tr>{body}</table>'


def _count(v: int | None) -> str:
    return "offen" if v is None else str(v)


def html(r: capacity.Result, c: dict) -> str:
    mark = lambda ok, yes, no: yes if ok else f'<b style="color:{c["bad"]}">{no}</b>'
    unit = lambda v, x: _num(v, 2 if x.unit == "TB" else 1) + (f" {x.unit}" if x.unit else "")
    h = lambda t: f'<h3 style="margin:14px 0 4px 0">{t}</h3>'
    out = [f'<p style="font-size:16px;margin:0 0 6px 0"><b>{esc(r.verdict)}</b></p>']
    if r.cameras and not r.assigned:
        out.append(f"<p>Noch keine Kamera zugeordnet. Gerechnet mit allen {len(r.cameras)} ohne Rekorder.</p>" if len(r.cameras) > 1
                   else "<p>Noch keine Kamera zugeordnet. Gerechnet mit der einen ohne Rekorder.</p>")
    if r.problems:
        out.append(f'<p style="color:{c["bad"]}">Wie geplant geht es nicht:<br>' + "<br>".join(esc(t) for t in r.problems) + "</p>")
    out += [h("Grenzen des Rekorders"), _table(["", "geplant", "möglich", "frei", ""], [
        [x.name, unit(x.used, x), unit(x.most, x) if x.most else "keine Angabe", unit(max(x.most - x.used, 0), x) if x.most else "",
         mark(x.ok, "passt" if x.most else "nicht geprüft", "zu viel")] for x in r.limits], c, (1, 2, 3))]
    if r.steps:
        out += [h("Alle Kameras zusammen, je Qualität"),
                _table(["Auflösung", "Bildrate", "Mbit/s", "Speicher", "Alle?", "So viele gehen", "Grenze"], [
                    [s.res, s.fps if s.fps != s.res else "", _num(s.mbit), f"{_num(s.tb, 2)} TB", mark(s.fits, "ja", "nein"), _count(s.count), s.by] for s in r.steps], c, (2, 3, 5)),
                f'<p style="color:{c["muted"]};margin:4px 0">„So viele gehen“ gilt bei gleicher Mischung der Modelle.</p>']
        out += [h("Je Modell, wenn nur dieses am Rekorder hängt"),
                _table(["Kamera", "Höchstens laut Hersteller", "So viele", "Geplant", "So viele"], [
                    [f"{len(g.devices)} × {esc(g.name)}", esc(g.maker), _count(g.top_count) if g.top_mbit is not None else "", f"{esc(g.planned)}, {_num(g.mbit)} Mbit/s", _count(g.count)]
                    for g in r.groups], c, (2, 4))]
    if r.live:
        out += [h("Anzeige"), f"<p>{esc(r.live)}</p>"]
    out += [h("Grundlage"), "".join(f'<p style="color:{c["muted"]};margin:2px 0">{esc(t)}</p>' for t in r.notes)]
    if x := hardware.recorder(r.recorder.product):
        out.append(f'<p style="color:{c["muted"]};margin:2px 0">Axis-Datenblätter, Stand 02.01.2027: <a style="color:{c["accent"]}" href="{x.url}">{esc(r.recorder.product)}</a></p>')
    return "".join(out)


class CapacityDialog(QDialog):
    def __init__(self, parent, doc, recorder: str = ""):
        super().__init__(parent)
        self.doc = doc
        self.setWindowTitle("Kameras und Rekorder abgleichen")
        self.resize(820, 760)
        self.pick = Combo()
        self.pick.setAccessibleName("Rekorder")
        for d in doc.project.devices():
            if d.type == "nvr":
                self.pick.addItem(d.name + (f", {d.product}" if d.product else ""), d.id)
        self.pick.setCurrentIndex(max(self.pick.findData(recorder), 0))
        self.view = QTextBrowser()
        self.view.setAccessibleName("Abgleich")
        self.view.setOpenExternalLinks(True)
        self.view.document().setDefaultFont(theme.font(14))
        fixed_scroll(self.view)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
        self.take = button("Diese Kameras zuordnen", self.assign)
        bb.addButton(self.take, QDialogButtonBox.ButtonRole.ActionRole)
        bb.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(label("Rekorder"))
        top.addWidget(self.pick, 1)
        box.addLayout(top)
        box.addWidget(self.view, 1)
        box.addWidget(bb)
        self.pick.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def recorder(self):
        return next((d for d in self.doc.project.devices() if d.id == self.pick.currentData()), None)

    def refresh(self):
        rec = self.recorder()
        dark = self.palette().color(QPalette.ColorRole.Window).lightness() < 128
        self.result = capacity.compare(self.doc.project, rec) if rec else None
        self.view.setHtml(html(self.result, theme.DARK if dark else theme.LIGHT) if rec
                          else "<p>Im Projekt ist noch kein Rekorder. Links unter „Allgemein“ „Rekorder (NVR)“ in den Plan setzen und rechts das Axis-Modell wählen.</p>")
        self.take.setEnabled(bool(rec and self.result.cameras and not self.result.assigned))

    def assign(self):
        for d in self.result.cameras:
            d.recorder = self.result.recorder.id
        self.doc.touch()
        self.doc.commit()
        self.refresh()


def show(parent, doc, recorder: str = "") -> None:
    dlg = CapacityDialog(parent, doc, recorder)
    dlg.exec()
    dlg.deleteLater()
