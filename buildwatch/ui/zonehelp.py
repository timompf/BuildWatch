"""Kurze Hilfe zu den Zonen der Bildqualität."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGridLayout, QVBoxLayout, QWidget

from .. import catalog
from .render import num
from .widgets import label

FACE_M = 0.16  # übliche Gesichtsbreite


def swatch(color: str) -> str:
    return f'<span style="color:{color}">■</span>'


class ZoneHelp(QWidget):
    def __init__(self, norm: str):
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        box.addWidget(label("Zonen der Bildqualität", "heading"))
        box.addWidget(label("Je näher an der Kamera, desto mehr Pixel treffen auf einen Meter und desto mehr ist zu erkennen. "
                            f"Stufen nach {catalog.NORMS[norm][0] if norm in catalog.NORMS else catalog.NORMS['iec'][0]}, von nah nach fern:",
                            "muted", True))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        for r, v in enumerate(reversed(catalog.levels(norm))):
            px = num(v.px_m, 0 if v.px_m % 1 == 0 else 1)
            name = label(f"{swatch(v.color)} <b>{v.name}</b><br>ab {px} px/m")
            name.setAlignment(Qt.AlignmentFlag.AlignTop)
            text = label(f"{v.more} Ein Gesicht ist mindestens {v.px_m * FACE_M:.0f} Pixel breit.", wrap=True)
            text.setAlignment(Qt.AlignmentFlag.AlignTop)
            grid.addWidget(name, r, 0)
            grid.addWidget(text, r, 1)
        box.addLayout(grid)
        box.addWidget(label("Ein enger Öffnungswinkel und eine höhere Auflösung schieben alle Zonen weiter weg. "
                            "Dunkelheit, Gegenlicht, Bewegung und starke Kompression mindern das Ergebnis.", "muted", True))
        box.addStretch(1)


def show(parent: QWidget, norm: str) -> None:
    dlg = QDialog(parent)
    dlg.setWindowTitle("Zonen der Bildqualität")
    dlg.setMinimumWidth(620)
    box = QVBoxLayout(dlg)
    box.setContentsMargins(16, 16, 16, 16)
    box.addWidget(ZoneHelp(norm), 1)
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    bb.rejected.connect(dlg.reject)
    box.addWidget(bb)
    dlg.exec()
    dlg.deleteLater()
