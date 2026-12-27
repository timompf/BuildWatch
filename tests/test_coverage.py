import math
import pytest
from shapely.geometry import GeometryCollection, LineString, Point, box
from buildwatch import catalog, coverage as c, products
from buildwatch.model import Obstacle, Settings, Sheet, Zone

S = Settings(norm="en")


def setup(mpp=0.1, **kw):
    """Kamera bei (50 m, 50 m), Blick nach rechts."""
    s = Sheet(width=1000, height=1000, m_per_px=mpp)
    d = catalog.create("cam_bullet", 500, 500)
    d.bearing, d.height = 90, 3.0
    for k, v in kw.items():
        setattr(d, k, v)
    s.devices.append(d)
    return s, d


def sees(cov, dx, dy=0.0):
    return cov.visible.contains(Point(50 + dx, 50 + dy))


def wall(s, x, h, kind="wall", half=30):
    s.obstacles.append(Obstacle(kind=kind, points=[(500 + x * 10, 500 - half * 10), (500 + x * 10, 500 + half * 10)], height=h))


def test_looks_in_bearing_direction():
    s, d = setup()
    cov = c.compute(s, d, S)
    assert sees(cov, 10) and not sees(cov, -10) and not sees(cov, 0, -10)
    d.bearing = 0
    assert sees(c.compute(s, d, S), 0, -10)


def test_without_scale_there_is_no_area():
    s, d = setup(mpp=None)
    assert c.compute(s, d, S) is None


def test_high_wall_blocks_everything_behind():
    s, d = setup()
    wall(s, 5, 3.0)
    cov = c.compute(s, d, S)
    assert sees(cov, 4.9) and not sees(cov, 5.1) and not sees(cov, 30)


def test_hedge_shadow_is_finite():
    s, d = setup(height=4.0)
    wall(s, 5, 2.0)  # 5 * (4-1,6)/(4-2) = 6 m
    cov = c.compute(s, d, S)
    assert sees(cov, 4.9) and not sees(cov, 5.5) and sees(cov, 6.2)


def test_obstacle_below_target_height_does_not_block():
    s, d = setup()
    wall(s, 5, 1.0)
    assert sees(c.compute(s, d, S), 6)


def test_low_camera_sees_over_edge_only_far_or_not():
    s, d = setup(height=1.0, tilt=0, tilt_auto=False)
    wall(s, 5, 1.3)  # Strahl zum Kopf steigt: Sperre ab d*(t-H)/(h-H) = 10 m
    cov = c.compute(s, d, S)
    assert sees(cov, 8) and not sees(cov, 12)


def test_camera_on_wall_line_sees_forward():
    s, d = setup()
    s.obstacles.append(Obstacle(points=[(500, 0), (500, 1000)], height=3))
    s.obstacles.append(Obstacle(points=[(501, 0), (501, 1000)], height=3))
    assert sees(c.compute(s, d, S), 10)


def test_camera_inside_detected_wall_sees_out_but_not_through_other_walls():
    s, d = setup()
    s.obstacles.append(Obstacle(points=[(497, 200), (503, 200), (503, 800), (497, 800)], closed=True, solid=True, height=3))
    wall(s, 8, 3)
    cov = c.compute(s, d, S)
    assert sees(cov, 5) and not sees(cov, 9)


def test_camera_in_closed_room_stays_in_room():
    s, d = setup()
    s.obstacles.append(Obstacle(points=[(450, 450), (560, 450), (560, 560), (450, 560)], closed=True, height=3))
    cov = c.compute(s, d, S)
    assert sees(cov, 5) and not sees(cov, 7)


def test_glass_is_clear_by_day_and_blocks_at_night():
    s, d = setup()
    wall(s, 5, 3, "glass")
    assert sees(c.compute(s, d, S), 8)
    assert not sees(c.compute(s, d, Settings(norm="en", night=True)), 8)


def test_night_limits_to_ir():
    s, d = setup(ir_m=10)
    assert sees(c.compute(s, d, S), 15)
    assert not sees(c.compute(s, d, Settings(norm="en", night=True)), 11)
    d.ir_m = 0
    assert c.compute(s, d, Settings(norm="en", night=True)).visible.is_empty


def test_bands_match_density():
    s, d = setup()  # 2688 px, 90°: 1344/d
    cov = c.compute(s, d, S)
    lv = [i for i, b in enumerate(cov.bands) if b.contains(Point(58, 50))]
    assert lv == [2]  # 8 m -> ~165 px/m: Erkennen
    assert sum(b.area for b in cov.bands) == pytest.approx(cov.visible.area, rel=1e-3)


def test_manual_range_beyond_quality_is_marked_weak():
    s, d = setup(range_m=70)
    cov = c.compute(s, d, S)
    assert cov.weak.contains(Point(115, 50))


def test_fisheye_covers_all_directions():
    s, d = setup()
    s.devices[0] = f = catalog.create("cam_fisheye", 500, 500)
    cov = c.compute(s, f, S)
    assert all(sees(cov, 3 * math.cos(a), 3 * math.sin(a)) for a in (0, 1.6, 3.1, 4.7))


def test_zones():
    s, d = setup()
    s.zones.append(Zone(name="vorn", points=[(560, 480), (580, 480), (580, 520), (560, 520)], level=2))
    s.zones.append(Zone(name="hinten", points=[(300, 480), (320, 480), (320, 520), (300, 520)]))
    s.zones.append(Zone(kind="private", name="Nachbar", points=[(600, 480), (620, 480), (620, 520), (600, 520)]))
    cov = {d.id: c.compute(s, d, S)}
    front, back, priv = c.analyse_zones(s, cov, S)
    assert front.share == pytest.approx(1, abs=1e-6) and front.ok
    assert back.share == 0 and not back.ok and back.gap.area == pytest.approx(8)
    assert not priv.ok and priv.devices == [d.id] and priv.area_seen == pytest.approx(8)
    s.zones[2].masked = True
    cov = {d.id: c.compute(s, d, S)}
    assert c.analyse_zones(s, cov, S)[2].ok
    assert not sees(cov[d.id], 11)


def test_self_crossing_zone_does_not_crash():
    s, d = setup()
    s.zones.append(Zone(points=[(560, 480), (580, 520), (580, 480), (560, 520)]))
    s.zones.append(Zone(points=[(560, 480), (580, 520)]))
    s.zones.append(Zone(kind="private", masked=True, points=[(560, 480), (580, 520), (580, 480), (560, 520)]))
    c.analyse_zones(s, {d.id: c.compute(s, d, S)}, S)


def test_ptz_has_swivel_area_and_pir_has_sector():
    s, d = setup()
    ptz = catalog.create("cam_ptz", 500, 500)
    assert c.compute(s, ptz, S).swivel.contains(Point(40, 50))
    pir = catalog.create("pir", 500, 500)
    pir.bearing = 90
    cov = c.compute(s, pir, S)
    assert sees(cov, 11) and not sees(cov, 13)
    assert c.compute(s, catalog.create("nvr", 5, 5), S) is None


def test_multi_head_camera_with_sliver_does_not_crash():
    """Ein hauchdünner Rest wird in GEOS zur Linie, daran scheiterte das Verrechnen der Köpfe."""
    s = Sheet(width=1000, height=1000, m_per_px=0.02)
    d = catalog.create("cam_multi", 491.5642772961701, 481.0093382910955)
    products.apply(products.find("Axis P3748-PLVE"), d)
    d.bearing, d.height = 45.53344606491694, 4
    s.devices.append(d)
    r, t = 496.66666666666663, 496.6666666666667
    s.obstacles = [Obstacle(kind="building", points=[(250, 470), (r, 470), (r, t), (250, t)], height=8, closed=True),
                   Obstacle(kind="wall", points=[(190, 750), (350, 380)], height=3),
                   Obstacle(kind="wall", points=[(140, 210), (920, 380)], height=8),
                   Obstacle(kind="wall", points=[(390, 30), (530, 350)], height=3)]
    cov = c.compute(s, d, Settings(norm="iec"))
    assert cov.visible.area > 1
    assert all(b.geom_type in ("Polygon", "MultiPolygon") for b in (cov.visible, cov.weak, *cov.bands))


def test_area_math_drops_lines():
    mixed = GeometryCollection([Point(0, 0).buffer(5), LineString([(0, 0), (9, 9)])])
    assert c.minus(c.EMPTY, c.solid(mixed)).is_empty
    assert c.solid(mixed).area == pytest.approx(Point(0, 0).buffer(5).area)
    assert c.common(box(0, 0, 1, 1), box(1, 0, 2, 1)).is_empty
