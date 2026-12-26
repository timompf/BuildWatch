import pytest
from shapely.geometry import Point
from buildwatch import catalog, coverage, optics, products
from buildwatch.model import Settings, Sheet


def test_catalog_is_consistent():
    ps = products.all_products()
    assert len(ps) > 130
    assert len({p.name for p in ps}) == len(ps)
    for p in ps:
        assert p.type_key in catalog.TYPES and p.poe_class in products.POE_W, p
        assert p.focal[0] <= p.focal[1] and p.hfov[0] >= p.hfov[1], p
        assert (p.focal[0] == p.focal[1]) == (p.hfov[0] == p.hfov[1]), p
        assert p.sensor in optics.SENSORS, p
        # Axis: ein L im Zusatz steht für eingebaute Beleuchtung
        suffix = p.model.split(" ")[0].partition("-")[2]
        assert ("L" in suffix) == (p.ir != 0), p


def test_focal_and_angle_roughly_agree_with_the_sensor():
    """Fängt Zeilen, bei denen Brennweite und Winkel aus verschiedenen Spalten stammen."""
    for p in products.all_products():
        # M507x: so in der Tabelle, die Kamera nutzt nur einen Teil des Sensors
        if p.form in ("fisheye", "pano") or p.model.startswith("M507"):
            continue
        for f, a in zip(p.focal, p.hfov):
            if a < 3:  # im Datenblatt stark gerundet
                continue
            ideal = optics.hfov_from_focal(f, optics.SENSORS[p.sensor])
            assert 0.55 < ideal / a < 1.6, (p.name, f, a, round(ideal, 1))


def test_zoom_curve_hits_the_datasheet_values():
    z = (3.4, 9.8, 100, 32)
    assert optics.zoom_hfov(3.4, *z) == pytest.approx(100)
    assert optics.zoom_hfov(9.8, *z) == pytest.approx(32)
    mid = optics.zoom_hfov(6, *z)
    assert 32 < mid < 100
    assert optics.zoom_focal(mid, *z) == pytest.approx(6, abs=0.01)


def test_apply_keeps_position_and_limits_the_angle():
    d = catalog.create("cam_bullet", 5, 6)
    d.name, d.bearing, d.height = "K07", 33, 4.4
    products.apply(products.find("Axis P3285-LVE 10 mm"), d)
    assert (d.x, d.y, d.name, d.bearing, d.height) == (5, 6, "K07", 33, 4.4)
    assert (d.type, d.hfov, d.res_w) == ("cam_dome", 100, 1920)
    products.set_hfov(d, 150)
    assert d.hfov == 100
    products.set_hfov(d, 10)
    assert d.hfov == 32 and d.focal == pytest.approx(9.8, abs=0.02)


def test_search():
    assert {p.model for p in products.search("p3285 lve")} == {"P3285-LVE"}
    assert all(p.form == "ptz" for p in products.search("axis ptz"))
    assert products.search("gibtsnicht") == []


def test_multisensor_looks_in_all_directions():
    s = Sheet(width=2000, height=2000, m_per_px=0.1)
    d = products.create(products.find("Axis P3738-PLE"), 1000, 1000)
    c = coverage.compute(s, d, Settings())
    assert all(c.visible.contains(Point(100 + x, 100 + y)) for x, y in [(8, 0), (-8, 0), (0, 8), (0, -8)])
    assert sum(b.area for b in c.bands) == pytest.approx(c.visible.area, rel=1e-3)


def test_unknown_ir_does_not_limit_the_night_view():
    s = Sheet(width=2000, height=2000, m_per_px=0.1)
    d = products.create(products.find("Axis P3288-LVE"), 1000, 1000)
    assert d.ir_m is None
    c = coverage.compute(s, d, Settings(night=True))
    assert c.reach > 40
