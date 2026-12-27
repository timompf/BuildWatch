import math

import pytest

from buildwatch import calc, catalog, coverage, hardware, products, store, signs
from buildwatch.model import Cable, Obstacle, Photo, Project, Revision, Sheet, Variant, Zone


def project():
    p = Project(sheets=[Sheet(width=1000, height=800, m_per_px=0.05, image=b"plan")])
    return p, p.sheets[0]


def add(s, kind, x=0, y=0, **kw):
    d = catalog.create(kind, x, y)
    d.name = kw.pop("name", kind)
    for k, v in kw.items():
        setattr(d, k, v)
    s.devices.append(d)
    return d


def test_new_projects_use_the_current_standard():
    st = Project().settings
    assert "2026" in catalog.NORMS[st.norm][0]
    assert [v.px_m for v in catalog.levels(st.norm)] == [20, 40, 80, 125, 250, 500, 1500]


def test_file_keeps_photos_variants_and_document_data(tmp_path):
    p, s = project()
    add(s, "cam_dome", accessories=["AXIS TP3005-E Wall Mount"], purpose="Einbruch")
    p.photos.append(Photo(image=b"foto", caption="Tor"))
    p.revisions.append(Revision("A", "01.01.2027", "Erstfassung"))
    p.variants.append(Variant(name="Klein", sheets=[Sheet(id=s.id), Sheet(id="nur-hier", image=b"zwei")]))
    p.docs = {"werte": {"a": [{"x": 1}]}}
    p.prices = {"AXIS TP3005-E Wall Mount": 80}
    f = tmp_path / "a.buildwatch"
    store.save(p, f)
    q = store.load(f)
    assert q.to_dict() == p.to_dict()
    assert q.photos[0].image == b"foto" and q.sheets[0].image == b"plan"
    assert [v.image for v in q.variants[0].sheets] == [b"plan", b"zwei"]


@pytest.mark.parametrize("bad", [{"docs": []}, {"prices": 3}, {"photos": [{"caption": 5}]}])
def test_broken_values_are_rejected(bad):
    with pytest.raises((ValueError, TypeError, AttributeError)):
        Project.from_dict({**Project().to_dict(), **bad})


def test_retention_per_camera_and_live_only():
    p, s = project()
    a = add(s, "cam_bullet", bitrate=8.0)
    b = add(s, "cam_bullet", bitrate=8.0, retention_days=10.0)
    p.settings.retention_days = 2
    assert calc.storage_tb(p, b) == pytest.approx(5 * calc.storage_tb(p, a))
    b.rec_mode = "live"
    assert calc.storage_tb(p, b) == 0


def test_switch_load_per_switch():
    p, s = project()
    one, two = add(s, "switch", poe_budget=20, ports=1), add(s, "switch", poe_budget=100)
    for port in (1, 1):
        add(s, "cam_bullet", switch=one.id, poe_w=12.0, port=port)
    x = calc.switch_load(p, one)
    assert x.poe_w == 24 and len(x.problems) == 3  # Budget, Anschlüsse, doppelt belegt
    assert not calc.switch_load(p, two).problems
    assert calc.summary(p).poe_ok  # die Gesamtsumme allein fällt nicht auf


@pytest.mark.parametrize("disks,raid,tb", [(4, "ohne", 16), (2, "RAID 1", 4), (4, "RAID 5", 12), (4, "RAID 6", 8), (4, "RAID 10", 8),
                                           (2, "RAID 5", 0), (1, "RAID 1", 0)])
def test_usable_storage(disks, raid, tb):
    assert calc.usable_tb(disks, 4, raid) == tb


def test_recorder_limits():
    p, s = project()
    r = hardware.apply(hardware.find("Axis S3008 Mk II 2 TB"), add(s, "nvr"))
    for _ in range(9):
        add(s, "cam_bullet", recorder=r.id, bitrate=20.0)
    text = " ".join(calc.recorder_load(p, r).problems)
    assert "9 Videokanäle" in text and "180 Mbit/s" in text and "TB nötig" in text


def test_ups_runtime_counts_poe_behind_the_switch():
    p, s = project()
    u = add(s, "ups", ups_wh=200.0)
    sw = add(s, "switch", ups=u.id, mains_w=10.0)
    assert calc.ups_minutes(p, u) == pytest.approx(200 * .9 / 10 * 60)
    add(s, "cam_bullet", switch=sw.id, poe_w=18.0)
    assert calc.ups_load_w(p, u) == pytest.approx(30)
    u.ups_min = 1000
    assert any("hält 360 min" in i.text for i in calc.check(p))


@pytest.mark.parametrize("bearing,north,text", [(90, 0, "morgens"), (270, 0, "abends"), (180, 0, "Winter"), (0, 0, ""), (0, 270, "morgens")])
def test_low_sun(bearing, north, text):
    s = Sheet(north=north)
    d = catalog.create("cam_tele", 0, 0)
    d.bearing = bearing
    got = calc.sun_hint(d, s)
    assert text in got if text else not got


def test_plate_shutter_matches_axis_table():
    # Axis-Whitepaper: 30 km/h bei 10° 9,7 ms, 130 km/h bei 20° 1,1 ms
    d = catalog.create("cam_tele", 0, 0)
    d.height, d.lpr_angle, d.lpr_speed = calc.PLATE_H, 10, 30
    assert calc.plate(Sheet(), d).shutter == pytest.approx(0.0097, rel=.03)
    d.lpr_angle, d.lpr_speed = 20, 130
    assert calc.plate(Sheet(), d).shutter == pytest.approx(0.0011, rel=.06)


def test_plate_width_and_angle():
    d = catalog.create("cam_tele", 0, 0)
    d.height, d.lpr_dist = 6.0, 5.0
    assert any("steil" in t for t in calc.plate(Sheet(), d).problems)
    d.height, d.lpr_dist = 2.0, 60.0
    assert any("px breit" in t for t in calc.plate(Sheet(), d).problems)


def test_cable_joins_devices_and_assigns_the_switch():
    p, s = project()
    cam, sw = add(s, "cam_dome", 100, 100), add(s, "switch", 500, 100)
    c = Cable(points=[(104, 100), (300, 200), (498, 101)])
    calc.attach_cable(s, c, 20)
    assert (c.start, c.end) == (cam.id, sw.id) and cam.switch == sw.id
    far = Cable(points=[(800, 700), (900, 700)])
    calc.attach_cable(s, far, 20)
    assert not far.start and not far.end


def test_bom_groups_and_prices():
    p, s = project()
    for _ in range(2):
        products.apply(products.find("Axis P3288-LVE"), add(s, "cam_dome", price=500.0, accessories=["AXIS TP3005-E Wall Mount"]))
    s.cables.append(Cable(points=[(0, 0), (100, 0)]))
    add(s, "lamp")
    p.prices = {"AXIS TP3005-E Wall Mount": 80}
    got = {x.name: (x.qty, x.total) for x in calc.bom(p)}
    assert got["Axis P3288-LVE"] == (2, 1000) and got["AXIS TP3005-E Wall Mount"] == (2, 160)
    assert got["Netzwerkkabel Cat 7"][0] == 6 and "Leuchte" not in got


def test_accessories_know_what_fits():
    acc = hardware.accessories("P3288-LVE")
    assert {"dabei", "empfohlen", "passt"} >= {a.fit for a in acc} and len(acc) > 20
    assert acc[0].fit == "dabei"
    models = {p.model for p in products.all_products()}
    assert all(hardware.accessories(m) for m in models)


def test_lamp_lets_a_camera_without_ir_see_at_night():
    p, s = project()
    d = add(s, "cam_bullet", 200, 400, ir_m=0.0, bearing=90.0, tilt_auto=True)
    p.settings.night = True
    assert coverage.compute(s, d, p.settings).visible.is_empty
    add(s, "lamp", 400, 400, range_m=5.0)
    c = coverage.compute(s, d, p.settings)
    assert 5 < c.visible.area < math.pi * 25 + .1
    assert c.reach == pytest.approx(15, abs=1.5)
    d.ir_m = 6.0
    assert coverage.compute(s, d, p.settings).visible.area > c.visible.area


def test_check_names_missing_duties_and_clears():
    p, s = project()
    d = add(s, "cam_bullet", name="K01", bearing=0.0)
    must = [i.text for i in calc.check(p) if i.must]
    assert len(must) == 4 and sum(t.startswith("K01") for t in must) == 3
    p.docs["werte"] = {"schild.nutzung": signs.FIRMA}
    d.purpose, d.area, d.goal, d.goal_dist = "Einbruch", "Hof", 125, 8
    assert not [i for i in calc.check(p) if i.must]
    d.goal_dist = 40
    d.retention_days, d.audio = 10.0, True
    text = " ".join(i.text for i in calc.check(p) if i.must)
    assert "px/m, gefordert" in text and "72 Stunden" in text and "Tonaufnahme" in text


def test_variant_comparison():
    p, s = project()
    add(s, "cam_bullet", price=100.0)
    facts = dict(calc.variant_facts(p, [s], [(Zone(), type("R", (), {"ok": True}))]))
    assert facts["Kameras"] == "1" and facts["Zonen erfüllt"] == "1 von 1" and facts["Material"] == "100,00 €"
