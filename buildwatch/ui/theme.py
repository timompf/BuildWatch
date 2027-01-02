"""Farben, Schrift und Stil. Eine Quelle für helle und dunkle Ansicht."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

DATA = Path(__file__).parent.parent / "data"
FAMILY = "Barlow"

# bg Rahmen, panel Seitenleisten, field Eingaben, soft Auswahl in Listen und Leisten
LIGHT = dict(bg="#EDF1F4", panel="#FFFFFF", field="#FFFFFF", line="#D3DCE2", edge="#7F919D", text="#17283A", muted="#546775",
             accent="#1D4F91", accent_text="#FFFFFF", accent_hover="#173F75", soft="#DCE7F4", hover="#EAF0F4", desk="#DCE3E8",
             disabled="#A3B0B9", good="#1C7348", bad="#B3261E")
DARK = dict(bg="#18222B", panel="#202D38", field="#18222B", line="#34454F", edge="#71858F", text="#E6EDF1", muted="#A3B5C0",
            accent="#86BDEE", accent_text="#0F1F2D", accent_hover="#A4CEF4", soft="#2C465E", hover="#2A3A46", desk="#10181F",
            disabled="#5C6E79", good="#74CF9E", bad="#FF9187")

MARK = "#E0218A"  # Auswahl und Griffe: kommt in Plänen, Luftbildern und Stufenfarben nicht vor
ROW = 32  # Höhe jeder Zeile mit Eingabe oder Knopf
LABEL_W = 120  # Spalte der Beschriftungen, die Felder beginnen überall an derselben Kante
LEFT_W, RIGHT_W = 272, 372  # Seitenspalten, die linke lässt sich ziehen
LEFT_MIN = 248

GROUP_COLORS = {"video": "#1D4F91", "net": "#4E5D68", "intrusion": "#7A3FA0", "fire": "#B3261E", "access": "#1F7A4D"}
OBSTACLE_COLORS = {"wall": "#22313D", "glass": "#2C9BC4", "hedge": "#3F7D3A", "building": "#5B4A3F", "area": "#0C7C6C",
                   "tree": "#2F7A45", "object": "#7D5A2A"}
CABLE_COLORS = {"cat7": "#C05A00", "cat6a": "#C05A00", "fiber": "#0C8A9A", "alarm": "#7A3FA0", "alarm4": "#7A3FA0",
                "alarm_e30": "#D81B60", "alarm4_e30": "#D81B60", "power": "#B3261E", "power_e30": "#B3261E"}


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
        pal.setColor(P.ColorGroup.Disabled, role, QColor(t["disabled"]))
    app.setPalette(pal)
    app.setStyleSheet(QSS % {**t, "data": DATA.as_posix()})
    return t


# Festes Raster: Zustände ändern nur Farbe, Fläche und Linie, nie Schriftstärke, Rand oder Innenabstand. Sonst verschiebt sich der Rest.
# Abstände 4, 8, 12, 16. Rundung 5 für Bedienelemente, 8 für schwebende Karten.
QSS = """
QToolTip { background: %(text)s; color: %(panel)s; border: none; padding: 5px 8px; }
QMainWindow { background: %(bg)s; }
QMainWindow::separator { background: %(line)s; width: 1px; height: 1px; }
QMenuBar { background: %(bg)s; padding: 2px 4px; } QMenuBar::item { padding: 5px 10px; border-radius: 5px; }
QMenuBar::item:selected { background: %(soft)s; }
QMenu { background: %(panel)s; border: 1px solid %(line)s; padding: 5px; }
QMenu::item { padding: 6px 28px 6px 26px; border-radius: 4px; }
QMenu::item:selected { background: %(soft)s; color: %(text)s; }
QMenu::item:disabled { color: %(disabled)s; }
QMenu::separator { height: 1px; background: %(line)s; margin: 5px 8px; }

QToolBar#bar { background: %(bg)s; border: none; border-bottom: 1px solid %(line)s; spacing: 2px; padding: 4px 8px 6px 8px; }
QToolBar#bar::separator { background: %(line)s; width: 1px; margin: 6px 8px; }
QToolBar#rail { background: %(panel)s; border: none; border-right: 1px solid %(line)s; spacing: 1px; padding: 6px 5px; }
QToolBar#rail::separator { background: %(line)s; height: 1px; margin: 5px 8px; }
QToolBar#rail QToolButton { min-width: 78px; padding: 3px 4px; font-size: 9.5pt; }
QToolBar#rail::separator { margin: 3px 8px; }
QToolBar#rail[compact="true"] { padding: 2px 5px; spacing: 0; }
QToolBar#rail[compact="true"] QToolButton { min-width: 54px; padding: 1px; }
QToolBar#rail[compact="true"]::separator { margin: 1px 8px; }
QToolButton { padding: 5px 8px; border-radius: 5px; border: 1px solid transparent; }
QToolButton:hover { background: %(hover)s; } QToolButton:pressed { background: %(soft)s; }
QToolButton:checked { background: %(soft)s; color: %(accent)s; }
QToolButton:disabled { color: %(disabled)s; }
QToolButton:focus, QPushButton:focus { border: 1px solid %(accent)s; }
QToolButton::menu-indicator { image: url("%(data)s/down.svg"); width: 10px; height: 10px; subcontrol-position: right center; right: 5px; }
QToolBar#bar QToolButton[popupMode="2"] { padding-right: 20px; }
QToolButton#primaryTool { background: %(accent)s; color: %(accent_text)s; font-weight: 600; padding: 5px 12px; }
QToolButton#primaryTool:hover { background: %(accent_hover)s; }

QDockWidget { titlebar-close-icon: none; }
#side { background: %(panel)s; }
#heading { font-weight: 600; font-size: 13pt; }
#section { font-weight: 600; padding-top: 8px; } #sheetName { font-weight: 600; }
#muted { color: %(muted)s; } #good { color: %(good)s; } #bad { color: %(bad)s; }
#fold { border: none; border-top: 1px solid %(line)s; border-radius: 0; background: transparent; padding: 8px 0 7px 0; min-height: 24px; font-weight: 600; text-align: left; }
#fold:hover { color: %(accent)s; background: transparent; } #fold:focus { color: %(accent)s; border: none; border-top: 1px solid %(accent)s; }
#banner { background: %(panel)s; border: 1px solid %(accent)s; border-radius: 8px; }
#floors { background: %(bg)s; border-bottom: 1px solid %(line)s; }
#popup { background: %(panel)s; border: 1px solid %(line)s; }
#docs { background: %(bg)s; } #docbar { background: %(bg)s; border-bottom: 1px solid %(line)s; }
#doclist { background: %(panel)s; border: none; border-right: 1px solid %(line)s; padding: 6px; }
#doclist::item { border-radius: 5px; padding: 0 8px; color: %(text)s; } #doclist::item:hover { background: %(hover)s; }
#doclist::item:selected { background: %(soft)s; color: %(accent)s; } #doclist::item:disabled { color: %(muted)s; background: transparent; }
#preview, #preview > QWidget > QWidget { background: %(desk)s; }
QDateEdit { background: %(field)s; border: 1px solid %(edge)s; border-radius: 5px; padding: 4px 7px; min-height: 22px; }
#grid { gridline-color: %(line)s; border: 1px solid %(line)s; } #grid QComboBox { border: none; border-radius: 0; background: transparent; }
QCheckBox[inline="true"] { padding-top: 6px; }
QToolButton[box="true"] { background: %(panel)s; border: 1px solid %(line)s; padding: 4px 26px 4px 14px; min-height: 22px; }
QToolButton[box="true"]:hover { background: %(hover)s; border-color: %(edge)s; }
QToolButton[plain="true"]::menu-indicator { image: none; }
#empty { background: %(panel)s; border: 1px solid %(line)s; border-radius: 8px; }

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox { background: %(field)s; border: 1px solid %(edge)s;
  border-radius: 5px; padding: 4px 7px; min-height: 22px; selection-background-color: %(accent)s; selection-color: %(accent_text)s; }
QPlainTextEdit { background: %(field)s; border: 1px solid %(edge)s; border-radius: 5px; padding: 4px 7px;  /* Höhe steht im Code */
  selection-background-color: %(accent)s; selection-color: %(accent_text)s; }
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover, QPlainTextEdit:hover { border-color: %(muted)s; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus { border-color: %(accent)s; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { background: %(bg)s; color: %(muted)s; border-color: %(line)s; }
QComboBox:disabled { border-color: %(line)s; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-position: top right; width: 18px; border: none; margin: 2px 2px 0 0; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-position: bottom right; width: 18px; border: none; margin: 0 2px 2px 0; }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover { background: %(hover)s; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url("%(data)s/up.svg"); width: 11px; height: 11px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url("%(data)s/down.svg"); width: 11px; height: 11px; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox::down-arrow { image: url("%(data)s/down.svg"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: %(field)s; border: 1px solid %(line)s; selection-background-color: %(soft)s; selection-color: %(text)s; }
QCheckBox { spacing: 8px; } QCheckBox:focus { color: %(accent)s; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid %(edge)s; border-radius: 4px; background: %(field)s; }
QScrollArea#sheets { background: %(panel)s; border: 1px solid %(line)s; border-radius: 8px; } QWidget#sheetsIn { background: transparent; }
QCheckBox[empty="true"]::indicator { background: transparent; border-color: %(line)s; }
QCheckBox::indicator:checked, QCheckBox[empty="true"]::indicator:checked { background: #1D4F91; border-color: %(accent)s; image: url("%(data)s/check.svg"); }

QPushButton { background: %(field)s; border: 1px solid %(line)s; border-radius: 5px; padding: 4px 14px; min-height: 22px; }
QPushButton:hover { background: %(hover)s; border-color: %(edge)s; } QPushButton:disabled { color: %(disabled)s; }
QPushButton[primary="true"] { background: %(accent)s; color: %(accent_text)s; border-color: %(accent)s; font-weight: 600; }
QPushButton[primary="true"]:hover { background: %(accent_hover)s; }
QPushButton[primary="true"]:focus { border: 3px double %(accent_text)s; padding: 2px 12px; }  /* Ring innen, außen gleich groß */
QPushButton[primary="true"]:disabled { background: %(line)s; color: %(muted)s; border-color: %(line)s; }
QPushButton[chip="true"] { padding: 2px 6px; min-height: 18px; font-size: 9.5pt; border-radius: 12px; }
QPushButton[chip="true"]:checked { background: %(soft)s; color: %(accent)s; border-color: %(accent)s; }
QPushButton[chip="true"]:disabled { color: %(disabled)s; border-color: %(line)s; }
QPushButton[chip="true"][active="true"] { background: %(soft)s; color: %(accent)s; border-color: %(accent)s; }
QPushButton[maker="true"] { padding: 2px 4px; min-height: 0; border-color: %(edge)s; } QPushButton[maker="true"][leer="true"] { color: %(muted)s; border-color: %(line)s; }
QPushButton[maker="true"]:checked { background: %(soft)s; color: %(accent)s; border-color: %(accent)s; }
QPushButton[maker="true"]:focus { border: 2px solid %(accent)s; padding: 1px 3px; }
QPushButton[option="true"] { padding: 0; min-height: 0; border: none; }
QPushButton[filter="true"] { padding: 4px 8px; }
QPushButton[filter="true"][active="true"] { background: %(soft)s; color: %(accent)s; border-color: %(accent)s; }
QPushButton[tag="true"] { background: %(soft)s; color: %(accent)s; border: 1px solid transparent; padding: 1px 8px; min-height: 20px; font-size: 9.5pt; text-align: left; }
QPushButton[tag="true"]:hover { border-color: %(accent)s; } QPushButton[tag="true"]:focus { border-color: %(accent)s; }
QToolButton[flip="true"] { min-width: 18px; padding: 5px 6px; min-height: 20px; } QToolButton[flip="true"]:checked { background: transparent; color: %(text)s; }
QPushButton[alert="true"] { background: transparent; color: %(bad)s; border: 1px solid %(bad)s; padding: 0 8px; min-height: 20px; font-size: 9.5pt; }
QPushButton[alert="true"]:hover { background: %(hover)s; } QPushButton[alert="true"]:focus { border: 2px solid %(bad)s; padding: 0 7px; }
QPushButton[link="true"] { background: transparent; border: 1px solid transparent; color: %(accent)s; padding: 2px 4px; min-height: 18px; }
QPushButton[tag="ohne"] { background: transparent; color: %(bad)s; border: 1px solid %(line)s; padding: 1px 8px; min-height: 20px; font-size: 9.5pt; text-align: left; }
QPushButton[tag="ohne"]:hover, QPushButton[tag="ohne"]:focus { border-color: %(bad)s; } QPushButton[small="true"] { padding: 3px 10px; }
QComboBox[clearable="true"] { padding-right: 18px; }
QAbstractSpinBox[mixed="true"] { color: %(muted)s; }
QToolButton[step="true"] { border-color: %(edge)s; padding: 0 0 3px 0; font-size: 12pt; } QToolButton[step="true"]:disabled { border-color: %(line)s; }
QToolButton[step="true"]:focus { border: 2px solid %(accent)s; }
QStatusBar QToolButton[alert="true"] { color: %(bad)s; border-color: %(bad)s; } QStatusBar QToolButton[alert="true"]:focus { border: 2px solid %(bad)s; }
QToolButton[clear="true"] { background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 0; color: %(muted)s; font-weight: 600; }
QToolButton[clear="true"]:hover { background: %(hover)s; color: %(text)s; } QToolButton[clear="true"]:focus { border-color: %(accent)s; }
QPushButton[link="true"]:hover { text-decoration: underline; } QPushButton[link="true"]:focus { border-color: %(accent)s; }

QTabWidget::pane { border: none; border-top: 1px solid %(line)s; }
QTabBar { background: transparent; }
QTabBar::tab { padding: 8px 10px; color: %(muted)s; border-bottom: 2px solid transparent; }
QTabBar::tab:hover { color: %(text)s; }
QTabBar::tab:selected { color: %(text)s; border-bottom-color: %(accent)s; }
QTabBar::tab:selected:focus { background: %(soft)s; }
QTabBar::close-button { image: url("%(data)s/x.svg"); } QTabBar::close-button:hover { background: %(hover)s; border-radius: 3px; }

QTreeWidget, QTableWidget, QListWidget { background: %(panel)s; border: none; outline: none; }
QTreeWidget::item { padding: 3px 2px; } QListWidget::item { padding: 6px 4px; border-radius: 5px; }
QTableWidget::item { padding: 0 6px; }
QTreeWidget::item:hover, QListWidget::item:hover { background: %(hover)s; }
QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected { background: %(soft)s; color: %(text)s; }
QTreeWidget::item:focus, QListWidget::item:focus { background: %(soft)s; color: %(text)s; }
QTreeWidget::branch { background: transparent; image: none; } QTreeWidget::branch:selected { background: %(soft)s; }
QTreeWidget::branch:has-children:closed { image: url("%(data)s/right.svg"); } QTreeWidget::branch:has-children:open { image: url("%(data)s/down.svg"); }
QHeaderView::section { background: %(panel)s; color: %(muted)s; border: none; border-bottom: 1px solid %(line)s; padding: 7px 9px; }
QTextBrowser { background: %(panel)s; border: none; } QTextBrowser#note { color: %(muted)s; }
QScrollArea { border: none; background: %(panel)s; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; } QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle { background: %(line)s; border-radius: 4px; margin: 1px; } QScrollBar::handle:hover { background: %(edge)s; }
QScrollBar::handle:vertical { min-height: 32px; } QScrollBar::handle:horizontal { min-width: 32px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; } QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QStatusBar { background: %(bg)s; border-top: 1px solid %(line)s; color: %(muted)s; } QStatusBar::item { border: none; }
QStatusBar QLabel { color: %(muted)s; padding: 0 6px; } QStatusBar QToolButton { padding: 2px 6px; }
QSlider::groove:horizontal { height: 4px; background: %(line)s; border-radius: 2px; }
QSlider:focus { background: %(soft)s; border-radius: 5px; }
QSlider::handle:horizontal { background: %(accent)s; width: 14px; margin: -5px 0; border-radius: 7px; }
"""
