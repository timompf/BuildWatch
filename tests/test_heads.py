"""Kameras mit mehreren Sensoren: jeder für sich einstellbar, soweit das Modell es kann."""
from dataclasses import replace

import pytest
from PySide6.QtCore import QPoint, Qt

from buildwatch import calc, catalog, coverage, heads, limits, products, store
from buildwatch.docs import auto
from buildwatch.heads import Head
from buildwatch.model import Device, Project, Settings, Sheet
from buildwatch.ui import report
from buildwatch.ui.widgets import Fold, Spin
from test_ui import win  # noqa: F401

MULTI = [p for p in products.all_products() if p.heads > 1]
make = lambda name: products.create(products.find("Axis " + name), 2000, 2000)
plan = lambda d: Sheet(name="Plan", width=4000, height=4000, m_per_px=0.05, devices=[d])
cover = lambda d: coverage.compute(plan(d), d, Settings())


def test_every_multi_sensor_model_says_what_moves_alone():
    assert len(MULTI) == 8
    for p in MULTI:
        assert p.solo == {"zoom", "richtung", "neigung"} and len(p.home) == p.heads, p.name
        d = products.create(p, 0, 0)
        assert not limits.head_locks(d) and not heads.mixed(d) and not limits.deviations(d)
        assert any("einzeln einstellbar" in a[1] for a in limits.abilities(p))


def test_a_model_without_proof_stays_locked(monkeypatch):
    d = make("P3738-PLE")
    p = products.find(d.product)
    monkeypatch.setattr(products, "find", lambda _: replace(p, solo=frozenset()))
    assert set(limits.head_locks(d)) == {"bearing", "hfov", "focal", "tilt", "tilt_auto"}
    d.head_hfov = [100.0, 50.0, 100.0, 100.0]
    assert any("gemeinsam" in t for t in limits.deviations(d))
    limits.clamp(d)
    assert d.head_hfov == []


def test_one_sensor_zooms_and_the_others_stay():
    d = make("P3738-PLE")
    before = cover(d)
    Head(d, 1).hfov = 40
    assert d.head_hfov == [108.0, 40, 108.0, 108.0] and d.hfov == 108
    assert Head(d, 1).focal == pytest.approx(8.1, abs=0.05) and Head(d, 0).focal == pytest.approx(3.2)
    after = cover(d)
    assert after.heads[0].visible.equals(before.heads[0].visible)
    assert after.heads[1].visible.area != pytest.approx(before.heads[1].visible.area)


def test_zoom_stops_at_the_lens():
    d = make("P3738-PLE")
    Head(d, 2).hfov = 5
    assert Head(d, 2).hfov == 40
    Head(d, 2).focal = 1
    assert d.head_hfov == [] and d.hfov == 108


def test_equal_values_become_common_again():
    d = make("P4705-PLVE")
    Head(d, 0).tilt_auto = False
    Head(d, 0).tilt = 50
    assert d.head_tilt == [50, None] and not d.tilt_auto and d.tilt == 50
    Head(d, 1).tilt = 50
    assert d.head_tilt == [] and not d.tilt_auto and d.tilt == 50


@pytest.mark.parametrize("want, got", [(90, 90), (170, 170), (0, 0), (200, 180), (300, 0), (350, 0)])
def test_p37_ple_sensor_turns_ninety_degrees_to_each_side(want, got):
    d = make("P3738-PLE")
    d.bearing = 0.0
    Head(d, 1).bearing = want
    assert Head(d, 1).bearing == got and not limits.deviations(d)


def test_heads_on_the_rail_cannot_pass_each_other():
    d = make("P3738-PLE")
    d.bearing = 0.0
    Head(d, 1).bearing = 130
    Head(d, 2).bearing = 95
    assert d.heads == [0.0, 130.0, 130.0, 270.0]
    d.heads = [0.0, 150.0, 120.0, 270.0]
    assert limits.deviations(d)
    limits.clamp(d)
    assert d.heads == [0.0, 150.0, 150.0, 270.0] and not limits.deviations(d)
    d.heads = [80.0, 90.0, 180.0, 270.0]
    Head(d, 0).bearing = 350
    Head(d, 3).bearing = 20
    assert d.heads[0] == 350 and d.heads[3] == 350 and not limits.deviations(d)


def test_motorised_and_twin_ceiling_sensors_reach_every_direction():
    for name in ("P3748-PLVE", "P4708-PLVE"):
        d = make(name)
        for a in range(0, 360, 30):
            Head(d, 0).bearing = a
            assert Head(d, 0).bearing == a and not limits.deviations(d)


def test_twin_on_the_wall_never_looks_into_the_wall():
    d = make("P4708-PLVE")
    d.mounting, d.bearing = "wand", 0.0
    limits.clamp(d)
    h = Head(d, 1)
    h.tilt_auto = False
    h.bearing = 170
    assert h.bearing == 75 and limits.tilt(h.view) == pytest.approx((0, 0), abs=0.1)
    h.bearing, h.tilt = 60, 89
    assert 55 < h.tilt < 60  # cos 75° / cos 60°
    h.bearing, h.tilt = 0, 89
    assert h.tilt == 75 and not limits.deviations(d)


@pytest.mark.parametrize("name, lo", [("P3748-PLVE", 23), ("P3738-PLE", 25)])
def test_no_sensor_looks_flatter_than_its_housing_allows(name, lo):
    d = make(name)
    h = Head(d, 3)
    h.tilt_auto = False
    h.tilt = 5
    assert h.tilt == lo and d.head_tilt[:3] == [None] * 3
    h.hfov = 41
    h.tilt_auto = True
    cov = cover(d)
    assert cov.heads[3].tilt == pytest.approx(lo) and limits.tilt_stops(h.view, cov.heads[3].tilt, cov.heads[3].reach, 1.6)


def test_old_file_with_impossible_direction_is_reported_then_adapted():
    d = make("P3738-PLE")
    d.heads = [0.0, 10.0, 20.0, 270.0]
    assert [t for t in limits.deviations(d) if "Sensor 3" in t] and heads.mixed(d)
    assert any("kann das nicht" in i.text for i in calc.check(Project(sheets=[plan(d)])))
    Head(d, 1).hfov = 60
    limits.conform(d)
    assert d.heads == [0.0, 10.0, 90.0, 270.0] and d.head_hfov[1] == 60 and not limits.deviations(d)


def test_file_keeps_settings_and_older_files_open(tmp_path):
    d = make("P3748-PLVE")
    Head(d, 2).hfov = 50
    Head(d, 1).tilt_auto = False
    Head(d, 1).tilt = 60
    store.save(Project(sheets=[plan(d)]), tmp_path / "a.buildwatch")
    again = store.load(tmp_path / "a.buildwatch").sheets[0].devices[0]
    assert again == d and again.head_tilt == [None, 60, None, None]
    old = {k: v for k, v in d.to_dict().items() if k not in ("head_hfov", "head_tilt")}
    assert not heads.mixed(Device.from_dict(old))
    assert Device.from_dict({**old, "head_hfov": [50.0], "head_tilt": [1.0]}).head_hfov == []


def test_changing_the_model_keeps_directions_only_where_possible():
    d = make("P3748-PLVE")
    d.bearing = 0.0
    Head(d, 1).bearing = 20
    Head(d, 2).bearing = 20
    products.apply(products.find("Axis P3738-PLE"), d)
    limits.clamp(d)
    assert d.heads == [0.0, 20.0, 90.0, 270.0] and not limits.deviations(d)
    products.apply(products.find("Axis P4708-PLVE"), d)
    assert d.heads == [-45.0, 45.0]
    products.apply(products.search("P3288-LVE")[0], d)
    assert d.heads == [0.0]


def test_lists_and_documents_name_each_sensor():
    d = make("P4708-PLVE")
    d.name, d.bearing = "K01", 0.0
    one = heads.views(d)[0]
    assert report._each(d, "bearing") == "0"
    Head(d, 1).hfov = 40
    assert report._each(d, "bearing") == "315 / 45" and report._each(d, "hfov") == "108 / 40"
    assert "Neigung" in auto._head_text(d, plan(d), cover(d), 0, one) and auto._head_text(d, plan(d), cover(d), 1, heads.view(d, 1), True).startswith("2: 45°")


def test_reset_puts_every_sensor_back():
    d = make("P3738-PLE")
    Head(d, 1).hfov = 50
    Head(d, 2).bearing = d.bearing + 100
    heads.reset(d)
    assert not heads.mixed(d) and d.heads == [0.0, 90.0, 180.0, 270.0]


# --- Oberfläche ---
@pytest.fixture
def side(win):  # noqa: F811
    d = make("P3738-PLE")
    d.bearing = 0.0
    win.doc.add_sheet(plan(d))
    win.doc.touch()
    win.doc.select([d.id])
    for f in win.inspector.findChildren(Fold):
        f.head.setChecked(True)
    return win, d


def field(win, name):
    return next(w for w in win.inspector.widget().findChildren(Spin) if w.accessibleName() == name)


def test_fields_follow_the_chosen_sensor(side):
    win, d = side
    win.doc.pick_head(1)
    assert field(win, "Ausrichtung").value() == 90 and "von 0° bis 180°" in field(win, "Ausrichtung").toolTip()
    field(win, "Öffnungswinkel").setValue(45)
    field(win, "Ausrichtung").setValue(200)
    assert d.head_hfov == [108.0, 45.0, 108.0, 108.0] and d.bearing == 0 and d.heads[1] == 180
    assert field(win, "Ausrichtung").value() == 180
    win.doc.pick_head(None)
    field(win, "Ausrichtung").setValue(30)
    field(win, "Öffnungswinkel").setValue(60)
    assert d.bearing == 30 and d.heads[1] == 180 and d.head_hfov == [] and d.hfov == 60


def test_choosing_and_setting_a_sensor_moves_nothing(side):
    from test_raster import places
    win, d = side
    spots = lambda: sorted((v[0], *v[2:]) for v in places(win.inspector).values())
    before = spots()
    win.doc.pick_head(2)
    assert spots() == before
    field(win, "Öffnungswinkel").setValue(41)
    field(win, "Ausrichtung").setValue(268)
    assert spots() == before


def test_selection_forgets_the_sensor(side):
    win, d = side
    win.doc.pick_head(3)
    win.doc.select([])
    win.doc.select([d.id])
    assert win.doc.head is None


def test_undo_restores_one_sensor(side):
    win, d = side
    win.doc.commit()
    win.doc.pick_head(1)
    field(win, "Öffnungswinkel").setValue(45)
    win.doc.commit()
    win.doc.undo()
    assert win.doc.sheet.devices[0].head_hfov == []


def test_number_in_the_plan_picks_and_turns_a_sensor(side, qtbot):
    win, d = side
    c = win.canvas
    c.fit()
    at = lambda i: next(q for k, q, n in c._handles() if k == "head" and n == i).toPoint()
    qtbot.mouseClick(c, Qt.MouseButton.LeftButton, pos=at(1))
    assert win.doc.head == 1 and win.doc.selection == {d.id}
    qtbot.mouseClick(c, Qt.MouseButton.LeftButton, pos=at(1))
    assert win.doc.head is None
    home = c.to_win(d.x, d.y).toPoint()
    qtbot.mousePress(c, Qt.MouseButton.LeftButton, pos=at(1))
    qtbot.mouseMove(c, home + QPoint(60, 60))
    qtbot.mouseRelease(c, Qt.MouseButton.LeftButton, pos=home + QPoint(60, 60))
    assert win.doc.head == 1 and d.heads[1] == pytest.approx(135, abs=2) and d.bearing == 0 and d.heads[0] == 0
    c.grab()


def test_plain_multi_sensor_camera_is_free(win):  # noqa: F811
    d = catalog.create("cam_multi", 500, 500)
    Head(d, 1).bearing = 300
    Head(d, 1).hfov = 20
    assert Head(d, 1).hfov == 20 and not limits.head_locks(d) and not limits.deviations(d)
    win.doc.add_sheet(plan(d))
    win.doc.select([d.id])
    win.doc.pick_head(1)
    assert field(win, "Öffnungswinkel").value() == 20
