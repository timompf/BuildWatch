"""Farben, Schrift und Stil. Eine Quelle für helle und dunkle Ansicht."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

DATA = Path(__file__).parent.parent / "data"
FAMILY = "Barlow"

LIGHT = dict(bg="#E6ECEF", panel="#F6F8F9", field="#FFFFFF", line="#C4D0D7", text="#1A2A37", muted="#566874",
             accent="#1D4F91", accent_text="#FFFFFF", hover="#D8E2E8", desk="#CFD9DF", good="#1F7A4D", bad="#B3261E")
DARK = dict(bg="#1D2932", panel="#25343F", field="#1A252D", line="#3B4D5A", text="#E5ECF0", muted="#A0B2BE",
            accent="#7DB7EA", accent_text="#10202E", hover="#31434F", desk="#151E25", good="#6CCB98", bad="#FF8F85")

MARK = "#E0218A"  # Auswahl und Griffe: kommt in Plänen, Luftbildern und Stufenfarben nicht vor
GROUP_COLORS = {"video": "#1D4F91", "net": "#4E5D68", "intrusion": "#7A3FA0", "fire": "#B3261E", "access": "#1F7A4D"}
OBSTACLE_COLORS = {"wall": "#22313D", "glass": "#2C9BC4", "hedge": "#3F7D3A", "building": "#5B4A3F"}
CABLE_COLORS = {"cat7": "#C05A00", "cat6a": "#C05A00", "fiber": "#0C8A9A", "alarm": "#7A3FA0", "power": "#B3261E"}


def load_fonts() -> None:
    for f in DATA.glob("Barlow-*.ttf"):
        QFontDatabase.addApplicationFont(str(f))


def font(px: float, weight=QFont.Weight.Medium) -> QFont:
    f = QFont(FAMILY)
    f.setPixelSize(max(int(round(px)), 1))
    f.setWeight(weight)
    f.setFeature(QFont.Tag("calt"), 0)  # sonst sind Doppelpunkt und Klammern in der PDF nicht durchsuchbar
    return f


def is_dark(app) -> bool:
    return app.styleHints().colorScheme() == Qt.ColorScheme.Dark


def apply(app, mode: str = "auto") -> dict:
    t = DARK if mode == "dark" or (mode == "auto" and is_dark(app)) else LIGHT
    app.setStyle("Fusion")
    f = QFont(FAMILY)
    f.setPointSizeF(10.5)
    app.setFont(f)
    P = QPalette
    pal = QPalette()
    for role, key in [(P.ColorRole.Window, "bg"), (P.ColorRole.Base, "field"), (P.ColorRole.AlternateBase, "panel"),
                      (P.ColorRole.Button, "panel"), (P.ColorRole.WindowText, "text"), (P.ColorRole.Text, "text"),
                      (P.ColorRole.ButtonText, "text"), (P.ColorRole.Highlight, "accent"),
                      (P.ColorRole.HighlightedText, "accent_text"), (P.ColorRole.ToolTipBase, "panel"),
                      (P.ColorRole.ToolTipText, "text"), (P.ColorRole.PlaceholderText, "muted"),
                      (P.ColorRole.Link, "accent"), (P.ColorRole.Accent, "accent")]:
        pal.setColor(role, QColor(t[key]))
    for role in (P.ColorRole.WindowText, P.ColorRole.Text, P.ColorRole.ButtonText):
        pal.setColor(P.ColorGroup.Disabled, role, QColor(t["muted"]))
    app.setPalette(pal)
    app.setStyleSheet(QSS % {**t, "data": DATA.as_posix()})
    return t


QSS = """
QToolTip { background: %(panel)s; color: %(text)s; border: 1px solid %(line)s; padding: 4px 6px; }
QMainWindow::separator { background: %(line)s; width: 1px; height: 1px; }
QMenuBar { background: %(bg)s; } QMenuBar::item { padding: 5px 10px; }
QMenuBar::item:selected, QMenu::item:selected { background: %(accent)s; color: %(accent_text)s; }
QMenu { background: %(panel)s; border: 1px solid %(line)s; padding: 4px; }
QMenu::item { padding: 6px 26px 6px 24px; border-radius: 3px; }
QMenu::item:disabled { color: %(muted)s; }
QMenu::separator { height: 1px; background: %(line)s; margin: 4px 8px; }
QToolBar { background: %(bg)s; border: none; border-bottom: 1px solid %(line)s; spacing: 2px; padding: 4px 6px; }
QToolBar::separator { background: %(line)s; width: 1px; margin: 5px 6px; }
QToolButton { padding: 4px 7px; border-radius: 4px; border: 1px solid transparent; }
QToolButton:hover { background: %(hover)s; }
QToolButton:checked { background: %(accent)s; color: %(accent_text)s; }
QToolButton:focus, QPushButton:focus { border: 1px solid %(accent)s; }
QDockWidget { titlebar-close-icon: none; }
#side { background: %(panel)s; }
#heading { font-weight: 600; font-size: 13pt; }
#section { font-weight: 600; padding-top: 8px; }
#muted { color: %(muted)s; } #good { color: %(good)s; } #bad { color: %(bad)s; }
#banner { background: %(panel)s; border: 1px solid %(accent)s; border-radius: 5px; }
#empty { background: %(panel)s; border: 1px solid %(line)s; border-radius: 6px; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit { background: %(field)s; border: 1px solid %(line)s;
  border-radius: 3px; padding: 4px 6px; min-height: 18px; selection-background-color: %(accent)s; selection-color: %(accent_text)s; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus { border-color: %(accent)s; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-position: top right; width: 18px; border: none; margin: 2px 2px 0 0; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-position: bottom right; width: 18px; border: none; margin: 0 2px 2px 0; }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover { background: %(hover)s; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url("%(data)s/up.svg"); width: 11px; height: 11px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url("%(data)s/down.svg"); width: 11px; height: 11px; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox::down-arrow { image: url("%(data)s/down.svg"); width: 12px; height: 12px; }
QTabBar::close-button { image: url("%(data)s/x.svg"); } QTabBar::close-button:hover { background: %(hover)s; border-radius: 3px; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid %(muted)s; border-radius: 3px; background: %(field)s; }
QCheckBox::indicator:checked { background: #1D4F91; border-color: #1D4F91; image: url("%(data)s/check.svg"); }
QTextBrowser { background: %(panel)s; border: none; }
QComboBox QAbstractItemView { background: %(field)s; border: 1px solid %(line)s; }
QPushButton { background: %(field)s; border: 1px solid %(line)s; border-radius: 4px; padding: 6px 14px; }
QPushButton:hover { background: %(hover)s; } QPushButton:disabled { color: %(muted)s; }
QPushButton[primary="true"] { background: %(accent)s; color: %(accent_text)s; border-color: %(accent)s; font-weight: 600; }
QPushButton[primary="true"]:hover { background: %(accent)s; } QPushButton[primary="true"]:disabled { background: %(line)s; color: %(muted)s; border-color: %(line)s; }
QTabWidget::pane { border: none; border-top: 1px solid %(line)s; }
QTabBar::tab { padding: 7px 12px; color: %(muted)s; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: %(text)s; border-bottom-color: %(accent)s; }
QTreeWidget, QTableWidget, QListWidget { background: %(panel)s; border: none; outline: none; }
QTreeWidget::item { padding: 4px 2px; } QListWidget::item { padding: 6px 4px; }
QTreeWidget::item:hover, QListWidget::item:hover { background: %(hover)s; }
QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected { background: %(accent)s; color: %(accent_text)s; }
QHeaderView::section { background: %(panel)s; color: %(muted)s; border: none; border-bottom: 1px solid %(line)s; padding: 5px 6px; }
QScrollArea { border: none; background: %(panel)s; }
QStatusBar { background: %(bg)s; border-top: 1px solid %(line)s; } QStatusBar::item { border: none; }
QSlider::groove:horizontal { height: 4px; background: %(line)s; border-radius: 2px; }
QSlider::handle:horizontal { background: %(accent)s; width: 14px; margin: -5px 0; border-radius: 7px; }
"""
