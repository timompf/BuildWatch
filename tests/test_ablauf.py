"""Ablauf und Handhabung: Hilfe, verschiedene Werte, Stand der Planung, Legende, Längen tippen, Springen, verwendete Modelle."""
import math

import pytest
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit, QPlainTextEdit, QTreeWidgetItemIterator

from buildwatch import catalog, products, progress
from buildwatch.coverage import ZoneResult
from buildwatch.model import Floor, Obstacle, Project, Sheet, Zone
from buildwatch.ui.finder import functions
from buildwatch.ui.helpdialog import HelpDialog, topics
from buildwatch.ui.widgets import Combo, Fold, IntSpin, Spin
from buildwatch.ui.window import HELP
from test_ui import click, win, with_plan  # noqa: F401

NONE = Qt.KeyboardModifier.NoModifier


def put(win, *kinds):
    """Setzt Geräte nebeneinander und wählt nichts."""
    out = [win.canvas.place_device(k, 100 + 80 * i, 120) for i, k in enumerate(kinds)]
    win.doc.select([])
    return out


def field(win, name, kind=QLineEdit):
    return next(w for w in win.inspector.findChildren(kind) if w.accessibleName() == name)


# --- Hilfe ---
def test_help_keeps_every_topic_and_fits_the_screen(win, qtbot):  # noqa: F811
    got = topics(HELP)
    assert len(got) == HELP.count("<b>") and all(t and len(b) > 20 for t, b in got)
    dlg = HelpDialog(win, HELP)
    qtbot.addWidget(dlg)
    dlg.show()
    assert dlg.height() <= 620 and not dlg.isModal()
    dlg.search.setText("strangschema ring")
    shown = [dlg.list.item(i).text() for i in range(dlg.list.count())]
    assert shown[0].startswith("Strangschema") and len(shown) < len(got)
    assert "Ring" in dlg.text.toPlainText()
    dlg.search.setText("xyzzy")
    assert dlg.list.count() == 0 and "Nichts gefunden" in dlg.text.toPlainText()


def test_help_opens_once(win, qtbot):  # noqa: F811
    win.help()
    first = win.help_window
    win.help()
    assert win.help_window is first and first.isVisible()
    first.close()


# --- Verschiedene Werte ---
def test_different_values_are_marked_and_an_entry_counts_for_all(win, qtbot):  # noqa: F811
    with_plan(win)
    a, b = put(win, "cam_bullet", "cam_bullet")
    a.height, b.height, a.codec, a.show_area = 3.0, 5.0, "H.264", False
    a.product, b.product = "Eins", "Zwei"
    win.doc.select([a.id, b.id])
    h = field(win, "Montagehöhe", Spin)
    assert h.text() == "" and h.lineEdit().placeholderText() == "verschieden"
    assert field(win, "Produkt").text() == "" and field(win, "Produkt").placeholderText() == "verschieden"
    assert field(win, "Codec", Combo).currentIndex() == -1
    area = next(w for w in win.inspector.findChildren(QCheckBox) if w.text() == "Sichtbereich anzeigen")
    assert area.checkState() == Qt.CheckState.PartiallyChecked
    assert (a.height, b.height) == (3.0, 5.0)  # Anzeigen allein ändert nichts
    win.activateWindow()
    h.setFocus()
    qtbot.waitUntil(h.hasFocus)
    h.selectAll()
    qtbot.keyClicks(h, h.locale().toString(3.0, "f", 2))  # genau der Wert des ersten Geräts
    qtbot.keyClick(h, Qt.Key.Key_Return)
    assert (a.height, b.height) == (3.0, 3.0) and h.text().endswith(" m")
    area.click()
    assert a.show_area and b.show_area and area.checkState() == Qt.CheckState.Checked


def test_leaving_a_mixed_field_changes_nothing(win, qtbot):  # noqa: F811
    with_plan(win)
    a, b = put(win, "cam_bullet", "cam_bullet")
    a.height, b.height, a.fps, b.fps = 3.0, 5.0, 10, 20
    win.doc.select([a.id, b.id])
    win.activateWindow()
    for name, kind in (("Montagehöhe", Spin), ("Bildrate", IntSpin)):
        w = field(win, name, kind)
        w.setFocus()
        w.clearFocus()
        assert w.text() == "" and w.lineEdit().placeholderText() == "verschieden"
    assert (a.height, b.height, a.fps, b.fps) == (3.0, 5.0, 10, 20)


def two(win, qtbot, name, kind, **values):
    """Zwei Kameras mit verschiedenen Werten, das Feld ist aktiv."""
    with_plan(win)
    pair = put(win, "cam_bullet", "cam_bullet")
    for attr, each in values.items():
        for d, v in zip(pair, each):
            setattr(d, attr, v)
    win.doc.touch()
    win.doc.commit()
    win.doc.select([d.id for d in pair])
    win.activateWindow()
    w = field(win, name, kind)
    if fold := next((f for f in win.inspector.findChildren(Fold) if f.isAncestorOf(w)), None):
        fold.head.setChecked(True)
    w.setFocus()
    qtbot.waitUntil(w.hasFocus)
    qtbot.wait(20)
    return *pair, w


def wheel(w):
    at = QPointF(5, 5)
    QApplication.sendEvent(w, QWheelEvent(at, w.mapToGlobal(at), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton, NONE, Qt.ScrollPhase.NoScrollPhase, False))


@pytest.mark.parametrize("keys", ["entf", "-", "x", "7 zurück", "7 rückgängig", "rad", "hoch", "7 zurück F8"])
def test_an_unfinished_number_changes_nothing(win, qtbot, keys):  # noqa: F811
    a, b, h = two(win, qtbot, "Montagehöhe", Spin, height=(3.0, 5.0))
    K = Qt.Key
    if keys[0] in "-x7":
        qtbot.keyClicks(h, keys[0])
    if keys == "entf":
        qtbot.keyClick(h, K.Key_Delete)
    if "zurück" in keys:
        qtbot.keyClick(h, K.Key_Backspace)
    if "rückgängig" in keys:
        qtbot.keyClick(h, K.Key_Z, Qt.KeyboardModifier.ControlModifier)
    if keys == "rad":
        wheel(h)
    if keys == "hoch":
        qtbot.keyClick(h, K.Key_Up)
    if "F8" in keys:
        win.step_device(1)
    else:
        h.clearFocus()
        assert h.text() == "" and h.lineEdit().placeholderText() == "verschieden"
    assert (a.height, b.height) == (3.0, 5.0)


def test_second_click_into_a_mixed_number(win, qtbot):  # noqa: F811
    a, b, h = two(win, qtbot, "Montagehöhe", Spin, height=(3.0, 5.0))
    qtbot.mouseClick(h.lineEdit(), Qt.MouseButton.LeftButton, pos=QPoint(12, 8))
    qtbot.keyClicks(h, "7")
    qtbot.keyClick(h, Qt.Key.Key_Return)
    assert (a.height, b.height) == (7.0, 7.0) and h.text().endswith(" m") and not h.lineEdit().placeholderText()


def test_wheel_leaves_a_mixed_choice_alone(win, qtbot):  # noqa: F811
    a, b, w = two(win, qtbot, "Codec", Combo, codec=("H.264", "H.265"))
    wheel(w)
    assert (a.codec, b.codec) == ("H.264", "H.265")


@pytest.mark.parametrize("name, kind, attr", [("Bereich", QLineEdit, "area"), ("Inhalt", QPlainTextEdit, "note")])
@pytest.mark.parametrize("undo", [True, False])
def test_emptying_a_mixed_text_brings_the_values_back(win, qtbot, name, kind, attr, undo):  # noqa: F811
    a, b, w = two(win, qtbot, name, kind, **{attr: ("Tor", "Hof")})
    qtbot.keyClicks(w, "x")
    assert getattr(a, attr) == getattr(b, attr) == "x"
    qtbot.keyClick(w, *((Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier) if undo else (Qt.Key.Key_Backspace,)))
    assert (getattr(a, attr), getattr(b, attr)) == ("Tor", "Hof")


def test_different_floors_are_marked(win):  # noqa: F811
    s = with_plan(win)
    a, b = put(win, "cam_bullet", "cam_bullet")
    s.floors.append(Floor(name="OG"))
    b.floor = s.floors[0].id
    win.doc.select([a.id, b.id])
    w = field(win, "Geschoss", Combo)
    assert w.currentIndex() == -1 and w.placeholderText() == "verschieden"


def test_recorder_fields_only_for_recorders(win):  # noqa: F811
    with_plan(win)
    nvr, sw = put(win, "nvr", "switch")
    win.doc.select([nvr.id, sw.id])
    names = {w.accessibleName() for w in win.inspector.findChildren(IntSpin)}
    assert "Kanäle" not in names and "Festplatten" not in names
    win.doc.select([nvr.id])
    assert "Kanäle" in {w.accessibleName() for w in win.inspector.findChildren(IntSpin)}


# --- Stand der Planung ---
def test_steps_follow_the_project(win):  # noqa: F811
    assert [s.done for s in progress.steps(Project())][0] is False
    with_plan(win)
    p = win.doc.project
    by = lambda: {s.key: s for s in progress.steps(p)}
    assert by()["plan"].done and by()["scale"].done and not by()["devices"].done
    d, = put(win, "cam_bullet")
    assert by()["devices"].done and not by()["details"].done and by()["details"].link == f"geraet:{d.id}"
    d.purpose, d.area, d.goal, d.goal_dist = "Einbruch aufklären", "Tor", 25, 3
    p.sheets[0].m_per_px = None
    assert not by()["scale"].done and by()["scale"].link == f"massstab:{p.sheets[0].id}"


def test_uncovered_zone_keeps_the_step_open():
    z = Zone(kind="watch", points=[(0, 0), (9, 0), (9, 9)], name="Hof")
    p = Project(sheets=[Sheet(name="EG", zones=[z])])
    step = lambda ok: next(s for s in progress.steps(p, [], [ZoneResult(z.id, ok, 5.0)]) if s.key == "zones")
    assert step(True).done and step(True).text == "1 Zone"
    assert not step(False).done and step(False).text == "1 Zone, 1 nicht ganz gedeckt" and step(False).link == f"zone:{z.id}"


def test_report_leads_to_zones_and_steps(win, qtbot):  # noqa: F811
    s = with_plan(win)
    z = Zone(kind="watch", points=[(10, 10), (60, 10), (60, 60)], name="Hof")
    s.zones.append(z)
    win.doc.touch()
    win.side.setCurrentWidget(win.report_view)
    qtbot.waitUntil(lambda: f"zone:{z.id}" in win._report_html)
    assert "Stand der Planung" in win._report_html
    win.follow(f"zone:{z.id}")
    assert win.doc.selection == {z.id} and win.side.currentWidget() is win.inspector
    win.follow("geraet:gibtsnicht")
    win.follow("katalog:")
    assert win.devices.search.hasFocus() or not win.isActiveWindow()


def test_status_bar_counts_open_points(win, qtbot):  # noqa: F811
    with_plan(win)
    assert not win.open_btn.isVisible()
    put(win, "cam_bullet")
    qtbot.waitUntil(win.open_btn.isVisible)
    assert win.open_btn.text().endswith("zu klären")
    win.open_btn.click()
    assert win.side.currentWidget() is win.report_view


def test_missing_scale_is_a_button(win):  # noqa: F811
    s = with_plan(win)
    s.m_per_px = None
    win.doc.touch()
    assert win.scale_label.text() == "Maßstab fehlt"
    win.scale_label.click()
    assert win.canvas.tool == "scale"


# --- Legende ---
def test_legend_folds_and_stays_folded(win, qtbot):  # noqa: F811
    with_plan(win)
    put(win, "cam_bullet")
    c = win.canvas
    c.grab()
    assert c._legend and not c.legend_head.isNull()
    qtbot.mouseClick(c, Qt.MouseButton.LeftButton, NONE, c.legend_head.center().toPoint())
    c.grab()
    assert not c._legend and not c.legend_open and not c.legend_head.isNull()
    assert QSettings().value("ansicht/legende offen", True, bool) is False
    assert not win.a_legend.isChecked()
    win.a_legend.trigger()
    c.grab()
    assert c._legend


def test_fit_moves_the_plan_out_of_the_legend(win):  # noqa: F811
    s = with_plan(win)
    put(win, "cam_bullet")
    c = win.canvas
    c.setMinimumSize(1200, 800)
    c.resize(1200, 800)
    s.width, s.height = 1200, 700
    c.grab()
    c.fit()
    zoom = c.zoom
    assert zoom == pytest.approx((1200 - 48) / 1200)
    assert c.origin.y() == pytest.approx(24)  # nach oben, die Legende steht unten links
    c.set_legend(False)
    c.fit()
    assert c.zoom == zoom and c.origin.y() > 40  # zugeklappt braucht sie kaum Platz


# --- Werkzeuge ---
def test_tools_are_named_while_there_is_room(win):  # noqa: F811
    with_plan(win)
    win.resize(1480, 800)
    for _ in range(3):
        QApplication.processEvents()
    w = win.rail.widgetForAction(win.tool_actions["building"])
    assert w.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon and w.width() >= w.sizeHint().width()
    win.resize(960, 600)
    for _ in range(3):
        QApplication.processEvents()
    assert w.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly


# --- Länge eintippen ---
def test_typed_length_sets_the_point(win, qtbot):  # noqa: F811
    s = with_plan(win)
    c = win.canvas
    c.set_tool("wall")
    click(qtbot, win, 50, 50)
    c.cursor_pos = (90.0, 50.0)  # nach rechts
    qtbot.keyClicks(c, "2,55")
    qtbot.keyClick(c, Qt.Key.Key_Backspace)
    assert c.typed == "2,5"
    qtbot.keyClick(c, Qt.Key.Key_Return)
    assert c.typed == "" and len(c.points) == 2
    assert math.dist(*c.points) * s.m_per_px == pytest.approx(2.5) and c.points[1][1] == pytest.approx(c.points[0][1], abs=2)
    qtbot.keyClicks(c, "3")
    qtbot.keyClick(c, Qt.Key.Key_Escape)
    assert c.typed == "" and len(c.points) == 2  # erst nur die Zahl
    qtbot.keyClick(c, Qt.Key.Key_Return)
    assert s.obstacles[-1].kind == "wall" and len(s.obstacles[-1].points) == 2


def test_typing_without_direction_or_scale_is_harmless(win, qtbot):  # noqa: F811
    s = with_plan(win)
    c = win.canvas
    qtbot.keyClicks(c, "5")
    assert c.typed == ""
    c.set_tool("wall")
    click(qtbot, win, 50, 50)
    c.cursor_pos = tuple(c.points[0])
    qtbot.keyClicks(c, "0")
    qtbot.keyClick(c, Qt.Key.Key_Return)
    assert len(c.points) == 1 and c.typed == ""
    qtbot.keyClicks(c, "4")
    qtbot.keyClick(c, Qt.Key.Key_Return)
    assert len(c.points) == 1 and c.typed == ""
    s.m_per_px = None
    qtbot.keyClicks(c, "4")
    assert c.typed == ""


def test_lengths_in_a_row_keep_the_direction(win, qtbot):  # noqa: F811
    s = with_plan(win)
    c = win.canvas
    c.set_tool("wall")
    click(qtbot, win, 50, 50)
    x, y = c.points[0]
    c.cursor_pos = (x + 5, y)
    for n in "34":
        qtbot.keyClicks(c, n)
        qtbot.keyClick(c, Qt.Key.Key_Return)
    assert [round((p[0] - x) * s.m_per_px, 2) for p in c.points] == [0, 3, 7]
    qtbot.keyClicks(c, "2")
    c.finish()  # Rechtsklick: die gezeigte Länge zählt mit
    assert round((s.obstacles[-1].points[-1][0] - x) * s.m_per_px, 2) == 9


def test_typed_outline_has_no_double_corner(win, qtbot):  # noqa: F811
    s = with_plan(win)
    c = win.canvas
    c.set_tool("building")
    click(qtbot, win, 50, 50)
    for dx, dy in ((9, 0), (0, 9), (-9, 0), (0, -9)):
        x, y = c.points[-1]
        c.cursor_pos = (x + dx, y + dy)
        qtbot.keyClicks(c, "4")
        qtbot.keyClick(c, Qt.Key.Key_Return)
    c.finish()
    assert len(s.obstacles[-1].points) == 4


# --- Gerät zu Gerät ---
def test_step_while_drawing_keeps_the_line(win, qtbot):  # noqa: F811
    with_plan(win)
    a, b = put(win, "cam_bullet", "cam_bullet")
    win.canvas.set_tool("wall")
    click(qtbot, win, 50, 50)
    said = []
    win.doc.told.connect(said.append)
    win.step_device(1)
    win.follow(f"geraet:{b.id}")
    assert len(win.canvas.points) == 1 and not win.doc.selection and "Linie" in said[0]


def test_each_step_is_undone_alone(win, qtbot):  # noqa: F811
    a, b, w = two(win, qtbot, "Bereich", QLineEdit, height=(3.0, 5.0))
    win.doc.select([a.id])
    a.area = "A1"
    win.doc.touch()
    win.step_device(1)
    b.area = "B1"
    win.doc.touch()
    win.doc.undo()
    assert [d.area for d in win.doc.project.devices()] == ["A1", ""]


def test_step_through_devices_keeps_the_field(win, qtbot):  # noqa: F811
    with_plan(win)
    a, sw, b, c = put(win, "cam_bullet", "switch", "cam_dome", "cam_bullet")
    a.name, b.name, c.name = "K10", "K2", "K1"
    win.doc.touch()
    win.step_device(1)
    assert win.doc.selection == {c.id}
    win.activateWindow()
    f = field(win, "Montagehöhe", Spin)
    f.setFocus()
    qtbot.waitUntil(f.hasFocus)
    win.step_device(1)
    assert win.doc.selection == {b.id}  # nach der Zahl, der Switch zählt nicht mit
    assert QApplication.focusWidget().accessibleName() == "Montagehöhe"
    win.step_device(1)
    assert win.doc.selection == {a.id}
    win.step_device(1)
    assert win.doc.selection == {c.id}
    win.step_device(-1)
    assert win.doc.selection == {a.id}


def test_step_commits_what_is_being_typed(win, qtbot):  # noqa: F811
    with_plan(win)
    a, b = put(win, "cam_bullet", "cam_bullet")
    win.doc.select([a.id])
    win.activateWindow()
    f = field(win, "Montagehöhe", Spin)
    f.setFocus()
    qtbot.waitUntil(f.hasFocus)
    f.selectAll()
    qtbot.keyClicks(f, "7")
    win.step_device(1)
    assert a.height == 7 and b.height != 7 and win.doc.selection == {b.id}


def test_step_without_devices_says_so(win):  # noqa: F811
    with_plan(win)
    win.step_device(1)
    assert win.statusBar().currentMessage()
    o = Obstacle(kind="wall", points=[(1, 1), (9, 9)])
    win.doc.sheet.obstacles.append(o)
    a, = put(win, "cam_bullet")
    win.doc.select([o.id])
    win.step_device(1)
    assert win.doc.selection == {a.id}


# --- Im Projekt verwendet ---
def used(win):
    it, out = QTreeWidgetItemIterator(win.devices.palette), {}
    while it.value():
        x = it.value()
        if x.parent():
            out.setdefault(x.parent().text(0), []).append(x)
        it += 1
    return out.get("Im Projekt verwendet", [])


def test_used_models_are_one_click_away(win):  # noqa: F811
    with_plan(win)
    a, b, c = put(win, "cam_dome", "cam_dome", "cam_bullet")
    p = next(p for p in products.all_products() if p.type_key == "cam_dome")
    for d in (a, b):
        products.apply(p, d)
    win.doc.touch()
    got = used(win)
    assert [x.text(0) for x in got] == [p.name]  # jedes Modell einmal, ohne Modell gar nicht
    win.devices.palette.itemClicked.emit(got[0], 0)
    assert win.canvas.tool.startswith("device:")
    d = win.canvas.place_device(win.canvas.tool[7:], 50, 50, win.canvas.device_template)
    assert d.product == p.name and d.name not in (a.name, b.name)
    win.devices.search.setText("xyzzy")
    assert not used(win)
    win.devices.search.clear()
    win.doc.reset(Project())
    assert not used(win)


def test_new_functions_are_in_the_menus(win):  # noqa: F811
    names = {a.text() for a, _ in functions(win.menuBar())}
    assert {"Nächstes Gerät", "Voriges Gerät", "Legende aufgeklappt"} <= names
