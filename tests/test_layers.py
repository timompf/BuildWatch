"""Ebenen: Reihenfolge, Sperren und Ausblenden."""
from buildwatch import floors, layers
from buildwatch.model import Note, Obstacle, Sheet, Zone
from test_floors import cam, house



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
