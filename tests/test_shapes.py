"""Punkte gezeichneter Formen nachträglich ändern."""
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtWidgets import QApplication, QPushButton

from buildwatch import shapes, trees
from buildwatch.model import Cable, Obstacle, Zone
from test_raster import moved, places
from test_ui import click, drag, win  # noqa: F401
from test_ui import with_plan as loaded

K = Qt.Key
SHIFT = Qt.KeyboardModifier.ShiftModifier
BOX = [(200, 200), (600, 200), (600, 500), (200, 500)]


def with_plan(win):  # noqa: F811
    """Plan geladen und ganz im Fenster, auch auf einem Bildschirm mit 1024 px."""
    s = loaded(win)
    if win.canvas.width() < 420:
        win.left.hide()
        QApplication.processEvents()
        win.canvas.zoom, win.canvas.origin = 0.5, QPointF(24, 24)
    return s


def put(win, e):  # noqa: F811
    s = win.doc.sheet or with_plan(win)
    getattr(s, {Obstacle: "obstacles", Zone: "zones", Cable: "cables"}[type(e)]).append(e)
    win.doc.touch()
    win.doc.commit()
    win.doc.select([e.id])
    return e


def house(win):  # noqa: F811
    return put(win, Obstacle(kind="building", points=list(BOX), closed=True, solid=True, height=6))


def wall(win, pts=((100, 100), (500, 100))):  # noqa: F811
    return put(win, Obstacle(kind="wall", points=list(pts)))


def near(a, b, by=3):
    return all(abs(x - y) <= by for x, y in zip(a, b))


def now(win, e):  # noqa: F811
    return win.doc.sheet.find(e.id)  # nach Rückgängig ist es ein neues Objekt


# --- Rechnen ---
def test_split_remove_and_least():
    o = Obstacle(kind="building", points=list(BOX), closed=True, solid=True)
    assert shapes.split(o) == (-1, 1) and o.points[1] == (400, 200)
    assert shapes.split(o, (-1, 4)) == (-1, 5) and o.points[5] == (200, 350)  # Seite vom letzten zum ersten Punkt
    for _ in range(3):
        assert shapes.remove(o, (-1, 0))
    assert not shapes.remove(o, (-1, 0)) and len(o.points) == 3
    w = Obstacle(kind="wall", points=[(0, 0), (10, 0)])
    assert not shapes.can_remove(w, (-1, 0)) and shapes.split(w, (-1, 1)) == (-1, 1) and shapes.can_remove(w, (-1, 0))


def test_holes_have_points_too():
    hole = [(300, 300), (400, 300), (400, 400)]
    o = Obstacle(kind="wall", points=list(BOX), holes=[hole], closed=True, solid=True)
    assert len(shapes.spots(o)) == 7 and shapes.neighbours(o, (0, 0)) == [(400, 400), (400, 300)]
    shapes.move(o, (0, 0), (310, 300))
    assert o.holes[0][0] == (310, 300) and hole[0] == (300, 300)
    assert not shapes.can_remove(o, (0, 0)) and shapes.can_remove(o, (-1, 0))


def test_crossed_and_trees():
    assert shapes.crossed(Zone(points=[(0, 0), (10, 10), (10, 0), (0, 10)])) and not shapes.crossed(Zone(points=list(BOX)))
    assert not shapes.editable(Obstacle(kind="tree", points=trees.ring(0, 0, 9), closed=True, solid=True))


# --- Maus ---
def test_pull_a_new_corner_out_of_a_side(win, qtbot):  # noqa: F811
    e = house(win)
    drag(qtbot, win, (400, 200), (400, 120))
    assert len(e.points) == 5 and near(e.points[1], (400, 120)) and win.doc.point == (-1, 1)
    win.doc.undo()
    assert now(win, e).points == BOX and win.doc.point is None


def test_click_on_plus_then_delete_the_point(win, qtbot):  # noqa: F811
    e = house(win)
    click(qtbot, win, 600, 350)
    assert e.points[2] == (600, 350) and win.doc.point == (-1, 2)
    win.delete()
    assert e.points == BOX and win.doc.sheet.obstacles == [e]


def test_delete_stops_at_the_least_and_never_takes_the_form(win, qtbot):  # noqa: F811
    e, told = house(win), []
    win.doc.told.connect(told.append)
    click(qtbot, win, 200, 200)
    for _ in range(4):
        win.delete()
    assert len(e.points) == 3 and win.doc.sheet.obstacles == [e] and "mindestens 3" in told[-1]
    click(qtbot, win, 480, 440)  # in die Form: jetzt gilt Entf wieder ihr
    assert win.doc.point is None
    win.delete()
    assert not win.doc.sheet.obstacles


def test_selecting_and_double_click_leave_the_line_alone(win, qtbot):  # noqa: F811
    e = wall(win)
    win.doc.select([])
    click(qtbot, win, 300, 100)
    click(qtbot, win, 300, 100)
    click(qtbot, win, 300, 100, dbl=True)
    assert len(e.points) == 2 and win.doc.selection == {e.id} and win.side.currentWidget() is win.inspector


def test_moving_the_whole_form_beside_the_plus_still_works(win, qtbot):  # noqa: F811
    e = wall(win)
    drag(qtbot, win, (200, 100), (200, 160))
    assert len(e.points) == 2 and near(e.points[0], (100, 160)) and near(e.points[1], (500, 160))


def test_shift_keeps_the_angle_and_foreign_corners_attract(win, qtbot):  # noqa: F811
    e = wall(win, ((100, 100), (400, 100)))
    a, b = win.canvas.to_win(400, 100).toPoint(), win.canvas.to_win(540, 130).toPoint()  # auch auf schmalen Bildschirmen im Fenster
    qtbot.mousePress(win.canvas, Qt.MouseButton.LeftButton, SHIFT, a)
    qtbot.mouseMove(win.canvas, (a + b) / 2)
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent
    QApplication.sendEvent(win.canvas, QMouseEvent(QEvent.Type.MouseMove, QPointF(b), QPointF(win.canvas.mapToGlobal(b)),
                                                   Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, SHIFT))
    qtbot.mouseRelease(win.canvas, Qt.MouseButton.LeftButton, SHIFT, b)
    assert e.points[1][1] == pytest.approx(100, abs=0.01) and e.points[1][0] > 500
    house(win)
    win.doc.select([e.id])
    end = tuple(e.points[1])
    drag(qtbot, win, end, (203, 203))
    assert e.points[1] == (200, 200)


def test_crossing_outline_is_reported(win, qtbot):  # noqa: F811
    house(win)
    told = []
    win.doc.told.connect(told.append)
    drag(qtbot, win, (200, 200), (700, 400))
    assert "überschneidet" in told[-1]


def test_cable_end_follows_to_another_device(win, qtbot):  # noqa: F811
    s = with_plan(win)
    cam, one, two = (win.canvas.place_device(t, x, y) for t, x, y in (("cam_bullet", 200, 200), ("switch", 600, 200), ("switch", 600, 500)))
    c = put(win, Cable(points=[(200.0, 200.0), (600.0, 200.0)], start=cam.id, end=one.id, kind="cat7"))
    drag(qtbot, win, (600, 200), (604, 504))
    assert (c.start, c.end) == (cam.id, two.id) and c.points[-1] == (600, 500)
    drag(qtbot, win, (400, 350), (400, 420))
    assert len(c.points) == 3 and (c.start, c.end) == (cam.id, two.id)
    win.doc.undo()
    win.doc.undo()
    assert s.id == win.doc.sheet.id and now(win, c).end == one.id


def test_continue_a_wall_at_both_ends_and_close_it(win, qtbot):  # noqa: F811
    e = wall(win)
    win.canvas.extend()
    click(qtbot, win, 500, 400)
    qtbot.keyClick(win.canvas, K.Key_Return)
    assert len(win.doc.sheet.obstacles) == 1 and len(e.points) == 3 and win.canvas.tool == "select" and win.doc.selection == {e.id}
    win.doc.set_point((-1, 0))
    win.canvas.extend()
    click(qtbot, win, 100, 400)
    qtbot.keyClick(win.canvas, K.Key_Backspace)
    qtbot.keyClick(win.canvas, K.Key_Backspace)  # der Anfang bleibt
    assert len(win.canvas.points) == 1
    click(qtbot, win, 100, 400)
    click(qtbot, win, 500, 400)
    qtbot.keyClick(win.canvas, K.Key_Return)
    assert e.closed and len(e.points) == 4
    win.canvas.extend()  # geschlossen: nichts weiterzuzeichnen
    assert win.canvas.tool == "select"


def test_escape_leaves_the_line_as_it_was(win, qtbot):  # noqa: F811
    e = wall(win)
    win.canvas.extend()
    click(qtbot, win, 500, 400)
    qtbot.keyClick(win.canvas, K.Key_Escape)
    assert len(e.points) == 2 and win.canvas.tool == "select" and win.doc.selection == {e.id}


# --- Tastatur und Menüs ---
def test_everything_by_keyboard(win, qtbot):  # noqa: F811
    e = house(win)
    key = lambda k, mod=Qt.KeyboardModifier.NoModifier: qtbot.keyClick(win.canvas, k, mod)
    key(K.Key_Return)
    assert win.doc.point == (-1, 0) and win.canvas.accessibleDescription() == "Punkt 1 von 4"
    key(K.Key_Return, SHIFT)
    assert win.doc.point == (-1, 3)
    key(K.Key_Right)
    assert e.points[3][0] > 200 and e.points[0] == (200, 200)
    win.doc.insert_point()
    assert win.doc.point == (-1, 4) and len(e.points) == 5
    key(K.Key_Escape)
    assert win.doc.point is None and win.doc.selection == {e.id}
    key(K.Key_Escape)
    assert not win.doc.selection


def test_context_menu_on_side_and_point(win, qtbot):  # noqa: F811
    e = house(win)
    names = lambda: {a.text(): a for a in win.context_menu().actions()}
    win.canvas.look(QPointF(win.canvas.to_win(300, 200)))
    names()["Punkt hier einfügen"].trigger()
    assert near(e.points[1], (300, 200))
    win.canvas.look(QPointF(win.canvas.to_win(600, 500)))
    names()["Punkt löschen"].trigger()
    assert (600, 500) not in e.points and len(e.points) == 4
    win.canvas.look(QPointF(win.canvas.to_win(320, 300)))
    assert not {"Punkt löschen", "Punkt hier einfügen"} & set(names())


def test_locked_and_trees_have_no_points(win, qtbot):  # noqa: F811
    e = house(win)
    win.doc.set_locked([e.id], True)
    win.doc.step_point()
    win.doc.insert_point()
    assert win.doc.point is None and e.points == BOX
    buttons = {b.text(): b for b in win.inspector.findChildren(QPushButton)}
    assert not buttons["Punkt einfügen"].isEnabled()
    win.canvas.place_tree(700, 600)
    assert win.doc.shape is None


def test_crowded_outline_shows_points_after_zooming_in(win):  # noqa: F811
    e = put(win, Obstacle(kind="wall", points=[(100 + i * 1.5, 100 + i % 2 * 9) for i in range(250)], closed=False))
    assert win.canvas._handles() == []
    win.canvas.zoom_at(6, win.canvas.to_win(*e.points[0]))
    assert win.canvas._handles()


@pytest.mark.parametrize("make", [house, wall], ids=["Gebäude", "Wand"])
def test_choosing_a_point_moves_nothing(win, qtbot, make):  # noqa: F811
    make(win)
    before = places(win)
    win.doc.set_point((-1, 1))
    assert not moved(before, places(win))
    win.doc.insert_point()
    assert not moved(before, places(win))
