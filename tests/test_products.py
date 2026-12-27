import math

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
    d.ir_m = None
    c = coverage.compute(s, d, Settings(night=True))
    assert c.reach > 40


def test_search_by_keyword():
    s = products.search
    assert s("4K") and all(p.res == (3840, 2160) for p in s("4K"))
    assert s("8 MP dome") == s("8mp Kuppel") and all(p.form == "dome" for p in s("8 MP dome"))
    assert all(p.outdoor for p in s("außen")) and s("außen") == s("Aussen") == s("OUTDOOR")
    assert all(not p.outdoor for p in s("innen"))
    assert len(s("außen")) + len(s("innen")) == len(products.all_products())
    assert all(p.ir != 0 for p in s("Infrarot")) and len(s("ir")) + len(s("ohne IR")) == len(products.all_products())
    assert {p.form for p in s("Fischauge")} == {"fisheye"}
    assert {p.form for p in s("schwenkbar")} == {"ptz"}
    assert all(p.heads > 1 for p in s("Multisensor"))
    assert all(p.hfov[0] >= 100 for p in s("Weitwinkel")) and all(p.hfov[1] <= 35 for p in s("Tele"))
    assert all(p.res == (1920, 1080) for p in s("1920 x 1080")) and s("1920 x 1080")
    assert all(p.poe_class == 4 for p in s("PoE Klasse 4"))
    assert all(round(p.res[0] * p.res[1] / 1e6) == 2 for p in s("2 MP"))
    assert all("V" in p.model.split("-")[-1] or p.traits.ik >= 10 for p in s("Vandalismus"))
    both = s("außen 4k ir bullet")
    assert both and all(p.outdoor and p.ir != 0 and p.res[0] == 3840 and p.form == "bullet" for p in both)


def test_traits_cover_every_product():
    for p in products.all_products():
        assert p.traits.temp and p.traits.temp[0] < p.traits.temp[1], p.name
        assert p.traits.mic in ("ja", "optional", "akustik", "-") and p.traits.remote in ("ptrz", "ptr", "pt", "-")
        assert p.traits.ip or not p.outdoor, p.name
    assert products.find("Axis Q3628-VE").traits.remote == "ptrz"
    assert products.find("Axis P1518-LE 29 mm").traits.remote == "pt"
    assert products.find("Axis P1518-LE 6 mm").traits.remote == "-"


def test_search_by_trait():
    s = products.search
    names = lambda t: {p.model for p in s(t)}
    assert names("PTRZ") == {"Q3628-VE", "Q3626-VE", "P3408-VE", "P3407-VE", "P3748-PLVE", "P3747-PLVE", "Q4809-PVE", "Q3839-PVE", "Q3839-SPVE"}
    assert all(p.form == "ptz" for p in s("PTZ"))
    assert "P3288-LVE" not in names("Mikrofon") | names("ohne Mikrofon")  # Akustiksensor
    assert "Q9227-SLV" in names("Mikrofon") and "P3275-LVE" in names("Mikrofon") & names("ohne Mikrofon")
    assert all(p.traits.ik >= 10 for p in s("IK10")) and names("IK 10") == names("ik10")
    assert all(p.traits.temp[0] <= -40 for p in s("frostfest"))
    assert "Q1800-LE-3" in names("Nummernschild") and names("Radar") == {"Q1656-DLE", "Q1686-DLE"}
    assert names("Edelstahl") == {"P3268-SLVE", "Q3538-SLVE", "Q3839-SPVE", "Q9227-SLV"}


def test_search_limits():
    s = products.search
    assert s("", min_mp=8) and all(p.megapixels >= 8 for p in s("", min_mp=8))
    assert s("", min_ir=40) and all(p.ir >= 40 for p in s("", min_ir=40))
    assert s("", max_poe=3) and all(p.poe_class <= 3 for p in s("", max_poe=3))


def test_aim_finds_widest_angle_for_all_zones():
    p = products.find("Axis Q1728-LE 13 mm")  # 3840 Pixel, 108 bis 49°
    assert products.aim(p) == 108
    assert products.aim(p, (60, 90)) == 90 and products.aim(p, (90, 60)) == 90  # Reihenfolge egal
    assert products.aim(p, (110, 0)) is None and products.aim(p, (0, 40)) is None
    tele = products.reach(p, 500)
    slant = 3840 / (2 * math.tan(math.radians(24.5))) / 500
    assert abs(tele - math.sqrt(slant**2 - 1.4**2)) < 1e-6  # Montagehöhe 3 m, Zielhöhe 1,6 m
    assert products.aim(p, zones={500: tele * 1.01}) is None
    a = products.aim(p, zones={500: 6, 80: 10})
    assert 49 < a < 108 and products.reach(p, 500, a) >= 6 > products.reach(p, 500, a + 0.2)
    assert products.aim(p, (100, 0), {500: 6}) is None  # weit und zugleich so fern geht nicht


def test_search_by_angle_and_zone():
    n = len(products.all_products())
    assert len(products.search("", angle=(0, 0), zones={})) == n
    wide = products.search("", angle=(100, 0))
    assert 0 < len(wide) < n and all(p.hfov[0] >= 100 for p in wide)
    far = products.search("", zones={250: 40})
    assert 0 < len(far) < n and all(products.reach(p, 250) >= 40 for p in far)
    assert {p.name for p in products.search("", angle=(60, 0), zones={250: 40})} < {p.name for p in far}


def test_lines_and_series():
    s = products.search
    assert all(p.line in products.LINES and p.model.startswith(p.series) and p.series[1:].isdigit() for p in products.all_products())
    assert s("P-Serie") == s("p serie") == s("P-Linie") == [p for p in products.all_products() if p.line == "P"]
    assert s("P32-Serie") == s("p32 serie") == [p for p in products.all_products() if p.series == "P32"]
    assert {p.line for p in s("günstig")} == {"M"}


def test_planned_type_only_without_a_catalog_model():
    dome, other, ptz = (catalog.create(k, 0, 0) for k in ("cam_dome", "cam_dome", "cam_ptz"))
    assert products.planned_type([dome]) == products.planned_type([dome, other]) == "cam_dome"
    assert products.planned_type([dome, ptz]) == products.planned_type([]) == ""
    dome.product = "Dome Eingang"  # Freitext ist kein Modell
    assert products.planned_type([dome]) == "cam_dome"
    products.apply(products.find("Axis P3285-LVE 10 mm"), other)
    assert products.planned_type([other]) == products.planned_type([dome, other]) == ""
    assert products.planned_type([catalog.create("switch", 0, 0)]) == ""


def test_every_camera_type_has_a_suggestion_except_the_door_station():
    cams = {k for k, t in catalog.TYPES.items() if t.coverage == "camera"}
    assert cams - set(products.SUGGEST) == {"cam_door"}
    for key, state in products.SUGGEST.items():
        hits = [p for p in products.search(" ".join(state.get("chips", []))) if p.form in state.get("forms", [p.form])]
        assert hits, key
    assert products.SUGGEST["cam_dome"] == {"forms": ["dome"]}
    assert products.SUGGEST["cam_tele"] == {"chips": ["tele"]}
