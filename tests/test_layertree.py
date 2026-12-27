"""Baum der Ebenen in der rechten Spalte."""
import pytest
from PySide6.QtCore import QPoint, Qt

from buildwatch import layers
from test_racks import fill
from test_raster import moved, places
from test_ui import win, with_house, with_plan  # noqa: F401


def test_tree_is_sorted_like_the_house(win):
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    d = win.canvas.place_device("cam_bullet", 400, 400)
    win.side.setCurrentWidget(win.tree)
    assert [(n, t) for n, t, _ in win.tree.rows()] == [
        (0, "1. Etage"), (1, "Kameras und Schilder"), (2, d.name), (0, "Außen"), (1, "Gebäude"), (2, "Gebäude 1")]


def test_eye_and_lock_work_on_every_step(win):
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    win.side.setCurrentWidget(win.tree)
    win.tree.toggle("@/buildings", "locked")
    win.tree.toggle("@" + f.id, "hidden")
    assert s.locked == ["@/buildings"] and s.hidden == ["@" + f.id]
    win.tree.toggle("@/buildings", "locked", everywhere=True)
    assert s.locked == []


def test_selection_goes_both_ways(win):
    s = with_house(win)
    d = win.canvas.place_device("cam_bullet", 100, 400)
    win.side.setCurrentWidget(win.tree)
    win.tree.row(s.obstacles[0].id).setSelected(True)
    assert s.obstacles[0].id in win.doc.selection
    win.doc.select([d.id])
    assert win.tree.row(d.id).isSelected() and not win.tree.row(s.obstacles[0].id).isSelected()
    assert win.side.currentWidget() is win.tree


def test_values_do_not_rebuild_or_shift_the_tree(win):
    s = with_house(win)
    d = win.canvas.place_device("cam_bullet", 100, 400)
    win.side.setCurrentWidget(win.tree)
    it, spots = win.tree.row(d.id), places(win)  # places, moved aus test_raster
    d.bearing = 200
    win.doc.touch()
    assert win.tree.row(d.id) is it and not moved(spots, places(win))


def test_floors_are_added_by_height_and_can_be_moved(win):
    with_house(win)
    roof, cellar, first = (win.doc.add_floor(n, h, True) for n, h in (("Dach", 6), ("Keller", -2.6), ("1. Etage", 3)))
    names = lambda: [f.name for f in win.doc.sheet.floors]
    assert names() == ["Keller", "1. Etage", "Dach"]
    win.doc.move_floor(roof.id, -1)
    assert names() == ["Keller", "Dach", "1. Etage"]
    win.doc.sort_floors()
    assert names() == ["Keller", "1. Etage", "Dach"]


def test_search_rename_drop_and_isolate(win):
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    win.doc.set_floor("")
    d = win.canvas.place_device("cam_bullet", 100, 400)
    win.side.setCurrentWidget(win.tree)
    win.tree.rename(s.obstacles[0].id, "Scheune")
    win.tree.find("scheu")
    assert [t for n, t, _ in win.tree.rows() if n == 2] == ["Scheune"]
    win.tree.find("")
    win.tree.drop([d.id], f.id)
    assert d.floor == f.id and win.doc.floor == f.id
    win.tree.only(d.id)
    shown = layers.visible(s, "")
    assert [e.id for e in shown.elements()] == [d.id]


def test_locked_and_built_in_devices_cannot_be_dropped(win):
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    win.doc.set_floor("")
    ns, sw = win.canvas.place_device("rack", 100, 100), win.canvas.place_device("switch", 700, 100)
    win.doc.put_in_rack([sw], ns)
    win.tree.drop([sw.id], f.id)
    assert sw.floor == "" and sw.rack == ns.id
    win.doc.set_locked([ns.id], True)
    win.tree.drop([ns.id], f.id)
    assert ns.floor == ""


def test_contents_stand_below_their_rack(win):
    s = with_plan(win)
    ns, sw, nvr, ups, _ = fill(s)
    win.doc.put_in_rack([sw], ns)
    win.side.setCurrentWidget(win.tree)
    names = [(n, t) for n, t, _ in win.tree.rows()]
    assert names[names.index((1, "NS01")) + 1] == (2, "SW01") and (1, "NVR01") in names


def test_clicks_on_eye_lock_and_floor(win, qtbot):
    s = with_house(win)
    f = win.doc.add_floor("1. Etage", 3, True)
    win.side.setCurrentWidget(win.tree)
    view = win.tree.view

    def hit(key, column):
        r = view.visualRect(view.indexFromItem(win.tree.row(key), column))
        qtbot.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, r.center())
    b = s.obstacles[0].id
    hit(b, 2)
    assert s.hidden == [b] and not win.doc.selection
    hit(b, 2)
    hit(b, 3)
    assert s.hidden == [] and s.locked == [b]
    hit("@", 0)
    assert win.doc.floor == "" and win.side.currentWidget() is win.tree
    win.tree.toggle("@", "locked")
    hit(b, 3)  # die Stufe darüber hält die Sperre
    assert set(s.locked) == {b, "@"}


def test_show_everything_also_resets_the_quick_menu(win):
    s = with_house(win)
    win.side.setCurrentWidget(win.tree)
    assert not win.tree.all_btn.isEnabled()
    next(a for a in win.layers.actions() if a.text() == "Hindernisse").trigger()
    win.doc.set_hidden(["@/buildings"], True)
    assert win.tree.all_btn.isEnabled()
    win.tree.all_btn.click()
    assert win.canvas.opt.obstacles and s.hidden == [] and not win.tree.all_btn.isEnabled()


def test_reveal_moves_the_plan_only_when_needed(win):
    with_house(win)
    d = win.canvas.place_device("cam_bullet", 500, 400)
    at = QPoint(win.canvas.origin.toPoint())
    win.canvas.reveal(d.id)
    assert win.canvas.origin.toPoint() == at
    win.canvas.zoom_at(20)
    win.canvas.origin += QPoint(5000, 0)
    win.canvas.reveal(d.id)
    assert win.canvas.rect().contains(win.canvas.to_win(d.x, d.y).toPoint())


def test_only_this_keeps_the_rack_around_a_device(win):
    s = with_house(win)
    ns, sw = win.canvas.place_device("rack", 100, 100), win.canvas.place_device("switch", 200, 100)
    cam = win.canvas.place_device("cam_bullet", 300, 100)
    win.doc.put_in_rack([sw], ns)
    win.tree.only(sw.id)
    assert {d.id for d in layers.visible(s, "").devices} == {ns.id, sw.id} and cam.id in s.hidden
