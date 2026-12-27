"""Ebenen: Reihenfolge, Sperren und Ausblenden."""
from buildwatch import floors, layers
from buildwatch.model import Note, Obstacle, Sheet, Zone
from buildwatch.ui import render, report
from test_floors import cam, house
from test_ui import win, with_house  # noqa: F401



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
