"""Fenster für Dokumente und Protokolle: Liste, Angaben, Vorschau."""
from __future__ import annotations

import base64
import json
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QDate, QIODevice, QLocale, QRect, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPalette, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QScrollArea,
                               QSizePolicy, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from .. import signs
from ..docs import auto, engine
from ..docs.engine import Book, Context
from ..docs.forms import BY_KEY, DOCUMENTS, Document, F, Section
from . import pages, theme
from .doc import Doc
from .widgets import Combo, Slot, button, fixed_scroll, label

WHOLE = "gesamt"
GROUPS = ("Kundendokumentation", "Protokolle", "Datenschutz")
RESULTS = (("", "Offen"), ("ok", "In Ordnung"), ("nok", "Mangel"), ("na", "Entfällt"))
SHORT = {"uebergabe": "Übergabe und Abnahme", "verzeichnis": "Verarbeitungsverzeichnis", "dsfa": "Folgenabschätzung prüfen",
         "infoblatt": "Informationsblatt", "merkblatt": "Merkblatt Hinweisschild", "anlagenbeschreibung": "Anlagenbeschreibung"}
ANSWERS = (("", "Offen"), ("ja", "Ja"), ("nein", "Nein"), ("na", "Entfällt"))
KINDS = (("text", "Kurzer Text"), ("long", "Langer Text"), ("date", "Datum"), ("choice", "Ja oder Nein"))
Item = Qt.ItemDataRole.UserRole


# --- Firmenangaben gelten für alle Projekte ---
def profile() -> dict:
    try:
        v = json.loads(QSettings().value("firma", "{}") or "{}")
        return v if isinstance(v, dict) else {}
    except (ValueError, TypeError):
        return {}


def save_profile(v: dict) -> None:
    QSettings().setValue("firma", json.dumps(v, ensure_ascii=False))


def use_profile(book: Book) -> bool:
    """Belegt die Angaben zum Errichter vor, solange im Projekt keine stehen."""
    if any(k.startswith(engine.PROFILE) for k in book.values):
        return False
    new = {k: v for k, v in (profile().get("werte") or {}).items() if k.startswith(engine.PROFILE) and v}
    book.values.update(new)
    return bool(new)


# --- Eingaben ---
class LongText(QPlainTextEdit):
    """Mehrzeiliges Feld mit fester Höhe. Längerer Text rollt im Feld, damit beim Tippen nichts darunter wandert."""
    LINES = 3

    def __init__(self, text: str, slot):
        super().__init__(text)
        self.setTabChangesFocus(True)
        fixed_scroll(self)
        self.textChanged.connect(lambda: slot(self.toPlainText()))
        self._size()

    def _size(self):
        self.setFixedHeight(self.LINES * self.fontMetrics().lineSpacing() + 20)

    def showEvent(self, e):
        super().showEvent(e)
        self._size()  # erst mit der Gestaltung stimmt die Schrift


class DateField(QWidget):
    """Datum mit Kalender. Leer, bis ein Tag gewählt ist."""

    def __init__(self, value: str, slot):
        super().__init__()
        self.slot = slot
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.edit = QDateEdit()
        self.edit.setLocale(QLocale(QLocale.Language.German))
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat("dd.MM.yyyy")
        self.edit.wheelEvent = lambda e: e.ignore()
        self.set_btn = button("Datum eintragen", self._today)
        self.del_btn = button("Entfernen", self._clear)
        empty = QLineEdit(placeholderText="offen", enabled=False)
        # Beide Zustände teilen sich dieselben zwei Zellen
        self.cells = [QStackedWidget(), QStackedWidget()]
        for s, on, off, w in zip(self.cells, (self.edit, self.del_btn), (empty, self.set_btn), (136, 144)):
            s.addWidget(off)
            s.addWidget(on)
            s.setFixedSize(w, theme.ROW)
            row.addWidget(s)
        row.addStretch()
        d = QDate.fromString(value, "yyyy-MM-dd")
        self.edit.setDate(d if d.isValid() else QDate.currentDate())
        self._show(d.isValid())
        self.edit.dateChanged.connect(lambda d: self.slot(d.toString("yyyy-MM-dd")))

    def _show(self, on):
        for s in self.cells:
            s.setCurrentIndex(int(on))

    def _today(self):
        self._show(True)
        self.edit.setFocus()
        self.slot(self.edit.date().toString("yyyy-MM-dd"))

    def _clear(self):
        self._show(False)
        self.slot("")


class Note(QTextBrowser):
    """Hinweis mit Verweisen. Die Höhe steht mit dem ersten Text fest, danach rollt er im Feld."""

    def __init__(self):
        super().__init__()
        self.setObjectName("note")
        self.setOpenLinks(False)
        self.document().setDocumentMargin(0)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.rows = 0
        self.html = ""

    def show_lines(self, html: str):
        if html == self.html:
            return
        self.html = html
        self.setHtml(html)
        if not self.rows:
            self.rows = min(html.count("<br>") + 1, 5)
            self.setFixedHeight(self.rows * self.fontMetrics().lineSpacing() + 4)


def combo(options, value, slot) -> Combo:
    """options: (Wert, Text). Ein fremder Wert bleibt wählbar."""
    w = Combo()
    if value not in [o for o, _ in options]:
        options = [*options, (value, str(value))]
    for v, t in options:
        w.addItem(t, v)
    w.setCurrentIndex([o for o, _ in options].index(value))
    w.currentIndexChanged.connect(lambda i: slot(w.itemData(i)))
    return w


class Grid(QTableWidget):
    """Tabelle ohne eigenen Rollbalken.

    Nur die Spalten in `fixed` (feste Texte) bestimmen die Zeilenhöhe. Eingaben enden mit „…“ und stehen ganz im Hinweis.
    """
    ROW = 34
    fixed: tuple[int, ...] = ()

    def __init__(self, heads, widths):
        super().__init__(0, len(heads))
        self.widths = widths
        self.setHorizontalHeaderLabels(heads)
        self.verticalHeader().hide()
        self.setObjectName("grid")
        self.setWordWrap(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        h = self.horizontalHeader()
        h.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        h.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.verticalHeader().setMinimumSectionSize(34)

    def wheelEvent(self, e):
        e.ignore()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        total, w = sum(self.widths), self.viewport().width()
        for i, x in enumerate(self.widths):
            self.setColumnWidth(i, int(w * x / total))
        self.fit()

    def fit(self):
        fm = self.fontMetrics()
        for r in range(self.rowCount()):
            need = self.ROW
            for c in self.fixed:
                if (it := self.item(r, c)) and self.columnSpan(r, c) == 1:
                    room = self.columnWidth(c) - (44 if it.flags() & Qt.ItemFlag.ItemIsUserCheckable else 20)
                    need = max(need, fm.boundingRect(0, 0, max(room, 40), 9999, Qt.TextFlag.TextWordWrap, it.text()).height() + 12)
            if self.rowHeight(r) != need:
                self.setRowHeight(r, need)
        h = self.horizontalHeader().sizeHint().height() + sum(self.rowHeight(i) for i in range(self.rowCount())) + 4
        if h != self.height():
            self.setFixedHeight(h)


def _tip(it: QTableWidgetItem):
    it.tableWidget().blockSignals(True)
    it.setToolTip(it.text())
    it.tableWidget().blockSignals(False)


class RowsField(QWidget):
    """Frei ausfüllbare Tabelle. Die letzte Zeile ist immer leer."""

    def __init__(self, f: F, rows: list[dict], slot):
        super().__init__()
        self.f, self.slot = f, slot
        self.rows = [dict(r) for r in rows]
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        self.grid = Grid([c[1] for c in f.cols] + [""], [c[2] for c in f.cols] + [9])
        self.grid.setAccessibleName(f.label)
        self.grid.itemChanged.connect(self._edited)
        box.addWidget(self.grid)
        self._fill()

    def _fill(self):
        g = self.grid
        g.blockSignals(True)
        g.setRowCount(0)
        g.setRowCount(len(self.rows) + 1)
        for r in range(len(self.rows) + 1):
            row = self.rows[r] if r < len(self.rows) else {}
            for c, (key, _, _, options) in enumerate(self.f.cols):
                v = str(row.get(key, "") or "")
                if options and options != ("",):
                    g.setCellWidget(r, c, combo([("", "")] + [(o, o) for o in options], v, lambda x, r=r, key=key: self._put(r, key, x)))
                else:
                    g.setItem(r, c, it := QTableWidgetItem(engine.german_date(v)))
                    it.setToolTip(it.text())
            if r < len(self.rows):
                b = QToolButton()
                b.setText("×")
                b.setToolTip("Zeile entfernen")
                b.setAccessibleName("Zeile entfernen")
                b.clicked.connect(lambda _=0, r=r: self._drop(r))
                g.setCellWidget(r, len(self.f.cols), b)
            else:
                it = QTableWidgetItem("")
                it.setFlags(Qt.ItemFlag.NoItemFlags)
                g.setItem(r, len(self.f.cols), it)
        g.blockSignals(False)
        g.fit()

    def _edited(self, it):
        if it.column() < len(self.f.cols):
            _tip(it)
            self._put(it.row(), self.f.cols[it.column()][0], it.text())

    def _put(self, r, key, value):
        new = r >= len(self.rows)
        if new:
            if not value:
                return
            self.rows.append({})
        self.rows[r][key] = value
        self.slot([dict(x) for x in self.rows])
        if new:
            QTimer.singleShot(0, self._fill)
        else:
            self.grid.fit()

    def _drop(self, r):
        del self.rows[r]
        self.slot([dict(x) for x in self.rows])
        QTimer.singleShot(0, self._fill)


class ResultsField(Grid):
    """Prüfpunkte mit Ergebnis. rows: (Kennung, Text, Soll, Pflicht, Gruppe)"""

    def __init__(self, rows, values: dict, answers, slot, measure: bool = False, hidden=(), on_hide=None, off=()):
        """`off`: Punkte, die nicht gelten. Sie behalten ihre Zeile, lassen sich aber nicht ausfüllen."""
        self.cols = ["text"] + (["soll", "w"] if measure else []) + ["r", "n"]
        heads = ["Prüfpunkt"] + (["Soll", "Ist"] if measure else []) + ["Ergebnis", "Bemerkung"]
        super().__init__(heads, [27, 25, 13, 16, 19] if measure else [48, 18, 34])
        self.data = {k: dict(v) for k, v in values.items() if isinstance(v, dict)}
        self.slot, self.on_hide = slot, on_hide
        self.fixed = tuple(i for i, k in enumerate(self.cols) if k in ("text", "soll"))
        self.setAccessibleName("Prüfpunkte")
        ro = Qt.ItemFlag.ItemIsEnabled
        last = ""
        self.keys: list[str | None] = []
        for id_, text, soll, must, group in rows:
            if group and group != last:
                last = group
                r = self.rowCount()
                self.insertRow(r)
                it = QTableWidgetItem(group)
                it.setFlags(ro)
                f = it.font()
                f.setBold(True)
                it.setFont(f)
                self.setItem(r, 0, it)
                self.setSpan(r, 0, 1, len(self.cols))
                self.keys.append(None)
            r = self.rowCount()
            self.insertRow(r)
            self.keys.append(id_)
            v = self.data.get(id_, {})
            for c, k in enumerate(self.cols):
                if k == "r":
                    w = combo(answers, str(v.get("r", "")), lambda x, id_=id_: self._put(id_, "r", x))
                    w.setEnabled(id_ not in off)
                    self.setCellWidget(r, c, w)
                    continue
                it = QTableWidgetItem({"text": text, "soll": soll}.get(k, str(v.get(k, ""))))
                it.setData(Item, id_)
                if k in ("text", "soll"):
                    it.setFlags(ro)
                if k == "text" and not must:
                    it.setFlags(ro | Qt.ItemFlag.ItemIsUserCheckable)
                    it.setCheckState(Qt.CheckState.Unchecked if id_ in hidden else Qt.CheckState.Checked)
                    it.setToolTip("Haken entfernen, dann entfällt der Punkt im Dokument")
                if k in ("w", "n"):
                    it.setToolTip(it.text())
                if id_ in off:
                    it.setFlags(Qt.ItemFlag.NoItemFlags)
                self.setItem(r, c, it)
        self.itemChanged.connect(self._edited)
        self.fit()

    def _edited(self, it):
        k = self.cols[it.column()]
        if k == "text":
            self.on_hide(it.data(Item), it.checkState() == Qt.CheckState.Unchecked)
        elif k in ("w", "n"):
            _tip(it)
            self._put(it.data(Item), k, it.text())

    def _put(self, id_, k, v):
        self.data.setdefault(id_, {})[k] = v
        self.slot({a: dict(b) for a, b in self.data.items()})


# --- Vorschau ---
class PagesView(QWidget):
    """Zeichnet nur sichtbare Seiten."""
    GAP = 16

    def __init__(self):
        super().__init__()
        self.lay = None
        self.cache: dict[int, QImage] = {}

    def show_layout(self, lay):
        self.lay, self.cache = lay, {}
        self._measure()
        self.update()

    def _rects(self) -> list[QRect]:
        out, y, w = [], self.GAP, max(self.width() - 2 * self.GAP, 50)
        for s in self.lay.pages if self.lay else ():
            h = int(w * s.size[1] / s.size[0])
            out.append(QRect(self.GAP, y, w, h))
            y += h + self.GAP
        return out

    def _measure(self):
        r = self._rects()
        self.setMinimumHeight(r[-1].bottom() + self.GAP if r else 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.oldSize().width() != e.size().width():
            self.cache = {}
            self._measure()

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            self._paint(p, e)
        finally:  # siehe Canvas.paintEvent
            p.end()

    def _paint(self, p, e):
        ratio = self.devicePixelRatioF()
        for i, r in enumerate(self._rects()):
            if r.intersects(e.rect()):
                if i not in self.cache:
                    self.cache[i] = self.lay.image_of(i, round(r.width() * ratio))
                p.drawImage(r, self.cache[i])
        for i in [i for i in self.cache if len(self.cache) > 14 and not self._rects()[i].intersects(e.rect())]:
            del self.cache[i]


# --- Fenster ---
class DocWindow(QWidget):
    show_device = Signal(str)

    def __init__(self, doc: Doc, parent=None, save=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.doc = doc
        self.setObjectName("docs")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle("Dokumente")
        self.setMinimumSize(900, 560)
        self.resize(1440, 880)
        self.key, self.run = "projektdaten", ""
        self.mine = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._bar())
        self.split = QSplitter()
        self.list = QListWidget()
        self.list.setObjectName("doclist")
        self.list.setMinimumWidth(230)
        self.list.setAccessibleName("Dokumente")
        self.list.currentItemChanged.connect(self._picked)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setMinimumWidth(430)
        fixed_scroll(self.scroll)
        fixed_scroll(self.list)
        self.view = PagesView()
        self.preview = QScrollArea()
        self.preview.setObjectName("preview")
        self.preview.setWidgetResizable(True)
        self.preview.setWidget(self.view)
        self.preview.setMinimumWidth(220)
        fixed_scroll(self.preview)
        for w, n in ((self.list, 260), (self.scroll, 620), (self.preview, 560)):
            self.split.addWidget(w)
        self.split.setSizes([260, 620, 560])
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 1)
        self.split.setChildrenCollapsible(False)
        outer.addWidget(self.split, 1)
        self.timer = QTimer(self, singleShot=True, interval=350)
        self.timer.timeout.connect(self.refresh)
        self.stale = QTimer(self, singleShot=True, interval=400)
        self.stale.timeout.connect(self.rebuild)
        doc.changed.connect(self._doc_changed)
        doc.replaced.connect(self._replaced)
        if save:
            QShortcut(QKeySequence.StandardKey.Save, self, save)
        geom = QSettings().value("dokumente/lage")
        if geom:
            self.restoreGeometry(geom)
        self._new_project()

    def _bar(self) -> QWidget:
        w = QWidget()
        w.setObjectName("docbar")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(w)
        row.setContentsMargins(16, 8, 12, 8)
        row.setSpacing(8)
        self.head = Slot(1, "heading", Qt.AlignmentFlag.AlignVCenter)
        self.state = Slot(1, align=Qt.AlignmentFlag.AlignVCenter)
        for t in (self.head, self.state):
            row.addWidget(t, 1)
        self.blank = QCheckBox("Leere Felder als Formular")
        self.blank.setToolTip("Druckt auch leere Wahlfelder mit Schreiblinien, zum Ausfüllen vor Ort")
        self.blank.toggled.connect(lambda _: self.timer.start(0))
        row.addWidget(self.blank)
        self.layout_btn = QToolButton()
        self.layout_btn.setText("Aufbau")
        self.layout_btn.setProperty("box", True)
        self.layout_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.layout_menu = QMenu(self)
        self.layout_menu.aboutToShow.connect(self._fill_layouts)
        self.layout_btn.setMenu(self.layout_menu)
        row.addWidget(self.layout_btn)
        row.addWidget(button("Als ODT …", lambda: self.export("odt")))
        row.addWidget(button("PDF ausgeben …", lambda: self.export("pdf"), primary=True))
        return w

    # --- Zustand ---
    @property
    def book(self) -> Book:
        return Book(self.doc.project, self.doc.coverages, self.doc.analyse)

    @property
    def d(self) -> Document | None:
        return BY_KEY.get(self.key)

    def _new_project(self):
        self.project_id = id(self.doc.project)
        if use_profile(self.book):
            self._changed()
        self.rebuild()

    def _replaced(self):
        if not self.isVisible():
            return
        if self.d and self.d.multi and self.run not in self.book.runs(self.d):
            self.run = ""
        self.rebuild()

    def _doc_changed(self):
        if not self.mine and self.isVisible():
            self.stale.start()

    def showEvent(self, e):
        super().showEvent(e)
        if self.project_id != id(self.doc.project):
            self._new_project()
        else:
            self.rebuild()

    def closeEvent(self, e):
        w = QApplication.focusWidget()
        if w and self.isAncestorOf(w):
            w.clearFocus()  # übernimmt eine Zelle, die noch bearbeitet wird
        QSettings().setValue("dokumente/lage", self.saveGeometry())
        super().closeEvent(e)

    def _changed(self):
        self.mine = True
        self.doc.touch()
        self.mine = False
        self.timer.start()

    def set_value(self, f: F, v):
        self.book.set(f, v, self.run)
        if f.key.startswith(engine.PROFILE):
            pr = profile()
            pr.setdefault("werte", {})[f.key] = v
            save_profile(pr)
        self._changed()

    # --- Liste ---
    def _fill_list(self):
        book = self.book
        self.list.blockSignals(True)
        self.list.clear()

        def head(t):
            it = QListWidgetItem(t)
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            f = it.font()
            f.setBold(True)
            it.setFont(f)
            it.setSizeHint(QSize(0, 38))
            it.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
            self.list.addItem(it)

        def add(key, title, n=0):
            it = QListWidgetItem(title + (f"  ({n})" if n else ""))
            it.setData(Item, key)
            it.setSizeHint(QSize(0, 32))
            it.setToolTip(f"{n} Pflichtangaben offen" if n else "")
            self.list.addItem(it)
            if key == self.key:
                self.list.setCurrentItem(it)
        add(WHOLE, "Gesamtdokumentation")
        for g in dict.fromkeys(d.group for d in DOCUMENTS):
            head(g)
            for d in DOCUMENTS:
                if d.group == g:
                    n = sum(len(book.missing(d, r)) for r in book.runs(d)) if d.multi else len(book.missing(d))
                    add(d.key, SHORT.get(d.key, d.title), 0 if d.optional and not self._touched(d) or d.alone and not signs.planned(book.p) else n)
        self.list.blockSignals(False)

    def _touched(self, d: Document) -> bool:
        return d.key == self.key or d.key in engine.bundle_members(self.book)

    def _picked(self, it):
        if it and it.data(Item):
            self.open(it.data(Item))

    def open(self, key: str, run: str = ""):
        self.key = key
        runs = self.book.runs(self.d) if self.d and self.d.multi else []
        self.run = run or (runs[-1] if runs else "")
        self.rebuild(top=True)

    # --- Formular ---
    def rebuild(self, top: bool = False):
        self.stale.stop()
        at = 0 if top else self.scroll.verticalScrollBar().value()
        body = QWidget()
        body.setObjectName("side")
        self.box = QVBoxLayout(body)
        self.box.setContentsMargins(20, 16, 20, 24)
        self.box.setSpacing(8)
        self.notes: list = []
        if self.key == WHOLE:
            self._whole_form()
        else:
            self._form(self.d)
        self.box.addStretch()
        self.scroll.setWidget(body)
        self.refresh()
        QTimer.singleShot(0, self.scroll, lambda: self.scroll.verticalScrollBar().setValue(at))

    def _whole_form(self):
        book = self.book
        self.box.addWidget(label("Alle gewählten Dokumente in einer Datei, mit Deckblatt und Inhaltsverzeichnis. "
                                 "Angaben, die mehrere Dokumente brauchen, stehen nur einmal darin.", "muted", True))
        members = engine.bundle_members(book)

        def toggle(key, on):
            now = [k for k in engine.bundle_members(self.book) if k != key] + ([key] if on else [])
            self.doc.project.docs["gesamt"] = [d.key for d in DOCUMENTS if d.key in now]
            self._changed()
        for g in GROUPS + tuple(x for x in dict.fromkeys(d.group for d in DOCUMENTS) if x not in GROUPS):
            ds = [d for d in DOCUMENTS if d.group == g and not d.internal and not d.alone]
            if not ds:
                continue
            self.box.addWidget(label(g, "section"))
            for d in ds:
                c = QCheckBox(d.title)
                c.setChecked(d.key in members)
                c.toggled.connect(lambda on, k=d.key: toggle(k, on))
                self.box.addWidget(c)
        self.box.addWidget(label("Hinweisschild, Informationsblatt und Merkblatt werden einzeln ausgegeben. "
                                 "Interne Unterlagen mit Preisen kommen nie in diese Datei.", "muted", True))

    def _form(self, d: Document):
        book = self.book
        if d.basis:
            self.box.addWidget(label(f"Grundlage: {d.basis}", "muted", True))
        if d.internal:
            self.box.addWidget(label("Nur für den Errichter, nicht Teil der Gesamtdokumentation.", "muted", True))
        if d.multi and not self._runs_row(d):
            return
        for s in book.sections(d):
            self._section(d, s, book)
        self.box.addSpacing(8)
        self.box.addWidget(button("Eigenen Abschnitt hinzufügen …", self.add_section), 0, Qt.AlignmentFlag.AlignLeft)
        a = book.layout(d.key)
        self.box.addWidget(label("Freier Text", "section"))
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        for i, (k, t) in enumerate((("vor", "Am Anfang"), ("nach", "Am Ende"))):
            g.addWidget(self._label(t), i, 0, Qt.AlignmentFlag.AlignTop)
            w = LongText(a[k], lambda v, k=k: (self.book.layout(d.key).__setitem__(k, v), self._changed()))
            w.setAccessibleName(t)
            g.addWidget(w, i, 1)
        self.box.addLayout(g)

    def _runs_row(self, d) -> bool:
        book, row = self.book, QHBoxLayout()
        runs = book.runs(d)
        if runs and self.run not in runs:
            self.run = runs[-1]
        if runs:
            w = combo([(r, pages.run_title(book, d, r)) for r in runs], self.run, lambda r: self.open(d.key, r))
            w.setAccessibleName("Termin")
            row.addWidget(w, 1)

        def new():
            run = self.book.add_run(d)
            self._changed()
            self.open(d.key, run)

        def drop():
            if QMessageBox.question(self, "Protokoll löschen", f"„{pages.run_title(self.book, d, self.run)}“ mit allen Einträgen löschen?") == QMessageBox.StandardButton.Yes:
                self.book.remove_run(d, self.run)
                self._changed()
                self.open(d.key)
        row.addWidget(button("Neues Protokoll", new, primary=not runs))
        if runs:
            row.addWidget(button("Löschen", drop))
        else:
            row.addWidget(label("Für jede Wartung ein eigenes Protokoll.", "muted"), 1)
        self.box.addLayout(row)
        return bool(runs)

    def _label(self, text, tip=""):
        w = label(text, "", True)
        w.setFixedWidth(150)
        w.setContentsMargins(0, 5, 0, 0)
        w.setToolTip(tip)
        return w

    def _section(self, d: Document, s: Section, book: Book):
        self.box.addSpacing(6)
        row = QHBoxLayout()
        locked = book.locked(s)
        on = locked or not book.hidden(d, s.key)
        if locked:
            row.addWidget(label(s.title, "section"))
        else:
            c = QCheckBox(s.title)
            c.setObjectName("section")
            c.setChecked(on)
            c.setToolTip("Haken entfernen, dann entfällt der Abschnitt")
            c.toggled.connect(lambda v: (self.book.set_hidden(d, s.key, not v), self._changed(), self.stale.start(0)))
            row.addWidget(c)
        row.addStretch()
        more = QToolButton()
        more.setText("⋯")
        more.setAccessibleName(f"Abschnitt {s.title} anpassen")
        more.setToolTip("Verschieben, umbenennen, Feld hinzufügen")
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more.setProperty("plain", True)
        m = QMenu(more)
        m.addAction("Nach oben", lambda: self._layout(lambda b: b.move(d, s.key, -1)))
        m.addAction("Nach unten", lambda: self._layout(lambda b: b.move(d, s.key, 1)))
        m.addAction("Umbenennen …", lambda: self.rename(d, s))
        m.addAction("Feld hinzufügen …", lambda: self.add_field(d, s))
        if any(x["key"] == s.key for x in book.layout(d.key)["eigene"]):
            m.addAction("Abschnitt löschen", lambda: self.remove_own(d, s.key, s.title))
        more.setMenu(m)
        row.addWidget(more)
        self.box.addLayout(row)
        if s.intro:
            self.box.addWidget(label(s.intro, "muted", True))
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(8)
        for f in s.fields:
            if f.kind != "sign":
                self._field(g, d, s, f, book, on and book.applies(f, self.run))
        self.box.addLayout(g)

    def _field(self, g: QGridLayout, d: Document, s: Section, f: F, book: Book, active: bool = True):
        """Abgewählte und nicht zutreffende Felder bleiben an ihrem Platz und sind gesperrt."""
        r = g.rowCount()
        shown = f.must or not book.hidden(d, f.key)
        wide = f.kind in ("table", "checks", "auto")
        single = len(s.fields) == 1 and wide
        own = f.key.removeprefix("w.").startswith("eigen.")
        if not single:
            cell = QHBoxLayout()
            cell.setSpacing(4)
            if f.must:
                cell.addWidget(self._label(f.label, f.help) if not wide else label(f.label, "", True), 1 if wide else 0)
            else:
                c = QCheckBox("" if not wide else f.label)
                c.setProperty("inline", not wide)
                c.setChecked(shown)
                c.setToolTip("Haken entfernen, dann entfällt der Punkt. Leere Punkte entfallen von selbst.")
                c.setAccessibleName(f"{f.label} drucken")
                c.setEnabled(active)
                c.toggled.connect(lambda v: (self.book.set_hidden(d, f.key, not v), self._changed(), self.stale.start(0)))
                cell.addWidget(c, 0, Qt.AlignmentFlag.AlignTop)
                if not wide:
                    t = self._label(f.label, f.help)
                    t.setFixedWidth(126)
                    cell.addWidget(t)
            if own:
                x = QToolButton()
                x.setText("×")
                x.setToolTip("Eigenes Feld löschen")
                x.setAccessibleName(f"{f.label} löschen")
                x.clicked.connect(lambda _=0: self.remove_own(d, f.key, f.label))
                cell.addWidget(x, 0, Qt.AlignmentFlag.AlignTop)
            g.addLayout(cell, r, 0, 1, 2 if wide else 1, Qt.AlignmentFlag.AlignTop)
        w = self._editor(d, f, book)
        if w is None:
            return
        w.setEnabled(active and shown)
        if f.help:
            w.setToolTip(f.help) if not isinstance(w, QLineEdit | QPlainTextEdit) else w.setPlaceholderText(f.help)
        if not isinstance(w, QWidget) or not w.accessibleName():
            w.setAccessibleName(f.label)
        g.addWidget(w, r + 1 if wide and not single else r, 0 if wide else 1, 1, 2 if wide else 1)

    def _editor(self, d: Document, f: F, book: Book) -> QWidget | None:
        v = book.get(f, self.run) if f.kind != "auto" else None
        put = lambda x: self.set_value(f, x)
        redo = any(g.when for s in d.sections for g in s.fields)
        if f.kind == "text":
            w = QLineEdit(v)
            w.textEdited.connect(put)
            return w
        if f.kind == "long":
            return LongText(v, put)
        if f.kind == "date":
            return DateField(v, put)
        if f.kind == "choice":
            return combo([("", "Bitte wählen")] + [(o, o) for o in f.options], v, lambda x: (put(x), redo and self.stale.start(0)))
        if f.kind == "multi":
            return self._multi(f, v, put)
        if f.kind == "table":
            return RowsField(f, v, put)
        if f.kind == "checks":
            hide = book.layout(d.key)["aus"]
            return ResultsField([(k, t, "", must, "") for k, t, must in f.options], v, ANSWERS, put,
                                hidden=[k for k, _, _ in f.options if f"{f.key}:{k}" in hide],
                                on_hide=lambda k, off: (self.book.set_hidden(d, f"{f.key}:{k}", off), self._changed()))
        return self._auto(d, f, book)

    def _multi(self, f: F, v: list, put) -> QWidget:
        w = QWidget()
        box = QVBoxLayout(w)
        box.setContentsMargins(0, 4, 0, 0)
        box.setSpacing(4)
        now = list(v)
        own = [x for x in v if x not in f.options]

        def write():
            put([o for o in f.options if o in now] + [x.strip() for x in extra.toPlainText().split("\n") if x.strip()])

        def toggle(o, on):
            now.append(o) if on else now.remove(o)
            write()
        for o in f.options:
            c = QCheckBox(o)
            c.setChecked(o in now)
            c.toggled.connect(lambda on, o=o: toggle(o, on))
            box.addWidget(c)
        extra = LongText("\n".join(own), lambda _: write())
        extra.setPlaceholderText("Weitere, je Zeile eine")
        extra.setAccessibleName(f"{f.label}, weitere")
        box.addWidget(extra)
        return w

    def _auto(self, d: Document, f: F, book: Book) -> QWidget:
        k = f.key.removeprefix("auto.")
        w = QWidget()
        box = QVBoxLayout(w)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)

        def store(key):
            def put(v):
                self.book.values[key] = v
                self._changed()
            return put
        hide = lambda id_, off: (self.book.set_hidden(d, id_, off), self._changed())
        if k.startswith("pruef_"):
            ts = [t for t in auto.tests(book) if t.group == k]
            aus = book.layout(d.key)["aus"]
            off = []
            if k == "pruef_kameras":
                kinds = dict((t.id.split(".")[-1], t.text) for t in ts if not t.must)
                if kinds:
                    row = QHBoxLayout()
                    row.addWidget(label("An allen Kameras:", "muted"))
                    for id_, text in kinds.items():
                        c = QCheckBox(text)
                        c.setChecked(id_ not in aus)
                        c.toggled.connect(lambda on, id_=id_: (hide(id_, not on), self.stale.start(0)))
                        row.addWidget(c)
                    row.addStretch()
                    box.addLayout(row)
                off = [t.id for t in ts if not t.must and t.id.split(".")[-1] in aus]
            if ts:
                box.addWidget(ResultsField([(t.id, t.text, t.soll, t.must, t.head) for t in ts], auto.results(book), RESULTS,
                                           store("pruefung.punkte"), True, aus, hide, off))
            else:
                box.addWidget(label("Noch nichts geplant.", "muted"))
            return w
        if k == "wartung":
            key = f"{self.run}/w.ergebnisse"
            box.addWidget(ResultsField([(str(r["aufgabe"]), str(r["aufgabe"]), "", True, "") for r in auto.plan_tasks(book)],
                                       auto._dict(book.values.get(key)), RESULTS, store(key)))
            return w
        if k == "unterlagen":
            box.addWidget(ResultsField([(x, BY_KEY[x].title, "", True, "") for x in auto.handover_docs(book)],
                                       auto._dict(book.values.get("uebergabe.unterlagen")), ANSWERS, store("uebergabe.unterlagen")))
            return w
        note = Note()
        note.anchorClicked.connect(lambda u: self.show_device.emit(u.toString()))
        box.addWidget(note)

        def show():
            from html import escape
            b = self.book
            if not f.must and not b.filled(f, self.run):
                note.show_lines("Kommt aus der Planung. Noch leer, entfällt deshalb.")
                return
            miss = auto.missing(b, f.key, self.run) if f.must else []
            t = "Kommt aus der Planung."
            if miss:
                t += "".join("<br>" + (f"<a href='{dev}'>{escape(m)}</a>" if dev else escape(m)) for m, dev in miss[:12])
                t += f"<br>und {len(miss) - 12} weitere" if len(miss) > 12 else ""
            note.show_lines(t)
        self.notes.append(show)
        return w

    # --- Aufbau ändern ---
    def _layout(self, fn):
        fn(self.book)
        self._changed()
        self.rebuild()

    def _ask(self, title, text, old="") -> str:
        t, ok = QInputDialog.getText(self, title, text, text=old)
        return t.strip() if ok else ""

    def rename(self, d, s):
        if t := self._ask("Abschnitt umbenennen", "Überschrift:", s.title):
            self._layout(lambda b: b.layout(d.key)["titel"].__setitem__(s.key, t))

    def add_section(self):
        if t := self._ask("Eigener Abschnitt", "Überschrift:"):
            self._layout(lambda b: b.add_section(self.d, t))

    def add_field(self, d, s):
        dlg = QDialog(self)
        dlg.setWindowTitle("Feld hinzufügen")
        g = QGridLayout(dlg)
        name = QLineEdit()
        kind = {"v": "text"}
        g.addWidget(label("Bezeichnung"), 0, 0), g.addWidget(name, 0, 1)
        g.addWidget(label("Art"), 1, 0), g.addWidget(combo(KINDS, "text", lambda v: kind.update(v=v)), 1, 1)
        must = QCheckBox("Pflichtangabe, steht auch leer im Dokument")
        g.addWidget(must, 2, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Hinzufügen")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        bb.accepted.connect(dlg.accept), bb.rejected.connect(dlg.reject)
        g.addWidget(bb, 3, 0, 1, 2)
        if dlg.exec() and name.text().strip():
            self._layout(lambda b: b.add_field(d, s.key, name.text().strip(), kind["v"], must.isChecked()))

    def remove_own(self, d, key, title):
        if QMessageBox.question(self, "Löschen", f"„{title}“ aus diesem Dokument löschen?") == QMessageBox.StandardButton.Yes:
            self._layout(lambda b: b.remove_own(d, key))

    def _templates(self) -> dict:
        try:
            v = json.loads(QSettings().value("dokumente/aufbau", "{}") or "{}")
            return v if isinstance(v, dict) else {}
        except (ValueError, TypeError):
            return {}

    def _fill_layouts(self):
        m = self.layout_menu
        m.clear()
        m.addAction("Als Vorlage speichern …", self.save_layout)
        names = self._templates()
        if names:
            m.addSeparator()
            for n in names:
                m.addAction(f"„{n}“ verwenden", lambda n=n: self.use_layout(self._templates()[n]))
            x = m.addMenu("Vorlage löschen")
            for n in names:
                x.addAction(n, lambda n=n: QSettings().setValue("dokumente/aufbau", json.dumps({k: v for k, v in self._templates().items() if k != n})))
        m.addSeparator()
        m.addAction("Auf Vorgabe zurücksetzen", lambda: self.use_layout({}))
        m.addSeparator()
        m.addAction("Firmenlogo wählen …", self.pick_logo)
        if profile().get("logo"):
            m.addAction("Firmenlogo entfernen", lambda: self.set_logo(None))

    def save_layout(self):
        if n := self._ask("Aufbau als Vorlage speichern", "Name:"):
            QSettings().setValue("dokumente/aufbau", json.dumps({**self._templates(), n: self.book.layout_template()}, ensure_ascii=False))

    def use_layout(self, template):
        """Ersetzt nur den Aufbau. Eingetragene Werte bleiben erhalten."""
        if QMessageBox.question(self, "Aufbau ersetzen", "Den Aufbau aller Dokumente in diesem Projekt ersetzen? Eingetragene Angaben bleiben erhalten.") \
                == QMessageBox.StandardButton.Yes:
            self._layout(lambda b: b.use_template(template))

    def pick_logo(self):
        f, _ = QFileDialog.getOpenFileName(self, "Firmenlogo", "", "Bilder (*.png *.jpg *.jpeg *.webp *.svg *.bmp)")
        if f:
            img = QImage(f)
            if img.isNull():
                QMessageBox.warning(self, "Firmenlogo", "Dieses Bild lässt sich nicht lesen.")
                return
            self.set_logo(img)

    def set_logo(self, img: QImage | None):
        pr = profile()
        if img is None:
            pr.pop("logo", None)
        else:
            if max(img.width(), img.height()) > 900:
                img = img.scaled(900, 900, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            data = QByteArray()
            buf = QBuffer(data)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            img.save(buf, "PNG")
            pr["logo"] = base64.b64encode(bytes(data)).decode()
        save_profile(pr)
        self.timer.start(0)

    # --- Ausgabe ---
    def make(self) -> pages.Layout | None:
        book, empty = self.book, self.blank.isChecked()
        if self.key == WHOLE:
            return pages.whole(self.doc, book, empty=empty, profile=profile())
        if self.d.multi and not self.run:
            return None
        return pages.single(self.doc, book, self.d, self.run, empty, profile())

    def refresh(self):
        """Liste, Hinweise und Vorschau. Das Formular selbst bleibt stehen."""
        self.timer.stop()
        book = self.book
        self._fill_list()
        for n in self.notes:
            n()
        d = self.d
        self.head.setText(d.title if d else "Gesamtdokumentation")
        if d:
            n = 0 if d.multi and not self.run else len(book.missing(d, self.run))
        else:
            n = sum(len(book.missing(BY_KEY[k], r)) for k in engine.bundle_members(book) for r in (book.runs(BY_KEY[k]) if BY_KEY[k].multi else [""]))
        self.state.setText("" if d and d.multi and not self.run else "Alle Pflichtangaben vorhanden" if not n else
                           "1 Pflichtangabe offen" if n == 1 else f"{n} Pflichtangaben offen")
        self.state.setObjectName("bad" if n else "good")
        self.state.style().polish(self.state)
        self.view.show_layout(self.make())

    def export(self, kind: str):
        w = QApplication.focusWidget()
        if w and self.isAncestorOf(w):
            w.clearFocus()
        lay = self.make()
        if lay is None:
            return
        book = self.book
        title = pages.run_title(book, self.d, self.run) if self.d else "Dokumentation"
        n = self.state.objectName() == "bad" and not self.blank.isChecked()
        if n and self.d is None:
            r = QMessageBox.question(self, "Ausgeben", f"{self.state.text()}. An diesen Stellen stehen leere Linien. Trotzdem ausgeben?")
            if r != QMessageBox.StandardButton.Yes:
                return
        name = f"{self.doc.project.name} {title}".replace("/", "-")
        folder = Path(QSettings().value("ordner/projekt", "") or Path.home())
        flt, ext = ("PDF (*.pdf)", ".pdf") if kind == "pdf" else ("OpenDocument, für Word und LibreOffice (*.odt)", ".odt")
        f, _ = QFileDialog.getSaveFileName(self, "Ausgeben", str(folder / (name + ext)), flt)
        if not f:
            return
        if not f.lower().endswith(ext):
            f += ext
            if Path(f).exists() and QMessageBox.question(self, "Ausgeben", f"„{Path(f).name}“ gibt es schon. Ersetzen?") != QMessageBox.StandardButton.Yes:
                return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.write(f, kind, title)
        except OSError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Ausgeben", f"Ausgabe nicht möglich: {e.strerror or e}")
            return
        QApplication.restoreOverrideCursor()
        self.state.setText(f"Ausgegeben: {Path(f).name}")

    def write(self, path: str, kind: str, title: str):
        if kind == "pdf":
            self.make().write_pdf(path, f"{self.doc.project.name}, {title}")
            return
        book, empty = self.book, self.blank.isChecked()
        parts = [(pages.run_title(book, d, r), b) for d, r, b in engine.bundle(book, empty=empty)] if self.d is None else \
            [(title, book.blocks(self.d, Context(run=self.run, empty=empty)))]
        pages.write_odt(self.doc, path, parts)
