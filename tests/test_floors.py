"""Mehrere Geschosse auf einem Plan."""
import json

import pytest
from shapely.geometry import Point, box

from buildwatch import catalog, coverage, floors
from buildwatch.model import Device, Floor, Obstacle, Project, Settings, Sheet, Zone

ST = Settings()


def house(**kw):
    """Gebäude 20 x 10 m bei (20, 20), 1 Pixel = 0,1 m, Innenraum und Balkon vor der Südseite."""
    s = Sheet(width=600, height=600, m_per_px=0.1, **kw)
    s.obstacles = [Obstacle(kind="building", points=[(200, 200), (400, 200), (400, 300), (200, 300)], height=6, closed=True, solid=True)]
    s.floors = [Floor("Innenraum EG", 0, True, "in"), Floor("Balkon", 3, False, "ba")]
    return s


def cam(s, x, y, floor="", **kw):
    d = catalog.create("cam_bullet", x, y)
    for k, v in {"floor": floor, "height": 2.5, "bearing": 90, "hfov": 90, "ir_m": 30.0, **kw}.items():
        setattr(d, k, v)
    s.devices.append(d)
    return d


def seen(s, d):
    return coverage.compute(s, d, ST).visible


def test_camera_inside_sees_the_room_and_nothing_outside():
    s = house()
    assert seen(s, cam(s, 250, 250)).is_empty  # auf „Außen“ ist das Gebäude ein Block
    v = seen(s, cam(s, 250, 250, "in"))
    assert v.area > 40 and box(20, 20, 40, 30).buffer(0.01).contains(v)


@pytest.mark.parametrize("y", [195, 200, 205])
def test_camera_on_the_outer_wall_looks_into_the_room(y):
    s = house()
    v = seen(s, cam(s, 300, y, "in", bearing=180))
    assert v.area > 20 and box(20, 20, 40, 30).buffer(0.01).contains(v)


def test_floors_do_not_disturb_each_other():
    s = house()
    d = cam(s, 100, 250)
    before = seen(s, d)
    s.obstacles += [Obstacle(points=[(150, 100), (150, 400)], height=9, floor="in"),
                    Obstacle(kind="building", points=[(140, 200), (160, 200), (160, 300)], height=9, closed=True, solid=True, floor="ba")]
    s.zones.append(Zone(kind="private", masked=True, points=[(100, 200), (200, 200), (200, 300), (100, 300)], floor="in"))
    assert seen(s, d).equals(before)


def test_inner_walls_block():
    s = house()
    d = cam(s, 250, 250, "in")
    s.obstacles.append(Obstacle(points=[(300, 200), (300, 300)], height=2.5, floor="in"))
    assert seen(s, d).bounds[2] <= 30.01


def test_balcony_is_limited_to_its_area_and_blocked_by_the_house():
    s = house()
    s.obstacles.append(Obstacle(kind="area", points=[(250, 295), (350, 295), (350, 320), (250, 320)], closed=True, floor="ba"))
    v = seen(s, cam(s, 252, 302, "ba", hfov=100))
    assert v.area > 5 and box(25, 29.5, 35, 32).buffer(0.01).contains(v)
    assert coverage.compute(s, s.devices[-1], ST).reach < 11


def test_roof_above_the_building_is_free():
    s = house()
    s.floors.append(Floor("Dach", 6, False, "da"))
    assert seen(s, cam(s, 250, 250, "da")).area > 40
    s.floors[-1].base = 3  # Terrasse im Gebäudeumriss ohne eigene Fläche
    v = seen(s, s.devices[-1])
    assert v.area > 40 and box(20, 20, 40, 30).buffer(0.01).contains(v)


def test_free_area_makes_a_courtyard():
    s = house()
    s.floors = []
    d = cam(s, 260, 250)
    assert floors.in_building(s, d)
    s.obstacles.append(Obstacle(kind="area", points=[(250, 220), (350, 220), (350, 280), (250, 280)], closed=True))
    v = seen(s, d)
    assert not floors.in_building(s, d)
    assert v.area > 20 and box(25, 22, 35, 28).buffer(0.01).contains(v)


def test_floor_plan_without_building():
    s = house()
    s.obstacles = []
    assert seen(s, cam(s, 250, 250, "in")).area > 40


def test_zones_count_cameras_of_their_floor_only():
    s = house()
    d = cam(s, 220, 250, "in")
    pts = [(260, 240), (280, 240), (280, 260), (260, 260)]
    s.zones = [Zone(points=pts, level=0, floor="in"), Zone(points=pts, level=0)]
    a, b = coverage.analyse_zones(s, {d.id: coverage.compute(s, d, ST)}, ST)
    assert a.ok and a.devices == [d.id] and b.share == 0 and not b.devices


def test_multi_head_camera_and_detector_inside():
    s = house()
    assert seen(s, cam(s, 300, 250, "in", heads=[0.0, 90.0, 180.0, 270.0])).area > 100
    assert seen(s, cam(s, 300, 250, "in", type="pir", range_m=30.0)).bounds[2] <= 40.01


def test_lamp_lights_its_own_floor_only():
    s = house()
    d = cam(s, 220, 250, "in", ir_m=2.0)
    lamp = cam(s, 300, 250, "", type="lamp", range_m=8.0, hfov=360)
    night = Settings(night=True)
    dark = coverage.compute(s, d, night).visible
    lamp.floor = "in"
    assert coverage.compute(s, d, night).visible.contains(Point(30, 25)) and not dark.contains(Point(30, 25))


def test_file_round_trip_and_old_files():
    s = house()
    cam(s, 250, 250, "in")
    again = Sheet.from_dict(json.loads(json.dumps(s.to_dict())))
    assert again.to_dict() == s.to_dict() and again.place(again.devices[0]) == "Plan, Innenraum EG"
    old = s.to_dict()
    del old["floors"], old["ground"]
    for k in ("devices", "obstacles"):
        for e in old[k]:
            del e["floor"]
    p = Project.from_dict({"sheets": [old]})
    assert p.sheets[0].devices[0].floor == "" and p.sheets[0].place(p.sheets[0].devices[0]) == "Plan"
    lost = s.to_dict()
    lost["floors"] = []
    assert Sheet.from_dict(lost).devices[0].floor == ""
