"""Was unter dem Mauszeiger liegt und wie es sich greifen lässt."""
import pytest

from buildwatch.model import Note, Obstacle, Zone
from test_layers import ring
from test_ui import click, drag, win, with_house  # noqa: F401


@pytest.fixture
def yard(win):
    s = with_house(win)  # Gebäude (300, 300) bis (600, 500)
    s.zones = [Zone(name="Tür", points=ring(400, 350, 80, 80)), Zone(name="Hof", points=ring(20, 20, 900, 700))]
    s.obstacles.append(Obstacle(kind="area", points=ring(50, 550, 100, 100), closed=True))
    win.doc.touch()
    return win, s


def test_the_smallest_area_wins(yard, qtbot):
    win, s = yard
    for at, want in (((440, 390), s.zones[0]), ((330, 330), s.obstacles[0]), ((100, 600), s.obstacles[1]), ((800, 100), s.zones[1])):
        click(qtbot, win, *at)
        assert win.doc.selected() == [want]


def test_clicking_again_goes_deeper(yard, qtbot):
    win, s = yard
    seen = []
    for _ in range(4):
        click(qtbot, win, 440, 390)
        seen.append(win.doc.selected()[0].id)
    assert seen == [s.zones[0].id, s.obstacles[0].id, s.zones[1].id, s.zones[0].id]


def test_double_click_does_not_go_deeper(yard, qtbot):
    win, s = yard
    d = win.canvas.place_device("nvr", 440, 390)
    win.doc.select([])
    click(qtbot, win, 440, 390, dbl=True)
    assert win.doc.selected() == [d]


def test_an_area_moves_only_when_selected(yard, qtbot):
    win, s = yard
    house, was = s.obstacles[0], list(s.obstacles[0].points)
    drag(qtbot, win, (350, 450), (410, 610))
    assert house.points == was
    click(qtbot, win, 330, 480)
    assert win.doc.selected() == [house]
    drag(qtbot, win, (330, 480), (350, 480))
    assert house.points[0][0] == pytest.approx(320, abs=3)


def test_locked_and_hidden_are_out_of_reach(yard):
    win, s = yard
    s.locked, s.hidden = ["@/buildings"], [s.zones[1].id]
    at = win.canvas.to_win(330, 330)
    assert win.canvas.hits(at) == [] and win.canvas.hits(at, locked=True) == [s.obstacles[0]]


def texts(menu):
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def test_menu_lists_what_lies_here_and_unlocks(yard):
    win, s = yard
    s.locked = ["@/buildings"]
    c = win.canvas
    c.look(c.to_win(440, 390))
    m = win.context_menu()
    sub = next(a.menu() for a in m.actions() if a.text() == "Hier auswählen")
    assert texts(sub) == ["Tür", "Hof"]
    sub.actions()[1].trigger()
    assert win.doc.selected() == [s.zones[1]]
    next(a for a in m.actions() if a.text() == "Gebäude 1 entsperren").trigger()
    assert s.locked == []


def test_bring_to_front_beats_size(yard, qtbot):
    win, s = yard
    win.doc.arrange([s.zones[1]], True)
    click(qtbot, win, 440, 390)
    assert win.doc.selected() == [s.zones[1]]
    win.doc.arrange([s.zones[1]], False)
    win.doc.arrange([s.zones[1]], False)
    assert s.order[s.zones[1].id] < 0


def test_text_is_picked_before_the_area_below(yard):
    win, s = yard
    s.notes.append(Note(text="Hinweis", x=440, y=390))
    assert win.canvas._hit(win.canvas.to_win(445, 395)) is s.notes[0]


def test_a_camera_above_the_selected_area_wins(win, qtbot):
    s = with_house(win)
    zone = Zone(points=[(50, 50), (300, 50), (300, 280), (50, 280)], name="Hof")
    s.zones.append(zone)
    cam = win.canvas.place_device("cam_bullet", 150, 150)
    win.doc.select([zone.id])
    win.canvas.look(win.canvas.to_win(150, 150))
    assert win.doc.selection == {cam.id}
    win.doc.select([zone.id])
    drag(qtbot, win, (150, 150), (200, 180))
    assert cam.x == pytest.approx(200, abs=3) and zone.points[0] == (50, 50)


def test_after_clicking_through_the_lower_one_moves(win, qtbot):
    s = with_house(win)
    zone = Zone(points=[(50, 50), (300, 50), (300, 280), (50, 280)], name="Hof")
    s.zones.append(zone)
    cam = win.canvas.place_device("cam_bullet", 150, 150)
    win.doc.select([])
    drag(qtbot, win, (150, 150), (150, 150))
    drag(qtbot, win, (150, 150), (150, 150))
    assert win.doc.selection == {zone.id}
    win.canvas.look(win.canvas.to_win(150, 150))
    assert win.doc.selection == {zone.id}
    drag(qtbot, win, (150, 150), (200, 150))
    assert cam.x == 150 and zone.points[0][0] == pytest.approx(100, abs=3)
