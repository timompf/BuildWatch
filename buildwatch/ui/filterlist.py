"""Gemeinsamer Aufbau aller Herstellerkataloge: Filterfläche, Schilder, Sortierung, Trefferliste und Datenblatt."""
from __future__ import annotations

import json

from PySide6.QtCore import QEvent, QMimeData, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QFont, QIcon, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QMenu, QPushButton, QStackedLayout, QStyle,
                               QStyledItemDelegate, QStyleOptionButton, QStyleOptionViewItem, QToolButton, QVBoxLayout, QWidget)

from ..similar import similar
from . import datasheet, icons, theme
from .widgets import Combo, FieldReset, Option, Raster, Slot, Tabs, Trimmed, button, cells, fixed_scroll, keep_space, label

CLEAR_TIP = "Leert alle Filter und das Suchfeld. Die Sortierung bleibt."
MIME = "application/x-buildwatch-device"
ROLE = Qt.ItemDataRole.UserRole


def start_drag(source: QWidget, key: str, template: dict, icon) -> None:
    m = QMimeData()
    m.setData(MIME, json.dumps({"type": key, "template": template}).encode())
    d = QDrag(source)
    d.setMimeData(m)
    d.setPixmap(icon.pixmap(32, 32))
    d.setHotSpot(d.pixmap().rect().center())
    d.exec(Qt.DropAction.CopyAction)


def ordered(items: list, sort: tuple, flip: bool = False) -> list:
    """Nach einem Merkmal aus `SORTS` sortiert. Gleiche Werte bleiben in der Reihenfolge des Katalogs."""
    _, _, value, down, _ = sort
    if not value:
        return items[::-1] if flip else items
    known = [p for p in items if value(p) is not None]
    return sorted(known, key=value, reverse=down != flip) + [p for p in items if value(p) is None]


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
        for text, font, role, top in ((prod.name.removeprefix(f"{prod.maker} "), f, QPalette.ColorRole.Text, 0),
                                      (o.widget.facts(prod, r.width() > 380, i.data(ROLE + 1) or ""), o.font, QPalette.ColorRole.PlaceholderText, half)):
            p.setFont(font)
            p.setPen(o.palette.color(role))
            line = QRect(r.left(), r.top() + top, r.width(), half)
            p.drawText(line, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, line.width()))


class TwoLines(QStyledItemDelegate):
    """Zeile zum Ankreuzen: Name, darunter der Text aus `ROLE + 1`. Gesperrte Kästchen sind blass."""

    def sizeHint(self, o, i):
        return QSize(120, 46)

    def paint(self, p, o, i):
        o = QStyleOptionViewItem(o)
        self.initStyleOption(o, i)
        lines = o.text, i.data(ROLE + 1) or ""
        o.text, o.icon = "", QIcon()
        o.features &= ~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
        style = o.widget.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, o, p, o.widget)
        box = QStyleOptionButton()
        box.rect = self._box(o.rect)
        box.palette = o.palette
        S = QStyle.StateFlag
        box.state = (S.State_On if o.checkState == Qt.CheckState.Checked else S.State_Off) | (
            S.State_Enabled if i.flags() & Qt.ItemFlag.ItemIsUserCheckable else S.State_None)
        p.save()
        if not i.flags() & Qt.ItemFlag.ItemIsUserCheckable:
            p.setOpacity(0.4)
        style.drawPrimitive(QStyle.PrimitiveElement.PE_IndicatorCheckBox, box, p, self.like)
        p.restore()
        r = o.rect.adjusted(36, 4, -8, -4)
        f = QFont(o.font)
        f.setWeight(QFont.Weight.DemiBold)
        half = r.height() // 2
        for n, (text, font, role) in enumerate(((lines[0], f, QPalette.ColorRole.Text), (lines[1], o.font, QPalette.ColorRole.PlaceholderText))):
            p.setFont(font)
            p.setPen(o.palette.color(role))
            line = QRect(r.left(), r.top() + n * half, r.width(), half)
            p.drawText(line, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, line.width()))

    def editorEvent(self, e, model, o, i):
        """Ein Klick irgendwo in die Zeile kreuzt an, nicht nur im Kästchen. Tasten behandelt Qt."""
        if e.type() != QEvent.Type.MouseButtonRelease:
            return e.type() == QEvent.Type.KeyPress and super().editorEvent(e, model, o, i)
        if e.button() != Qt.MouseButton.LeftButton or not i.flags() & Qt.ItemFlag.ItemIsUserCheckable:
            return False
        on = Qt.CheckState(i.data(Qt.ItemDataRole.CheckStateRole)) == Qt.CheckState.Checked
        return model.setData(i, Qt.CheckState.Unchecked if on else Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)

    @staticmethod
    def _box(r: QRect) -> QRect:
        return QRect(r.left() + 10, r.center().y() - 8, 17, 17)

    def __init__(self, parent):
        super().__init__(parent)
        self.like = QCheckBox(parent)  # gibt dem Kästchen das Aussehen aller anderen
        self.like.hide()


class _List(QListWidget):
    template = None  # liefert die Vorlage zu einem Modell
    facts = None  # liefert die Eckdaten: Modell, ausführlich, vorangestellter Text

    def startDrag(self, _):
        if it := self.currentItem():
            p = it.data(ROLE)
            start_drag(self, p.type_key, self.template(p), it.icon())


class FilterList(QWidget):
    """Filter, Sortierung und Trefferliste eines Katalogs.

    Ein Katalog legt `SORTS`, `PAGES` und die Texte fest und liefert `_prepare`, `_limits`, `_active`, `_line`, `clear` und `fill`.
    Seine Modelle haben `name`, `maker` und `type_key`.
    """
    picked = Signal(object)
    taken = Signal(object)  # Modell aus dem Vergleich übernommen, es muss nicht in der Liste stehen
    reset = Signal()
    filled = Signal()
    TAGS = 6  # Zellen für gesetzte Filter über der Liste. Sind es mehr, nennt die letzte den Rest
    # Schlüssel, Beschriftung, Wert (None = keine Angabe, steht immer am Ende), zuerst der größte, Text in der Zeile
    SORTS: list[tuple] = [("", "Katalog", None, False, None)]
    PAGES: tuple[tuple[str, str], ...] = ()  # Titel und Name der Methode, die die Filterseite füllt
    LIMITS: dict[str, tuple[str, list]] = {}
    LIST_NAME = "Modelle"
    NONE = "Kein Modell passt. Einen Filter entfernen oder alle zurücksetzen."

    def __init__(self, beside: bool = False, norm: str = "iec"):
        """`beside`: Filter fest neben der Liste statt zum Aufklappen."""
        super().__init__()
        self.text = ""
        self.beside, self.norm = beside, norm
        self.limits: dict[str, Combo] = {}
        self._prepare()
        self.more = self._panel(beside)
        self.more_btn = QPushButton("Filter")
        self.more_btn.setAutoDefault(False)
        self.more_btn.setProperty("filter", True)
        self.more_btn.setFixedWidth(84)
        self.more_btn.clicked.connect(self._show_more)
        self.sort = Combo()
        self.sort.setAccessibleName("Sortieren nach")
        self.sort.setToolTip("Sortieren nach")
        for k, name, *_ in self.SORTS:
            self.sort.addItem(name, k)
        self.sort.currentIndexChanged.connect(lambda _: self._sorted(False))
        self.flip = QToolButton()
        self.flip.setCheckable(True)
        self.flip.setProperty("flip", True)
        self.flip.setFixedSize(32, 32)
        self.flip.setAccessibleName("Reihenfolge umkehren")
        self.flip.toggled.connect(lambda _: self._sorted())
        self.count = label("", "muted")
        self.clear_btn = button("Alle zurücksetzen", self.clear)
        self.clear_btn.setToolTip(CLEAR_TIP)
        self.clear_btn.setProperty("link", True)
        self.clear_btn.setAutoDefault(False)
        if not beside:
            keep_space(self.clear_btn)
        columns = 3 if beside else 2
        self.tags = Raster(columns, self.TAGS // columns, 24, "Kein Filter gesetzt")
        head = QHBoxLayout()
        head.addWidget(self.count, 1)
        head.addWidget(self.clear_btn)
        self.none = label(self.NONE, "muted", True)
        self.none.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.list = _List()
        fixed_scroll(self.list)
        self.list.template, self.list.facts = self.template, self.facts
        self.list.setItemDelegate(_Row(self.list))
        self.list.setUniformItemSizes(True)
        self.list.setDragEnabled(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setAccessibleName(self.LIST_NAME)
        self.list.itemClicked.connect(lambda i: self.picked.emit(i.data(ROLE)))
        self.list.itemActivated.connect(lambda i: self.picked.emit(i.data(ROLE)))
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(16)
        box = QVBoxLayout()
        box.setSpacing(8)
        tools = QHBoxLayout()
        tools.setSpacing(4)
        if beside:
            self.more_btn.hide()
            self.more_count.hide()
            tools.addWidget(label("Sortieren nach", "muted"))
            tools.addSpacing(4)
        else:
            tools.addWidget(self.more_btn)
            tools.addSpacing(4)
        outer.addLayout(box, 1)
        if beside:
            outer.addWidget(self.more)
        tools.addWidget(self.sort, 1)
        tools.addWidget(self.flip)
        box.addLayout(tools)
        box.addWidget(self.tags)
        box.addLayout(head)
        self.hits = QStackedLayout()  # Liste und Hinweis auf derselben Fläche
        self.hits.addWidget(self.list)
        self.hits.addWidget(self.none)
        box.addLayout(self.hits, 1)
        self.sheet_btn = button("Datenblatt", self.show_sheet)
        self.sheet_btn.setAutoDefault(False)
        self.sheet_btn.setToolTip("Was über das gewählte Modell bekannt ist. Geht auch mit der rechten Maustaste")
        self.like_btn = button("Ähnliche …", self.show_similar)
        self.like_btn.setAccessibleName("Ähnliche Modelle vergleichen")
        self.like_btn.setAutoDefault(False)
        self.list.currentItemChanged.connect(lambda *_: self._sync_buttons())
        self._sync_buttons()
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._row_menu)
        box.addLayout(cells(self.sheet_btn, self.like_btn))

    # --- Was ein Katalog liefert ---
    def _prepare(self):
        """Felder anlegen, bevor die Filterseiten entstehen."""

    def facts(self, p, long: bool = False, lead: str = "") -> str:
        raise NotImplementedError

    def template(self, p) -> dict:
        raise NotImplementedError

    def _active(self) -> list[tuple[int, str, object]]:
        """Gesetzte Filter: Seite, Beschriftung und wie man sie wieder löst."""
        raise NotImplementedError

    def _line(self, p, key: str) -> tuple[list[str], str]:
        """Zusätze der zweiten Zeile und Hinweis zu einem Treffer."""
        raise NotImplementedError

    def _edited(self):
        self.fill()

    def clear(self):
        raise NotImplementedError

    def fill(self) -> int:
        raise NotImplementedError

    # --- Aufbau der Filter ---
    def _limit(self, key: str) -> Combo:
        title, options = self.LIMITS[key]
        c = Combo()
        c.setAccessibleName(title)
        for name, value in options:
            c.addItem(name, value)
        c.currentIndexChanged.connect(lambda _: self._edited())
        FieldReset(c, title)
        self.limits[key] = c
        return c

    def _panel(self, beside: bool) -> QFrame:
        """Filter auf mehreren Seiten. Zum Aufklappen bleibt die Fläche offen, während die Treffer mitlaufen."""
        w = QFrame(self) if beside else QFrame(self, Qt.WindowType.Popup)
        w.setObjectName("popup")
        w.setFixedWidth(400)
        self.pages = QStackedLayout(w)
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(16, 6, 16, 8)
        box.setSpacing(0)
        self.pages.addWidget(page)
        self.tabs = Tabs(" (0)")
        self.tabs.setExpanding(True)
        self.sheets = QStackedLayout()
        for name, build in self.PAGES:
            self.tabs.addTab(name)
            sheet = QWidget(page)  # ohne Elternteil blitzt die Seite beim Aufbau als eigenes Fenster auf
            col = QVBoxLayout(sheet)
            col.setContentsMargins(0, 12, 0, 8)
            col.setSpacing(8)
            getattr(self, build)(col)
            col.addStretch(1)
            self.sheets.addWidget(sheet)
        self.tabs.setVisible(len(self.PAGES) > 1)
        self.tabs.setAccessibleName("Filterseiten")
        self.tabs.currentChanged.connect(self.sheets.setCurrentIndex)
        box.addWidget(self.tabs)
        box.addLayout(self.sheets, 1)
        self.more_count = label("", "muted")
        self.clear_all = button("Alle zurücksetzen", self.clear)
        self.clear_all.setToolTip(CLEAR_TIP)
        self.clear_all.setAutoDefault(False)
        self.clear_all.setProperty("small", True)
        foot = QHBoxLayout()
        foot.addWidget(self.more_count, 1)
        foot.addWidget(self.clear_all)
        box.addLayout(foot)
        return w

    @staticmethod
    def _title(box, text: str, first: bool = False):
        w = label(text, "section")
        if first:
            w.setStyleSheet("padding-top: 0")
        box.addWidget(w)

    @staticmethod
    def _name(text: str):
        w = label(text)
        w.setFixedWidth(theme.LABEL_W)  # Felder aller Seiten an einer Kante
        return w

    # --- Bedienung ---
    def _page(self, i: int):
        self.pages.setCurrentIndex(i)

    def _sorted(self, keep_flip: bool = True):
        if not keep_flip:  # jedes Merkmal beginnt mit seiner üblichen Richtung
            self._quiet(self.flip, False)
        self._edited()
        self.list.scrollToTop()

    @staticmethod
    def _quiet(w, value):
        """Wert setzen, ohne neu zu suchen."""
        w.blockSignals(True)
        if isinstance(w, Option):
            w.banned = False
            w.update()
        w.setChecked(value) if hasattr(w, "setChecked") else w.setCurrentIndex(value) if isinstance(w, Combo) else w.setValue(value)
        w.blockSignals(False)

    def _fit_sheets(self):
        """Jede Filterseite so hoch, wie ihr Inhalt braucht. Erst mit der Gestaltung stimmt die Höhe."""
        for w in (self.more, *self.more.findChildren(QWidget)):
            w.ensurePolished()
        for i in range(self.sheets.count()):
            sheet, box = self.sheets.widget(i), self.sheets.widget(i).layout()
            sheet.setMinimumHeight(box.totalHeightForWidth(self.more.width() - 32) if box.hasHeightForWidth() else box.totalSizeHint().height())

    def showEvent(self, e):
        super().showEvent(e)
        if self.beside:
            self._fit_sheets()
            last = self.like_btn  # Tabulatortaste wie auf dem Bildschirm: erst die Liste, dann die Filter
            for w in self.more.findChildren(QWidget):
                if w.focusPolicy() & Qt.FocusPolicy.TabFocus and w.window() is self.window():
                    self.setTabOrder(last, w)
                    last = w

    def _show_more(self):
        self._page(0)
        self._fit_sheets()
        self.more.resize(self.more.width(), max(self.pages.widget(0).heightForWidth(self.more.width()), self.more.minimumSizeHint().height()))
        at = self.more_btn.mapToGlobal(self.more_btn.rect().topLeft())
        # Am Fenster ausrichten: Wayland verrät nicht, wo es auf dem Bildschirm liegt
        area = QRect(self.window().mapToGlobal(QPoint(0, 0)), self.window().size())
        x = min(self.mapToGlobal(self.rect().topRight()).x() + 12, area.right() - self.more.width())
        y = max(min(at.y() - 40, area.bottom() - self.more.height()), area.top())
        self.more.move(x, y)
        self.more.show()

    # --- Treffer ---
    def _show_active(self):
        active = self._active()
        self.more_btn.setText(f"Filter ({len(active)})" if active else "Filter")
        self.more_btn.setProperty("active", bool(active))
        self.more_btn.style().unpolish(self.more_btn)
        self.more_btn.style().polish(self.more_btn)
        for i, (name, _) in enumerate(self.PAGES):
            n = sum(page == i for page, *_ in active)
            self.tabs.setTabText(i, f"{name} ({n})" if n else name)
        self.tags.clear()
        shown = active if len(active) <= self.TAGS else active[:self.TAGS - 1]
        for page, text, undo in shown:
            b = Trimmed(f"{text}  ×", undo)
            b.setProperty("tag", "ohne" if text.startswith(("ohne ", "nicht ")) else True)
            b.setToolTip(f"Filter „{text}“ entfernen")
            b.setAccessibleName(b.toolTip())
            self.tags.add(b)
        if rest := active[len(shown):]:
            w = Slot(1, align=Qt.AlignmentFlag.AlignVCenter)
            w.setText(f"und {len(rest)} weitere")
            w.setToolTip("\n".join(text for _, text, _ in rest))
            self.tags.add(w)
        self.clear_btn.setVisible(bool(active or self.text) and not self.beside)  # daneben steht er im Filterfeld
        self.clear_all.setEnabled(bool(active or self.text))

    def show_sheet(self):
        if p := self.product():
            datasheet.show(self.window(), p, self.norm)

    def _sync_buttons(self):
        p = self.product()
        found = bool(p and similar(p))
        self.sheet_btn.setEnabled(p is not None)
        self.like_btn.setEnabled(found)
        self.like_btn.setToolTip("Zum gewählten Modell gibt es kein weiteres dieser Art in den Katalogen" if p and not found else
                                 "Ähnliche Modelle zum gewählten anzeigen und vergleichen. Geht auch mit der rechten Maustaste")

    def show_similar(self):
        from .comparedialog import choose  # braucht selbst Bausteine von hier
        if (p := self.product()) and (new := choose(self.window(), p, self.norm, "Modell übernehmen" if self.beside else "In den Plan setzen")):
            self.taken.emit(new)

    def _row_menu(self, pos):
        if self.list.itemAt(pos):
            m = QMenu(self)
            m.addAction("Datenblatt", self.show_sheet)
            m.addAction("Ähnliche Modelle vergleichen …", self.show_similar).setEnabled(self.like_btn.isEnabled())
            m.exec(self.list.viewport().mapToGlobal(pos))

    def set_text(self, text: str) -> int:
        self.text = text
        return self.fill()

    def _show_hits(self, hits: list) -> int:
        """Liste, Zahl und Sortierknopf auf den neuen Stand bringen. Die Auswahl bleibt, solange das Modell passt."""
        current = self.product()
        self._show_active()
        sort = next(s for s in self.SORTS if s[0] == self.sort.currentData())
        key, _, _, down, note = sort
        down = down != self.flip.isChecked()
        self.flip.setText("↓" if down else "↑")
        self.flip.setEnabled(bool(key))
        self.flip.setToolTip(("Absteigend" if down else "Aufsteigend") + ". Klicken kehrt die Reihenfolge um")
        self.list.clear()
        for p in ordered(hits, sort, self.flip.isChecked()):
            it = QListWidgetItem(icons.device_icon(p.type_key), p.name)
            it.setData(ROLE, p)
            more, tip = self._line(p, key)
            it.setData(ROLE + 1, ", ".join(([note(p)] if note else []) + more))
            it.setToolTip(tip)
            self.list.addItem(it)
            if p == current:
                self.list.setCurrentItem(it)
        self.count.setText("1 Modell" if len(hits) == 1 else f"{len(hits)} Modelle")
        self.more_count.setText(self.count.text())
        self.hits.setCurrentWidget(self.list if hits else self.none)
        for x in self.findChildren(FieldReset):
            x.sync()
        self.filled.emit()
        return len(hits)

    def select(self, name: str = ""):
        """Modell markieren, sonst das erste."""
        rows = range(self.list.count())
        i = next((r for r in rows if self.list.item(r).data(ROLE).name == name), 0)
        self.list.setCurrentRow(i)
        self.list.scrollToItem(self.list.currentItem(), QAbstractItemView.ScrollHint.PositionAtCenter)

    def product(self):
        it = self.list.currentItem()
        return it.data(ROLE) if it else None
