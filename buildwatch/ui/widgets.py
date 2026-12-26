"""Kleine Bausteine für Formulare."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QSpinBox)


def label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text: str, slot, primary: bool = False) -> QPushButton:
    b = QPushButton(text)
    b.clicked.connect(lambda: slot())
    if primary:
        b.setProperty("primary", True)
    return b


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
        self.setHorizontalSpacing(10)
        self.setVerticalSpacing(7)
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
            self.addRow(title, w)
        return w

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
