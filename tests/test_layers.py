"""Ebenen: Reihenfolge, Sperren und Ausblenden."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox

from buildwatch import floors, layers
from buildwatch.model import Note, Obstacle, Sheet, Zone
from buildwatch.ui import render, report
from test_floors import cam, house
from test_ui import drag, win, with_house  # noqa: F401



def ring(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def test_every_element_has_a_layer():
    s = house()
    assert layers.of(s.obstacles[0]) == "buildings" and layers.of(cam(s, 1, 1)) == "video"
    assert layers.of(Zone(kind="private")) == "private" and layers.of(Note(numbered=True)) == "notes"
    assert [k for k, _ in layers.LAYERS][-1] == "buildings"


def test_small_areas_lie_on_top_until_moved_by_hand():
    s = Sheet(width=900, height=700)
    small, big = Zone(points=ring(10, 10, 20, 20)), Zone(points=ring(0, 0, 500, 500))
    s.zones = [small, big]
    assert layers.stacked(s, s.zones) == [big, small]
    s.order = {big.id: 1}
    assert layers.stacked(s, s.zones) == [small, big]


def test_hidden_floor_keeps_shared_elements_elsewhere():
    s = house()
    w = Obstacle(points=[(0, 0), (9, 9)], floor="in", also=["ba"])
    s.obstacles.append(w)
    s.hidden = ["@in"]
    got = layers.visible(s, "")
    assert [(o.floor, o.also) for o in got.obstacles if o.id == w.id] == [("ba", [])] and w.floor == "in"
    assert any(o.id == w.id and o.floor == "in" for o in layers.visible(s, "in").obstacles)
    s.hidden = ["@/buildings"]
    assert not [o for o in layers.visible(s, "").obstacles if o.kind == "building"]


def test_keys_survive_saving_and_are_pruned():
    s = house()
    d = cam(s, 1, 1, "in")
    s.locked, s.hidden, s.order = [d.id, "@in/walls", "@in"], ["weg", "@nix", "@in/quatsch"], {"weg": 2, d.id: 1}
    t = Sheet.from_dict(s.to_dict())
    assert t.locked == [d.id, "@in/walls", "@in"] and t.hidden == [] and t.order == {d.id: 1}
    assert layers.is_locked(t, t.devices[0])
    t.remove({d.id})
    assert t.locked == ["@in/walls", "@in"] and t.order == {}


def test_buildings_can_have_a_name():
    s = house()
    s.obstacles[0].name = "Scheune"
    z = Zone(points=ring(150, 150, 300, 300))
    assert floors.buildings_in(s, z)[0][1] == "Scheune"


def pixel(win, s, x, y, **opt):
    img = report.sheet_image(win.doc, s, render.Options(labels=False, gaps=False, **opt), 1000)
    return img.pixelColor(int(x), int(y)).getRgb()[:3]


def test_zone_is_drawn_above_the_building(win):
    s = with_house(win)
    before = pixel(win, s, 450, 400)
    s.zones.append(Zone(points=ring(400, 350, 100, 100), level=6))
    r, g, b = pixel(win, s, 400, 400)  # Rand der Zone
    assert (r, g, b) == (194, 43, 75) and pixel(win, s, 450, 400) != before


def test_hidden_is_left_out_of_pictures_but_not_of_documents(win):
    s = with_house(win)
    inside = pixel(win, s, 450, 400)
    s.hidden = ["@/buildings"]
    assert pixel(win, s, 450, 400) == (255, 255, 255)
    assert pixel(win, s, 450, 400, hidden=False) == inside


def test_hidden_camera_still_covers_its_zone(win):
    s = with_house(win)
    d = win.canvas.place_device("cam_bullet", 100, 400)
    s.zones.append(Zone(points=ring(150, 380, 60, 40), level=0))
    share = win.doc.analyse(s)[0].share
    s.hidden = [d.id]
    assert share > 0 and win.doc.analyse(s)[0].share == share


def test_locked_elements_stay_put(win, qtbot):
    s = with_house(win)
    a, b = win.canvas.place_device("nvr", 100, 100), win.canvas.place_device("nvr", 200, 100)
    told = []
    win.doc.told.connect(told.append)
    win.doc.set_locked([a.id], True)
    win.doc.select([a.id, b.id])
    qtbot.keyClick(win.canvas, Qt.Key.Key_Right)
    assert a.x == 100 and b.x > 200
    win.delete()
    assert s.devices == [a] and a.name in told[-1]
    win.doc.undo()
    assert len(win.doc.sheet.devices) == 2


def test_select_all_skips_locked_and_hidden(win):
    s = with_house(win)
    a, b = win.canvas.place_device("nvr", 100, 100), win.canvas.place_device("nvr", 200, 100)
    win.doc.set_locked(["@/buildings"], True)
    win.doc.set_hidden([b.id], True)
    win.select_all()
    assert win.doc.selection == {a.id}
    win.doc.show_all()
    win.doc.unlock_all()
    win.select_all()
    assert len(win.doc.selection) == 3 and not s.hidden and not s.locked


def test_drag_frame_and_handles_leave_locked_alone(win, qtbot):
    s = with_house(win)
    a, b = win.canvas.place_device("cam_bullet", 100, 100), win.canvas.place_device("nvr", 200, 100)
    win.doc.set_locked([a.id], True)
    win.doc.select([a.id])
    assert win.canvas._handles() == []
    win.doc.select([a.id, b.id])
    drag(qtbot, win, (200, 100), (240, 100))
    assert a.x == 100 and b.x == pytest.approx(240, abs=3)
    win.doc.select([])
    drag(qtbot, win, (40, 40), (280, 180))
    assert win.doc.selection == {b.id}
    win.doc.select([a.id])
    boxes = [w for w in win.inspector.findChildren(QComboBox) if w.accessibleName() == "Geschoss"]
    assert boxes and not boxes[0].isEnabled()


def test_a_floor_with_locked_elements_is_not_deleted(win):
    from buildwatch.ui import floorbar
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    win.canvas.place_device("nvr", 400, 400)
    win.doc.set_locked(["@" + f.id], True)
    floorbar.remove(win, win.doc, f.id)
    assert s.floors == [f] and len(s.devices) == 1


def test_drawing_on_a_hidden_layer_shows_it_again(win):
    s = with_house(win)
    win.doc.set_hidden(["@/video", "@/zones"], True)
    d = win.canvas.place_device("cam_bullet", 100, 100)
    assert s.hidden == ["@/zones"] and layers.visible(s, "").devices == [d]


def test_page_keys_change_the_floor(win, qtbot):
    with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    qtbot.keyClick(win.canvas, Qt.Key.Key_PageDown)
    assert win.doc.floor == ""
    qtbot.keyClick(win.canvas, Qt.Key.Key_PageUp)
    qtbot.keyClick(win.canvas, Qt.Key.Key_PageUp)
    assert win.doc.floor == f.id


def test_locked_content_keeps_its_rack(win, monkeypatch):
    s = with_house(win)
    ns, sw = win.canvas.place_device("rack", 100, 100), win.canvas.place_device("switch", 200, 100)
    win.doc.put_in_rack([sw], ns)
    win.doc.set_locked([sw.id], True)
    told = []
    win.doc.told.connect(told.append)
    monkeypatch.setattr(win.inspector, "_ask_contents", lambda inside: False)
    win.doc.select([ns.id])
    win.inspector.delete()
    assert {ns.id, sw.id} <= {d.id for d in s.devices} and sw.name in told[-1]
    win.doc.take_out([sw])
    assert sw.rack == ns.id


def test_locked_device_does_not_move_into_a_rack(win):
    with_house(win)
    ns, sw = win.canvas.place_device("rack", 100, 100), win.canvas.place_device("switch", 200, 100)
    win.doc.set_locked([sw.id], True)
    win.doc.put_in_rack([sw], ns)
    assert not sw.rack and sw.x == 200


def test_drawing_on_a_locked_layer_says_so(win):
    with_house(win)
    win.doc.set_locked([layers.key("", "video")], True)
    told = []
    win.doc.told.connect(told.append)
    win.canvas.place_device("cam_bullet", 100, 100)
    assert told and "gesperrt" in told[-1]


def test_lock_key_frees_what_the_layer_locks(win):
    s = with_house(win)
    d = win.canvas.place_device("cam_bullet", 100, 100)
    win.doc.set_locked([layers.key("", "video")], True)
    win.doc.select([d.id])
    win._mark_selection("locked")
    assert not s.locked


def test_hidden_camera_has_no_handles(win):
    with_house(win)
    d = win.canvas.place_device("cam_bullet", 100, 100)
    win.doc.select([d.id])
    assert win.canvas._handles()
    win.doc.set_hidden([d.id], True)
    win.doc.select([d.id])
    assert win.canvas._handles() == []


def test_page_keys_follow_the_height(win, qtbot):
    with_house(win)
    up, down = win.doc.add_floor("1. Etage", 3, True), win.doc.add_floor("Keller", -3, True)
    win.doc.set_floor("")
    qtbot.keyClick(win.canvas, Qt.Key.Key_PageUp)
    assert win.doc.floor == up.id
    qtbot.keyClick(win.canvas, Qt.Key.Key_PageDown)
    qtbot.keyClick(win.canvas, Qt.Key.Key_PageDown)
    assert win.doc.floor == down.id
