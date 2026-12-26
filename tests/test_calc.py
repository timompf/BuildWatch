import pytest
from buildwatch import calc, catalog
from buildwatch.model import Cable, Project, Sheet


def test_cable_length_with_reserve():
    s = Sheet(m_per_px=0.1)
    c = Cable(points=[(0, 0), (300, 0), (300, 400)], extra_m=5)
    assert calc.cable_length(s, c, 10) == pytest.approx(82.5)
    assert calc.cable_length(Sheet(), c, 10) is None


def test_storage():
    p = Project(sheets=[Sheet()])
    d = catalog.create("cam_bullet", 0, 0)
    d.bitrate = 8.0
    p.sheets[0].devices.append(d)
    p.settings.retention_days = 1
    s = calc.summary(p)
    assert s.storage_tb == pytest.approx(8e6 / 8 * 86400 / 1e12)
    d.record_share = 50
    assert calc.summary(p).storage_tb == pytest.approx(0.0432)


def test_poe_budget():
    p = Project(sheets=[Sheet()])
    p.sheets[0].devices += [catalog.create("cam_ptz", 0, 0), catalog.create("switch", 0, 0)]
    s = calc.summary(p)
    assert (s.poe_w, s.poe_budget, s.poe_ok) == (25, 120, True)
    p.sheets[0].devices[1].poe_budget = 20
    assert not calc.summary(p).poe_ok


def test_estimate_grows_with_resolution_and_codec():
    a, b = catalog.create("cam_bullet", 0, 0), catalog.create("cam_bullet", 0, 0)
    b.codec = "H.264"
    assert 1.5 < calc.bitrate_mbit(a) < 6 < calc.bitrate_mbit(b) * 1.5
    assert calc.bitrate_mbit(b) > calc.bitrate_mbit(a)
