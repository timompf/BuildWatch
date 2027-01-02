"""Fenster „Strom und Leitungen“: alle Stränge, Zentralen, Netzteile und PoE-Leitungen des Projekts."""
from __future__ import annotations

from html import escape as esc

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

from .. import power
from . import theme
from .capacitydialog import _table
from .widgets import fixed_scroll

EMPTY = ("<p>Noch keine verbundenen Geräte. Zentrale und Geräte in den Plan setzen, mit „Kabel“ verbinden und rechts das Modell wählen. "
         "Ein Kabel zurück zur Zentrale ergibt einen Ring.</p>")


def html(x: power.Analysis, c: dict) -> str:
    h = lambda t: f'<h3 style="margin:14px 0 4px 0">{t}</h3>'
    red = lambda t: f'<b style="color:{c["bad"]}">{t}</b>'
    small = lambda t: f'<p style="color:{c["muted"]};margin:2px 0">{esc(t)}</p>'
    cells = lambda row: [*(esc(v) for v in row[:-1]), red(row[-1]) if row[-1] == "passt nicht" else row[-1]]
    feeds = [f for f in x.feeds if f.circuits or f.children]
    bad = [t for t, _ in x.clashes] + [f"{k.name}: {t}" for k in x.circuits for t in k.problems] + [f"{f.device.name}: {t}" for f in feeds for t in f.problems]
    bad += [f"{w.cable.name}: zu wenig Spannung an {w.device.name}" for w in x.poe if not w.ok]
    hints = [f"{k.name}: {t}" for k in x.circuits for t in k.hints] + [f"{f.device.name}: {t}" for f in feeds for t in f.hints]
    missing = list(dict.fromkeys([n for k in x.circuits for n in (*k.open_rest, *k.open_alarm)] + [n for f in feeds for n in f.open]))
    if not (x.circuits or x.poe or x.clashes):
        return EMPTY
    verdict = "1 Punkt passt nicht" if len(bad) == 1 else f"{len(bad)} Punkte passen nicht" if bad else "Soweit Angaben vorliegen, passt alles" if missing else "Alles passt"
    out = [f'<p style="font-size:16px;margin:0 0 6px 0"><b>{verdict}</b></p>']
    if bad:
        out.append(f'<p style="color:{c["bad"]}">' + "<br>".join(map(esc, bad)) + "</p>")
    if hints:
        out.append("<p>" + "<br>".join(map(esc, hints)) + "</p>")
    if x.circuits:
        out += [h("Ringe, Busse und Stränge"), _table(power.CIRCUIT_HEAD, [cells(power.circuit_row(k)) for k in x.circuits], c, (1, 2, 3, 4, 6))]
    if feeds:
        out += [h("Zentralen und Netzteile"), _table(power.FEED_HEAD, [cells(power.feed_row(f)) for f in feeds], c, (1, 2, 4, 5))]
    if x.poe:
        out += [h("PoE-Leitungen"), _table(power.POE_HEAD, [cells(power.poe_row(w)) for w in x.poe], c, (2, 3, 4, 6))]
    if missing:
        out += [h("Offene Werte"), f"<p>{esc(', '.join(missing))}</p>"]
    used = {k.system.key: k.system for k in x.circuits}
    out += [h("Grundlage"), *(small(t) for t in power.LAWS), *(small(f"{s.name}: {s.note}") for s in used.values() if s.note)]
    return "".join(out)


class PowerDialog(QDialog):
    def __init__(self, parent, doc):
        super().__init__(parent)
        self.setWindowTitle("Strom und Leitungen")
        self.resize(980, 760)
        self.view = QTextBrowser()
        self.view.setAccessibleName("Strom und Leitungen")
        self.view.document().setDefaultFont(theme.font(14))
        fixed_scroll(self.view)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        dark = self.palette().color(QPalette.ColorRole.Window).lightness() < 128
        self.view.setHtml(html(power.analyse(doc.project), theme.DARK if dark else theme.LIGHT))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
        bb.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        box.addWidget(self.view, 1)
        box.addWidget(bb)


def show(parent, doc) -> None:
    dlg = PowerDialog(parent, doc)
    dlg.exec()
    dlg.deleteLater()
