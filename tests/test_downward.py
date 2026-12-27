"""Kameras höherer Geschosse sehen auf tiefere."""
import pytest
from shapely.geometry import Point

from buildwatch import coverage, limits, products
from buildwatch.model import Floor, Obstacle, Settings, Zone
from buildwatch.ui import render, report
from test_floors import ST, cam, house
from test_ui import win  # noqa: F401

SLAB = [(250, 300), (350, 300), (350, 320), (250, 320)]  # Balkon 10 x 2 m vor der Südseite, Boden auf 3 m


def balcony(s, **kw):
    s.obstacles.append(Obstacle(kind="area", points=SLAB, closed=True, floor="ba"))
    return cam(s, 300, 319, "ba", **{"bearing": 180, "tilt_auto": False, "tilt": 45, **kw})


def down(s, d, floor="", st=ST):
    c = coverage.compute(s, d, st).below.get(floor)
    return c.visible if c else coverage.EMPTY


def test_balcony_camera_sees_the_yard_but_not_through_its_own_floor():
    s = house()
    d = balcony(s, hfov=90)
    v = down(s, d)
    assert v.area > 20 and v.contains(Point(30, 36))
    # Kamera 5,5 m hoch, Ziel 1,6 m: die Kante 0,1 m vor der Kamera verdeckt bis 0,1 * 3,9 / 2,5 m
    d.tilt = 90
    v = down(s, d)
    assert v.bounds[1] == pytest.approx(31.9 + 0.1 * 3.9 / 2.5, abs=0.02)


def test_same_view_as_a_camera_outside_at_the_same_height():
    s = house()
    up = cam(s, 300, 340, "ba", bearing=180, tilt_auto=False, tilt=30)
    out = cam(s, 300, 340, "", bearing=180, tilt_auto=False, tilt=30, height=5.5)
    a, b = down(s, up), coverage.compute(s, out, ST).visible
    assert a.area > 50 and a.symmetric_difference(b).area < 0.01


def test_parapet_hides_the_ground_close_by_and_a_yard_wall_what_is_behind_it():
    s = house()
    d = balcony(s, tilt=30)
    free = down(s, d)
    parapet = Obstacle(points=[(250, 320), (350, 320)], height=1.0, floor="ba")
    s.obstacles.append(parapet)
    d.y = 310  # 1 m hinter der Brüstung, Oberkante 4 m: Schatten bis 1 * 3,9 / 1,5 = 2,6 m
    v = down(s, d)
    assert v.bounds[1] == pytest.approx(31 + 2.6, abs=0.05)
    parapet.height = 3
    assert down(s, d).is_empty
    s.obstacles.remove(parapet)
    d.y = 319
    s.obstacles.append(Obstacle(points=[(100, 400), (500, 400)], height=2.5))  # Schatten von 8,1 bis 8,1 * 3,9 / 3 m
    v = down(s, d)
    assert free.contains(Point(30, 41)) and not v.contains(Point(30, 41)) and v.contains(Point(30, 43))


def test_other_building_blocks_by_its_height():
    s = house()
    d = balcony(s, tilt=20)
    shed = Obstacle(kind="building", points=[(280, 400), (320, 400), (320, 420), (280, 420)], height=3, closed=True, solid=True)
    s.obstacles.append(shed)
    v = down(s, d)
    assert not v.contains(Point(30, 41)) and not v.contains(Point(30, 43)) and v.contains(Point(30, 54))
    shed.height = 9
    assert not down(s, d).contains(Point(30, 54))


def test_roof_edge_and_the_balcony_below():
    s = house()
    s.floors.append(Floor("Dach", 6, False, "da"))
    s.obstacles.append(Obstacle(kind="area", points=SLAB, closed=True, floor="ba"))
    d = cam(s, 300, 290, "da", bearing=180, tilt_auto=False, tilt=50)
    v = coverage.compute(s, d, ST).below
    assert set(v) == {"", "ba"}
    assert v["ba"].visible.bounds[3] <= 32.01
    # Dachkante 1 m vor der Kamera (8,5 m hoch), Balkonboden bis 3 m Abstand
    assert v["ba"].visible.bounds[1] == pytest.approx(29 + 3.9 / 2.5, abs=0.05)
    assert v[""].visible.bounds[1] == pytest.approx(29 + 3 * 6.9 / 5.5, abs=0.05)


def test_loggia_inside_the_outline_looks_out():
    s = house()
    s.obstacles.append(Obstacle(kind="area", points=[(250, 270), (350, 270), (350, 300), (250, 300)], closed=True, floor="ba"))
    d = cam(s, 300, 295, "ba", bearing=180, tilt_auto=False, tilt=30)
    assert down(s, d).area > 20
    d.bearing = 0
    assert down(s, d).is_empty


def test_rooms_are_closed_and_nobody_looks_up():
    s = house()
    s.floors.append(Floor("Innenraum OG", 3, True, "og"))
    assert not coverage.compute(s, cam(s, 250, 250, "og"), ST).below
    assert not coverage.compute(s, cam(s, 300, 400), ST).below
    assert "in" not in coverage.compute(s, balcony(s), ST).below


def test_masks_several_heads_and_night():
    s = house()
    d = balcony(s, tilt=30)
    whole = down(s, d)
    s.zones = [Zone(kind="private", masked=True, points=[(250, 380), (350, 380), (350, 400), (250, 400)])]
    assert not down(s, d).intersects(Point(30, 39)) and whole.contains(Point(30, 39))
    s.zones = [Zone(kind="private", masked=True, points=[(200, 318), (400, 318), (400, 340), (200, 340)], floor="ba")]
    assert down(s, d).area < whole.area
    s.zones = []
    d.heads = [-90.0, 0.0, 90.0]
    assert down(s, d).area > whole.area
    d.ir_m = 8.0
    assert down(s, d, st=Settings(night=True)).distance(Point(30, 31.9)) < 8 and down(s, d, st=Settings(night=True)).area < whole.area


def test_zones_count_cameras_from_above():
    s = house()
    d = balcony(s, tilt=30)
    s.zones = [Zone(points=[(290, 370), (310, 370), (310, 390), (290, 390)], level=0),
               Zone(kind="private", points=[(290, 370), (310, 370), (310, 390), (290, 390)])]
    a, b = coverage.analyse_zones(s, {d.id: coverage.compute(s, d, ST)}, ST)
    assert a.ok and a.devices == [d.id] and not b.ok and b.devices == [d.id]


def test_drawn_and_listed(win, monkeypatch):  # noqa: F811
    s = house()
    d = balcony(s, tilt=30)
    d.name = "K09"
    drawn, names = [], []
    real, plate = render._coverage, render.plate
    monkeypatch.setattr(render, "_coverage", lambda p, e, cov, *a, **k: (drawn.append(cov), real(p, e, cov, *a, **k)))
    monkeypatch.setattr(render, "plate", lambda p, x, y, t, *a, **k: (names.append(t), plate(p, x, y, t, *a, **k)))
    cov = win.doc.coverages(s)[d.id]
    for floor, others, want in ((None, True, [cov.below[""], cov]), ("", False, [cov.below[""]]), ("ba", False, [cov]), ("in", False, [])):
        drawn.clear(), names.clear()
        report.sheet_image(win.doc, s, render.Options(floor=floor, others=others))
        assert [id(c) for c in drawn] == [id(c) for c in want], floor
        assert names.count("K09") == bool(want)
    s.obstacles = [o for o in s.obstacles if o.kind != "area"]  # ohne Boden nicht doppelt in der Übersicht
    drawn.clear()
    report.sheet_image(win.doc, s, render.Options())
    assert len(drawn) == 1 and drawn[0] is win.doc.coverages(s)[d.id].below[""]


def test_lists_name_the_reach_below_when_the_own_floor_is_out_of_sight():
    s = house()
    c = coverage.compute(s, balcony(s, tilt=30), ST)
    assert c.far == (c.below[""].reach if c.visible.is_empty else c.reach)
    s.devices[-1].tilt = 45
    c = coverage.compute(s, s.devices[-1], ST)
    c.visible = coverage.EMPTY
    assert c.far == c.below[""].reach > 1


@pytest.mark.parametrize("mount", ["", "decke", "wand"])
def test_datasheet_limits_hold_below_as_well(mount):
    """Neigung und senkrechter Winkel laut Datenblatt, Sicht nach unten und Höhe über Gelände ergeben dasselbe Bild."""
    s, seen = house(), 0
    for p in products.all_products():
        up, out = (products.create(p, 300, 340) for _ in range(2))
        for d in (up, out):
            d.bearing, d.mounting = 180, mount
        up.floor = "ba"
        s.devices = [up, out]
        c, lim = coverage.compute(s, up, ST), limits.tilt(up)
        if lim:
            assert lim[0] - 1e-6 <= c.tilt <= lim[1] + 1e-6, p.name
        out.height, out.tilt, out.tilt_auto = up.height + 3, c.tilt, False
        want, got = coverage.compute(s, out, ST), c.below.get("")
        if not got:
            assert want.visible.is_empty, p.name
            continue
        seen += 1
        assert got.tilt == c.tilt
        for a, b in ((got.visible, want.visible), (got.swivel, want.swivel)):
            assert a.symmetric_difference(b).area < 0.01, p.name
    assert seen > 100
