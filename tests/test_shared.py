"""Ein Element für mehrere Geschosse, und Menüs mit Haken, die offen bleiben."""
import json

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QCheckBox

from buildwatch import coverage, floors
from buildwatch.model import Floor, Note, Obstacle, Sheet, Zone, floors_of
from buildwatch.ui import render, report
from test_floors import ST, cam, house, seen, yard  # noqa: F401
from test_ui import win  # noqa: F401


def test_wall_blocks_on_every_floor_it_applies_to():
    s = house()
    s.floors.append(Floor("Innenraum OG", 3, True, "og"))
    a, b, c = (cam(s, 250, 250, f) for f in ("in", "og", "ba"))
    wide = seen(s, b).bounds[2]
    w = Obstacle(points=[(300, 200), (300, 300)], height=2.5, floor="in")
    s.obstacles.append(w)
    assert seen(s, a).bounds[2] <= 30.01 and seen(s, b).bounds[2] == wide
    w.also = ["og"]
    assert seen(s, a).bounds[2] <= 30.01 and seen(s, b).bounds[2] <= 30.01


def test_masked_area_and_free_area_apply_to_both():
    s = house()
    s.floors.append(Floor("Balkon 2", 6, False, "b2"))
    s.obstacles.append(Obstacle(kind="area", points=[(250, 295), (350, 295), (350, 320), (250, 320)], closed=True, floor="ba", also=["b2"]))
    v = seen(s, cam(s, 252, 302, "b2", hfov=100))
    assert 0 < v.area < 26
    s.zones.append(Zone(kind="private", masked=True, points=[(250, 290), (350, 290), (350, 330), (250, 330)], floor="ba", also=["b2"]))
    assert seen(s, s.devices[-1]).area < 0.5


def test_building_drawn_upstairs_and_also_on_the_ground_counts_once():
    s = house()
    b = Obstacle(kind="building", points=[(450, 200), (500, 200), (500, 300), (450, 300)], height=6, closed=True, solid=True, floor="ba", also=[""])
    s.obstacles.append(b)
    for f in ("", "ba"):
        assert sum(o.id == b.id for o in floors.scene(s, f).sheet.obstacles) == 1


def test_zone_is_rated_per_floor():
    s = house()
    d = cam(s, 220, 250, "in")
    s.zones = [Zone(name="Tür", points=[(260, 240), (280, 240), (280, 260), (260, 260)], level=0, floor="in", also=["ba"])]
    rs = coverage.analyse_zones(s, {d.id: coverage.compute(s, d, ST)}, ST)
    assert [(r.floor, r.ok) for r in rs] == [("in", True), ("ba", False)]
    assert [s.place(z, r.floor) for z, r in s.zone_pairs(rs)] == ["Plan, Innenraum EG", "Plan, Balkon"]
    assert s.place(s.zones[0]) == "Plan, Innenraum EG + Balkon"


def test_cut_building_counts_per_floor():
    s = yard(cut=["b1"])
    s.zones[0].floor, s.zones[0].also = "in", [""]
    assert {o.id for o, *_ in floors.buildings_in(s, s.zones[0])} == {"b1", "b2"}
    inside, outside = coverage.analyse_zones(s, {}, ST)
    assert inside.area == pytest.approx(600) and outside.area == pytest.approx(400)


def test_saved_and_cleaned():
    s = house()
    s.zones = [Zone(points=[(0, 0), (9, 0), (9, 9)], floor="in", also=["ba", "weg", "in", "ba", ""])]
    again = Sheet.from_dict(json.loads(json.dumps(s.to_dict())))
    assert floors_of(again.zones[0]) == ["in", "ba", ""]
    old = s.to_dict()
    del old["zones"][0]["also"]
    assert Sheet.from_dict(old).zones[0].also == []


@pytest.fixture
def plan(win):  # noqa: F811
    s = house()
    s.obstacles.append(Obstacle(kind="wall", points=[(300, 200), (300, 300)], floor="in", id="w"))
    s.zones = [Zone(name="Flur", points=[(210, 210), (290, 210), (290, 290), (210, 290)], level=0, floor="in", id="z")]
    s.notes = [Note(text="Fluchtweg", x=350, y=250, floor="in", id="n")]
    win.doc.add_sheet(s)
    win.resize(1300, 850)
    win.show()
    win.doc.commit()
    return win, win.doc.sheet


def boxes(win):
    return {b.text(): b for b in win.inspector.findChildren(QCheckBox) if b.text() in ("Außen", "Innenraum EG", "Balkon")}


@pytest.mark.parametrize("id_", ["w", "z", "n"])
def test_tick_in_the_properties(plan, qtbot, id_):
    win, s = plan
    e = s.find(id_)
    win.doc.select([id_])
    assert set(boxes(win)) == {"Außen", "Balkon"}
    boxes(win)["Balkon"].click()
    qtbot.waitUntil(lambda: e.also == ["ba"])
    win.doc.set_floor("ba")
    assert win.doc.selection == {id_}  # bleibt gewählt, dasselbe Element
    assert set(boxes(win)) == {"Außen", "Balkon"}
    boxes(win)["Balkon"].click()
    qtbot.waitUntil(lambda: e.also == [])
    assert win.doc.floor == "in" and win.doc.selection == {id_}
    win.doc.undo()
    assert win.doc.sheet.find(id_).also == ["ba"]


def test_ground_building_is_ticked_and_locked(plan):
    win, s = plan
    win.doc.select([s.obstacles[0].id])
    assert all(b.isChecked() and not b.isEnabled() for b in boxes(win).values())


def test_moving_copying_and_deleting_floors(plan, monkeypatch):
    win, s = plan
    w = s.find("w")
    w.also = ["ba"]
    win.doc.set_floor("ba")
    (copy,) = win.doc.duplicate([w], 5)
    assert floors_of(s.find(copy)) == ["in", "ba"]
    win.doc.move_to_floor([s.find(copy)], "ba")
    assert floors_of(s.find(copy)) == ["ba"]
    win.doc.remove_floor("in")
    assert floors_of(s.find("w")) == ["ba"] and not s.find("z")


def test_drawn_once_and_reported_per_floor(plan, monkeypatch, tmp_path):
    win, s = plan
    s.find("z").also = ["ba"]
    win.doc.touch()
    win.doc._analyse()
    names = []
    real = render.plate
    monkeypatch.setattr(render, "plate", lambda p, x, y, text, *a, **k: (names.append(text), real(p, x, y, text, *a, **k)))
    for floor, others in ((None, True), ("in", True), ("ba", True), ("ba", False), ("", True), ("", False)):
        names.clear()
        report.sheet_image(win.doc, s, render.Options(floor=floor, others=others))
        labels = [t for t in names if t.startswith("Flur")]
        assert len(labels) == (0 if (floor, others) == ("", False) else 1), (floor, others)
        if floor is None:
            assert labels[0].count("gedeckt") == 2 and "Balkon" in labels[0]
        elif floor:
            assert labels[0].count("gedeckt") == 1
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    import pypdfium2
    text = " ".join(pg.get_textpage().get_text_range() for pg in pypdfium2.PdfDocument(tmp_path / "a.pdf"))
    assert "Flur, Innenraum EG" in text and "Flur, Balkon" in text


def click(menu, text):
    a = next(a for a in menu.actions() if a.text() == text)
    from PySide6.QtTest import QTest
    at = menu.actionGeometry(a).center()
    QTest.mouseMove(menu, at)
    menu.setActiveAction(a)
    QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=at)
    return a


def test_menus_with_ticks_stay_open(plan):
    win, s = plan
    win.layers.popup(QPoint(50, 50))
    a = click(win.layers, "Kabel")
    assert win.layers.isVisible() and not a.isChecked() and not win.canvas.opt.cables
    click(win.layers, "Kabel")
    assert win.layers.isVisible() and win.canvas.opt.cables
    win.layers.close()
    win.levels.popup(QPoint(50, 50))
    click(win.levels, "Verfolgen")
    click(win.levels, "Umreißen")
    assert win.levels.isVisible() and win.doc.project.settings.hidden_levels == [40, 80]
    click(win.levels, "Alle einblenden")
    assert win.levels.isVisible() and win.doc.project.settings.hidden_levels == []
    assert all(a.isChecked() for a in win.levels.actions()[:7])
    from PySide6.QtTest import QTest
    win.levels.setActiveAction(win.levels.actions()[0])
    QTest.keyClick(win.levels, Qt.Key.Key_Space)
    assert win.levels.isVisible() and win.doc.project.settings.hidden_levels == [1500]
    win.levels.close()


def test_commands_still_close(plan):
    win, s = plan
    view = win.layers.parent() and next(a.menu() for a in win.menuBar().actions() if a.text() == "Ansicht")
    view.popup(QPoint(50, 50))
    click(view, "Nacht")
    assert view.isVisible() and win.doc.project.settings.night
    click(view, "Ganzen Plan zeigen")
    QApplication.processEvents()
    assert not view.isVisible()
