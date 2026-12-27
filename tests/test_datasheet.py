"""Datenblätter: Angaben, Grenzen und Sperren je Modell."""
import pytest

from buildwatch import calc, catalog, coverage, limits, products, store
from buildwatch.model import Project, Settings, Sheet
from buildwatch.ui import datasheet
from buildwatch.ui.widgets import Fold
from tests.test_ui import win  # noqa: F401

ALL = products.all_products()
PTZ = next(p.name for p in ALL if p.form == "ptz" and p.spec.tilt_ref == "unten" and p.spec.tilt[1] == 90 and p.hfov[1] < 10)
one = lambda text: next(p for p in ALL if text in p.name)


def plan(d):
    return Sheet(name="Plan", width=4000, height=4000, m_per_px=0.05, devices=[d])


def test_every_product_has_plausible_data():
    for p in ALL:
        s = p.spec
        assert s != products.Spec(), f"{p.name} fehlt in axis-datenblatt.txt"
        assert s.zoom in limits.ZOOMS, p.name
        assert (s.zoom == "fest") == (p.focal[0] == p.focal[1]), p.name
        assert p.form != "ptz" or s.zoom == "betrieb" and s.pan_range and s.tilt and s.speed, p.name
        assert not s.vfov or 5 >= s.vfov[1] > 0 or s.vfov[0] <= 360, p.name
        assert limits.abilities(p) and p.url.startswith("https://www.axis.com/"), p.name


def test_a_fresh_device_of_every_model_fits_its_datasheet():
    for p in ALL:
        d = products.create(p, 0, 0)
        assert not limits.deviations(d) and not limits.outdated(d), p.name
        for angle in p.hfov:
            products.set_hfov(d, angle)
            assert not limits.deviations(d), p.name


def test_locks_follow_the_model():
    fixed, ptz, dome, fish = next(p for p in ALL if p.form == "dome"), one(PTZ), one("P3285-LVE"), next(p for p in ALL if p.form == "fisheye")
    of = lambda p: limits.locks(products.create(p, 0, 0))
    assert "pan_range" not in of(ptz) and "focal" not in of(ptz) and "pan_range" in of(dome)
    assert "mounting" not in of(dome) and "tilt" not in of(dome)
    assert {"tilt", "tilt_auto", "focal", "hfov"} <= set(of(fish))
    assert "sensor" in of(fixed) and not limits.locks(catalog.create("cam_dome", 0, 0))


def test_unknown_zero_point_is_shown_but_never_locks():
    found = [p for p in ALL if p.spec.tilt and p.spec.tilt_ref in ("?", "gehaeuse")]
    assert found
    for p in found:
        d = products.create(p, 0, 0)
        assert limits.tilt(d) is None and "tilt" not in limits.locks(d)


def test_ceiling_dome_cannot_look_flat():
    p = one("P3285-LVE")
    d = products.create(p, 2000, 2000)
    d.height = 3.0
    products.set_hfov(d, p.hfov[1])
    lo = limits.tilt(d)[0]
    cov = coverage.compute(plan(d), d, Settings())
    assert cov.tilt == pytest.approx(lo) and limits.tilt_stops(d, cov.tilt, cov.reach, Settings().target_h)
    d.mounting = "wand"
    wall = coverage.compute(plan(d), d, Settings())
    assert wall.reach > cov.reach * 1.5 and wall.tilt < lo


def test_ptz_swivel_reaches_the_ground_below():
    d = products.create(one(PTZ), 2000, 2000)
    d.height = 5.0
    products.set_hfov(d, d.zoom[3])
    cov = coverage.compute(plan(d), d, Settings())
    assert cov.near > 5 and cov.swivel.contains(coverage.Point(cov.at.x + 0.3, cov.at.y))


def test_old_values_stay_until_the_user_adapts_them(tmp_path):
    p = one("P3285-LVE")
    d = products.create(p, 0, 0)
    d.vzoom, d.mounting, d.pan_range, d.tilt, d.tilt_auto, d.res_w, d.res_h = None, "", 90.0, 40.0, False, 640, 400
    proj = Project(sheets=[plan(d)])
    store.save(proj, tmp_path / "alt.buildwatch")
    again = store.load(tmp_path / "alt.buildwatch").sheets[0].devices[0]
    assert again.pan_range == 90 and again.res_w == 640 and limits.outdated(again)
    assert any("kann das nicht" in i.text for i in calc.check(proj))
    limits.conform(d)
    assert not limits.deviations(d) and not limits.outdated(d)
    assert d.pan_range == 0 and d.tilt == 40 and (d.res_w, d.res_h) == p.res


def test_adapting_keeps_the_wall_mount_and_angle():
    p = one("P3285-LVE")
    d = products.create(p, 0, 0)
    d.mounting, d.pan_range = "wand", 30.0
    products.set_hfov(d, 60)
    limits.conform(d)
    assert d.mounting == "wand" and d.hfov == pytest.approx(60, abs=0.2) and d.pan_range == 0


@pytest.fixture
def side(win):  # noqa: F811
    def put(p):
        d = products.create(p, 2000, 2000)
        win.doc.add_sheet(plan(d))
        win.doc.touch()
        win.doc.select([d.id])
        for f in win.inspector.findChildren(Fold):
            f.head.setChecked(True)
        return win, d
    return put


def field(win, name):
    from PySide6.QtWidgets import QCheckBox, QWidget
    return next(w for w in win.inspector.findChildren(QWidget) if w.accessibleName() == name or isinstance(w, QCheckBox) and w.text() == name)


def test_inspector_locks_what_the_model_lacks(side):
    win, d = side(one("P3285-LVE"))
    assert not field(win, "Schwenkbereich").isEnabled() and "Schwenkantrieb" in field(win, "Schwenkbereich").toolTip()
    assert field(win, "Montage an").isEnabled() and field(win, "Brennweite").isEnabled()
    field(win, "Neigung automatisch").setChecked(False)
    tilt = field(win, "Neigung")
    assert tilt.isEnabled() and tilt.minimum() == limits.tilt(d)[0]
    tilt.setValue(-20)
    assert d.tilt == limits.tilt(d)[0]
    size = field(win, "Auflösung")
    big = next(i for i in range(size.count()) if "4000 × 3000" in size.itemText(i))
    assert not size.model().item(big).isEnabled()
    win.doc.commit()


def test_inspector_shows_impossible_values_and_adapts(side):
    win, d = side(one("P3285-LVE"))
    d.tilt_auto, d.tilt, d.pan_range = False, -30.0, 90.0
    win.doc.touch()
    assert field(win, "Neigung").value() == -30 and d.tilt == -30 and field(win, "Schwenkbereich").value() == 90
    from PySide6.QtWidgets import QPushButton
    b = next(b for b in win.inspector.findChildren(QPushButton) if b.text() == "An Datenblatt anpassen")
    assert b.isEnabled()
    b.click()
    assert d.pan_range == 0 and d.tilt == limits.tilt(d)[0] and not limits.deviations(d)
    win.doc.commit()


@pytest.mark.parametrize("norm", list(catalog.NORMS))
def test_datasheet_for_every_model(qtbot, norm):
    for p in ALL:
        text = datasheet.html(p, norm, datasheet.theme.LIGHT)
        assert p.url in text and "None" not in text and "nan" not in text.split("<")[0], p.name
        assert not datasheet.drawing(p, norm, datasheet.theme.DARK).isNull()


def test_datasheet_pdf_and_dialog(win, tmp_path):  # noqa: F811
    p = one(PTZ)
    assert datasheet.write_pdf(p, "iec", str(tmp_path / "blatt.pdf"))
    assert (tmp_path / "blatt.pdf").read_bytes()[:4] == b"%PDF"
    dlg = datasheet.DataSheet(win, p, "iec")
    assert p.model in dlg.view.toPlainText() and "im laufenden Betrieb" in dlg.view.toPlainText()
    cat = win.devices.catalog
    cat.select(p.name)
    assert cat.sheet_btn.isEnabled()
