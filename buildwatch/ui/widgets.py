"""Kleine Bausteine für Formulare."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QPen, QTextLayout, QTextOption, QValidator
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout, QLabel, QLineEdit, QMenu,
                               QPlainTextEdit, QPushButton, QScrollBar, QSizePolicy, QSpinBox, QTabBar, QToolButton, QToolTip, QVBoxLayout, QWidget)

from . import theme


def label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    w.setIndent(0)  # sonst rückt Qt gestaltete Überschriften ein
    return w


def button(text: str, slot, primary: bool = False) -> QPushButton:
    b = QPushButton(text)
    b.clicked.connect(lambda: slot())
    if primary:
        b.setProperty("primary", True)
    return b


class CheckMenu(QMenu):
    """Menü mit Haken: An- und Abwählen lässt es offen. Befehle und Auswahlen mit genau einem Wert schließen es wie üblich."""

    @staticmethod
    def stays(a) -> bool:
        return bool(a and a.isEnabled() and (a.property("stays") or a.isCheckable() and not (a.actionGroup() and a.actionGroup().isExclusive())))

    def mouseReleaseEvent(self, e):
        a = self.actionAt(e.position().toPoint())
        if a is self.activeAction() and self.stays(a):
            a.trigger()
        else:
            super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.stays(self.activeAction()):
            self.activeAction().trigger()
        else:
            super().keyPressEvent(e)


class Slot(QLabel):
    """Text auf festem Platz: immer `lines` Zeilen hoch, egal wie lang der Text ist.

    Was nicht passt, endet mit „…“ und steht ganz im Hinweis und nach einem Klick. `text()` liefert immer den ganzen Text.
    """

    def __init__(self, lines: int = 1, name: str = "muted", align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop):
        super().__init__()
        self.lines, self.full, self.cut = lines, "", False
        self.setObjectName(name)
        self.setIndent(0)
        self.setAlignment(align)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def text(self) -> str:
        return self.full

    def setText(self, text: str):
        if text != self.full:
            self.full = text
            self.setAccessibleName(text)
            self._lay()

    def sizeHint(self):
        return QSize(40, self.lines * self.fontMetrics().lineSpacing())

    minimumSizeHint = sizeHint

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._lay()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() in (e.Type.FontChange, e.Type.StyleChange):
            self._lay()

    def _wrapped(self) -> list[str]:
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        out = []
        for part in self.full.split("\n") if self.full else []:
            lay = QTextLayout(part, self.font())
            lay.setTextOption(opt)
            lay.beginLayout()
            while (line := lay.createLine()).isValid():
                line.setLineWidth(max(self.width(), 20))
                out.append(part[line.textStart():line.textStart() + line.textLength()].rstrip())
            lay.endLayout()
        return out

    def _lay(self):
        rows = self._wrapped()
        self.cut = len(rows) > self.lines
        if self.cut:
            last = f"{rows[self.lines - 1]} …"
            if self.fontMetrics().horizontalAdvance(last) > self.width():
                last = self.fontMetrics().elidedText(rows[self.lines - 1] + " " + rows[self.lines], Qt.TextElideMode.ElideRight, self.width())
            rows = [*rows[:self.lines - 1], last]
        super().setText("\n".join(rows))
        self.setToolTip(self.full if self.cut else "")

    def mousePressEvent(self, e):
        if self.cut:
            QToolTip.showText(e.globalPosition().toPoint(), self.full, self)
        else:
            super().mousePressEvent(e)


class _Bar(QScrollBar):
    """Hält seinen Platz frei und zeichnet sich nur, wenn es etwas zu rollen gibt."""

    def paintEvent(self, e):
        if self.maximum() > self.minimum():
            super().paintEvent(e)


def fixed_scroll(area) -> None:
    """Der Rollbalken darf die Breite des Inhalts nicht ändern, wenn er erscheint oder verschwindet."""
    area.setVerticalScrollBar(_Bar(area))
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)


def keep_space(w: QWidget) -> None:
    """Ausgeblendet bleibt der Platz frei."""
    p = w.sizePolicy()
    p.setRetainSizeWhenHidden(True)
    w.setSizePolicy(p)


def cells(*widgets, columns: int = 0) -> QGridLayout:
    """Zeile aus gleich breiten Spalten. `None` lässt eine Spalte frei."""
    g = QGridLayout()
    g.setContentsMargins(0, 0, 0, 0)
    g.setSpacing(8)
    for c in range(columns or len(widgets)):
        g.setColumnStretch(c, 1)
        g.setColumnMinimumWidth(c, 1)
    for c, w in enumerate(widgets):
        if w is not None:
            w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            g.addWidget(w, 0, c)
    return g


class _Head(QPushButton):
    """Titelzeile eines Abschnitts mit Pfeil am rechten Rand."""

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(self.palette().color(QPalette.ColorRole.PlaceholderText), 1.6, c=Qt.PenCapStyle.RoundCap, j=Qt.PenJoinStyle.RoundJoin))
        p.translate(self.width() - 8, self.height() / 2 + 1)
        p.rotate(0 if self.isChecked() else -90)
        p.drawPolyline([QPointF(-4, -2), QPointF(0, 2), QPointF(4, -2)])


class Fold(QWidget):
    """Abschnitt zum Auf- und Zuklappen. Der Zustand bleibt je Titel gespeichert, `hint` zeigt zugeklappt die Eckwerte."""

    def __init__(self, title: str, open_: bool = False, hint=None):
        super().__init__()
        self.title, self.hint = title, hint
        self.key = f"abschnitt/{title}"
        self.head = _Head()
        self.head.setObjectName("fold")
        self.head.setAccessibleName(title)
        self.head.setCheckable(True)
        self.head.setChecked(QSettings().value(self.key, open_, bool))
        self.head.toggled.connect(self._toggle)
        self.info = Slot(1, align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row = QVBoxLayout(self.head)
        bold = QFont(self.font())
        bold.setWeight(QFont.Weight.DemiBold)
        row.setContentsMargins(QFontMetrics(bold).horizontalAdvance(title) + 16, 2, 18, 0)
        row.addWidget(self.info)
        self.info.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.body = QWidget()
        self.box = QVBoxLayout(self.body)
        self.box.setContentsMargins(0, 0, 0, 8)
        self.box.setSpacing(8)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.head)
        outer.addWidget(self.body)
        self.head.setText(title)
        self.body.setVisible(self.head.isChecked())

    def _toggle(self, on: bool):
        self.body.setVisible(on)
        QSettings().setValue(self.key, on)
        self.refresh()

    def refresh(self):
        self.info.setText(self.hint() if self.hint and not self.head.isChecked() else "")


class Option(QPushButton):
    """Auswahl mit der Zahl der Treffer dahinter. Mit `note` über die ganze Breite.

    Klicken wechselt: auswählen, ausschließen (`banned`), frei. Jeder Wechsel meldet `toggled`.
    """
    HOW = "Einmal klicken wählt aus, noch einmal schließt aus, ein dritter Klick hebt auf."

    def __init__(self, title: str, note: str = ""):
        super().__init__(title)
        self.title, self.note, self.n = title, note, None
        self.banned = False
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setProperty("option", True)
        self.setAccessibleName(f"{title} {note}".strip())

    def setChecked(self, on: bool):
        self.banned = self.banned and not on
        super().setChecked(on)

    def nextCheckState(self):
        if self.isChecked():
            self.banned = True
            self.setChecked(False)
        elif self.banned:
            self.banned = False
            self.toggled.emit(False)
        else:
            self.setChecked(True)

    def set_count(self, n: int):
        """Treffer, die eine Auswahl ergibt. Bei einem Ausschluss die Modelle, die er entfernt."""
        self.n = n
        self.setAccessibleDescription(("ausgeschlossen, " if self.banned else "") + ("1 Modell" if n == 1 else f"{n} Modelle"))
        self.update()

    def sizeHint(self):
        fm = self.fontMetrics()
        w = fm.horizontalAdvance(self.title) + 14 + fm.horizontalAdvance("000") + 14
        return QSize(w + (fm.horizontalAdvance(self.note) + 18 if self.note else 0), 34 if self.note else 28)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal, on = self.palette(), self.isChecked()
        C, group = QPalette.ColorRole, QPalette.ColorGroup.Normal if self.isEnabled() else QPalette.ColorGroup.Disabled
        accent, text = pal.color(C.Highlight), pal.color(group, C.WindowText)
        muted = pal.color(C.PlaceholderText) if self.isEnabled() else text
        if self.banned:
            on, accent = True, QColor("#FF9187" if pal.color(C.Window).lightness() < 128 else "#B3261E")
        fill = QColor(accent)
        fill.setAlpha(34 if on else 14 if self.underMouse() and self.isEnabled() else 0)
        edge = QColor(accent) if on or self.hasFocus() else QColor(muted)
        if not on and not self.hasFocus():
            edge.setAlpha(90 if self.isEnabled() else 45)
        p.setBrush(fill)
        p.setPen(QPen(edge, 1.4 if on else 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.7, 0.7, -0.7, -0.7), 5, 5)
        f = self.font()
        f.setWeight(f.Weight.DemiBold if on or self.note else f.Weight.Medium)
        p.setFont(f)
        r = self.rect().adjusted(10, 0, -10, 0)
        mid = Qt.AlignmentFlag.AlignVCenter
        p.setPen(accent if on else text)
        f.setStrikeOut(self.banned)
        p.setFont(f)
        count = "" if self.n is None else f"−{self.n}" if self.banned and self.n else str(self.n)
        room = r.width() if self.note else r.width() - self.fontMetrics().horizontalAdvance(count) - 8
        p.drawText(r, mid | Qt.AlignmentFlag.AlignLeft, p.fontMetrics().elidedText(self.title, Qt.TextElideMode.ElideRight, room))
        p.setFont(self.font())
        if self.note:
            p.setPen(text)
            p.drawText(r.adjusted(24, 0, 0, 0), mid | Qt.AlignmentFlag.AlignLeft, self.note)
        if self.n is not None:
            p.setPen(muted)
            p.drawText(r, mid | Qt.AlignmentFlag.AlignRight, count)


class Raster(QWidget):
    """Feste Zahl gleich breiter Spalten. Jeder Baustein behält seine Zelle, nichts bricht um.

    Mit `rows` steht auch die Höhe fest, `hint` füllt dann die leere Fläche.
    """
    GAP = 4

    def __init__(self, columns: int, rows: int = 0, cell: int = 28, hint: str = ""):
        super().__init__()
        self.columns, self.rows, self.cell, self.hint = columns, rows, cell, hint
        self.items: list[QWidget] = []
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def add(self, w: QWidget):
        w.setParent(self)
        self.items.append(w)
        w.show()
        self._place()
        self.updateGeometry()

    def clear(self):
        for w in self.items:
            w.hide()
            w.deleteLater()
        self.items = []
        self.updateGeometry()
        self.update()

    def _rect(self, i: int) -> QRect:
        w = self.width() + self.GAP
        r, c = divmod(i, self.columns)
        left, right = w * c // self.columns, w * (c + 1) // self.columns - self.GAP
        return QRect(left, r * (self.cell + self.GAP), max(right - left, 1), self.cell)

    def _place(self):
        for i, w in enumerate(self.items):
            w.setGeometry(self._rect(i))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def paintEvent(self, _):
        if self.hint and not self.items:
            p = QPainter(self)
            p.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
            p.drawText(QRect(0, 0, self.width(), self.cell), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.hint)

    def sizeHint(self):
        n = self.rows or -(-len(self.items) // self.columns)
        return QSize(120, max(n * (self.cell + self.GAP) - self.GAP, 0))

    def minimumSizeHint(self):
        return QSize(60, self.sizeHint().height())


class Trimmed(QPushButton):
    """Knopf in einer festen Zelle. Zu langer Text endet mit „…“, `text()` bleibt vollständig."""

    def __init__(self, text: str, slot):
        super().__init__()
        self.full = text
        self.setAccessibleName(text)
        self.setAutoDefault(False)
        self.clicked.connect(lambda: slot())

    def text(self) -> str:
        return self.full

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.ensurePolished()
        head, cross, _ = self.full.partition("  ×")  # das Zeichen zum Entfernen bleibt immer zu sehen
        room = self.width() - 18 - self.fontMetrics().horizontalAdvance(cross)
        super().setText(self.fontMetrics().elidedText(head, Qt.TextElideMode.ElideRight, max(room, 8)) + cross)


class Grip(QWidget):
    """Senkrechter Griff am Rand einer Spalte: ziehen, mit den Pfeiltasten verschieben, Doppelklick stellt die Vorgabe her.

    `asked` meldet die gewünschte Breite, `done` das Ende einer Änderung. Wie breit die Spalte wird, entscheidet der Empfänger.
    """
    asked = Signal(int)
    done = Signal()
    WIDTH, STEP = 10, 16
    HOW = "Pfeil links und rechts ändern die Breite, Pos1 macht sie schmal, Ende breit, die Eingabetaste stellt die Vorgabe her"

    def __init__(self, column: QWidget, name: str, standard: int):
        super().__init__(column)
        self.column, self.standard, self.start = column, standard, None
        self.setFixedWidth(self.WIDTH)
        self.setCursor(Qt.CursorShape.SplitHCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName(name)
        self.setAccessibleDescription(self.HOW)
        self.setToolTip(f"{name}: ziehen oder Pfeiltasten. Doppelklick stellt die Vorgabe her")

    def _ask(self, width: int, done: bool = True):
        self.asked.emit(width)
        if done:
            self.done.emit()

    def _x(self, e) -> int:
        return round(self.mapTo(self.window(), e.position()).x())  # im Fenster gemessen, der Griff wandert beim Ziehen mit

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.start = self._x(e), self.column.width()
            self.update()

    def mouseMoveEvent(self, e):
        if self.start:
            self._ask(self.start[1] + self._x(e) - self.start[0], False)

    def mouseReleaseEvent(self, e):
        if self.start:
            self.start = None
            self.done.emit()
            self.update()

    def mouseDoubleClickEvent(self, e):
        self._ask(self.standard)

    def keyPressEvent(self, e):
        K, w = Qt.Key, self.column.width()
        to = {K.Key_Left: w - self.STEP, K.Key_Right: w + self.STEP, K.Key_Home: 0, K.Key_End: 10000,
              K.Key_Return: self.standard, K.Key_Enter: self.standard}.get(e.key())
        if to is None:
            super().keyPressEvent(e)
        else:
            self._ask(to)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        on = self.start is not None or self.hasFocus() or self.underMouse()
        x, y = self.width() / 2, self.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        if on:
            p.setBrush(pal.color(QPalette.ColorRole.Highlight))
            p.drawRoundedRect(QRectF(x - 1.5, 4, 3, self.height() - 8), 1.5, 1.5)
        else:
            p.setBrush(pal.color(QPalette.ColorRole.PlaceholderText))
            for i in (-1, 0, 1):
                p.drawEllipse(QPointF(x, y + 7 * i), 1.7, 1.7)


class Tabs(QTabBar):
    """Reiter mit fester Breite. `reserve` ist der längste Zusatz, der hinter einem Titel stehen kann, bei Bedarf je Reiter."""

    def __init__(self, *reserve: str):
        super().__init__()
        self.reserve = reserve or ("",)
        self.setDrawBase(False)
        self.setElideMode(Qt.TextElideMode.ElideNone)

    def tabSizeHint(self, i: int) -> QSize:
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.tabText(i).split(" (")[0] + self.reserve[min(i, len(self.reserve) - 1)]) + 20, super().tabSizeHint(i).height())

    minimumTabSizeHint = tabSizeHint


class Levels(QWidget):
    """Reichweite je Qualitätsstufe als Balken. Jede Stufe behält ihre Zeile, ohne Reichweite steht dort ein Strich."""
    ROW = 22

    def __init__(self):
        super().__init__()
        self.rows: list[tuple[str, str, float | None]] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_rows(self, rows):
        if rows != self.rows:
            self.rows = rows
            self.setAccessibleName(", ".join(f"{n} bis {_num(m)} m" if m else f"{n} nicht erreicht" for n, _, m in rows))
            self.updateGeometry()
            self.update()

    def sizeHint(self):
        return QSize(120, self.ROW * len(self.rows))

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fm = p.fontMetrics()
        left = max((fm.horizontalAdvance(n) for n, _, _ in self.rows), default=0) + 12
        right = fm.horizontalAdvance("0000,0 m") + 10
        far = max((m for _, _, m in self.rows if m), default=1)
        text, line = self.palette().color(QPalette.ColorRole.WindowText), self.palette().color(QPalette.ColorRole.Window)
        w = max(self.width() - left - right, 10)
        for i, (name, color, m) in enumerate(self.rows):
            y = i * self.ROW
            p.setPen(text)
            p.drawText(QRectF(0, y, left, self.ROW), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
            p.drawText(QRectF(self.width() - right, y, right, self.ROW), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, f"{_num(m)} m" if m else "–")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(line)
            p.drawRoundedRect(QRectF(left, y + 7, w, 8), 4, 4)
            if not m:
                continue
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(left, y + 7, max(w * m / far, 8), 8), 4, 4)


def _num(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


class _Quiet:
    """Mausrad ändert keine Werte, wenn das Feld nicht aktiv ist oder „verschieden“ zeigt."""

    def wheelEvent(self, e):
        unclear = getattr(self, "mixed", False) or isinstance(self, QComboBox) and self.currentIndex() < 0
        super().wheelEvent(e) if self.hasFocus() and not unclear else e.ignore()


MIXED = "verschieden"  # mehrere Elemente gewählt, die sich in diesem Feld unterscheiden


class _Typing(_Quiet):
    """Merkt sich, ob getippter Text noch nicht übernommen ist. `mixed`: Die Werte unterscheiden sich, das Feld ist leer und nennt das als Platzhalter."""
    mixed = False
    settled = None  # läuft, wenn bei verschiedenen Werten genau der des ersten Elements eingetippt wurde

    def set_mixed(self, on: bool):
        if on == self.mixed:
            return
        if on:
            self._plain = self.suffix(), self.specialValueText()
            self.mixed = True
            super().setSpecialValueText("")
            self.setSuffix("")
        else:
            self.mixed = False
            self.setSuffix(self._plain[0])
            super().setSpecialValueText(self._plain[1])
        self.lineEdit().setPlaceholderText(MIXED if on else "")

    def setSpecialValueText(self, text: str):
        if self.mixed:
            self._plain = self._plain[0], text
        else:
            super().setSpecialValueText(text)

    def textFromValue(self, v) -> str:
        return "" if self.mixed else super().textFromValue(v)

    def stepEnabled(self):
        """Ohne gemeinsamen Wert gibt es nichts zum Hoch- und Runterzählen."""
        return self.StepEnabledFlag.StepNone if self.mixed else super().stepEnabled()

    def _edited(self, text: str):
        self.typing = True
        self._valid = self.validate(text, len(text))[0] == QValidator.State.Acceptable

    def done(self):
        """Eingabe beendet. Den Wert des ersten Elements meldet Qt nicht, er hat sich ja nicht geändert. Halbe Eingaben zählen nicht."""
        typed, self.typing = self.typing, False
        if typed and self._valid and self.mixed and self.settled:
            self.settled()

    def __init__(self):
        super().__init__()
        self.typing = self._valid = False
        self.lineEdit().textEdited.connect(self._edited)
        self.valueChanged.connect(lambda _: setattr(self, "typing", False))
        self.editingFinished.connect(self.done)


class Spin(_Typing, QDoubleSpinBox):
    pass


class IntSpin(_Typing, QSpinBox):
    pass


class OptionalSpin(_Quiet, QSpinBox):
    """Ganze Zahl, 0 heißt „beliebig“. Wirkt schon beim Tippen."""

    def __init__(self, top: int, unit: str):
        super().__init__()
        self.setRange(0, top)
        self.setSuffix(unit)
        self.setSpecialValueText("beliebig")
        self.setSingleStep(5)
        self.setMinimumWidth(84)
        self.setFixedHeight(theme.ROW)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        QTimer.singleShot(0, self.selectAll)  # sonst steht die Eingabe mitten in „beliebig“


def commit_input() -> None:
    """Übernimmt eine Zahl, die noch im aktiven Feld getippt wird."""
    w = QApplication.focusWidget()
    if isinstance(w, _Typing) and w.typing:
        w.interpretText()
        w.done()


class Combo(_Quiet, QComboBox):
    pass


class FieldReset(QToolButton):
    """Kleines „×“ im Feld. Es setzt nur dieses Feld auf „beliebig“ und zeigt sich, solange etwas eingestellt ist."""

    def __init__(self, field: OptionalSpin | Combo, name: str):
        super().__init__(field)
        self.field = field
        field.setProperty("clearable", True)  # hält den Platz frei, damit das Zeichen nie auf dem Text liegt
        self.setText("×")
        self.setProperty("clear", True)
        self.setFixedSize(18, 20)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(f"{name} zurücksetzen")
        self.setAccessibleName(f"{name} zurücksetzen")
        self.clicked.connect(self._clear)
        field.installEventFilter(self)
        self.sync()

    def _clear(self):
        self.field.setFocus()  # das Zeichen verschwindet gleich, der Fokus bliebe sonst irgendwo
        self.field.setCurrentIndex(0) if isinstance(self.field, QComboBox) else self.field.setValue(0)
        self.sync()

    def sync(self):
        f = self.field
        self.setVisible((f.currentIndex() if isinstance(f, QComboBox) else f.value()) > 0)

    def eventFilter(self, o, e):
        if e.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.move(o.width() - 24 - self.width(), (o.height() - self.height()) // 2)
            self.raise_()
        return False


class Form(QFormLayout):
    """Formular, das Felder eines Objekts direkt bearbeitet.

    `targets` sind die Objekte, die geändert werden, das erste liefert die Anzeige. Weichen die anderen ab, steht dort „verschieden“.
    """

    def __init__(self, on_change):
        super().__init__()
        self.on_change = on_change
        self.targets: list = []
        self.special: dict[str, list] = {}  # Feld: eigene Ziele, etwa ein einzelner Sensor
        self._sync = []
        self.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
        self.setHorizontalSpacing(8)
        self.setVerticalSpacing(8)
        self.setContentsMargins(0, 0, 0, 0)

    def _set(self, attr, value, after):
        changed = False
        for t in self.special.get(attr, self.targets):
            if getattr(t, attr) != value:
                setattr(t, attr, value)
                changed = True
                if after:
                    after(t)
        if changed:
            self.on_change()

    def mixed(self, attr) -> bool:
        """Unterscheiden sich die gewählten Elemente in diesem Feld?"""
        if len(self.targets) < 2:
            return False
        first, *rest = [getattr(t, attr) for t in self.special.get(attr, self.targets)]
        return any(v != first for v in rest)

    def _bind(self, w, attr, read, title, after, tip):
        text = isinstance(w, (QLineEdit, QPlainTextEdit))
        empty = None  # eigener Platzhalter des Felds
        kept = []  # Texte vor der Eingabe, solange sie sich unterscheiden

        def write(value):
            """Ein wieder geleertes Textfeld gibt jedem Element seinen Text zurück."""
            if kept and not value:
                for t, old in kept:
                    setattr(t, attr, old)
                self.on_change()
            else:
                self._set(attr, value, after)
        w.write = write

        def sync():
            nonlocal empty
            if self.targets and not (w.hasFocus() and (text or getattr(w, "typing", False))):
                mixed = self.mixed(attr)
                kept[:] = [(t, getattr(t, attr)) for t in self.special.get(attr, self.targets)] if mixed and text else []
                w.blockSignals(True)
                if text or isinstance(w, QComboBox):
                    if mixed and w.placeholderText() != MIXED:
                        empty = w.placeholderText()
                        w.setPlaceholderText(MIXED)
                    elif not mixed and empty is not None:
                        w.setPlaceholderText(empty)
                        empty = None
                elif isinstance(w, QCheckBox):
                    w.setTristate(mixed)
                else:
                    w.set_mixed(mixed)
                if mixed and isinstance(w, QComboBox):
                    w.setCurrentIndex(-1)
                elif mixed and isinstance(w, QCheckBox):
                    w.setCheckState(Qt.CheckState.PartiallyChecked)
                elif mixed and text:
                    w.setPlainText("") if isinstance(w, QPlainTextEdit) else w.setText("")
                else:
                    read(getattr(self.special.get(attr, self.targets)[0], attr))
                w.blockSignals(False)
        self._sync.append(sync)
        if tip:
            w.setToolTip(tip)
        if isinstance(w, QCheckBox):
            self.addRow(w)
        else:
            w.setAccessibleName(title)
            w.setMinimumWidth(90)  # lange Hinweise im Feld sollen die Seitenleiste nicht verbreitern
            self.row(title, w)
        return w

    def row(self, title: str, w: QWidget):
        """Beschriftung mit fester Breite, damit die Felder aller Abschnitte an einer Kante stehen."""
        lab = QLabel(title)
        lab.setFixedWidth(theme.LABEL_W)
        if not isinstance(w, QPlainTextEdit):  # Beschriftung und Feld auf einer Linie
            lab.setFixedHeight(theme.ROW)
            w.setFixedHeight(theme.ROW)
        lab.setBuddy(w)
        self.addRow(lab, w)

    def refresh(self):
        for s in self._sync:
            s()

    def number(self, title, attr, lo, hi, step=1.0, digits=1, unit="", after=None, tip="", empty=None):
        """`empty`: Text für den kleinsten Wert, der dann als None gilt."""
        w = Spin()
        w.setRange(lo, hi)
        w.setDecimals(digits)
        w.setSingleStep(step)
        w.setKeyboardTracking(False)
        if unit:
            w.setSuffix(" " + unit)
        if empty:
            w.setSpecialValueText(empty)
        self._bind(w, attr, lambda v: w.setValue(lo if v is None else v), title, after, tip)
        put = lambda v: self._set(attr, None if empty and v <= lo else round(v, 4), after)
        w.valueChanged.connect(put)
        w.settled = lambda: put(w.value())
        return w

    def integer(self, title, attr, lo, hi, step=1, unit="", after=None, tip=""):
        w = IntSpin()
        w.setRange(lo, hi)
        w.setSingleStep(step)
        w.setKeyboardTracking(False)
        if unit:
            w.setSuffix(" " + unit)
        self._bind(w, attr, w.setValue, title, after, tip)
        w.valueChanged.connect(lambda v: self._set(attr, v, after))
        w.settled = lambda: self._set(attr, w.value(), after)
        return w

    def text(self, title, attr, tip=""):
        w = QLineEdit()
        self._bind(w, attr, lambda v: (w.setText(v), w.setCursorPosition(0)), title, None, tip)  # lange Texte zeigen den Anfang
        w.textEdited.connect(w.write)
        return w

    def long_text(self, title, attr):
        w = QPlainTextEdit()
        fixed_scroll(w)
        w.setFixedHeight(72)
        w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)  # sonst zieht das Feld seine Zeile auseinander
        w.setTabChangesFocus(True)
        self._bind(w, attr, w.setPlainText, title, None, "")
        w.textChanged.connect(lambda: w.write(w.toPlainText()))
        return w

    def choice(self, title, attr, options: list[tuple], after=None, tip=""):
        """options: (Wert, Text)"""
        w = Combo()
        w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        w.setMinimumContentsLength(10)
        for v, t in options:
            w.addItem(t, v)

        def read(v):
            i = next((i for i, (o, _) in enumerate(options) if o == v), -1)
            w.setCurrentIndex(i)
        self._bind(w, attr, read, title, after, tip)
        w.currentIndexChanged.connect(lambda i: i >= 0 and self._set(attr, options[i][0], after))
        return w

    def check(self, title, attr, after=None, tip=""):
        w = QCheckBox(title)
        self._bind(w, attr, w.setChecked, title, after, tip)
        w.toggled.connect(lambda v: self._set(attr, v, after))
        w.clicked.connect(lambda _: self._set(attr, w.isChecked(), after))  # vom Zwischenzustand zu „an“ meldet Qt kein Umschalten
        return w
