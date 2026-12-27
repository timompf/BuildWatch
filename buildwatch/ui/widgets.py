"""Kleine Bausteine für Formulare."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QSizePolicy, QSpinBox, QVBoxLayout, QWidget)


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
        self.info = label("", "muted")
        self.info.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row = QVBoxLayout(self.head)
        row.setContentsMargins(90, 2, 18, 0)
        row.addWidget(self.info)
        self.info.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.info.setMinimumWidth(1)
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


class Levels(QWidget):
    """Reichweite je Qualitätsstufe als Balken."""
    ROW = 22

    def __init__(self):
        super().__init__()
        self.rows: list[tuple[str, str, float]] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_rows(self, rows):
        if rows != self.rows:
            self.rows = rows
            self.setAccessibleName(", ".join(f"{n} bis {_num(m)} m" for n, _, m in rows))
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
        right = max((fm.horizontalAdvance(f"{_num(m)} m") for _, _, m in self.rows), default=0) + 10
        far = max((m for _, _, m in self.rows), default=1)
        text, line = self.palette().color(QPalette.ColorRole.WindowText), self.palette().color(QPalette.ColorRole.Window)
        w = max(self.width() - left - right, 10)
        for i, (name, color, m) in enumerate(self.rows):
            y = i * self.ROW
            p.setPen(text)
            p.drawText(QRectF(0, y, left, self.ROW), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
            p.drawText(QRectF(self.width() - right, y, right, self.ROW), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, f"{_num(m)} m")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(line)
            p.drawRoundedRect(QRectF(left, y + 7, w, 8), 4, 4)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(left, y + 7, max(w * m / far, 8), 8), 4, 4)


def _num(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


class _Quiet:
    """Mausrad ändert keine Werte, wenn das Feld nicht aktiv ist."""

    def wheelEvent(self, e):
        super().wheelEvent(e) if self.hasFocus() else e.ignore()


class _Typing(_Quiet):
    """Merkt sich, ob getippter Text noch nicht übernommen ist."""

    def __init__(self):
        super().__init__()
        self.typing = False
        self.lineEdit().textEdited.connect(lambda _: setattr(self, "typing", True))
        self.valueChanged.connect(lambda _: setattr(self, "typing", False))
        self.editingFinished.connect(lambda: setattr(self, "typing", False))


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

    def focusInEvent(self, e):
        super().focusInEvent(e)
        QTimer.singleShot(0, self.selectAll)  # sonst steht die Eingabe mitten in „beliebig“


def commit_input() -> None:
    """Übernimmt eine Zahl, die noch im aktiven Feld getippt wird."""
    w = QApplication.focusWidget()
    if isinstance(w, _Typing) and w.typing:
        w.interpretText()
        w.typing = False


class Combo(_Quiet, QComboBox):
    pass


class Form(QFormLayout):
    """Formular, das Felder eines Objekts direkt bearbeitet.

    `targets` sind die Objekte, die geändert werden, das erste liefert die Anzeige.
    """

    def __init__(self, on_change):
        super().__init__()
        self.on_change = on_change
        self.targets: list = []
        self._sync = []
        self.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.setHorizontalSpacing(8)
        self.setVerticalSpacing(8)
        self.setContentsMargins(0, 0, 0, 0)

    def _set(self, attr, value, after):
        changed = False
        for t in self.targets:
            if getattr(t, attr) != value:
                setattr(t, attr, value)
                changed = True
                if after:
                    after(t)
        if changed:
            self.on_change()

    def _bind(self, w, attr, read, title, after, tip):
        def sync():
            if self.targets and not (w.hasFocus() and (isinstance(w, (QLineEdit, QPlainTextEdit)) or getattr(w, "typing", False))):
                w.blockSignals(True)
                read(getattr(self.targets[0], attr))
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
        lab.setMinimumWidth(112)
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
        w.valueChanged.connect(lambda v: self._set(attr, None if empty and v <= lo else round(v, 4), after))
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
        return w

    def text(self, title, attr, tip=""):
        w = QLineEdit()
        self._bind(w, attr, w.setText, title, None, tip)
        w.textEdited.connect(lambda v: self._set(attr, v, None))
        return w

    def long_text(self, title, attr):
        w = QPlainTextEdit()
        w.setFixedHeight(64)
        w.setTabChangesFocus(True)
        self._bind(w, attr, w.setPlainText, title, None, "")
        w.textChanged.connect(lambda: self._set(attr, w.toPlainText(), None))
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
        return w
