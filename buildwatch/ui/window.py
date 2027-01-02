"""Hauptfenster."""
from __future__ import annotations

import copy
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QObject, QRunnable, QSettings, QSize, QStandardPaths, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QImage, QKeySequence
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QDockWidget, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QSizePolicy, QTabBar,
                               QTabWidget, QTextBrowser, QToolBar, QToolButton, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, calc, catalog, detect, geo, importer, layers, limits, naming, notes, products, progress, racks, scale, shapes, store
from ..docs.engine import Book
from ..model import Device, Note, Obstacle, Project, floors_of, new_id
from . import capacitydialog, datasheet, details, icons, picking, powerdialog, render, report, strangdialog, theme, zonehelp
from .canvas import PAN, Canvas
from .devices import DevicePanel, ProductDialog
from .doc import Doc
from .floorbar import FloorBar
from .finder import FunctionFinder
from .helpdialog import HelpDialog
from .inspector import Inspector, ProjectPage, zone_text
from .layertree import LayerTree
from .numberdialog import NumberDialog
from .printdialog import PrintDialog
from .updatedialog import Updates
from .render import num
from .widgets import CheckMenu, Combo, Spin, button, commit_input, fixed_scroll, keep_space, label

FILTER = f"{APP_NAME}-Projekt (*.buildwatch)"
PLANS = "Pläne (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.gif *.svg *.pdf *.dxf *.dwg);;Alle Dateien (*)"

TOOLS = [("select", "Auswahl", "V"), ("scale", "Maßstab", "M"), ("measure", "Messen", "L"), None,
         ("wall", "Wand", "W"), ("glass", "Glas", "G"), ("hedge", "Hecke", "H"), ("building", "Gebäude", "B"), ("area", "Fläche", "F"),
         ("object", "Objekt", "J"), ("tree", "Baum", "U"), None,
         ("watch", "Zone", "Z"), ("private", "Privat", "P"), ("cable", "Kabel", "K"), ("note", "Text", "T"), ("memo", "Notiz", "O")]


class _Signals(QObject):
    done = Signal(object, object)


class Job(QRunnable):
    """Rechnet im Hintergrund, damit die Oberfläche bedienbar bleibt."""

    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args
        self.signals = _Signals()
        self.setAutoDelete(False)

    def run(self):
        try:
            self.signals.done.emit(self.fn(*self.args), None)
        except Exception as e:
            self.signals.done.emit(None, e)


def backup_lock(path: Path):
    """Sperre neben der Sicherung. Das System gibt sie auch nach einem Absturz frei."""
    f = open(path.with_suffix(".lock"), "w")
    try:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


class Banner(QFrame):
    """Hinweis über dem Plan mit Knöpfen."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("banner")
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(14, 8, 8, 8)
        self.hide()

    def show_text(self, text: str, actions=()):
        while self.row.count():
            w = self.row.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        t = QLabel(text)
        t.setWordWrap(True)
        t.setMinimumWidth(min(480, max(self.parent().width() - 420, 160)))
        self.row.addWidget(t, 1)
        for i, (name, slot) in enumerate(actions):
            self.row.addWidget(button(name, lambda slot=slot: (self.hide(), slot()), primary=i == 0 and len(actions) > 1))
        for i in range(self.row.count()):  # verborgene Bausteine zählen im Layout nicht
            self.row.itemAt(i).widget().show()
        self.show()
        self.place()

    def place(self):
        self.ensurePolished()
        self.row.activate()
        w = min(self.row.sizeHint().width(), self.parent().width() - 24)
        h = max(self.row.minimumSize().height(), self.row.heightForWidth(w))
        self.setGeometry((self.parent().width() - w) // 2, 12, w, h)
        self.raise_()


class SettingsDialog(QDialog):
    """Einstellungen des Programms. Sie gelten sofort und auf diesem Rechner, nicht im Projekt."""
    NOTES = {"Karte und Plan verschieben mit": "Leertaste mit linker Maustaste geht immer.\n"
             "Rechts: Ein Klick ohne Ziehen öffnet weiter das Menü.\n"
             "Links: verschiebt auf freier Fläche, den Auswahlrahmen zieht dann Umschalt.\n"
             "In der Karte mit Haussuche verschiebt jede Maustaste."}

    def __init__(self, parent, choices: dict[str, QActionGroup]):
        super().__init__(parent)
        self.setWindowTitle("Einstellungen")
        self.setMinimumWidth(520)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(8)
        for title, group in choices.items():
            w = Combo()
            for a in group.actions():
                w.addItem(a.text())
            w.setCurrentIndex(group.actions().index(group.checkedAction()))
            w.currentIndexChanged.connect(lambda i, group=group: group.actions()[i].trigger())
            w.setAccessibleName(title)
            w.setFixedHeight(theme.ROW)
            head = label(title, "section")
            head.setBuddy(w)
            box.addWidget(head)
            box.addWidget(w)
            if title in self.NOTES:
                box.addWidget(label(self.NOTES[title], "muted", True))
        box.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        box.addWidget(bb)


class MainWindow(QMainWindow):
    def __init__(self, open_path: str | None = None):
        super().__init__()
        self.settings = QSettings()
        # Vor den Bausteinen, sonst behalten sie die Schrift des Systems
        theme.apply(QApplication.instance(), self.settings.value("ansicht/farben", "auto"))
        self.doc = Doc()
        self.canvas = Canvas(self.doc)
        self.pool = QThreadPool(self)
        self._jobs: set = set()
        self._pdf_info: dict = {}
        self._clip: list = []
        self._clip_text = ""
        self._alt_jobs: dict = {}  # Plan-ID: laufender Abruf der anderen Kartenansicht
        self._net = None
        self._suggestions: dict = {}  # Plan-ID: gefundene Maßstäbe, die noch niemand gesehen hat
        self._shown_sheet = None
        self._report_html = ""
        self.updates = Updates(self)
        self.help_window = None  # entsteht beim ersten Öffnen und bleibt neben der Arbeit offen
        self.docs = None  # Fenster für Dokumente, entsteht beim ersten Öffnen
        self.data_dir = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.autosave_path = self.data_dir / f"sicherung-{new_id()}.buildwatch"  # je Fenster eine
        self._backup_lock = backup_lock(self.autosave_path)
        self.templates = self._load_templates()
        self.setWindowIcon(icons.app_icon())
        self.resize(1480, 900)
        self.setMinimumSize(960, 600)  # darunter passt die Werkzeugspalte nicht mehr
        self._center()
        self._docks()
        self._actions()
        self._style()
        self.statusBar().setSizeGripEnabled(False)
        self.pos_label, self.scale_label = QLabel(), QToolButton()
        self.statusBar().addWidget(self.pos_label, 1)
        self.open_btn = button("", lambda: self.show_page(self.report_view))
        self.open_btn.setProperty("alert", True)
        self.open_btn.setFixedSize(112, 24)
        self.open_btn.setToolTip("Pflichtangaben und Fehler der Planung. Ein Klick zeigt sie in der Auswertung.")
        keep_space(self.open_btn)
        self.open_btn.hide()
        self.statusBar().addPermanentWidget(self.open_btn)
        self._issues: list = []
        self._check_timer = QTimer(self, singleShot=True, interval=300)  # nicht bei jedem Mausschritt prüfen
        self._check_timer.timeout.connect(self._check)
        self.doubles_btn = button("", lambda: self.renumber(True))
        self.doubles_btn.setProperty("alert", True)
        self.doubles_btn.setFixedWidth(196)
        self.doubles_btn.setToolTip("Kennzeichen, die im Projekt mehrfach vorkommen. Ein Klick zeigt sie und schlägt neue vor.")
        keep_space(self.doubles_btn)
        self.statusBar().addPermanentWidget(self.doubles_btn)
        self.scale_label.setFixedWidth(168)
        self.scale_label.clicked.connect(self._scale_clicked)
        self.statusBar().addPermanentWidget(self.scale_label)
        self.zoom_box = QWidget()
        z = QHBoxLayout(self.zoom_box)
        z.setContentsMargins(12, 0, 6, 0)
        z.setSpacing(0)
        self.zoom_btn = QToolButton()
        for text, tip, slot in (("−", "Verkleinern", lambda: self.canvas.zoom_at(0.8)), (None, "Ganzen Plan zeigen (Strg+0)", self.canvas.fit),
                                ("+", "Vergrößern", lambda: self.canvas.zoom_at(1.25))):
            b = QToolButton() if text else self.zoom_btn
            b.setText(text or "")
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.setFixedWidth(28 if text else 64)
            b.clicked.connect(lambda _=0, slot=slot: slot())
            z.addWidget(b)
        keep_space(self.zoom_box)
        self.statusBar().addPermanentWidget(self.zoom_box)
        self.canvas.zoomed.connect(lambda: self.zoom_btn.setText(f"{self.canvas.zoom * 100:.0f} %"))
        self.doc.changed.connect(self._sync)
        self.doc.replaced.connect(self._sheets)
        self.doc.replaced.connect(self._sync)
        self.doc.replaced.connect(self._sheet_shown)
        self.doc.told.connect(lambda t: self.statusBar().showMessage(t, 8000))
        self.canvas.status.connect(self.pos_label.setText)
        self.canvas.scale_drawn.connect(self.ask_length)
        self.canvas.note_placed.connect(self.edit_note)
        self.canvas.files_dropped.connect(self.open_files)
        self.canvas.image_dropped.connect(lambda i: self.add_image(QImage(i), "Bild"))
        self.canvas.context.connect(self._context)
        self.canvas.tool_changed.connect(self._tool_changed)
        self.canvas.opened.connect(self.show_properties)
        self.canvas.level_clicked.connect(self.toggle_level)
        self.canvas.level_menu.connect(self._level_menu)
        self.canvas.legend_toggled.connect(self.a_legend.setChecked)
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _: self._style())
        self._save_timer = QTimer(self, interval=60_000)
        self._save_timer.timeout.connect(self.autosave)
        self._save_timer.start()
        geom = self.settings.value("fenster/lage")
        if geom:
            self.restoreGeometry(geom)
        self._sheets()
        self._sync()
        QTimer.singleShot(0, lambda: self._start(open_path))

    # --- Aufbau ---
    def _center(self):
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.setTabsClosable(True)
        self.tabs.currentChanged.connect(lambda i: self.doc.set_index(i))
        self.tabs.tabCloseRequested.connect(self.close_sheet)
        self.tabs.tabBarDoubleClicked.connect(self.rename_sheet)
        self.tabs.setAccessibleName("Pläne")
        self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.setFixedHeight(40)  # auch ohne Plan, sonst rückt beim ersten alles nach unten
        box.addWidget(self.tabs)
        self.floorbar = FloorBar(self.doc)
        self.floorbar.others_toggled.connect(lambda on: (setattr(self.canvas.opt, "others", on), self.canvas.update()))
        box.addWidget(self.floorbar)
        self.rail = QToolBar("Zeichenwerkzeuge")
        self.rail.setObjectName("rail")
        self.rail.setOrientation(Qt.Orientation.Vertical)
        self.rail.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.rail.setIconSize(QSize(18, 18))
        row = QHBoxLayout()
        row.setSpacing(0)
        row.addWidget(self.rail)
        row.addWidget(self.canvas, 1)
        box.addLayout(row, 1)
        self.setCentralWidget(body)
        self.banner = Banner(self.canvas)
        self.empty = QFrame(self.canvas)
        self.empty.setObjectName("empty")
        e = QVBoxLayout(self.empty)
        e.setContentsMargins(28, 24, 28, 24)
        e.setSpacing(8)
        e.addWidget(label("Womit soll die Planung beginnen?", "heading"))
        e.addSpacing(4)
        for title, text, slot, first in (
                ("Haus auf der Karte suchen", "Adresse eingeben und den Ausschnitt übernehmen. Der Maßstab stimmt sofort.", self.open_map, True),
                ("Grundriss oder Bild laden", "Bild, PDF oder Bildschirmfoto. Auch per Ziehen oder mit Strg+V.", self.import_dialog, False),
                ("Projekt öffnen", "Eine gespeicherte Planung fortsetzen.", self.open_dialog, False)):
            row = QHBoxLayout()
            row.setSpacing(16)
            b = button(title, slot, primary=first)
            b.setFixedWidth(210)
            row.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(label(text, "muted", True), 1)
            e.addLayout(row)
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(0)
        e.addLayout(self.recent_box)
        self.empty.setFixedWidth(560)
        self.canvas.installEventFilter(self)

    def eventFilter(self, o, e):
        if o is self.canvas and e.type() == e.Type.Resize:
            self._place_overlays()
        if e.type() == e.Type.Resize:
            self._fit_rail()
        return False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        s = Qt.ToolButtonStyle
        for b, wide in self._compact:  # sonst verschwindet die Ausgabe am rechten Rand
            b.setToolButtonStyle(s.ToolButtonTextBesideIcon if self.width() >= wide else s.ToolButtonIconOnly)

    def _fit_rail(self):
        """Namen neben den Symbolen, solange der Plan genug Platz behält. Gemessen wird mit der Leiste zusammen, sonst schaltet sie hin und her."""
        s = Qt.ToolButtonStyle
        room = self.width() - self.left.width() - theme.RIGHT_W
        style = s.ToolButtonTextBesideIcon if room >= 700 and self.canvas.height() >= 500 else s.ToolButtonIconOnly
        if self.rail.toolButtonStyle() != style:
            self.rail.setToolButtonStyle(style)
            self.rail.setProperty("compact", style == s.ToolButtonIconOnly)
            for w in (self.rail, *self.rail.findChildren(QToolButton)):
                w.style().unpolish(w)
                w.style().polish(w)

    def _place_overlays(self):
        self.empty.adjustSize()
        self.empty.move((self.canvas.width() - self.empty.width()) // 2, (self.canvas.height() - self.empty.height()) // 2)
        if self.banner.isVisible():
            self.banner.place()

    def _docks(self):
        self.devices = DevicePanel(self.templates)
        self.devices.chosen.connect(self._choose_device)
        self.left = self._dock("Geräte", self.devices, Qt.DockWidgetArea.LeftDockWidgetArea, theme.LEFT_W)
        self.devices.follow(self)
        self.left.installEventFilter(self)

        self.inspector = Inspector(self.doc)
        self.inspector.save_template.connect(self.save_template)
        self.inspector.measure_scale.connect(lambda: self.canvas.set_tool("scale"))
        self.inspector.detect_scale.connect(lambda: self.detect_scale(True))
        self.inspector.find_walls.connect(self.find_walls)
        self.inspector.pick_product.connect(self.pick_product)
        self.inspector.step_asked.connect(self.step_device)
        self.tree = LayerTree(self.doc, self.canvas.opt)
        self.tree.revealed.connect(self.canvas.reveal)
        self.tree.note_opened.connect(self.edit_note)
        self.tree.show_all.connect(self.show_all)
        self.report_view = QTextBrowser()
        fixed_scroll(self.report_view)
        self.report_view.document().setDocumentMargin(14)
        self.report_view.setOpenLinks(False)
        self.report_view.anchorClicked.connect(lambda u: self.follow(u.toString()))
        self.side = QTabWidget()
        self.side.setDocumentMode(True)
        self.side.tabBar().setDrawBase(False)
        self.side.tabBar().setExpanding(True)
        self.project = ProjectPage(self.doc)
        self.inspector.project_asked.connect(self.show_project)
        self.inspector.extend_line.connect(self.canvas.extend)
        for page, title in ((self.inspector, "Eigenschaften"), (self.project, "Projekt"), (self.tree, "Ebenen"), (self.report_view, "Auswertung")):
            self.side.addTab(page, title)
            page.setAccessibleName(title)
        self.side.tabBar().setAccessibleName("Seite rechts")
        self.side.currentChanged.connect(lambda _: self._sync())
        self.right = self._dock("Eigenschaften", self.side, Qt.DockWidgetArea.RightDockWidgetArea, theme.RIGHT_W)
        self.doc.selection_changed.connect(self._selection)
        self.doc.floor_changed.connect(self._floor_shown)

    def _dock(self, title, w, area, width):
        d = QDockWidget(title, self)
        d.setObjectName(title)
        d.setTitleBarWidget(QWidget())
        d.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        d.setWidget(w)
        w.setFixedWidth(width)  # Inhalte dürfen die Spalte nicht verbreitern
        self.addDockWidget(area, d)
        return d

    def _act(self, text, slot, key=None, icon=None, check=False, menu=None):
        a = QAction(text, self)
        if key:
            a.setShortcut(QKeySequence(key))
        a.setCheckable(check)
        (a.toggled if check else a.triggered).connect(slot if check else lambda *_: slot())
        a.icon_name = icon
        self.icon_actions.append(a)
        if menu is not None:
            menu.addAction(a)
        return a

    def _actions(self):
        self.icon_actions: list[QAction] = []
        mb = self.menuBar()
        S = QKeySequence.StandardKey
        m = mb.addMenu("Datei")
        self._act("Neues Projekt", self.new_project, S.New, menu=m)
        a_open = self._act("Projekt öffnen …", self.open_dialog, S.Open, "open", menu=m)
        self.recent = m.addMenu("Zuletzt geöffnet")
        self.recent.aboutToShow.connect(self._fill_recent)
        a_save = self._act("Speichern", self.save, S.Save, "save", menu=m)
        self._act("Speichern unter …", self.save_as, "Ctrl+Shift+S", menu=m)
        m.addSeparator()
        a_map = self._act("Plan von der Karte …", self.open_map, "Ctrl+M", "map", menu=m)
        a_plan = self._act("Plan laden …", self.import_dialog, "Ctrl+I", "image", menu=m)
        m.addSeparator()
        a_pdf = self._act("Als PDF ausgeben …", self.export_pdf, "Ctrl+P", "pdf", menu=m)
        a_docs = self._act("Dokumente und Protokolle …", self.open_docs, "Ctrl+D", "docs", menu=m)
        self._act("Strangschema …", self.open_schema, "Ctrl+Shift+B", menu=m)
        self._act("Plan als Bild ausgeben …", self.export_png, menu=m)
        self._act("Gerätelisten als CSV ausgeben …", self.export_csv, menu=m)
        m.addSeparator()
        self._act("Beenden", self.close, "Ctrl+Q", menu=m)
        m = mb.addMenu("Bearbeiten")
        self.a_undo = self._act("Rückgängig", self.doc.undo, S.Undo, "undo", menu=m)
        self.a_redo = self._act("Wiederholen", self.doc.redo, "Ctrl+Shift+Z", "redo", menu=m)
        m.addSeparator()
        self._act("Kopieren", self.copy, S.Copy, menu=m)
        self._act("Einfügen", self.paste, S.Paste, menu=m)
        self._act("Duplizieren", lambda: self.doc.selection and self.doc.duplicate(self.doc.selected(), 24), "Ctrl+Shift+D", menu=m)
        self._act("Löschen", self.delete, S.Delete, menu=m)
        points = m.addMenu("Punkte der Form")
        for text, slot, key in (("Nächsten Punkt wählen", self.doc.step_point, None), ("Punkt einfügen", self.doc.insert_point, "Ins"),
                                ("Punkt löschen", self.doc.remove_point, None), ("Linie weiterzeichnen", self.canvas.extend, None)):
            self._act(text, slot, key, menu=points).setProperty("words", "Ecke Eckpunkt Umriss Gebäude Wand Zone Kabel bearbeiten anpassen")
        self._act("Alles auswählen", self.select_all, S.SelectAll, menu=m)
        for text, by, key in (("Nächstes Gerät", 1, "F8"), ("Voriges Gerät", -1, "Shift+F8")):
            self._act(text, lambda by=by: self.step_device(by), key, menu=m).setProperty("words", "springen weiter zurück durchgehen Kamera Reihenfolge")
        m.addSeparator()
        self._act("Geräte neu nummerieren …", self.renumber, "Ctrl+Shift+N", menu=m).setProperty("words", "Kennzeichen Bezeichnung Nummer doppelt durchnummerieren Reihenfolge Kameras")
        m.addSeparator()
        self._act("Sperren oder entsperren", lambda: self._mark_selection("locked"), "Ctrl+L", menu=m)
        self._act("Alles entsperren", lambda: self.doc.sheet and self.doc.unlock_all(), "Ctrl+Shift+L", menu=m)
        self._act("Ausblenden", lambda: self._mark_selection("hidden"), "Ctrl+H", menu=m)
        self._act("Alles einblenden", self.show_all, "Ctrl+Shift+H", menu=m)
        self._act("In den Vordergrund", lambda: self.doc.selection and self.doc.arrange(self.doc.selected(), True), "Ctrl+PgUp", menu=m)
        self._act("In den Hintergrund", lambda: self.doc.selection and self.doc.arrange(self.doc.selected(), False), "Ctrl+PgDown", menu=m)
        m.addSeparator()
        self._act("Einstellungen …", self.open_settings, "Ctrl+,", menu=m)
        m = mb.addMenu("Projekt")
        a_project = self._act("Projekt-Eigenschaften", self.show_project, "F4", "project", menu=m)
        a_project.setProperty("words", "Name Nummer Kunde Adresse Bearbeiter Notiz")
        m.addSeparator()
        for title, words in ProjectPage.SECTIONS.items():
            self._act(title, lambda title=title: self.show_project(title), menu=m).setProperty("words", words)
        m.addSeparator()
        self._act("Kameras und Rekorder abgleichen …", self.open_capacity, menu=m).setProperty("words", "Recorder Receiver NVR Kapazität Kanäle Datenrate Speicher Auflösung Bildrate Qualität Auswertung Leistung")
        self._act("Strom und Leitungen …", self.open_power, menu=m).setProperty("words", "Stromberechnung Leitungsberechnung Spannungsabfall Ringleitung Ringbus Bus BUS-1 BUS-2 esserbus X-LINE Akku Batterie Netzteil mA Ampere Querschnitt Auswertung PoE")
        m = mb.addMenu("Plan")
        self._act("Plan-Eigenschaften", self.show_plan, menu=m).setProperty("words", "Name Norden Graustufen Abblenden Geschoss Fußboden")
        m.addSeparator()
        self._act("Maßstab automatisch erkennen", lambda: self.detect_scale(True), menu=m)
        self._act("Maßstab mit Strecke anlegen", lambda: self.canvas.set_tool("scale"), menu=m)
        self._act("Maßstab aus Google-Maps-Link …", self.scale_from_link, menu=m)
        m.addSeparator()
        self._act("Wände im Plan erkennen", self.find_walls, menu=m)
        self._act("Plan umbenennen …", lambda: self.rename_sheet(self.doc.index), "F2", menu=m)
        self._act("Plan entfernen", lambda: self.close_sheet(self.doc.index), menu=m)
        self.tools_menu = mb.addMenu("Werkzeuge")
        m = CheckMenu("Ansicht", self)
        mb.addMenu(m)
        a_fit = self._act("Ganzen Plan zeigen", self.canvas.fit, "Ctrl+0", "fit", menu=m)
        self._act("Vergrößern", lambda: self.canvas.zoom_at(1.25), S.ZoomIn, menu=m)
        self._act("Verkleinern", lambda: self.canvas.zoom_at(0.8), S.ZoomOut, menu=m)
        m.addSeparator()
        self.a_night = self._act("Nacht", self._night, "N", "night", check=True, menu=m)
        self.a_aerial = self._act("Luftbild statt Karte", self._aerial, "S", "aerial", check=True, menu=m)
        self.a_aerial.setProperty("words", "Satellit Satellitenbild Satellitenansicht Normalansicht Straßenkarte Hintergrund wechseln umschalten")
        self.layers = CheckMenu("Ebenen", self)
        self.layer_actions: list[QAction] = []
        m.addMenu(self.layers)
        self.a_legend = self._act("Legende aufgeklappt", self._legend, check=True, menu=m)
        self.a_legend.setChecked(self.settings.value("ansicht/legende offen", True, bool))
        self.canvas.set_legend(self.a_legend.isChecked())
        for text, attr in (("Sichtbereiche", "coverage"), ("Beschriftungen", "labels"), ("Notizen", "notes"), ("Zonen", "zones"), ("Lücken in Zonen", "gaps"),
                           ("Hindernisse", "obstacles"), ("Kabel", "cables"), ("Weitere Gewerke", "other"), ("Legende", "legend")):
            a = self._act(text, lambda on, attr=attr: self._layer(attr, on), check=True, menu=self.layers)
            a.setChecked(True)
            self.layer_actions.append(a)
        self.layers.addSeparator()
        self.levels = CheckMenu("Zonen der Sichtbereiche", self)
        self.layers.addMenu(self.levels)
        self.levels.aboutToShow.connect(self._fill_levels)
        m.addSeparator()
        for i in range(self.side.count()):
            self._act(f"{self.side.tabText(i)} zeigen", lambda i=i: self.show_page(self.side.widget(i)), f"Ctrl+{i + 1}", menu=m)
        self._act("Geräte und Katalog durchsuchen", self._search_devices, "Ctrl+Shift+F", menu=m)
        m.addSeparator()
        self.choices: dict[str, QActionGroup] = {}  # Einstellungen mit genau einem Wert, im Menü und im Fenster dieselben
        self._choice(m, "Farben", "ansicht/farben", "auto", (("auto", "Wie das System"), ("light", "Hell"), ("dark", "Dunkel")), lambda _: self._style())
        self._choice(m, "Karte und Plan verschieben mit", "bedienung/verschieben", "mitte", [(k, v[0]) for k, v in PAN.items()],
                     lambda k: setattr(self.canvas, "pan_button", PAN[k][1]))
        m = mb.addMenu("Hilfe")
        a_find = self._act("Funktion suchen …", self.find_function, "F3", "search", menu=m)
        self._act("Bedienung", self.help, "F1", menu=m)
        self._act("Zonen der Bildqualität", lambda: zonehelp.show(self, self.doc.project.settings.norm), menu=m)
        self._act("Nach Updates suchen …", self.updates.ask, menu=m).setProperty("words", "Version Aktualisierung neu GitHub")
        self._act(f"Über {APP_NAME}", self.about, menu=m)

        bar = QToolBar("Projekt und Ansicht")
        bar.setObjectName("bar")
        bar.setMovable(False)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        bar.setIconSize(QSize(20, 20))
        self.addToolBar(bar)
        self._bar = bar
        for e in ((a_open, "Öffnen"), (a_save, "Speichern"), (a_project, "Projekt"), None, (a_map, "Karte"), (a_plan, "Plan laden"), None,
                  (self.a_undo, "Rückgängig"), (self.a_redo, "Wiederholen"), None, (self.a_night, "Nacht"), (self.a_aerial, "Luftbild")):
            if not e:
                bar.addSeparator()
                continue
            e[0].setIconText(" " + e[1])  # Qt setzt Symbol und Text sonst zu dicht
            bar.addAction(e[0])
        for a in (self.a_undo, self.a_redo):
            bar.widgetForAction(a).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        layers = self._act("Ebenen", lambda: None, icon="layers")
        layers.setIconText(" Ebenen")
        layers.setMenu(self.layers)
        layers.setToolTip("Sichtbereiche, Beschriftungen und andere Ebenen ein- und ausblenden")
        bar.addAction(layers)
        bar.widgetForAction(layers).setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        space = QWidget()
        space.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(space)
        a_find.setIconText(" Funktion suchen")
        bar.addAction(a_find)
        a_docs.setIconText(" Dokumente")
        bar.addAction(a_docs)
        a_pdf.setIconText(" PDF ausgeben")
        a_pdf.on_accent = True
        bar.addAction(a_pdf)
        bar.widgetForAction(a_pdf).setObjectName("primaryTool")
        self._compact = [(bar.widgetForAction(a), 1400) for a in (a_open, a_save, a_project, self.a_night, self.a_aerial, layers)] + [(bar.widgetForAction(a_find), 1480), (bar.widgetForAction(a_plan), 1040)]

        self.tool_actions = {}
        group = QActionGroup(self)
        for t in TOOLS:
            if not t:
                self.rail.addSeparator()
                self.tools_menu.addSeparator()
                continue
            a = QAction(t[1], self, checkable=True)
            a.setShortcut(QKeySequence(t[2]))
            a.setToolTip(f"{t[1]} ({t[2]})")
            a.icon_name = t[0]
            a.triggered.connect(lambda _, k=t[0]: self._pick_tool(k))
            group.addAction(a)
            self.rail.addAction(a)
            self.tools_menu.addAction(a)
            self.icon_actions.append(a)
            self.tool_actions[t[0]] = a
        group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        self.tool_actions["select"].setChecked(True)

    def _choice(self, menu, title, key, default, options, apply):
        """Untermenü mit genau einem gültigen Wert. Er bleibt gespeichert und gilt sofort."""
        now = self.settings.value(key, default)
        if now not in dict(options):
            now = default
        sub, g = menu.addMenu(title), QActionGroup(self)
        for value, text in options:
            a = QAction(text, self, checkable=True)
            a.setChecked(value == now)
            a.triggered.connect(lambda _, value=value: (self.settings.setValue(key, value), apply(value)))
            g.addAction(a)
            sub.addAction(a)
        self.choices[title] = g
        if key != "ansicht/farben":  # die Farben setzt _style, sobald alles steht
            apply(now)

    def _style(self):
        app = QApplication.instance()
        t = theme.apply(app, self.settings.value("ansicht/farben", "auto"))
        for a in self.icon_actions:
            if getattr(a, "icon_name", None):
                a.setIcon(icons.tool_icon(a.icon_name, t["accent_text" if getattr(a, "on_accent", False) else "text"], t["accent"], t["disabled"]))
        self.canvas.theme = t
        self.tree.set_theme(t)
        self.canvas.update()

    # --- Abgleich ---
    def _sync(self):
        s, p = self.doc.sheet, self.doc.project
        name = Path(self.doc.path).name if self.doc.path else p.name
        self.setWindowTitle(f"{name}[*] – {APP_NAME}")
        self.setWindowModified(self.doc.dirty)
        self.a_undo.setEnabled(self.doc.can_undo)
        self.a_redo.setEnabled(self.doc.can_redo)
        self.a_night.blockSignals(True)
        self.a_night.setChecked(p.settings.night)
        self.a_night.blockSignals(False)
        self._sync_aerial()
        self.devices.catalog.set_norm(p.settings.norm)
        if s is None and self.empty.isHidden():
            self._recent_buttons()
        self.empty.setVisible(s is None)
        for k, a in self.tool_actions.items():
            a.setEnabled(s is not None)
        self.zoom_box.setVisible(s is not None)
        self._place_overlays()
        self.scale_label.setText("" if not s else f"1 Pixel = {num(s.m_per_px * 100, 2)} cm" if s.m_per_px else "Maßstab fehlt")
        self.scale_label.setEnabled(s is not None)
        missing = bool(s) and not s.m_per_px
        if self.scale_label.property("alert") != missing:
            self.scale_label.setProperty("alert", missing)
            self.scale_label.style().polish(self.scale_label)
        self.scale_label.setToolTip("Maßstab mit einer bekannten Strecke anlegen" if missing else "Maßstab in den Plan-Eigenschaften zeigen")
        self.devices.show_used(p)
        self._check_timer.start()
        if s and self.tabs.count() > self.doc.index and self.tabs.tabText(self.doc.index) != s.name:
            self.tabs.setTabText(self.doc.index, s.name)
        n = len(naming.doubles(p))
        if n:
            self.doubles_btn.setText(f"{n} Kennzeichen doppelt")
        self.doubles_btn.setVisible(n > 0)
        page = self.side.currentWidget()
        if page is self.tree:
            self.tree.sync()
        elif page is self.report_view:
            self._fill_report()

    def _check(self):
        """Offene Pflichtangaben in der Statuszeile. Ohne Gerät ist noch nichts zu klären."""
        p = self.doc.project
        n = sum(x.must for x in calc.check(p)) if any(True for _ in p.devices()) else 0
        if n:
            self.open_btn.setText(f"{n} zu klären")
        self.open_btn.setVisible(n > 0)

    def _scale_clicked(self):
        if self.doc.sheet and not self.doc.sheet.m_per_px:
            self._pick_tool("scale")
        else:
            self.show_plan()

    def _legend(self, on: bool):
        if on != self.settings.value("ansicht/legende offen", True, bool):
            self.settings.setValue("ansicht/legende offen", on)
        self.canvas.set_legend(on)

    def _sheets(self):
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        for s in self.doc.project.sheets:
            self.tabs.addTab(s.name)
        self.tabs.setCurrentIndex(self.doc.index)
        self.tabs.blockSignals(False)

    def _floor_shown(self):
        if self.side.currentWidget() is self.tree:
            self.tree.sync()
        elif not self.doc.selection:
            self.show_properties()

    def show_properties(self):
        self.side.setCurrentWidget(self.inspector)

    def show_page(self, page):
        """Zeigt einen Reiter rechts und setzt den Fokus hinein, damit es mit der Tastatur weitergeht."""
        self.side.setCurrentWidget(page)
        inside = [w for w in (page, *page.findChildren(QWidget)) if w.focusPolicy() & Qt.FocusPolicy.TabFocus and w.isEnabled() and w.isVisible()]
        if inside:
            inside[0].setFocus(Qt.FocusReason.ShortcutFocusReason)

    def show_project(self, section: str = ""):
        self.side.setCurrentWidget(self.project)
        self.project.open_section(section)

    def show_plan(self):
        self.doc.select([])
        self.show_page(self.inspector)

    def _search_devices(self):
        self.devices.search.setFocus()
        self.devices.search.selectAll()

    def find_function(self):
        FunctionFinder(self).exec()

    def open_settings(self):
        SettingsDialog(self, self.choices).exec()

    def _layer(self, attr: str, on: bool):
        setattr(self.canvas.opt, attr, on)
        self.canvas.update()
        if self.side.currentWidget() is self.tree:
            self.tree.sync()

    def show_all(self):
        """Hebt alles Ausgeblendete auf, auch die Schalter im Menü „Ebenen“."""
        for a in self.layer_actions:
            a.setChecked(True)
        if self.doc.sheet:
            self.doc.show_all()
        self.tree.sync()

    def _selection(self):
        if self.side.currentWidget() is self.tree:
            self.tree.sync()
        elif self.doc.selection:
            self.show_properties()

    def _fill_report(self):
        from html import escape
        t = self.canvas.theme
        issues = calc.check(self.doc.project)
        h = [self._steps_html(issues, t), "<h3>Zonen in diesem Plan</h3>"]
        s = self.doc.sheet
        zones = {z.id: z for z in s.zones} if s else {}
        for r in self.doc.zone_results:
            if r.id in zones:
                z = zones[r.id]
                if not r.area:
                    state = "Keine Fläche" if r.cut else "Ohne Maßstab"
                elif z.kind == "private":
                    state = "Geschützt" if r.ok else "Im Kamerabild"
                else:
                    state = f"{r.share * 100:.0f} % gedeckt"
                h.append(f"<table width='100%' cellspacing=0 cellpadding=0><tr><td colspan=2 style='font-size:5pt'>&nbsp;</td></tr>"
                         f"<tr><td><a href='zone:{z.id}' style='color:{t['accent']}'><b>{escape(f'{z.name}, {s.floor_name(r.floor)}' if z.also else z.name) or 'Ohne Namen'}</b></a></td><td align=right>"
                         f"<b style='color:{t['good' if r.ok else 'bad']}'>{state}</b></td></tr></table>"
                         f"<p style='margin-top:2px;margin-bottom:4px;color:{t['muted']}'>"
                         + escape(zone_text(self.doc, z, r)).replace("\n", "<br>") + "</p>")
        if not zones:
            h.append("<p>Noch keine Zonen. Mit „Zone“ festlegen, was überwacht werden soll, und mit „Privat“, was nicht ins Bild darf.</p>")
        h.append(details.issues_html(self.doc.project, t, issues))
        h.append("<h3>Gesamtes Projekt</h3><table width='100%' cellspacing=0 cellpadding=4>")
        h += [f"<tr><td style='color:{t["muted"]}'>{escape(a)}</td><td><b>{escape(b)}</b></td></tr>" for a, b in report.summary_rows(self.doc)]
        h.append("</table>")
        html = "".join(h)
        if html != self._report_html:  # sonst springt die Ansicht beim Lesen
            self._report_html = html
            at = self.report_view.verticalScrollBar().value()
            self.report_view.setHtml(html)
            self.report_view.verticalScrollBar().setValue(at)

    def _steps_html(self, issues, t) -> str:
        """Stand der Planung: je Schritt eine Zeile, der nächste offene ist hervorgehoben."""
        from html import escape
        rows, ahead = [], True
        for s in progress.steps(self.doc.project, issues, self.doc.zone_results):
            sign, color = ("✓", "good") if s.done else ("•", "muted") if s.done is None else ("○", "text")
            title = escape(s.title)
            if s.link and not s.done:
                title = f"<a href='{s.link}' style='color:{t['accent']}'>{title}</a>"
            if s.done is False and ahead:
                title, ahead = f"<b>{title}</b>", False
            rows.append(f"<tr><td width=18 style='color:{t[color]}'>{sign}</td><td>{title}</td><td style='color:{t['muted']}'>{escape(s.text)}</td></tr>")
        return "<h3>Stand der Planung</h3><table width='100%' cellspacing=0 cellpadding=3>" + "".join(rows) + "</table>"

    def follow(self, link: str):
        """Führt einen Verweis der Auswertung aus. Ziele, die es nicht mehr gibt, bleiben ohne Wirkung."""
        kind, _, id_ = link.partition(":")
        p = self.doc.project
        if self._drawing():
            return
        if kind == "geraet":
            self.show_device(id_)
        elif kind == "zone":
            if (i := next((i for i, s in enumerate(p.sheets) if s.find(id_)), None)) is not None:
                self._show_element(i, id_)
        elif kind == "massstab":
            if (i := next((i for i, s in enumerate(p.sheets) if s.id == id_), None)) is not None:
                self.doc.set_index(i)
                self.tabs.setCurrentIndex(i)
                self._pick_tool("scale")
        elif kind == "karte":
            self.open_map()
        elif kind == "katalog":
            self._search_devices()
        elif kind == "zeichnen" and self.doc.sheet:
            self._pick_tool(id_)
        elif kind == "dokumente":
            self.open_docs()

    def _drawing(self) -> bool:
        """Eine begonnene Linie ginge beim Springen verloren."""
        if self.canvas.points:
            self.doc.told.emit("Erst die begonnene Linie beenden (Eingabetaste) oder abbrechen (Esc).")
        return bool(self.canvas.points)

    def _show_element(self, i: int, id_: str):
        self.doc.set_index(i)
        self.tabs.setCurrentIndex(i)
        self.doc.select([id_])
        self.canvas.reveal(id_)
        self.show_properties()

    def step_device(self, by: int):
        """Zum nächsten oder vorigen Gerät gleicher Art. Das aktive Feld bleibt aktiv, so lassen sich Angaben der Reihe nach eintragen."""
        commit_input()
        self.doc.commit()  # jedes Gerät ist ein eigener Schritt beim Rückgängigmachen
        if self._drawing():
            return
        p = self.doc.project
        now = next((e for e in self.doc.selected() if isinstance(e, Device)), None)
        ring = naming.peers(p, now)
        if not ring:
            self.doc.told.emit("Noch keine Geräte im Projekt.")
            return
        at = next((i for i, d in enumerate(ring) if now and d.id == now.id), -1 if by > 0 else 0)
        d = ring[(at + by) % len(ring)]
        w = self.focusWidget()
        name = w.accessibleName() if w and self.inspector.isAncestorOf(w) else ""
        self._show_element(next(i for i, s in enumerate(p.sheets) if s.find(d.id)), d.id)
        same = name and next((x for x in self.inspector.findChildren(QWidget) if x.accessibleName() == name and x.isVisible() and x.isEnabled()), None)
        if same:
            same.setFocus(Qt.FocusReason.TabFocusReason)
            self.inspector.ensureWidgetVisible(same)
            if hasattr(same, "selectAll"):
                same.selectAll()

    # --- Werkzeuge ---
    def _pick_tool(self, key):
        self.canvas.set_tool(key if self.doc.sheet else "select")
        self.canvas.setFocus()

    def _tool_changed(self, tool):
        for k, a in self.tool_actions.items():
            a.setChecked(k == tool)

    def _choose_device(self, key, template):
        if not self.doc.sheet:
            self.banner.show_text("Zuerst einen Plan laden, dann lassen sich Geräte setzen.", [("Schließen", lambda: None)])
            return
        self.canvas.set_tool("device:" + key, template)
        self.canvas.setFocus()

    def _night(self, on):
        self.doc.project.settings.night = on
        self.doc.touch()

    def pick_product(self):
        sel = [d for d in self.doc.selected() if hasattr(d, "product") and catalog.get(d.type).coverage == "camera"]
        if not sel:
            return
        planned = products.planned_type(sel)
        dlg = ProductDialog(self, "" if planned else sel[0].product, self.doc.project.settings.norm, planned)
        if dlg.exec() and dlg.product():
            for d in sel:
                products.apply(dlg.product(), d)
                if dlg.angle():
                    products.set_hfov(d, dlg.angle())
                limits.clamp(d)
            self.doc.touch()
            self.doc.commit()
            self.inspector.rebuild()

    # --- Zonen der Sichtbereiche ---
    def hide_levels(self, gone):
        """Zeichnet die Stufen `gone` (px/m) nicht, auf dem Plan und in jeder Ausgabe."""
        catalog.hide(self.doc.project.settings, gone)
        self.doc.touch()
        names = [v.name.split(" (")[0] for v in reversed(catalog.hidden(self.doc.project.settings))]
        self.statusBar().showMessage("Ausgeblendet: " + ", ".join(names) if names else "Alle Zonen der Sichtbereiche sichtbar", 6000)

    def toggle_level(self, px: float):
        self.hide_levels({v.px_m for v in catalog.hidden(self.doc.project.settings)} ^ {px})

    def _fill_levels(self):
        m, st = self.levels, self.doc.project.settings
        m.clear()
        lv = list(reversed(catalog.levels(st.norm)))
        gone = [v.px_m for v in catalog.hidden(st)]
        ticks = {}

        def sync():  # das Menü bleibt beim An- und Abwählen offen
            off = {v.px_m for v in catalog.hidden(st)}
            for px, a in ticks.items():
                a.setChecked(px not in off)
            every.setEnabled(bool(off))
        for v in lv:
            a = ticks[v.px_m] = m.addAction(v.name.split(" (")[0])
            a.setCheckable(True)
            a.setChecked(v.px_m not in gone)
            a.triggered.connect(lambda _, px=v.px_m: (self.toggle_level(px), sync()))
        m.addSeparator()
        for text, pick in (("Alles weiter weg ausblenden ab", catalog.farther), ("Alles näher ausblenden ab", catalog.closer)):
            sub = m.addMenu(text)
            for v in lv:
                sub.addAction(v.name.split(" (")[0], lambda px=v.px_m, pick=pick: self.hide_levels(pick(st.norm, px)))
        m.addSeparator()
        every = m.addAction("Alle einblenden", lambda: (self.hide_levels([]), sync()))
        every.setProperty("stays", True)
        every.setEnabled(bool(gone))

    def level_menu(self, px: float) -> QMenu:
        """Menü einer Zeile der Legende."""
        m, st = QMenu(self), self.doc.project.settings
        name = next(v.name.split(" (")[0] for v in catalog.levels(st.norm) if v.px_m == px)
        gone = [v.px_m for v in catalog.hidden(st)]
        m.addAction(f"{name} {'einblenden' if px in gone else 'ausblenden'}", lambda: self.toggle_level(px))
        m.addAction(f"Nur {name} zeigen", lambda: self.hide_levels([v.px_m for v in catalog.levels(st.norm) if v.px_m != px]))
        m.addSeparator()
        m.addAction(f"Ab {name} alles weiter weg ausblenden", lambda: self.hide_levels(catalog.farther(st.norm, px)))
        m.addAction(f"Ab {name} alles näher ausblenden", lambda: self.hide_levels(catalog.closer(st.norm, px)))
        m.addSeparator()
        m.addAction("Alle einblenden", lambda: self.hide_levels([])).setEnabled(bool(gone))
        return m

    def _level_menu(self, px, pos):
        self.level_menu(px).exec(pos)

    def _context(self, pos):
        self.context_menu().exec(pos)

    def context_menu(self) -> QMenu:
        m = QMenu(self)
        c, s = self.canvas, self.doc.sheet
        if len(c.here) > 1:
            sub = m.addMenu("Hier auswählen")
            for e in c.here:
                sub.addAction(picking.title(s, e), lambda e=e: self.doc.select([e.id]))
        for e in c.here_locked:
            m.addAction(f"{picking.title(s, e)} entsperren", lambda e=e: self.doc.unlock(e))
        if not m.isEmpty():
            m.addSeparator()
        if e := self.doc.shape:
            if self.doc.point:
                m.addAction("Punkt löschen", self.doc.remove_point).setEnabled(shapes.can_remove(e, self.doc.point))
            elif c.here_side:
                m.addAction("Punkt hier einfügen", lambda at=c.here_side: self.doc.insert_point(*at))
            if shapes.extendable(e):
                m.addAction("Linie weiterzeichnen", self.canvas.extend)
            if self.doc.point or c.here_side or shapes.extendable(e):
                m.addSeparator()
        if self.doc.selection:
            m.addAction("Eigenschaften", self.show_properties)
            m.addAction("Duplizieren", lambda: self.doc.duplicate(self.doc.selected(), 24))
            m.addAction("Löschen", self.inspector.delete)
            sel = self.doc.selected()
            m.addSeparator()
            m.addAction("Sperren oder entsperren", lambda: self._mark_selection("locked"))
            m.addAction("Ausblenden", lambda: self._mark_selection("hidden"))
            m.addAction("In den Vordergrund", lambda: self.doc.arrange(sel, True))
            m.addAction("In den Hintergrund", lambda: self.doc.arrange(sel, False))
            m.addSeparator()
            if len(sel) == 1 and hasattr(sel[0], "bearing"):
                m.addAction("Notiz …", lambda: self.edit_device_note(sel[0]))
            self._rack_actions(m, sel)
            if any(isinstance(e, Device) for e in sel):
                m.addAction("Neu nummerieren …", self.renumber)
            if len(sel) == 1 and hasattr(sel[0], "bearing") and catalog.get(sel[0].type).coverage == "camera":
                m.addSeparator()
                m.addAction("Axis-Modell wählen …", self.pick_product)
                if p := products.find(sel[0].product):
                    m.addAction("Datenblatt", lambda: datasheet.show(self, p, self.doc.project.settings.norm))
                m.addAction("Als Vorlage speichern …", lambda: self.save_template(sel[0]))
        else:
            m.addAction("Einfügen", self.paste)
            m.addAction("Ganzen Plan zeigen", self.canvas.fit)
            m.addSeparator()
            m.addAction("Plan-Eigenschaften", self.show_plan)
            m.addAction("Projekt-Eigenschaften", self.show_project)
        return m

    def _rack_actions(self, m, sel):
        """Einbauen in einen Netzwerkschrank, für den Schrank selbst und für einbaubare Geräte."""
        if not sel or not all(hasattr(d, "rack") for d in sel):
            return
        if len(sel) == 1 and sel[0].type == "rack":
            details.rack_menu(self.inspector, sel[0], m.addMenu("Gerät einbauen"))
        elif all(racks.fits(d) and not d.rack for d in sel) and (found := racks.all_racks(self.doc.sheet)):
            sub = m.addMenu("In Schrank einbauen")
            for r in found:
                sub.addAction(r.name or "Netzwerkschrank", lambda r=r: self.doc.put_in_rack(sel, r))

    def delete(self):
        at = self.focusWidget()
        listed = at is not None and (at is self.tree or self.tree.isAncestorOf(at))  # dort ist das ganze Element gemeint
        if self.doc.shape and self.doc.point and not listed:  # ein gewählter Punkt geht vor, die Form bleibt
            self.doc.remove_point()
        elif self.doc.selection:
            self.inspector.delete()

    def renumber(self, only_doubles: bool = False):
        """Fenster zum Nummerieren. Die Änderung ist ein Rückgängig-Schritt."""
        commit_input()
        dlg = NumberDialog(self, self.doc, only_doubles)
        if dlg.exec() and (changed := [c for c in dlg.changes if c.differs]):
            self.doc.commit()  # vorherige Eingaben bleiben ein eigener Schritt
            for c in changed:
                c.device.name = c.new
            self.doc.touch()
            self.doc.commit()
            self.doc.told.emit(f"{len(changed)} Kennzeichen geändert. Rückgängig mit Strg+Z.")

    def select_all(self):
        """Alles Sichtbare auf dem gewählten Geschoss, ohne Gesperrtes."""
        s = self.doc.sheet
        if s:
            self.doc.select(e.id for e in layers.visible(s, self.doc.floor).elements()
                            if self.doc.floor in floors_of(e) and not layers.is_locked(s, e))

    def _mark_selection(self, attr: str):
        """Auswahl sperren oder ausblenden. Ist alles davon schon gesperrt, wird es wieder frei."""
        sel = self.doc.selected()
        if not sel:
            return
        ids = [e.id for e in sel]
        if attr == "hidden":
            self.doc.select([])
            self.doc.set_hidden(ids, True)
            self.statusBar().showMessage(f"{len(ids)} ausgeblendet. Strg+Umschalt+H zeigt alles wieder", 6000)
        else:
            s = self.doc.sheet
            if not all(layers.is_locked(s, e) for e in sel):
                self.doc.set_locked(ids, True)
                return
            wide = any(k in s.locked for e in sel for k in self.doc._keys_of(e) if k != e.id)
            for e in sel:
                self.doc.unlock(e)
            if wide:
                self.statusBar().showMessage("Die Sperre galt für die ganze Ebene oder das Geschoss und ist jetzt aufgehoben", 6000)

    def copy(self):
        w = QApplication.focusWidget()
        if isinstance(w, (QLineEdit, QPlainTextEdit)):
            w.copy()
            return
        self._clip = copy.deepcopy(racks.with_contents(self.doc.sheet, self.doc.selected()) if self.doc.sheet else [])
        if self._clip:
            # Kein eigenes QMimeData: PySide stürzt damit beim Beenden ab
            self._clip_text = "BuildWatch: " + ", ".join(getattr(e, "name", "") or "Element" for e in self._clip)
            QGuiApplication.clipboard().setText(self._clip_text)

    def paste(self):
        w = QApplication.focusWidget()
        if isinstance(w, (QLineEdit, QPlainTextEdit)):
            w.paste()
            return
        m = QGuiApplication.clipboard().mimeData()
        if self._clip and m.text() == self._clip_text:  # sonst wurde inzwischen etwas anderes kopiert
            if self.doc.sheet:
                self.doc.duplicate(self._clip, 24, racks_too=False)
        elif m.hasImage():
            self.add_image(QGuiApplication.clipboard().image(), "Zwischenablage")
        elif m.hasUrls() and any(u.isLocalFile() for u in m.urls()):
            self.open_files([u.toLocalFile() for u in m.urls() if u.isLocalFile()])
        elif m.hasText() and scale.parse_maps_url(m.text(), 1000) and self.doc.sheet:
            self._apply_link(m.text())

    def edit_note(self, note: Note):
        text, ok = QInputDialog.getMultiLineText(self, *(("Notiz", "Notiz an dieser Stelle:") if note.numbered else ("Text", "Text auf dem Plan:")), note.text)
        if ok and text.strip():
            note.text = text.strip()
            if self.doc.sheet.find(note.id) is None:
                self.doc.sheet.notes.append(note)
                self.doc.drawn(note)
            self.doc.touch()
            self.doc.commit()

    def edit_device_note(self, d):
        text, ok = QInputDialog.getMultiLineText(self, "Notiz", f"Notiz zu {d.name or 'diesem Gerät'}:", d.note)
        if ok and text.strip() != d.note:
            d.note = text.strip()
            self.doc.touch()
            self.doc.commit()
            self.inspector.rebuild()

    # --- Pläne ---
    def import_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Plan laden", self.settings.value("ordner/plan", ""), PLANS)
        if files:
            self.settings.setValue("ordner/plan", str(Path(files[0]).parent))
            self.open_files(files)

    def open_files(self, files: list[str]):
        for f in files:
            ext = Path(f).suffix.lower().lstrip(".")
            if ext == "buildwatch":
                self.open_project(f)
                return
            try:
                if ext == "pdf":
                    n = importer.pdf_pages(f)
                    page = 0
                    if n > 1:
                        page, ok = QInputDialog.getInt(self, "PDF laden", f"„{Path(f).name}“ hat {n} Seiten. Welche Seite?", 1, 1, n)
                        if not ok:
                            continue
                        page -= 1
                    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                    try:
                        imp = importer.load_pdf(f, page)
                    finally:
                        QApplication.restoreOverrideCursor()
                elif ext in ("dxf", "dwg"):
                    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                    try:
                        imp = importer.load_dxf(f) if ext == "dxf" else importer.load_dwg(f)
                    finally:
                        QApplication.restoreOverrideCursor()
                else:
                    imp = importer.load_image(f)
                self._add(imp)
            except (importer.ImportFailed, OSError) as e:
                QMessageBox.warning(self, "Plan laden", str(e))

    def add_image(self, img: QImage, name: str):
        try:
            self._add(importer.from_image(img, name))
        except importer.ImportFailed as e:
            QMessageBox.warning(self, "Plan laden", str(e))

    def _add(self, imp: importer.Imported):
        self._pdf_info[imp.sheet.id] = (imp.pdf_m_per_px, imp.pdf_text)
        self.doc.add_sheet(imp.sheet)
        if imp.sheet.m_per_px:
            self.banner.show_text(f"Maßstab {imp.sheet.scale_source}. Mit „Messen“ an einer bekannten Strecke prüfen.", [("Schließen", lambda: None)])
        else:
            self.detect_scale(False)

    def open_map(self):
        from .mapdialog import MapDialog
        dlg = MapDialog(self)
        if dlg.exec() and dlg.image is not None:
            self.add_map(dlg)

    def add_map(self, dlg):
        imp = importer.from_image(dlg.image, dlg.place_name or "Karte")
        s = imp.sheet
        s.m_per_px = dlg.m_per_px
        s.scale_source = "aus der Karte"
        s.attribution = dlg.attribution
        s.geo = [dlg.georef.x, dlg.georef.y, dlg.georef.per_px]
        s.obstacles = [Obstacle(kind="building", points=pts, height=h, closed=True, solid=True, holes=holes)
                       for pts, h, holes in dlg.buildings]
        if dlg.place_name and not self.doc.project.address:
            self.doc.project.address = dlg.place_name
        self.doc.add_sheet(s)
        extra = f" {len(s.obstacles)} Gebäude sind als Hindernisse eingezeichnet." if s.obstacles else ""
        self.banner.show_text(f"Der Maßstab stammt aus der Karte.{extra}", [("Schließen", lambda: None)])

    def _sync_aerial(self):
        s = self.doc.sheet
        a = self.a_aerial
        a.blockSignals(True)
        a.setChecked(bool(s and s.geo) and geo.is_aerial(s.shown_attribution))
        a.blockSignals(False)
        a.setEnabled(bool(s and s.geo) and s.id not in self._alt_jobs)
        a.setToolTip("Zwischen Karte und Luftbild wechseln (S)" if s and s.geo else
                     "Zwischen Karte und Luftbild wechseln. Geht bei Plänen, die über „Karte“ geladen sind")

    def _aerial(self, on: bool):
        s = self.doc.sheet
        if not s or not s.geo or s.id in self._alt_jobs:
            self._sync_aerial()
            return
        other = on != geo.is_aerial(s.attribution)  # nicht die Ansicht, mit der der Plan geladen wurde
        if not other or s.alt_image:
            self.banner.hide()
            self.doc.show_alt(other)
            return
        from .mapdialog import AltFetch, Net
        self._net = self._net or Net(self)
        job = self._alt_jobs[s.id] = AltFetch(self._net, geo.GeoRef(*s.geo), s.width, s.height, on, self)
        job.done.connect(lambda img, source, error: self._alt_done(s.id, on, img, source, error))
        self._sync_aerial()
        self.banner.show_text("Luftbild wird geladen …" if on else "Karte wird geladen …")

    def _alt_done(self, sheet_id: str, aerial: bool, img: QImage | None, source: str, error: str):
        self._alt_jobs.pop(sheet_id).deleteLater()
        s, here = self._sheet(sheet_id), self.doc.sheet and self.doc.sheet.id == sheet_id
        if s and img:
            buf = QBuffer()
            ext = "jpg" if aerial else "png"
            img.save(buf, ext.upper(), 92 if aerial else -1)
            if "OpenStreetMap" not in source and any(o.kind == "building" for o in s.obstacles) and "OpenStreetMap" in s.attribution:
                source += ", Gebäude © OpenStreetMap-Mitwirkende"
            self.doc.add_alt(s, bytes(buf.data().data()), ext, source)
        self._sync_aerial()
        if here:
            if img:
                self.banner.hide()
            else:
                self.banner.show_text(f"{'Das Luftbild' if aerial else 'Die Karte'} ist nicht abrufbar. {error}",
                                      [("Nochmal versuchen", lambda: self._aerial(aerial)), ("Schließen", lambda: None)])

    def close_sheet(self, i: int):
        if not 0 <= i < len(self.doc.project.sheets):
            return
        s = self.doc.project.sheets[i]
        n = len(list(s.elements()))
        if n and QMessageBox.question(self, "Plan entfernen", f"„{s.name}“ mit {n} Elementen entfernen?") != QMessageBox.StandardButton.Yes:
            return
        self.doc.remove_sheet(i)

    def rename_sheet(self, i: int):
        if not 0 <= i < len(self.doc.project.sheets):
            return
        s = self.doc.project.sheets[i]
        t, ok = QInputDialog.getText(self, "Plan umbenennen", "Name:", text=s.name)
        if ok and t.strip():
            s.name = t.strip()
            self.doc.touch()
            self._sheets()

    def _run(self, fn, args, done):
        j = Job(fn, *args)
        self._jobs.add(j)

        def finish(r, e):
            self._jobs.discard(j)
            done(r, e)
        j.signals.done.connect(finish)
        self.pool.start(j)

    # --- Maßstab ---
    def _sheet(self, sheet_id: str):
        return next((s for s in self.doc.project.sheets if s.id == sheet_id), None)

    def _sheet_shown(self):
        """Hinweise gehören zu einem Plan und verschwinden beim Wechsel."""
        now = self.doc.sheet.id if self.doc.sheet else None
        if now == self._shown_sheet:
            return
        self._shown_sheet = now
        self.banner.hide()
        self.canvas.highlight = None
        if now in self._suggestions and not self.doc.sheet.m_per_px:
            self._detected(now, *self._suggestions.pop(now))

    def set_scale(self, m_per_px: float, source: str, sheet_id: str | None = None):
        s = self._sheet(sheet_id) if sheet_id else self.doc.sheet
        if s and 1e-6 < m_per_px < 1000:
            s.m_per_px, s.scale_source = m_per_px, source
            self.canvas.highlight = None
            self.doc.touch()
            self.doc.commit()
            self.banner.hide()

    def _no_image(self, s) -> bool:
        if s.image:
            return False
        self.banner.show_text(f"Das Planbild von „{s.name}“ fehlt in der Datei. Geräte und Maßstab sind erhalten.", [("Schließen", lambda: None)])
        return True

    def detect_scale(self, asked: bool):
        s = self.doc.sheet
        if not s or self._no_image(s):
            return
        self._suggestions.pop(s.id, None)
        self.banner.show_text("Maßstab wird gesucht …")
        img = QImage.fromData(s.image)
        self._run(detect.detect, (importer.to_array(img), *self._pdf_info.get(s.id, (None, ""))),
                  lambda r, e: self._detected(s.id, r or [], e, asked))

    def _detected(self, sheet_id, found, error, asked):
        s = self.doc.sheet
        if not s or s.id != sheet_id:
            self._suggestions[sheet_id] = (found, error, asked)
            return
        own = ("Strecke anlegen", lambda: (setattr(self.canvas, "highlight", None), self.canvas.set_tool("scale")))
        if not found:
            why = "Die Erkennung ist fehlgeschlagen." if error else "Kein Maßstab im Bild gefunden."
            self.banner.show_text(f"{why} Eine Strecke mit bekannter Länge anlegen, zum Beispiel eine Hauswand oder ein Parkfeld.",
                                  [own, ("Später", lambda: None)])
            return
        c = found[0]
        self.canvas.highlight = c.line
        self.canvas.update()
        sure = "" if c.confidence >= 0.8 else " Bitte prüfen, die Erkennung ist unsicher."
        self.banner.show_text(f"Maßstab erkannt: 1 Pixel = {num(c.m_per_px * 100, 2)} cm. {c.method}: {c.detail}.{sure}",
                              [("Übernehmen", lambda: self.set_scale(c.m_per_px, c.method, sheet_id)), own,
                               ("Verwerfen", lambda: (setattr(self.canvas, "highlight", None), self.canvas.update()))])

    def ask_length(self, a, b):
        import math
        n = math.dist(a, b)
        s = self.doc.sheet
        dlg = QDialog(self)
        dlg.setWindowTitle("Maßstab anlegen")
        box = QVBoxLayout(dlg)
        box.addWidget(label("Wie lang ist die eingezeichnete Strecke in Wirklichkeit?"))
        spin = Spin()
        spin.setRange(0.01, 100000)
        spin.setDecimals(3)
        spin.setSuffix(" m")
        spin.setValue(n * s.m_per_px if s.m_per_px else 5.0)
        spin.selectAll()
        box.addWidget(spin)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Maßstab setzen")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        box.addWidget(bb)
        if dlg.exec():
            self.set_scale(spin.value() / n, "Strecke angelegt")

    def scale_from_link(self):
        if not self.doc.sheet:
            return
        t, ok = QInputDialog.getText(self, "Maßstab aus Google-Maps-Link",
                                     "Link aus der Adresszeile zu genau diesem Ausschnitt.\nDer Screenshot muss die ganze Karte "
                                     "in Originalgröße zeigen:")
        if ok:
            self._apply_link(t)

    def _apply_link(self, text):
        s = self.doc.sheet
        ratio = self.devicePixelRatioF()
        v = scale.parse_maps_url(text, s.height)
        if not v:
            QMessageBox.warning(self, "Maßstab", "Der Link enthält keine Zoomstufe (@Breite,Länge,20z) und keine Höhe (…,150m).")
            return
        if re.search(r"@-?[\d.]+,-?[\d.]+,[\d.]+z", text) and ratio > 1:
            v /= ratio  # Bildschirmfoto mit vergrößerter Anzeige
        self.set_scale(v, "Google-Maps-Link")
        self.banner.show_text(f"Maßstab aus dem Link: 1 Pixel = {num(v * 100, 2)} cm. Mit „Messen“ an einer bekannten Strecke prüfen.",
                              [("Schließen", lambda: None)])

    def find_walls(self):
        s = self.doc.sheet
        if not s or self._no_image(s):
            return
        self.banner.show_text("Wände werden gesucht …")
        self._run(detect.detect_walls, (importer.to_array(QImage.fromData(s.image)), s.m_per_px),
                  lambda r, e: self._walls(s.id, r or []))

    def _walls(self, sheet_id, walls):
        s = self.doc.sheet
        if not s or s.id != sheet_id:
            return
        if not walls:
            self.banner.show_text("Keine dick gezeichneten Wände gefunden. Mit „Wand“ lassen sie sich nachzeichnen.", [("Schließen", lambda: None)])
            return
        new = [Obstacle(kind="wall", points=o, holes=[list(h) for h in hs], closed=True, solid=True, height=2.5, floor=self.doc.floor) for o, hs in walls]
        s.obstacles += new
        self.doc.touch()
        self.doc.commit()
        self.doc.select(o.id for o in new)
        self.banner.show_text(f"{len(new)} Wandflächen übernommen. Türen und Fenster bleiben offen, wenn der Plan sie ohne Füllung zeigt.",
                              [("Behalten", lambda: None), ("Rückgängig", lambda: self._drop_walls(sheet_id, {o.id for o in new}))])

    def _drop_walls(self, sheet_id, ids):
        s = self._sheet(sheet_id)
        if s:
            s.remove(ids)
            self.doc.select(self.doc.selection - ids)
            self.doc.touch()
            self.doc.commit()

    # --- Projektdatei ---
    def _may_discard(self) -> bool:
        commit_input()
        if not self.doc.dirty:
            return True
        B = QMessageBox.StandardButton
        box = QMessageBox(QMessageBox.Icon.Question, APP_NAME, f"Änderungen an „{self.doc.project.name}“ speichern?",
                          B.Save | B.Discard | B.Cancel, self)
        box.button(B.Save).setText("Speichern")
        box.button(B.Discard).setText("Verwerfen")
        box.button(B.Cancel).setText("Abbrechen")
        r = box.exec()
        return r == B.Discard or (r == B.Save and self.save())

    def new_project(self):
        if self._may_discard():
            self.canvas.set_tool("select")
            self.doc.reset(Project())
            self.autosave_path.unlink(missing_ok=True)

    def open_dialog(self):
        f, _ = QFileDialog.getOpenFileName(self, "Projekt öffnen", self.settings.value("ordner/projekt", ""), FILTER + ";;Alle Dateien (*)")
        if f:
            self.open_project(f)

    def open_project(self, path: str):
        if not self._may_discard():
            return
        try:
            p = store.load(path)
        except store.StoreError as e:
            QMessageBox.warning(self, "Projekt öffnen", str(e))
            return
        self.canvas.set_tool("select")
        self.banner.hide()
        self.doc.reset(p, str(path))
        self.autosave_path.unlink(missing_ok=True)
        next((True for s in p.sheets if self._no_image(s)), None)
        self._remember(path)

    def _remember(self, path):
        self.settings.setValue("ordner/projekt", str(Path(path).parent))
        old = self.settings.value("zuletzt", []) or []
        old = [old] if isinstance(old, str) else list(old)
        self.settings.setValue("zuletzt", [str(path), *[o for o in old if o != str(path)]][:8])

    def _recent_files(self) -> list[str]:
        old = self.settings.value("zuletzt", []) or []
        return [f for f in ([old] if isinstance(old, str) else old) if os.path.exists(f)]

    def _fill_recent(self):
        self.recent.clear()
        for f in self._recent_files():
            self.recent.addAction(Path(f).name, lambda f=f: self.open_project(f)).setToolTip(f)
        if self.recent.isEmpty():
            self.recent.addAction("Noch keine Projekte").setEnabled(False)

    def _recent_buttons(self):
        while self.recent_box.count():
            w = self.recent_box.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        files = self._recent_files()[:4]
        if files:
            self.recent_box.addWidget(label("Zuletzt geöffnet", "section"))
        for f in files:
            b = button(Path(f).stem, lambda f=f: self.open_project(f))
            b.setProperty("link", True)
            b.setToolTip(f)
            self.recent_box.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)

    def save(self) -> bool:
        return self._write(self.doc.path) if self.doc.path else self.save_as()

    def save_as(self) -> bool:
        f = self._ask_file("Projekt speichern", self.doc.project.name + ".buildwatch", FILTER, ".buildwatch")
        return bool(f) and self._write(f)

    def _ask_file(self, title, name, flt, ext) -> str:
        name = name.replace("/", "-")
        f, _ = QFileDialog.getSaveFileName(self, title, str(Path(self.settings.value("ordner/projekt", "") or Path.home()) / name), flt)
        if not f or f.lower().endswith(ext):
            return f
        f += ext  # diesen Namen hat der Dateidialog nicht geprüft
        if os.path.exists(f) and QMessageBox.question(self, title, f"„{Path(f).name}“ gibt es schon. Ersetzen?") != QMessageBox.StandardButton.Yes:
            return ""
        return f

    def _write(self, path) -> bool:
        commit_input()
        self.doc.commit()
        try:
            store.save(self.doc.project, path)
        except OSError as e:
            QMessageBox.warning(self, "Projekt speichern", f"Speichern nicht möglich: {e.strerror or e}")
            return False
        self.doc.mark_saved(str(path))
        self._remember(path)
        self.autosave_path.unlink(missing_ok=True)
        self.statusBar().showMessage("Gespeichert", 2500)
        return True

    def autosave(self):
        if self.doc.dirty and self.doc.project.sheets:
            try:
                store.save(self.doc.project, self.autosave_path)
            except OSError:
                self.statusBar().showMessage("Automatische Sicherung nicht möglich", 5000)

    def _start(self, open_path):
        self._offer_restore()
        if open_path:
            self.open_files([open_path])

    def ask_restore(self, text: str) -> str:
        box = QMessageBox(QMessageBox.Icon.Question, APP_NAME, text, parent=self)
        yes = box.addButton("Wiederherstellen", QMessageBox.ButtonRole.AcceptRole)
        drop = box.addButton("Löschen", QMessageBox.ButtonRole.DestructiveRole)
        later = box.addButton("Später", QMessageBox.ButtonRole.RejectRole)
        box.setEscapeButton(later)
        box.setDefaultButton(yes)
        box.exec()
        return {yes: "restore", drop: "delete"}.get(box.clickedButton(), "later")

    def _offer_restore(self):
        """Sicherungen abgestürzter Fenster anbieten. Laufende Fenster halten ihre Sperre."""
        for f in sorted(self.data_dir.glob("sicherung-*.buildwatch"), key=lambda f: f.stat().st_mtime, reverse=True):
            lock = None if f == self.autosave_path else backup_lock(f)
            if not lock:
                continue
            try:
                p = store.load(f)
                when = datetime.fromtimestamp(f.stat().st_mtime).strftime("%d.%m.%Y, %H:%M")
                do = self.ask_restore(f"Von „{p.name}“ gibt es eine ungespeicherte Planung vom {when} Uhr.")
                if do == "restore":
                    self.doc.reset(p)
                    self.doc._saved = ""  # gilt als ungespeichert
                    self._sync()
                    store.save(p, self.autosave_path)
                if do in ("restore", "delete"):
                    f.unlink()
                    lock.close()  # Windows löscht keine offene Datei
                    f.with_suffix(".lock").unlink(missing_ok=True)
                if do == "restore":
                    return
            except (store.StoreError, OSError) as e:
                QMessageBox.warning(self, "Sicherung", f"{f.name}: {e}")
            finally:
                lock.close()

    def others_open(self) -> bool:
        """Läuft BuildWatch noch ein zweites Mal? Jedes Fenster hält die Sperre seiner Sicherung."""
        for f in self.data_dir.glob("sicherung-*.lock"):
            if f != self.autosave_path.with_suffix(".lock"):
                lock = backup_lock(f)
                if not lock:
                    return True
                lock.close()
        return False

    def closeEvent(self, e):
        if not self._may_discard():
            e.ignore()
            return
        self.autosave_path.unlink(missing_ok=True)
        if self._backup_lock:
            self._backup_lock.close()
            Path(self._backup_lock.name).unlink(missing_ok=True)
        if self.docs:
            self.docs.close()
        self.settings.setValue("fenster/lage", self.saveGeometry())
        self.pool.waitForDone(3000)
        e.accept()

    # --- Vorlagen ---
    def _load_templates(self) -> list[dict]:
        try:
            v = json.loads((self.data_dir / "vorlagen.json").read_text("utf-8"))
            return [t for t in v if isinstance(t, dict) and {"name", "type", "werte"} <= set(t)]
        except (OSError, ValueError):
            return []

    def save_template(self, d):
        name, ok = QInputDialog.getText(self, "Als Vorlage speichern", "Name der Vorlage:", text=d.product or catalog.get(d.type).label)
        if not ok or not name.strip():
            return
        skip = {"id", "x", "y", "name", "bearing", "note", "type"}
        entry = {"name": name.strip(), "type": d.type, "werte": {k: v for k, v in d.to_dict().items() if k not in skip}}
        self.templates = sorted([t for t in self.templates if t["name"] != entry["name"]] + [entry], key=lambda t: t["name"].lower())
        (self.data_dir / "vorlagen.json").write_text(json.dumps(self.templates, ensure_ascii=False, indent=1), "utf-8")
        self.devices.set_templates(self.templates)

    # --- Ausgabe ---
    def ask_notes(self) -> bool:
        """Fragt vor der Ausgabe, wie die Notizen erscheinen. Falsch: abgebrochen."""
        if not self.canvas.opt.notes or not notes.items(self.doc.project):
            return True
        now = notes.mode(self.doc.project)
        text, ok = QInputDialog.getItem(self, "Notizen ausgeben", "Notizen an Geräten und im Plan:", list(notes.MODES), notes.MODES.index(now), False)
        if ok and text != now:
            Book(self.doc.project).values["plan.notizen"] = text
            self.doc.touch()
        return ok

    def _export(self, title, ext, flt, write, ask=True):
        if not self.doc.sheet:
            self.banner.show_text("Es gibt noch keinen Plan zum Ausgeben.", [("Schließen", lambda: None)])
            return
        commit_input()
        if ask and not self.ask_notes():
            return
        self.doc.commit()
        if f := self._ask_file(title, self.doc.project.name + ext, flt, ext):
            self._output(title, lambda: write(f), f)

    def _output(self, title: str, write, where: str):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            write()
        except OSError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, title, f"Ausgabe nicht möglich: {e.strerror or e}")
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Ausgegeben: {where}", 6000)

    def open_schema(self):
        commit_input()
        strangdialog.SchemaDialog(self).exec()

    def open_capacity(self):
        commit_input()
        capacitydialog.show(self, self.doc, next((d.id for d in self.doc.selected() if getattr(d, "type", "") == "nvr"), ""))

    def open_power(self):
        commit_input()
        powerdialog.show(self, self.doc)

    def export_pdf(self):
        title = "Als PDF ausgeben"
        if self.doc.sheet:
            commit_input()
            dlg = PrintDialog(self, self.doc, self.canvas.opt)
            ok = dlg.exec()
            dlg.deleteLater()
            if not ok:
                return
        out = self.doc.project.prints.out
        if out == "pdf" or not self.doc.sheet:
            self._export(title, ".pdf", "PDF (*.pdf)", lambda f: report.write_pdf(self.doc, f, self.canvas.opt), ask=False)
            return
        folder = QFileDialog.getExistingDirectory(self, "Ordner für die Blätter", self.settings.value("ordner/projekt", "") or str(Path.home()))
        if not folder:
            return
        there = [n for n in report.names(self.doc.project, ".png" if out == "pngs" else ".pdf") if (Path(folder) / n).exists()]
        if there and QMessageBox.question(self, title, (f"Eine Datei gibt es dort schon: „{there[0]}“." if len(there) == 1 else f"{len(there)} Dateien gibt es dort schon, z. B. „{there[0]}“.") + " Ersetzen?") != QMessageBox.StandardButton.Yes:
            return
        self._output(title, lambda: report.write_each(self.doc, folder, self.canvas.opt), folder)

    def open_docs(self, key: str = ""):
        from .docwindow import DocWindow
        commit_input()
        if self.docs is None:
            self.docs = DocWindow(self.doc, self, self.save)
            self.docs.show_device.connect(self.show_device)
        self.docs.show()
        self.docs.raise_()
        self.docs.activateWindow()
        if key:
            self.docs.open(key)

    def show_device(self, id_: str):
        """Springt zu einem Gerät, dem eine Angabe fehlt."""
        i = next((i for i, s in enumerate(self.doc.project.sheets) if any(d.id == id_ for d in s.devices)), None)
        if i is None:
            return
        self._show_element(i, id_)
        self.raise_()
        self.activateWindow()

    def export_png(self):
        def write(f):
            if not report.sheet_image(self.doc, self.doc.sheet, self.canvas.shown()).save(f):
                raise OSError("Datei nicht schreibbar")
        self._export("Plan als Bild ausgeben", ".png", "PNG (*.png)", write)

    def export_csv(self):
        self._export("Gerätelisten ausgeben", ".csv", "CSV (*.csv)", lambda f: report.write_csv(self.doc, f), ask=False)

    # --- Hilfe ---
    def help(self):
        if self.help_window is None:
            self.help_window = HelpDialog(self, HELP)
        self.help_window.show()
        self.help_window.raise_()
        self.help_window.activateWindow()

    def about(self):
        QMessageBox.about(self, f"Über {APP_NAME}", f"<b>{APP_NAME} {__version__}</b><p>Planung von Videoanlagen und weiterer Sicherheitstechnik."
                          "<p>Karten: © OpenStreetMap-Mitwirkende, © GeoBasis-DE / BKG und die Vermessungsverwaltungen der Länder."
                          "<br>Schrift Barlow (OFL), Qt für Python (LGPL), OpenCV, Tesseract, Shapely, PDFium, ezdxf (MIT)."
                          "<br>DWG-Dateien liest das eigenständige Programm dwg2dxf aus GNU LibreDWG 0.13.3 (GPL-3.0-or-later), "
                          "Quelltext: github.com/LibreDWG/libredwg."
                          "<p>Sichtbereiche sind Planungswerte. Sie ersetzen keine Probeaufnahme vor Ort.")


HELP = """<b>Stand der Planung</b><br>Rechts unter „Auswertung“ steht oben, welche Schritte erledigt sind und welcher als Nächstes kommt. Ein Klick führt dorthin. Solange Pflichtangaben fehlen, steht ihre Zahl unten in der Statuszeile.
<p><b>Alles finden</b><br>F3 öffnet „Funktion suchen“: Stichwort tippen, Eingabetaste führt aus. F4 zeigt die Projekt-Eigenschaften, Strg+1 bis Strg+4 wechseln rechts den Reiter. Ein Doppelklick auf ein Element zeigt seine Eigenschaften.
<p><b>Mit der Tastatur zeichnen</b><br>Werkzeug über sein Kürzel wählen. Die Pfeiltasten bewegen ein Fadenkreuz, mit Umschalt schneller. Die Eingabetaste setzt einen Punkt, noch einmal an derselben Stelle beendet. Ohne Werkzeug und Auswahl verschieben die Pfeiltasten den Plan.
<p><b>Axis-Katalog</b><br>Links unter „Kataloge“ nach Modell oder Schlagwort suchen, auch kombiniert: „P32 LVE“, „Kuppel 4K außen“, „8 MP IR“, „schwenkbar“, „PTRZ“, „Kennzeichen“, „IK10“, „ohne Mikrofon“. „Filter“ grenzt nach Produktlinie, Serie, Bauform, Öffnungswinkel, Reichweite je Zone und Ausstattung ein. Die Zahl hinter jeder Auswahl nennt die Treffer, ein Klick auf „×“ über der Liste oder im Feld löst einen Filter, „Alle zurücksetzen“ leert alles auf einmal. Ein zweiter Klick auf eine Auswahl schließt sie aus, etwa alle Dome-Kameras, ein dritter hebt sie auf. Daneben wählst du, wonach sortiert wird. Alles bleibt gespeichert, links und beim Modellwechsel getrennt. Ist im Plan nur die Art gesetzt, etwa „Dome-Kamera“, schlägt die Modellwahl Modelle dieser Art vor, ohne die gespeicherten Filter. Ein Klick nimmt sie dazu, Änderungen gelten dann nur in diesem Fenster.
<p><b>Brand und Einbruch</b><br>Links unter „Kataloge“ hat jeder Hersteller seinen Katalog: Hekatron, Esser, Hertek und Notifier für Brand, Telenot und Honeywell für Einbruch, mit Filtern, Sortierung und Datenblatt wie bei Axis. Die Suche läuft über alle Hersteller und findet Bauart, Modell, Artikelnummer und VdS-Anerkennung. Geräte ohne Modell stehen unter „Allgemein“. An einem gesetzten Gerät steht rechts „Modell wählen“. Lieferbarkeit und Anerkennung vor der Bestellung beim Hersteller prüfen.
<p><b>Leiste links breiter oder schmaler</b><br>Am Griff an ihrem rechten Rand ziehen. Mit der Tastatur: Griff mit Tab wählen, dann Pfeil links und rechts. Ein Doppelklick stellt die übliche Breite her. BuildWatch merkt sich die Breite.
<p><b>Zonen</b><br>Was Überblicken bis Begutachten bedeutet, steht unter „Hilfe“, „Zonen der Bildqualität“.
<p><b>Ebenen</b><br>Kleine Flächen liegen über großen. Noch ein Klick auf dieselbe Stelle wählt das nächste Element darunter, Rechtsklick und „Hier auswählen“ zeigt alle. Zonen und Gebäude lassen sich in der Fläche erst verschieben, wenn sie gewählt sind, am Rand immer. Rechts im Reiter „Ebenen“ steht alles nach Geschoss und Ebene. Das Auge blendet aus, das Schloss sperrt, jeweils für ein Element, eine Ebene oder ein ganzes Geschoss. Doppelklick benennt um, Ziehen legt auf ein anderes Geschoss. Ausgeblendetes fehlt im Plan, im PDF und im Bild, zählt aber weiter in der Berechnung und steht in den Dokumenten. Kürzel: Strg+L sperrt, Strg+H blendet aus, mit Umschalt wird alles frei oder sichtbar. Bild auf und Bild ab wechselt das Geschoss.
<p><b>PDF ausgeben</b><br>Strg+P öffnet die Blattauswahl. Jede Zeile ist ein Geschoss, jede Spalte eine Planart, jeder Haken ein Blatt. „Alles mit Inhalt“ wählt alles, was nicht leer ist. Mit festem Maßstab verteilt sich ein großer Plan auf mehrere Blätter, die sich 10 mm überlappen. Schnittmarken und eine kleine Übersicht zeigen, wie sie zusammengehören. „Ausgabe“ schreibt eine PDF oder je Blatt eine Datei. „Symbole“ stellt ein, wie groß die Geräte auf dem Papier stehen, auch in den Dokumenten. Die Auswahl steht im Projekt.
<p><b>Zonen der Sichtbereiche ausblenden</b><br>Ein Klick auf eine Zone in der Legende blendet sie aus oder ein. Ein Klick auf die Kopfzeile klappt die Legende zu, im PDF bleibt sie vollständig. Rechtsklick blendet ab dieser Zone alles aus, was weiter weg oder näher liegt. Dasselbe steht unter „Ebenen“, „Zonen der Sichtbereiche“. PDF, Bild und Dokumente zeigen dieselbe Auswahl, die Berechnung bleibt gleich.
<p><b>Kamera setzen</b><br>Links anklicken, dann in den Plan klicken und mit gedrückter Taste in Blickrichtung ziehen. Strg setzt mehrere nacheinander.
<p><b>Ausrichten</b><br>Der runde Griff dreht die Kamera, Umschalt rastet auf 15° ein. Die beiden Rauten ändern den Öffnungswinkel.
<p><b>Kameras mit mehreren Sensoren</b><br>Die Nummern um das Gerät sind die Sensoren. Anklicken wählt einen, Ziehen dreht ihn, noch ein Klick stellt wieder alle gemeinsam ein. Rechts unter „Blickfeld“, „Einstellen“ geht dasselbe. Ausrichtung, Winkel, Brennweite und Neigung gelten dann nur für diesen Sensor, in den Grenzen des Modells.
<p><b>Gebäude in einer Zone</b><br>Liegt ein Gebäude in einer Überwachungszone, lässt es sich in den Eigenschaften der Zone abziehen. Fläche und Abdeckung zählen dann ohne seine Grundfläche.
<p><b>Geschosse</b><br>„+ Geschoss“ über dem Plan legt Innenraum, Etage, Balkon oder Dach an. Jedes Geschoss hat eigene Geräte, Wände und Zonen, Höhen zählen ab seinem Fußboden, unter „Außen“ ab Gelände. Unter jedem Höhenfeld steht, ab wo der Wert gilt und was er über Gelände ergibt. Das Werkzeug „Fläche“ zeichnet Balkon oder Terrasse und unter „Außen“ einen Innenhof im Gebäude. 
<p><b>Von oben nach unten sehen</b><br>Kameras auf Balkon, Terrasse und Dach zeigen ihren Bereich auch auf tieferen offenen Geschossen und unter „Außen“ und zählen dort in den Zonen. Gebäude, Wände und Brüstungen verdecken in ihrer Höhe. Den Boden des Geschosses mit „Fläche“ zeichnen, dann verdeckt auch er. Innenräume sind durch Wände und Decken abgeschlossen.
<p><b>Ein Element für mehrere Geschosse</b><br>Wände, Gebäude, Flächen, Zonen und Texte haben in den Eigenschaften „Gilt auch für“. Mit Haken gilt dasselbe Element auf weiteren Geschossen, Änderungen wirken überall.
<p><b>Zeichnen</b><br>Punkte anklicken, Doppelklick oder Eingabetaste beendet. Rücktaste nimmt den letzten Punkt zurück, Esc bricht ab.
<p><b>Länge eintippen</b><br>Nach dem ersten Punkt mit der Maus die Richtung zeigen, die Länge in Metern tippen, etwa 3,5, und mit der Eingabetaste setzen. Umschalt hält den Winkel. Dafür braucht der Plan einen Maßstab.
<p><b>Gezeichnetes anpassen</b><br>Gebäude, Fläche, Wand, Hecke, Objekt, Zone oder Kabel anklicken. Quadrate sind die Punkte: ziehen verschiebt sie, Umschalt hält den Winkel, fremde Ecken ziehen sie an. Das Plus auf einer Seite setzt einen neuen Punkt, anklicken oder gleich ziehen. Rechtsklick auf eine Seite setzt ihn genau dort, Rechtsklick auf einen Punkt löscht ihn. Ein Kabelende auf ein anderes Gerät ziehen schließt es dort an. Offene Wände, Glas und Hecken führt „Linie weiterzeichnen“ fort. Mit der Tastatur: Eingabetaste wählt den nächsten Punkt, mit Umschalt den vorigen, Pfeiltasten verschieben ihn, Einfg setzt einen dahinter, Entf löscht ihn, Esc beendet.
<p><b>Ansicht</b><br>Mausrad zoomt. Mittlere Maustaste oder Leertaste verschiebt. Eine andere Maustaste wählst du unter „Bearbeiten“, „Einstellungen“. Strg+0 zeigt den ganzen Plan.
<p><b>Karte oder Luftbild (S)</b><br>„Luftbild“ oben wechselt den Hintergrund eines Plans, der über „Karte“ geladen ist. Maßstab, Geräte und Zeichnungen bleiben, wo sie sind. Die andere Ansicht kommt beim ersten Mal aus dem Internet und steht danach im Projekt. PDF, Bild und Dokumente zeigen die gewählte Ansicht.
<p><b>Kabel (K)</b><br>Geräte nacheinander anklicken, jedes wird mit dem vorigen verbunden. Ein Ring endet mit einem Klick auf die Zentrale, an der er begonnen hat. Klicks neben Geräte setzen Ecken, Doppelklick oder Eingabetaste beendet. Danach sind alle neuen Kabel ausgewählt, rechts lässt sich ihre Art auf einmal ändern. BuildWatch trägt Start und Ziel ein und ordnet die Kamera dem Switch zu. Alle Kabel liegen auf der Ebene „Kabel“.
<p><b>Strangschema (Strg+Umschalt+B)</b><br>Entsteht aus den Kabeln: Ein Weg von der Zentrale über mehrere Melder und zurück ist ein Ring, ohne Rückweg ein Stich. Abzweige stehen am Teilnehmer, alles andere auf dem Blatt „Allgemein“. Geräte ohne Kabel fehlen im Schema und stehen als Hinweis im Fenster. Ausgabe als PDF oder als Datei für das Prüfbuch.
<p><b>Kennzeichen (Strg+Umschalt+N)</b><br>„Bearbeiten“, „Geräte neu nummerieren“ vergibt fortlaufende Kennzeichen, für das Projekt, einen Plan, ein Geschoss oder die Auswahl. Die Vorschau zeigt alt und neu. Eigene Namen wie „Einfahrt“ bleiben, solange der Haken fehlt. Doppelte Kennzeichen stehen im Plan rot, unter dem Feld „Kennzeichen“ und unten in der Statuszeile. Ein Klick dort behebt nur die doppelten.
<p><b>Netzwerkschrank</b><br>Switch, Rekorder, USV, Patchfeld, Monitor und Einbruchmelderzentrale lassen sich einbauen: im Plan auf den Schrank ziehen, oder am Schrank rechts „Einbauen“ und „Aus dem Plan …“. Im Plan steht dann nur der Schrank. Ein Klick auf ein Gerät in seiner Liste öffnet dessen Eigenschaften, unter „Schrank“ kommt es wieder einzeln in den Plan. Ein Kabel zum Schrank führt zum Switch darin.
<p><b>Von Gerät zu Gerät (F8)</b><br>F8 springt zum nächsten Gerät derselben Art, Umschalt+F8 zum vorigen, in der Reihenfolge der Kennzeichen. Das Feld, in dem du gerade schreibst, bleibt gewählt. Dasselbe tun die Pfeile über den Eigenschaften.
<p><b>Mehrere Geräte auf einmal ändern</b><br>Mit Umschalt anklicken oder einen Rahmen ziehen. Wo sich die Werte unterscheiden, steht „verschieden“. Was du dort einträgst, gilt für alle, der Rest bleibt je Gerät erhalten.
<p><b>Im Projekt verwendet</b><br>Modelle, die schon im Plan stehen, stehen links unter „Allgemein“ ganz oben und lassen sich von dort wieder setzen.
<p><b>Zuordnen</b><br>Mehrere Kameras markieren und rechts unter „Anschluss“ Switch und Rekorder wählen, oder am Rekorder „Kameras zuordnen“.
<p><b>Kameras und Rekorder abgleichen</b><br>Am Rekorder „Mit Kameras abgleichen“ oder im Menü „Projekt“. Zeigt, wie viele Kameras in welcher Auflösung und Bildrate laufen und was zuerst begrenzt: Kanäle, Datenrate oder Speicher. Grenzen und Bildraten stammen aus den Axis-Datenblättern, die Datenrate je Kamera ist ein Richtwert, bis du sie an der Kamera einträgst.
<p><b>Dokumente (Strg+D)</b><br>Pflichtpunkte stehen immer im Dokument, leere mit Schreiblinie. Wahlpunkte entfallen leer oder ohne Haken. „⋯“ verschiebt Abschnitte und fügt eigene Felder hinzu, „Aufbau“ speichert das als Vorlage.
<p><b>Hinweisschild</b><br>Unter „Projekt“ steht der Abschnitt „Hinweisschild“: Nutzung und Bundesland wählen, dann steht dort, ob ein Schild vorgeschrieben ist. „Übernimmt: Betreiber“ übergibt die Aufgabe im Übergabeprotokoll. Das Gerät „Hinweisschild“ markiert die Standorte im Plan.
<p><b>Notizen</b><br>An einer Kamera: Rechtsklick und „Notiz …“, oder rechts bei den Eigenschaften. Frei im Plan: Werkzeug „Notiz“ (O). Bei der Ausgabe wählst du, ob der Text im Plan steht oder dort nur eine Nummer und der Text im Anhang. „Text“ ist eine Beschriftung und steht immer im Plan.
<p><b>Updates</b><br>Einmal am Tag fragt BuildWatch beim Start bei GitHub nach einer neuen Fassung und zeigt sie über dem Plan. Geladen wird nur, was gültig signiert ist. Nach deiner Bestätigung wird sie installiert und BuildWatch startet neu. Unter Linux ist einmal ein Befehl im Terminal nötig, das Fenster nennt ihn, danach genügt ein Klick. Selbst suchen und abschalten: „Hilfe“, „Nach Updates suchen“. Übertragen werden dabei keine Projektdaten.
<p><b>Verdeckung</b><br>Wände, Hecken und Gebäude werfen Sichtschatten nach ihrer Höhe. Glas ist am Tag durchsichtig und sperrt nachts, weil es das IR-Licht spiegelt."""
