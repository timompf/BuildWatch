"""Fehler aus der Abschlussprüfung, damit sie nicht zurückkommen."""
import json
import os
import zipfile

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from shapely.geometry import Point, box

from buildwatch import calc, catalog, coverage as c, geo, products, store
from buildwatch.model import Device, Obstacle, Project, Settings, Sheet, Zone
from test_ui import plan, win  # noqa: F401

S = Settings()


def sheet(*obstacles, **kw):
    return Sheet(width=10000, height=10000, m_per_px=0.01, obstacles=list(obstacles), **kw)


def mauer(h=5.0):  # 30 cm dick, x = 50,0 bis 50,3 m
    return Obstacle(points=[(5000, 0), (5030, 0), (5030, 10000), (5000, 10000)], closed=True, solid=True, height=h)


LINE = Obstacle(points=[(5000, 0), (5000, 10000)], height=5.0)
LEFT, RIGHT = box(0, 0, 50, 100), box(50.3, 0, 100, 100)


# --- Sichtbereich ---
def test_multihead_on_outer_face_does_not_see_through_wall():
    d = products.create(products.search("P3737-PLE")[0], 5000, 5000)
    d.bearing = 90
    v = c.compute(sheet(mauer()), d, S).visible
    assert v.intersection(RIGHT).area < 1 and v.intersection(LEFT).area > 100


@pytest.mark.parametrize("dx", [0, 5, 14])
@pytest.mark.parametrize("heads", [[0.0, 90.0, 180.0, 270.0], None])
def test_all_round_camera_stays_on_one_side_of_a_line(dx, heads):
    d = catalog.create("cam_dome", 5000 - dx, 5000)
    d.bearing = 90
    if heads:
        d.heads = heads
    else:
        d.hfov, d.lens = 360, "ftheta"
    v = c.compute(sheet(LINE), d, S).visible
    sides = sorted([v.intersection(LEFT).area, v.intersection(box(50.05, 0, 100, 100)).area])
    assert sides[0] < 1 and sides[1] > 100


@pytest.mark.parametrize("inside", [0, 2, 20])
@pytest.mark.parametrize("turn", [0, 10, -10])
def test_camera_slightly_inside_facade_looks_along_it(inside, turn):
    haus = Obstacle(kind="building", points=[(5000, 2000), (8000, 2000), (8000, 8000), (5000, 8000)], closed=True, solid=True, height=8)
    d = catalog.create("cam_bullet", 5000 + inside, 5000)
    d.bearing, d.hfov = turn, 90
    v = c.compute(sheet(haus), d, S).visible
    assert v.area > 200 and v.intersection(box(50.01, 20, 80, 80)).area < 0.5


def test_single_camera_on_thick_wall_still_looks_through_its_bearing():
    d = catalog.create("cam_bullet", 5015, 5000)
    d.bearing = 90
    assert c.compute(sheet(mauer()), d, S).visible.intersection(RIGHT).area > 100


def test_ptz_reaches_pan_range_plus_image_angle():
    d = catalog.create("cam_ptz", 5000, 5000)
    d.bearing, d.pan_range, d.hfov, d.tilt_auto, d.tilt = 0, 180, 58.5, True, 0
    sw = c.compute(sheet(), d, S).swivel
    ux, uy = c.direction(110)
    r = 8
    assert sw.contains(Point(50 + ux * r, 50 + uy * r))
    ux, uy = c.direction(125)
    assert not sw.contains(Point(50 + ux * r, 50 + uy * r))


def test_automatic_tilt_is_the_same_at_night():
    d = catalog.create("cam_bullet", 5000, 5000)
    d.height, d.ir_m, d.hfov = 5, 10, 90
    day, night = c.compute(sheet(), d, S), c.compute(sheet(), d, Settings(night=True))
    assert day.tilt == night.tilt and day.near == night.near and night.reach < day.reach


def test_data_rate_counts_every_sensor():
    d = Device(heads=[0, 90, 180, 270])
    assert calc.bitrate_mbit(d) == pytest.approx(4 * calc.bitrate_mbit(Device()))
    d.bitrate = 5
    assert calc.bitrate_mbit(d) == 5


def test_norm_change_keeps_or_raises_the_requirement():
    p = Project(sheets=[Sheet(zones=[Zone(level=2), Zone(level=1)])])
    catalog.change_norm(p, "en", "iec")
    a, b = p.sheets[0].zones
    lv = catalog.levels("iec")
    assert lv[a.level].px_m == 125 and lv[b.level].px_m == 80
    catalog.change_norm(p, "iec", "en")
    assert (a.level, b.level) == (2, 1)


# --- Projektdatei ---
def write(path, data, **files):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("projekt.json", data if isinstance(data, str) else json.dumps({"format": 1, "projekt": data}))


def project(**device):
    s = Sheet(width=100, height=100, m_per_px=0.1, devices=[Device(x=5, y=5)]).to_dict()
    s["devices"][0].update(device)
    return {"name": "x", "settings": Settings().to_dict(), "sheets": [s]}


@pytest.mark.parametrize("bad", [dict(height=None), dict(x="abc"), dict(res_w=0), dict(heads=[]), dict(zoom=[1, 2]),
                                 dict(hfov=-4), dict(x=float("nan")), dict(name=5), dict(heads="ab")])
def test_wrong_values_are_rejected(tmp_path, bad):
    write(tmp_path / "a.buildwatch", project(**bad))
    with pytest.raises(store.StoreError):
        store.load(tmp_path / "a.buildwatch")


def test_other_broken_files_are_rejected(tmp_path):
    f = tmp_path / "a.buildwatch"
    for data in ({**project(), "settings": None}, {**project(), "sheets": None}, "[" * 200_000, "[]", {**project(), "sheets": [3]}):
        write(f, data)
        with pytest.raises(store.StoreError):
            store.load(f)
    write(f, project())
    assert store.load(f).sheets[0].devices[0].x == 5


def test_broken_file_keeps_open_project(win, tmp_path):  # noqa: F811
    win.add_image(plan(), "alt")
    write(tmp_path / "a.buildwatch", project(height=None))
    win.doc.mark_saved("")
    win.open_project(str(tmp_path / "a.buildwatch"))
    assert win.doc.sheet.name == "alt" and win.messages


def test_missing_plan_image_is_reported(win, tmp_path):  # noqa: F811
    write(tmp_path / "a.buildwatch", project())
    win.open_project(str(tmp_path / "a.buildwatch"))
    assert "fehlt" in banner(win)
    win.detect_scale(True)
    win.find_walls()
    win.pool.waitForDone(5000)
    assert "gesucht" not in banner(win)


def test_save_keeps_mode_and_link_and_survives_refused_chmod(tmp_path, monkeypatch):
    f, ln = tmp_path / "echt.buildwatch", tmp_path / "link.buildwatch"
    store.save(Project(), f)
    os.chmod(f, 0o600)
    ln.symlink_to(f)
    store.save(Project(name="neu"), ln)
    assert ln.is_symlink() and store.load(f).name == "neu" and (os.name == "nt" or f.stat().st_mode & 0o777 == 0o600)

    def no(*a):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(os, "chmod", no)
    store.save(Project(name="drei"), f)
    assert store.load(f).name == "drei"


# --- Fenster ---
def banner(w):
    return w.banner.row.itemAt(0).widget().text() if not w.banner.isHidden() else ""


def test_save_asks_before_replacing_when_extension_is_added(win, tmp_path, monkeypatch):  # noqa: F811
    f = tmp_path / "Haus.buildwatch"
    f.write_bytes(b"alt")
    asked = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "Haus"), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(a) or QMessageBox.StandardButton.No)
    assert not win.save_as() and asked and f.read_bytes() == b"alt"


def height_field(w):
    from buildwatch.ui.widgets import Spin
    return next(s for s in w.inspector.findChildren(Spin) if s.accessibleName() == "Montagehöhe")


def test_typed_value_is_saved_without_leaving_the_field(win, qtbot, tmp_path):  # noqa: F811
    win.add_image(plan(), "p")
    win.canvas.place_device("cam_dome", 50, 50)
    win.doc.commit()
    win.activateWindow()
    s = height_field(win)
    s.setFocus()
    s.selectAll()
    qtbot.keyClicks(s, "4,5")
    win.doc.changed.emit()  # verzögerte Neuberechnung darf die Eingabe nicht verwerfen
    assert s.text().startswith("4,5")
    win.doc.path = str(tmp_path / "a.buildwatch")
    assert win.save()
    assert store.load(tmp_path / "a.buildwatch").sheets[0].devices[0].height == 4.5


def test_scale_suggestion_belongs_to_its_plan(win, qtbot):  # noqa: F811
    from buildwatch.detect import Candidate
    win.add_image(plan(), "A")
    win.pool.waitForDone(20000)
    qtbot.wait(20)
    win.doc.sheet.m_per_px = 0.02
    win.add_image(plan(), "B")
    win.pool.waitForDone(20000)
    qtbot.wait(20)
    a, b = win.doc.project.sheets
    win.doc.set_index(0)
    assert banner(win) == ""
    win._detected(b.id, [Candidate(0.123, 0.9, "m", "d")], None, False)  # Ergebnis kommt, während A offen ist
    assert banner(win) == ""
    win.doc.set_index(1)
    assert "12,30 cm" in banner(win)
    button = win.banner.row.itemAt(1).widget()
    win.doc.set_index(0)
    button.click()
    a, b = win.doc.project.sheets
    assert a.m_per_px == 0.02 and b.m_per_px == 0.123


def test_undo_of_walls_keeps_later_changes(win):  # noqa: F811
    win.add_image(plan(), "A")
    win._walls(win.doc.sheet.id, [([(0, 0), (50, 0), (50, 50)], [])])
    undo = win.banner.row.itemAt(2).widget()
    win.canvas.place_device("cam_dome", 50, 50)
    undo.click()
    assert len(win.doc.sheet.devices) == 1 and not win.doc.sheet.obstacles


def test_closing_a_tab_on_the_left_keeps_the_view(win):  # noqa: F811
    for n in "ABC":
        win.add_image(plan(), n)
    win.doc.set_index(1)
    win.close_sheet(0)
    assert win.doc.sheet.name == "B" and win.tabs.currentIndex() == 0


def test_copy_is_a_snapshot_and_yields_to_a_newer_clipboard(win):  # noqa: F811
    win.add_image(plan(), "A")
    win.canvas.place_device("cam_dome", 50, 50)
    win.canvas.setFocus()
    d = win.doc.sheet.devices[0]
    d.height = 3
    win.copy()
    d.height = 9
    win.paste()
    assert [e.height for e in win.doc.sheet.devices] == [9, 3]
    QApplication.clipboard().setText("fremder Text")
    win.paste()
    assert len(win.doc.sheet.devices) == 2


def test_link_with_earlier_at_sign(win):  # noqa: F811
    win.add_image(plan(), "A")
    win._apply_link("von max@example.org https://www.google.com/maps/@48.1,11.5,20z")
    assert win.doc.sheet.m_per_px


def test_resolution_with_same_width(win):  # noqa: F811
    d = Device(res_w=2880, res_h=2160)
    d.resolution = (2880, 1620)
    assert (d.res_w, d.res_h) == (2880, 1620)
    assert "resolution" not in d.to_dict()


# --- Sicherung ---
def fresh(qtbot, monkeypatch, answer, path=None):
    from buildwatch.ui import window
    monkeypatch.setattr(window.MainWindow, "ask_restore", lambda self, text: answer, raising=False)
    w = window.MainWindow(path)
    qtbot.addWidget(w, before_close_func=lambda w: (w.pool.waitForDone(20000), w.doc.mark_saved("")))
    qtbot.wait(50)
    return w


def orphan(win):  # noqa: F811
    p = Project(sheets=[Sheet(name="verloren", width=10, height=10)])
    for f in win.data_dir.glob("sicherung*"):
        if not f.name.startswith(win.autosave_path.stem):
            f.unlink()
    f = win.data_dir / "sicherung-alt.buildwatch"
    store.save(p, f)
    return f


def test_backup_is_offered_even_when_a_file_is_opened(win, qtbot, monkeypatch, tmp_path):  # noqa: F811
    f = orphan(win)
    other = tmp_path / "x.buildwatch"
    store.save(Project(name="anderes"), other)
    w = fresh(qtbot, monkeypatch, "later", str(other))
    assert w.doc.project.name == "anderes" and f.exists()
    w.save()
    w.close()
    assert f.exists()
    w = fresh(qtbot, monkeypatch, "restore")
    assert w.doc.sheet.name == "verloren" and w.doc.dirty and not f.exists() and w.autosave_path.exists()


def test_backup_of_a_running_window_is_left_alone(win, qtbot, monkeypatch):  # noqa: F811
    orphan(win).unlink()
    a = fresh(qtbot, monkeypatch, "restore")
    a.add_image(plan(), "läuft")
    a.autosave()
    b = fresh(qtbot, monkeypatch, "restore")
    assert b.doc.sheet is None
    b.close()
    assert a.autosave_path.exists()
    a.doc.mark_saved("")
    a.close()
    assert not a.autosave_path.exists()


# --- Karte ---
REF = geo.GeoRef(0.0, 0.0, 1.0)


def test_overpass_error_with_status_ok_is_noticed():
    with pytest.raises(ValueError):
        geo.parse_buildings('{"remark":"runtime error: Query timed out","elements":[]}', REF)
    for t in ("[]", "null", '{"elements": 3}'):
        with pytest.raises(ValueError):
            geo.parse_buildings(t, REF)


def test_building_with_courtyard():
    def way(role, pts):
        return {"type": "way", "role": role, "geometry": [{"lat": a, "lon": b} for a, b in pts]}
    rel = {"type": "relation", "tags": {"building": "yes", "height": "9"}, "members": [
        way("outer", [(0, 0), (0, .001), (.001, .001)]), way("outer", [(.001, .001), (.001, 0), (0, 0)]),
        way("inner", [(.0004, .0004), (.0004, .0006), (.0006, .0006), (.0006, .0004), (.0004, .0004)])]}
    (pts, h, holes), = geo.parse_buildings(json.dumps({"elements": [rel]}), REF)
    assert len(pts) == 4 and h == 9 and len(holes) == 1 and len(holes[0]) == 4
    assert "relation" in geo.buildings_query((0, 0, 1, 1))


def test_place_label():
    assert geo.short_name("1a, Marktplatz, Altstadt, München, Bayern", {"road": "Marktplatz", "house_number": "1a", "city": "München", "postcode": "80331"}) == "Marktplatz 1a, 80331 München"
    assert geo.short_name("12, Marktplatz, München", {}) == "Marktplatz 12"
    assert geo.short_name("Schloss, Dorf", {}) == "Schloss"


def test_buildings_fall_back_to_the_second_service(win, qtbot, monkeypatch):  # noqa: F811
    from PySide6.QtNetwork import QNetworkReply
    from buildwatch.ui import mapdialog
    monkeypatch.setattr(mapdialog.MapView, "_fetch", lambda self: None)
    dlg = mapdialog.MapDialog(win)
    qtbot.addWidget(dlg)
    dlg.show()
    dlg.georef, dlg.attribution = REF, "x"
    urls = []

    class Sig:
        def connect(self, f):
            self.f = f

    class Reply:
        def __init__(self, ok):
            self.ok, self.finished = ok, Sig()

        def deleteLater(self): ...

        def error(self):
            return QNetworkReply.NetworkError.NoError if self.ok else QNetworkReply.NetworkError.TimeoutError

        def errorString(self):
            return "weg"

        def readAll(self):
            from PySide6.QtCore import QByteArray
            return QByteArray(b'{"elements":[{"type":"way","tags":{},"geometry":[{"lat":0,"lon":0},{"lat":0,"lon":1},{"lat":1,"lon":1}]}]}')
    replies = [Reply(False), Reply(True)]
    monkeypatch.setattr(dlg.net, "post", lambda req, body: urls.append(req.url().host()) or replies[len(urls) - 1])
    dlg._load_buildings(100, 100, list(geo.OVERPASS))
    replies[0].finished.f()
    replies[1].finished.f()
    assert len(set(urls)) == 2 and len(dlg.buildings) == 1 and "OpenStreetMap" in dlg.attribution


def test_first_window_uses_the_bundled_font():
    """In eigenem Prozess, weil es nur beim ersten Fenster auffällt."""
    import subprocess
    import sys
    code = ("from PySide6.QtWidgets import QApplication, QLabel\n"
            "from PySide6.QtCore import QStandardPaths\n"
            "QStandardPaths.setTestModeEnabled(True)\n"
            "a = QApplication([]); a.setApplicationName('bw-font')\n"
            "from buildwatch.ui import theme, window\n"
            "theme.load_fonts(); w = window.MainWindow(); w.show()\n"
            "print({x.font().families()[0] for x in w.findChildren(QLabel)})")
    call = [sys.executable, "--python", "-c"] if sys.executable.endswith("BuildWatch.exe") else [sys.executable, "-c"]
    out = subprocess.run([*call, code], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30).stdout
    assert out.strip() == "{'Barlow'}"
