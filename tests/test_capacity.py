"""Abgleich von Kameras und Rekorder gegen die Angaben der Datenblätter."""
import pytest

from buildwatch import calc, capacity, catalog, hardware, products
from buildwatch.docs import auto
from buildwatch.docs.engine import Book, Table
from buildwatch.ui import capacitydialog
from test_planning import add, project
from test_ui import win, with_plan  # noqa: F401


def setup(model="Axis S3008 Mk II 8 TB", cams=("Axis P3288-LVE",) * 4, join=True, **kw):
    p, s = project()
    rec = hardware.apply(hardware.find(model), add(s, "nvr", name="NVR01"))
    for i, m in enumerate(cams):
        d = products.create(products.find(m), 0, 0)
        d.name, d.recorder = f"K{i + 1:02d}", rec.id if join else ""
        for k, v in kw.items():
            setattr(d, k, v)
        s.devices.append(d)
    return p, rec


def step(r, res, fps):
    return next(s for s in r.steps if s.res == res and s.fps == fps)


def test_every_recorder_and_camera_has_manufacturer_data():
    assert all(hardware.recorder(h.name) for h in hardware.all_hardware() if h.kind == "nvr")
    for x in products.all_products():
        r = hardware.rates(x.name)
        assert r and 0 < r.full[0] <= r.full[1], x.name
        assert r.full[1] <= max(x.spec.fps, 1), x.name


@pytest.mark.parametrize("name, px, want", [
    ("Axis P3288-LVE", 3840 * 2160, (25, 25)), ("Axis P1388-LE", 3840 * 2160, (25, 50)), ("Axis M3138-LVE", 3840 * 2160, (12.5, 12.5)),
    ("Axis M3138-LVE", 2688 * 1512, (25, 25)), ("Axis P1518-LE 6 mm", 1, (25, 25)), ("Axis P1518-LE 29 mm", 1, (25, 50))])
def test_frame_rates_from_the_datasheet(name, px, want):
    assert hardware.rates(name).at(px) == want


def test_data_rate_limits_the_number():
    p, rec = setup(cams=["Axis P3288-LVE"] * 8, bitrate=15.0, fps=15, retention_days=0.1)
    r = capacity.compare(p, rec)
    assert r.ok and r.steps[0].mbit == pytest.approx(120)
    top = step(r, "volle Auflösung", "höchste, 25 B/s")  # 15 Mbit/s bei 15 B/s werden 25 bei 25 B/s
    assert top.mbit == pytest.approx(200) and not top.fits and (top.count, top.by) == (6, "Datenrate")
    assert step(r, "volle Auflösung", "15 B/s").fits
    assert step(r, "höchstens 4 MP", "25 B/s").fits
    assert "volle Auflösung mit 15 B/s" in r.verdict and "höchstens 4 MP mit 25 B/s" in r.verdict
    assert r.groups[0].top_count == 6 and r.groups[0].count == 8


def test_exactly_at_the_limit_still_fits():
    p, rec = setup(cams=["Axis P3288-LVE"] * 8, bitrate=20.0, retention_days=0.01)
    r = capacity.compare(p, rec)
    assert r.ok and r.steps[0].fits and r.steps[0].count == 8


def test_sensors_use_channels_and_storage_counts():
    p, rec = setup("Axis S3008 Mk II 2 TB", ["Axis P3738-PLE"] * 3)
    p.settings.retention_days = 30
    r = capacity.compare(p, rec)
    assert r.limits[0].used == 12 and not r.limits[0].ok
    assert not r.ok and "Kanäle: 12 von 8" in r.problems and any(t.startswith("Speicher") for t in r.problems)
    assert not any(s.fits for s in r.steps) and "nicht" in r.verdict
    assert r.steps[0].count == 0


def test_camera_slower_than_the_step_keeps_its_own_rate():
    p, rec = setup(cams=["Axis M3128-LVE"], fps=15)
    r = capacity.compare(p, rec)
    full = step(r, "volle Auflösung", "höchste, 12,5 B/s")
    assert full.mbit == pytest.approx(r.steps[0].mbit * 12.5 / 15)
    assert any("K01" in n and "12,5" in n for n in r.notes)
    assert not any(s.fps == "25 B/s" and s.res == "volle Auflösung" for s in r.steps), "gleiche Zeilen stehen nur einmal da"


def test_codec_the_recorder_cannot_record():
    p, rec = setup(codec="MJPEG", retention_days=0.01)
    assert any("MJPEG" in t for t in capacity.compare(p, rec).problems)
    assert any("MJPEG" in i.text and i.must for i in calc.check(p))
    for d in p.devices():
        d.codec = "H.265+ / Smart"
    assert not calc.recorder_load(p, rec).problems
    assert hardware.records("Axis S2216 Mk II", "MJPEG"), "ohne Angabe im Datenblatt kein Fehler"


def test_raid_without_enough_disks():
    p, rec = setup("Axis S4000 8 TB", disks=0)
    rec.disks = 2
    r = capacity.compare(p, rec)
    assert "RAID 5 braucht mehr Festplatten" in r.problems and not any(s.fits for s in r.steps)


def test_unassigned_cameras_are_used_until_one_is_assigned():
    p, rec = setup(join=False)
    r = capacity.compare(p, rec)
    assert len(r.cameras) == 4 and not r.assigned
    next(d for d in p.devices() if catalog.is_camera(d)).recorder = rec.id
    r = capacity.compare(p, rec)
    assert len(r.cameras) == 1 and r.assigned and any("3 weitere Kameras" in n for n in r.notes)


def test_live_view_and_missing_values():
    assert "9er-Ansicht, je 1280 × 720 mit 15 B/s" in capacity.compare(*setup("Axis S2108", ["Axis P3288-LVE"] * 5)).live
    assert "Kein Monitorausgang" in capacity.compare(*setup()).live
    p, s = project()
    rec = add(s, "nvr", channels=0, disks=0)
    assert capacity.compare(p, rec).steps == []
    add(s, "cam_bullet")
    r = capacity.compare(p, rec)
    assert r.ok and r.steps[0].count is None and any("Nicht geprüft" in n for n in r.notes)
    assert "keine Herstellerangabe" in r.groups[0].maker


def test_document_contains_the_comparison():
    p, rec = setup()
    tables = [b for b in auto._storage(Book(p), None) if isinstance(b, Table)]
    assert any("Alle Kameras" in t.head and len(t.rows) > 3 for t in tables)


def test_dialog_assigns_and_switches(win, monkeypatch):  # noqa: F811
    s = with_plan(win)
    dlg = capacitydialog.CapacityDialog(win, win.doc)
    assert "noch kein Rekorder" in dlg.view.toPlainText() and not dlg.take.isEnabled()
    a = hardware.apply(hardware.find("Axis S3008 Mk II 8 TB"), add(s, "nvr", name="NVR01"))
    b = hardware.apply(hardware.find("Axis S2108"), add(s, "nvr", name="NVR02"))
    cams = [add(s, "cam_bullet", name=f"K{i}") for i in range(3)]
    dlg = capacitydialog.CapacityDialog(win, win.doc, b.id)
    assert dlg.recorder() is b and "Livebild" in dlg.view.toPlainText()
    dlg.take.click()
    assert all(d.recorder == b.id for d in cams) and not dlg.take.isEnabled()
    dlg.pick.setCurrentIndex(0)
    assert dlg.recorder() is a
    assert any("abgleichen" in x.text() for x in win.findChildren(type(win.a_undo)))
