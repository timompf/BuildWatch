"""Erreichbarkeit: Projektseite, Funktionssuche, Einstellungen, Verschieben und Zeichnen per Tastatur."""
import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PySide6.QtWidgets import QApplication, QLineEdit

from buildwatch.ui import theme
from buildwatch.ui.canvas import PAN
from buildwatch.ui.finder import FunctionFinder, functions
from buildwatch.ui.widgets import Combo, Fold
from buildwatch.ui.window import SettingsDialog
from test_ui import click, drag, win, with_plan  # noqa: F401

NONE = Qt.KeyboardModifier.NoModifier
B = Qt.MouseButton


def set_pan(win, key):
    group = win.choices["Karte und Plan verschieben mit"]
    group.actions()[list(PAN).index(key)].trigger()


def pull(qtbot, win, button, a=QPoint(300, 200), by=QPoint(60, 40), mod=NONE):
    """Zieht im Fenster und liefert, um wie viel sich der Plan verschoben hat."""
    before = QPointF(win.canvas.origin)
    qtbot.mousePress(win.canvas, button, mod, a)
    for t in (0.2, 0.6, 1):
        qtbot.mouseMove(win.canvas, a + by * t)
    qtbot.mouseRelease(win.canvas, button, mod, a + by)
    return (win.canvas.origin - before).toPoint()


# --- Verschieben ---
@pytest.mark.parametrize("key", PAN)
def test_only_the_chosen_button_moves_the_plan(win, qtbot, key):  # noqa: F811
    with_plan(win)
    win._context = lambda pos: None
    win.canvas.context.disconnect()
    set_pan(win, key)
    for k, (_, b) in PAN.items():
        assert pull(qtbot, win, b) == (QPoint(60, 40) if k == key else QPoint(0, 0)), k


def test_choice_is_kept_and_junk_is_ignored(win, qtbot):  # noqa: F811
    from buildwatch.ui.window import MainWindow
    set_pan(win, "rechts")
    assert QSettings().value("bedienung/verschieben") == "rechts"
    w = MainWindow()
    qtbot.addWidget(w)
    assert w.canvas.pan_button == B.RightButton
    QSettings().setValue("bedienung/verschieben", "quatsch")
    w = MainWindow()
    qtbot.addWidget(w)
    assert w.canvas.pan_button == B.MiddleButton


def test_right_button_still_opens_the_menu_and_finishes(win, qtbot):  # noqa: F811
    s = with_plan(win)
    set_pan(win, "rechts")
    asked = []
    win.canvas.context.disconnect()
    win.canvas.context.connect(asked.append)
    pull(qtbot, win, B.RightButton)
    assert not asked
    qtbot.mouseClick(win.canvas, B.RightButton, NONE, QPoint(300, 200))
    assert len(asked) == 1
    win.canvas.set_tool("wall")
    click(qtbot, win, 200, 200)
    pull(qtbot, win, B.RightButton)
    assert len(win.canvas.points) == 1 and not s.obstacles  # Ziehen unterbricht das Zeichnen nicht
    click(qtbot, win, 400, 200)
    click(qtbot, win, 400, 200, btn=B.RightButton)
    assert len(s.obstacles) == 1


def test_left_button_keeps_selecting_and_moving(win, qtbot):  # noqa: F811
    s = with_plan(win)
    d = win.canvas.place_device("cam_bullet", 300, 300)
    set_pan(win, "links")
    win.doc.select([])
    click(qtbot, win, 300, 300)
    assert win.doc.selection == {d.id}
    before = QPointF(win.canvas.origin)
    drag(qtbot, win, (300, 300), (400, 300))
    assert abs(d.x - 400) < 3 and win.canvas.origin == before
    win.doc.select([])
    corner = win.canvas.to_win(100, 100).toPoint()
    far = win.canvas.to_win(600, 600).toPoint() - corner
    assert pull(qtbot, win, B.LeftButton, corner, far, Qt.KeyboardModifier.ShiftModifier) == QPoint(0, 0)
    assert win.doc.selection == {d.id}  # Umschalt zieht den Rahmen
    assert len(s.devices) == 1


def test_left_button_selects_a_zone_by_click_and_moves_the_plan_by_drag(win, qtbot):  # noqa: F811
    from buildwatch.model import Zone
    s = with_plan(win)
    z = Zone(points=[(100, 100), (900, 100), (900, 700), (100, 700)])
    s.zones.append(z)
    win.doc.touch()
    set_pan(win, "links")
    a = win.canvas.to_win(400, 400).toPoint()
    assert pull(qtbot, win, B.LeftButton, a) == QPoint(60, 40) and not win.doc.selection
    click(qtbot, win, 400, 400)
    assert win.doc.selection == {z.id}


def test_settings_window_and_menu_show_the_same(win, qtbot):  # noqa: F811
    dlg = SettingsDialog(win, win.choices)
    qtbot.addWidget(dlg)
    w = {c.accessibleName(): c for c in dlg.findChildren(Combo)}["Karte und Plan verschieben mit"]
    w.setCurrentIndex(list(PAN).index("vor"))
    assert win.canvas.pan_button == B.ForwardButton
    assert win.choices["Karte und Plan verschieben mit"].checkedAction().text() == PAN["vor"][0]


# --- Projektseite ---
def test_project_page_is_reachable_with_a_selection(win, qtbot):  # noqa: F811
    with_plan(win)
    d = win.canvas.place_device("cam_bullet", 300, 300)
    win.show_project()
    assert win.side.currentWidget() is win.project and win.doc.selection == {d.id}
    qtbot.keyClicks(win.project.first, "X")
    assert "X" in win.doc.project.name
    win.show_project("Preise für Material")
    fold = next(f for f in win.project.findChildren(Fold) if f.title == "Preise für Material")
    qtbot.waitUntil(lambda: fold.head.isChecked() and not fold.visibleRegion().isEmpty())


def test_every_section_has_a_menu_entry(win):  # noqa: F811
    folds = {f.title for f in win.project.findChildren(Fold)}
    assert folds == set(win.project.SECTIONS)
    names = {a.text() for a, path in functions(win.menuBar()) if path == ("Projekt",)}
    assert folds < names


def test_project_page_follows_undo(win):  # noqa: F811
    win.doc.project.customer = "Muster GmbH"
    win.doc.touch()
    win.doc.commit()
    field = lambda: next(w for w in win.project.findChildren(QLineEdit) if w.accessibleName() == "Kunde")
    assert field().text() == "Muster GmbH"
    win.doc.undo()
    assert field().text() == ""


def test_double_click_opens_the_properties(win, qtbot):  # noqa: F811
    with_plan(win)
    d = win.canvas.place_device("cam_bullet", 300, 300)
    win.side.setCurrentWidget(win.tree)
    click(qtbot, win, 300, 300, dbl=True)
    assert win.side.currentWidget() is win.inspector and win.doc.selection == {d.id}


# --- Funktionssuche ---
def test_finder_finds_by_name_path_and_words(win, qtbot):  # noqa: F811
    dlg = FunctionFinder(win)
    qtbot.addWidget(dlg)
    rows = lambda: [dlg.list.item(i).text() for i in range(dlg.list.count())]
    for text, hit in (("kunde", "Projekt-Eigenschaften"), ("maustaste rechte", "Rechte Maustaste"), ("dunkel", "Dunkel"), ("norm", "Bewertung")):
        dlg.search.setText(text)
        assert any(hit in r for r in rows()), text
    dlg.search.setText("bundesland")
    qtbot.keyClick(dlg.search, Qt.Key.Key_Return)
    assert win.side.currentWidget() is win.project
    dlg.search.setText("gibtsnicht")
    dlg.run()
    assert "Nichts gefunden" in rows()[0]


def test_finder_skips_what_is_not_available(win, qtbot):  # noqa: F811
    dlg = FunctionFinder(win)
    qtbot.addWidget(dlg)
    dlg.search.setText("wand")  # Werkzeuge brauchen einen Plan
    dlg.run()
    assert win.canvas.tool == "select"
    with_plan(win)
    dlg.find("wand")
    dlg.run()
    assert win.canvas.tool == "wall"


def test_everything_in_the_bars_is_in_a_menu_and_shortcuts_are_unique(win):  # noqa: F811
    entries = [a for a, _ in functions(win.menuBar())]
    for a in (*win.tool_actions.values(), *(a for a in win._bar.actions() if a.text() and not a.menu())):
        assert a in entries, a.text()
    keys = [a.shortcut().toString() for a in entries if not a.shortcut().isEmpty()]
    assert len(keys) == len(set(keys))


# --- Tastatur ---
def test_draw_a_wall_with_the_keyboard(win, qtbot):  # noqa: F811
    s, c = with_plan(win), win.canvas
    key = lambda k, n=1, mod=NONE: [qtbot.keyClick(c, k, mod) for _ in range(n)]
    c.set_tool("wall")
    key(Qt.Key.Key_Right)
    key(Qt.Key.Key_Return)
    key(Qt.Key.Key_Right, 3, Qt.KeyboardModifier.ShiftModifier)
    key(Qt.Key.Key_Return)
    assert len(c.points) == 2 and not s.obstacles
    key(Qt.Key.Key_Return)
    (x0, y0), (x1, y1) = s.obstacles[0].points
    assert abs((x1 - x0) * c.zoom - 120) < 1 and abs(y1 - y0) < 0.01


def test_place_a_camera_with_the_keyboard(win, qtbot):  # noqa: F811
    s, c = with_plan(win), win.canvas
    win.devices.chosen.emit("cam_bullet", {})
    qtbot.keyClick(c, Qt.Key.Key_Up)
    QApplication.sendEvent(c, QEvent(QEvent.Type.Leave))
    c.grab()  # zeichnet das Fadenkreuz auch ohne Maus
    qtbot.keyClick(c, Qt.Key.Key_Return)
    assert len(s.devices) == 1 and c.tool == "select" and c._drag is None


def test_crosshair_takes_the_plan_along(win, qtbot):  # noqa: F811
    with_plan(win)
    c = win.canvas
    c.set_tool("measure")
    before = QPointF(c.origin)
    for _ in range(40):
        qtbot.keyClick(c, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
    assert c.origin.x() > before.x() and c.rect().contains(c.to_win(*c._key).toPoint())


def test_arrows_move_the_plan_without_selection(win, qtbot):  # noqa: F811
    with_plan(win)
    before = QPointF(win.canvas.origin)
    qtbot.keyClick(win.canvas, Qt.Key.Key_Right)
    assert win.canvas.origin.x() == before.x() - 80


# --- Schmale Fenster ---
@pytest.mark.parametrize("wide", [960, 1039, 1040, 1399, 1400, 1479, 1480])
def test_nothing_is_cut_off(win, qtbot, wide):  # noqa: F811
    theme.load_fonts()  # die Schrift des Programms, sonst misst der Test die des Rechners
    win._style()
    win.resize(wide, 650)
    for _ in range(3):
        QApplication.processEvents()
    assert win.right.geometry().right() < win.width()
    for a in win._bar.actions():
        w = win._bar.widgetForAction(a)
        assert w.isVisible() and w.geometry().right() < win._bar.width(), a.text()
    with_plan(win)
    QApplication.processEvents()
    assert win.floorbar.buttons[""].width() >= 60


# --- Farben ---
@pytest.mark.parametrize("t", [theme.LIGHT, theme.DARK], ids=["hell", "dunkel"])
def test_contrast(t):
    from PySide6.QtGui import QColor

    def light(name):
        c = QColor(t[name])
        r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (c.redF(), c.greenF(), c.blueF()))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def ratio(a, b):
        hi, lo = sorted((light(a), light(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)
    for a, b in (("text", "panel"), ("muted", "panel"), ("muted", "bg"), ("accent", "soft"), ("accent_text", "accent"), ("good", "panel"), ("bad", "panel")):
        assert ratio(a, b) >= 4.5, (a, b)
    for a, b in (("edge", "field"), ("edge", "panel")):  # Ränder der Eingabefelder
        assert ratio(a, b) >= 3, (a, b)
