import os
import json
import math

import numpy as np
import pytest
from PySide6.QtCore import QLocale, QPoint, QPointF, QSettings, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QMessageBox

from buildwatch import catalog, geo, importer, products, store
from buildwatch.model import Obstacle, Project, Sheet, Zone
from buildwatch.ui import report

DOMES = sum(p.form == "dome" for p in products.all_products())


@pytest.fixture
def win(qtbot, tmp_path, monkeypatch):
    QStandardPaths.setTestModeEnabled(True)
    QApplication.setApplicationName("bw-test-" + os.environ.get("PYTEST_XDIST_WORKER", "0"))
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: messages.append(a[2]))
    messages = []
    from buildwatch.ui.window import MainWindow
    monkeypatch.setattr(MainWindow, "ask_restore", lambda self, text: "later")
    QLocale.setDefault(QLocale(QLocale.Language.German, QLocale.Country.Germany))
    w = MainWindow()
    w.messages = messages
    w.autosave_path = tmp_path / "sicherung.buildwatch"

    def settle(w):  # sonst fragt das Schließen nach dem Speichern
        w.pool.waitForDone(20000)
        commit_input()
        w.doc.mark_saved("")
    from buildwatch.ui.widgets import commit_input
    qtbot.addWidget(w, before_close_func=settle)
    w.resize(1300, 800)
    w.show()
    return w


def plan(w=1000, h=800):
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(0xFFFFFFFF)
    return img


def with_plan(win, mpp=0.02):
    win.add_image(plan(), "EG")
    win.doc.sheet.m_per_px = mpp
    win.canvas.fit()
    if win.canvas.zoom < 0.5:  # schmaler Bildschirm: die Maus trifft nur ganze Pixel, sonst wären das mehrere Bildpunkte
        win.canvas.zoom, win.canvas.origin = 0.5, QPointF(24, 24)
    win.doc.touch()
    win.doc.commit()
    return win.doc.sheet


def click(qtbot, win, x, y, dbl=False, mod=Qt.KeyboardModifier.NoModifier, btn=Qt.MouseButton.LeftButton):
    p = win.canvas.to_win(x, y).toPoint()
    (qtbot.mouseDClick if dbl else qtbot.mouseClick)(win.canvas, btn, mod, p)


def drag(qtbot, win, a, b):
    a, b = (win.canvas.to_win(*q).toPoint() if isinstance(q, tuple) else q for q in (a, b))
    qtbot.mousePress(win.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a)
    for t in (0.3, 0.7, 1):
        qtbot.mouseMove(win.canvas, a + (b - a) * t)
    qtbot.mouseRelease(win.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b)


def test_starts_empty_and_hides_the_start_card_with_a_plan(win, qtbot):
    assert win.empty.isVisible()
    with_plan(win)
    assert not win.empty.isVisible()


def test_place_aim_undo_redo(win, qtbot):
    s = with_plan(win)
    win.devices.chosen.emit("cam_bullet", {})
    drag(qtbot, win, (300, 300), (500, 300))
    d = s.devices[0]
    assert d.name == "K01" and d.bearing == pytest.approx(90, abs=1)
    assert win.canvas.tool == "select"
    assert win.doc.coverages()[d.id].visible.area > 10
    aim = win.canvas._handles()[0][1].toPoint()
    c = win.canvas.to_win(300, 300).toPoint()
    drag(qtbot, win, aim, c + QPoint(0, 150))
    assert win.doc.sheet.devices[0].bearing == pytest.approx(180, abs=1)
    win.doc.undo()
    assert win.doc.sheet.devices[0].bearing == pytest.approx(90, abs=1)
    win.doc.undo()
    assert win.doc.sheet.devices == []
    win.doc.redo()
    assert len(win.doc.sheet.devices) == 1
    assert win.doc.sheet.image


def test_device_without_scale(win, qtbot):
    win.add_image(plan(), "EG")
    win.canvas.place_device("cam_dome", 100, 100)
    win.canvas.grab()
    assert win.doc.coverages()[win.doc.sheet.devices[0].id] is None
    texts = [w.text() for w in win.inspector.findChildren(type(win.pos_label))]
    assert any("Maßstab" in t for t in texts)


def test_axis_model_from_palette_and_dialog(win, qtbot):
    with_plan(win)
    win.devices.search.setText("p3285 29")
    view = win.devices.catalog
    assert win.devices.tabs.currentWidget() is win.devices.catalogs and win.devices.catalogs.view is view and win.devices.tabs.tabText(1) == "Kataloge (1)"
    assert [view.list.item(i).text() for i in range(view.list.count())] == ["Axis P3285-LVE 29 mm"]
    view.picked.emit(view.list.item(0).data(Qt.ItemDataRole.UserRole))
    click(qtbot, win, 400, 400)
    d = win.doc.sheet.devices[0]
    assert (d.product, d.hfov, d.res_w) == ("Axis P3285-LVE 29 mm", 29.1, 1920)
    from buildwatch.ui.window import ProductDialog
    dlg = ProductDialog(win, d.product)
    qtbot.addWidget(dlg)
    assert dlg.product().name == d.product
    dlg.search.setText("P3738")
    assert dlg.product().heads == 4
    dlg.search.setText("xxxx")
    assert dlg.product() is None


def test_draw_wall_zone_cable(win, qtbot):
    s = with_plan(win)
    win._pick_tool("wall")
    click(qtbot, win, 100, 100)
    click(qtbot, win, 400, 100)
    qtbot.keyClick(win.canvas, Qt.Key.Key_Return)
    assert len(s.obstacles) == 1 and len(s.obstacles[0].points) == 2 and not s.obstacles[0].closed
    win._pick_tool("watch")
    for q in ((500, 500), (700, 500), (700, 700)):
        click(qtbot, win, *q)
    click(qtbot, win, 500, 700)
    click(qtbot, win, 500, 700, dbl=True)
    assert len(s.zones) == 1 and len(s.zones[0].points) == 4
    win._pick_tool("cable")
    click(qtbot, win, 100, 600)
    click(qtbot, win, 300, 600)
    qtbot.keyClick(win.canvas, Qt.Key.Key_Escape)
    assert s.cables == []
    win.canvas.grab()


def test_select_move_delete(win, qtbot):
    s = with_plan(win)
    d = win.canvas.place_device("nvr", 200, 200)
    win.doc.select([])
    drag(qtbot, win, (200, 200), (300, 260))
    assert (d.x, d.y) == (pytest.approx(300, abs=3), pytest.approx(260, abs=3))
    win.delete()
    assert s.devices == []


def test_scale_by_reference(win, qtbot):
    with_plan(win, None)
    got = []
    win.canvas.scale_drawn.disconnect()
    win.canvas.scale_drawn.connect(lambda a, b: got.append(math.dist(a, b)))
    win._pick_tool("scale")
    click(qtbot, win, 100, 100)
    click(qtbot, win, 600, 100)
    assert got[0] == pytest.approx(500, abs=3)
    win.set_scale(5 / got[0], "Strecke")
    assert win.doc.sheet.m_per_px == pytest.approx(0.01, rel=0.01)


def test_inspector_edits(win, qtbot):
    from buildwatch.ui.widgets import Spin
    s = with_plan(win)
    d = win.canvas.place_device("cam_bullet", 200, 200)
    spins = {w.accessibleName(): w for w in win.inspector.findChildren(Spin)}
    spins["Brennweite"].setValue(6)
    assert d.hfov == pytest.approx(50.0, abs=0.2)
    spins["Öffnungswinkel"].setValue(90)
    assert d.focal == pytest.approx(2.8, abs=0.01)
    spins["Reichweite"].setValue(12)
    assert d.range_m == 12
    spins["Reichweite"].setValue(0)
    assert d.range_m is None
    spins["IR-Reichweite"].setValue(-1)
    assert d.ir_m is None
    win.canvas.grab()


def test_zone_level_survives_norm_change(win):
    s = with_plan(win)
    s.zones.append(Zone(points=[(0, 0), (100, 0), (100, 100)], level=6))
    win.doc.project.settings.norm = "iec"
    win.doc.touch()
    win.doc.project.settings.norm = "en"
    win.doc.touch()
    win.doc.select([s.zones[0].id])
    win.canvas.grab()


def test_save_open_and_broken_file(win, tmp_path, qtbot):
    with_plan(win)
    win.canvas.place_device("cam_ptz", 10, 10)
    f = tmp_path / "x.buildwatch"
    assert win.doc.dirty
    assert win._write(str(f)) and not win.doc.dirty
    win.doc.reset(Project())
    win.open_files([str(f)])
    assert len(win.doc.sheet.devices) == 1
    bad = tmp_path / "kaputt.buildwatch"
    bad.write_bytes(b"PK\x03\x04quatsch")
    win.open_files([str(bad)])
    assert win.messages and len(win.doc.sheet.devices) == 1
    txt = tmp_path / "a.png"
    txt.write_text("kein Bild")
    win.open_files([str(txt)])
    assert len(win.messages) == 2 and len(win.doc.project.sheets) == 1


def test_exports(win, tmp_path):
    s = with_plan(win)
    win.canvas.place_device("cam_bullet", 200, 200).note = "=HYPERLINK(1)"
    s.zones.append(Zone(points=[(300, 100), (500, 100), (500, 300)], name="Tor"))
    s.attribution = "© Quelle"
    win.add_image(plan(200, 2000), "OG")  # Hochformat ohne Maßstab
    win.canvas.place_device("smoke", 20, 20)
    pdf, csv = tmp_path / "a.pdf", tmp_path / "a.csv"
    report.write_pdf(win.doc, str(pdf), win.canvas.opt)
    import pypdfium2
    doc = pypdfium2.PdfDocument(str(pdf))
    assert len(doc) == 5  # Verzeichnis, zwei Pläne, Notizen, Geräteliste
    text = doc[1].get_textpage().get_text_bounded()
    assert "Bildqualit" in text and "K01" in text and "1:" in text
    report.write_csv(win.doc, str(csv))
    t = csv.read_text("utf-8-sig")
    assert "K01;Bullet-Kamera" in t and "'=HYPERLINK" in t
    assert report.sheet_image(win.doc, s, win.canvas.opt).width() == 2400
    with pytest.raises(OSError):
        report.write_pdf(win.doc, "/gibtsnicht/a.pdf", win.canvas.opt)


def test_autosave_and_restore(win):
    with_plan(win)
    win.canvas.place_device("cam_dome", 50, 50)
    win.doc.commit()
    win.autosave()
    assert len(store.load(win.autosave_path).sheets[0].devices) == 1


def test_detection_banner(win, qtbot):
    import sys
    sys.path.insert(0, "tests")
    from test_scale import floorplan
    a = np.asarray(floorplan("m").convert("RGB")).copy()
    img = QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format.Format_RGB888).copy()
    win.add_image(img, "Grundriss")
    qtbot.waitUntil(lambda: win.canvas.highlight is not None, timeout=30000)
    from PySide6.QtWidgets import QPushButton
    win.banner.findChildren(QPushButton)[0].click()
    assert win.doc.sheet.m_per_px == pytest.approx(0.01, rel=0.02)
    win.find_walls()
    qtbot.waitUntil(lambda: len(win.doc.sheet.obstacles) > 0, timeout=30000)


def test_array_conversion_keeps_pixels():
    img = QImage(7, 3, QImage.Format.Format_RGB32)  # ungerade Breite: Zeilen werden aufgefüllt
    img.fill(0xFF102030)
    a = importer.to_array(img)
    assert a.shape == (3, 7, 3) and (a == [0x10, 0x20, 0x30]).all()


def test_map_dialog(win, qtbot, monkeypatch):
    from buildwatch.ui import mapdialog
    monkeypatch.setattr(mapdialog.MapView, "_fetch", lambda self: None)
    dlg = mapdialog.MapDialog(win)
    qtbot.addWidget(dlg)
    dlg.show()
    dlg.view.zoom = 6
    dlg._update_info()
    assert not dlg.accept_btn.isEnabled()
    dlg._go(geo.Place("12, Marktplatz, München, Bayern", 48.137, 11.575, "DE-BY"))
    assert dlg.place_name == "Marktplatz 12"
    assert dlg.view.zoom == 19 and dlg.accept_btn.isEnabled() and dlg.aerial.isEnabled()
    dlg._to_aerial()
    assert dlg.view.source.key == "dop-by"
    dlg.view._load.stop()
    tile = QImage(512, 512, QImage.Format.Format_RGB32)
    tile.fill(0xFF336699)
    for k in dlg.view._visible():
        dlg.view.tiles[k] = tile
    dlg.with_buildings.setChecked(False)
    dlg.take()
    assert dlg.image.width() == 2 * dlg.view.width()
    lat = geo.unproject(*dlg.view.center)[0]
    assert dlg.m_per_px == pytest.approx(geo.ground_m_per_px(lat, 19) / 2)
    assert dlg.image.pixelColor(5, 5).name() == "#336699"
    dlg.buildings = [([(10, 10), (100, 10), (100, 100)], 6.0, [])]
    win.add_map(dlg)
    s = win.doc.sheet
    assert s.m_per_px and s.attribution and s.obstacles[0].solid and win.doc.project.address == "Marktplatz 12"
    win.canvas.grab()


def test_map_zoom_keeps_point_under_cursor(win, qtbot, monkeypatch):
    from buildwatch.ui import mapdialog
    monkeypatch.setattr(mapdialog.MapView, "_fetch", lambda self: None)
    v = mapdialog.MapView(mapdialog.Net(win))
    qtbot.addWidget(v)
    v.resize(800, 600)
    v.go(48.0, 11.0, 15)
    pos = QPointF(620, 130)

    def world():
        r = v.ref()
        return r.x + pos.x() * r.per_px, r.y - pos.y() * r.per_px
    before = world()
    v.zoom_by(1, pos)
    assert world() == pytest.approx(before)


def test_templates(win, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QInputDialog
    win.data_dir = tmp_path
    with_plan(win)
    d = products.create(products.find("Axis P1488-LE"), 5, 5)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Hofkamera", True))
    win.save_template(d)
    assert json.loads((tmp_path / "vorlagen.json").read_text())[0]["name"] == "Hofkamera"
    t = win._load_templates()[0]
    e = win.canvas.place_device(t["type"], 9, 9, t["werte"])
    assert e.product == "Axis P1488-LE" and e.name == "K01" and (e.x, e.y) == (9, 9)


def test_copies_do_not_share_lists(win):
    with_plan(win)
    a = products.create(products.find("Axis P3738-PLE"), 5, 5)
    win.doc.sheet.devices.append(a)
    win.doc.duplicate([a], 10)
    b = win.doc.sheet.devices[1]
    assert b.heads is not a.heads and b.id != a.id
    assert catalog.create("cam_multi", 0, 0).heads is not catalog.create("cam_multi", 0, 0).heads


def test_drag_from_palette_and_context_free_paste(win, qtbot):
    """Einfügen: Bild wird Plan, Kopie eines Geräts bekommt neuen Namen."""
    QApplication.clipboard().setImage(plan(400, 300))
    win.canvas.setFocus()
    win.paste()
    assert win.doc.sheet.width == 400
    win.canvas.place_device("cam_dome", 50, 50)
    win.copy()
    win.paste()
    assert [d.name for d in win.doc.sheet.devices] == ["K01", "K02"]


def test_huge_plan_is_limited(monkeypatch):
    monkeypatch.setattr(importer, "MAX_PIXELS", 10_000)
    s = importer.from_image(plan(1000, 500), "x").sheet
    assert s.width * s.height <= 10_000 and s.width == pytest.approx(2 * s.height, abs=2)


def test_pdf_import_with_scale(tmp_path, win, qtbot):
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageSize, QPainter, QPdfWriter
    f = tmp_path / "plan.pdf"
    w = QPdfWriter(str(f))
    w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    w.setPageMargins(QMarginsF(0, 0, 0, 0))
    p = QPainter(w)
    p.drawText(2000, 2000, "Erdgeschoss Maßstab 1:100")
    w.newPage()
    p.drawText(2000, 2000, "Seite zwei")
    p.end()
    assert importer.pdf_pages(f) == 2
    imp = importer.load_pdf(f, 0)
    from buildwatch import detect
    c = detect.detect(importer.to_array(imp.image), imp.pdf_m_per_px, imp.pdf_text)
    # A4 ist 0,21 m breit, bei 1:100 also 21 m
    assert c[0].m_per_px * imp.sheet.width == pytest.approx(21, rel=0.005)
    bad = tmp_path / "x.pdf"
    bad.write_bytes(b"%PDF-kaputt")
    with pytest.raises(importer.ImportFailed):
        importer.pdf_pages(bad)


def test_catalog_filters(win):
    view = win.devices.catalog
    win.devices.search.setText("Kuppel")
    n = view.list.count()
    view.chips["außen"].setChecked(True)
    view.chips["4k"].setChecked(True)
    assert 0 < view.list.count() < n and view.count.text() == f"{view.list.count()} Modelle"
    view.chips["innen"].setChecked(True)
    assert not view.chips["außen"].isChecked()
    win.devices.search.setText("gibtsnicht")
    assert not view.none.isHidden() and view.list.isHidden()
    view.clear()
    assert win.devices.search.text() == "" and view.list.count() == len(products.all_products()) and not view.chips["4k"].isChecked()
    view.forms["ptz"].setChecked(True)
    assert {view.list.item(i).data(Qt.ItemDataRole.UserRole).form for i in range(view.list.count())} == {"ptz"}
    win.devices.search.setText("Rauchmelder")  # nicht bei Axis, also der erste Hersteller mit Treffern
    assert win.devices.tabs.currentWidget() is win.devices.catalogs and win.devices.catalogs.maker == "Hekatron"


def test_fold_remembers_state(win, qtbot):
    from buildwatch.ui.widgets import Fold
    with_plan(win)
    a = win.canvas.place_device("cam_bullet", 100, 100)
    b = win.canvas.place_device("cam_dome", 300, 300)
    get = lambda: next(f for f in win.inspector.findChildren(Fold) if f.title == "Bild")
    assert get().body.isHidden() and "×" in get().info.text()
    get().head.click()
    win.doc.select([a.id])
    assert not get().body.isHidden() and get().info.text() == ""
    get().head.click()


def test_unselected_cameras_step_back(win):
    s = with_plan(win)
    a = win.canvas.place_device("cam_bullet", 100, 100)
    win.canvas.place_device("cam_bullet", 700, 100)
    win.doc.select([])
    q = next(b for b in reversed(win.doc.coverages()[a.id].bands) if not b.is_empty).representative_point()
    p = win.canvas.to_win(q.x / s.m_per_px, q.y / s.m_per_px).toPoint()
    free = win.canvas.grab().toImage().pixelColor(p).name()
    win.doc.select([s.devices[1].id])
    assert win.canvas.grab().toImage().pixelColor(p).name() != free


def test_all_tools_stay_visible_in_a_low_window(win, qtbot):
    with_plan(win)
    for h in (600, 900):
        win.resize(1100, h)
        QApplication.processEvents()
        QApplication.processEvents()
        for a in win.tool_actions.values():
            w = win.rail.widgetForAction(a)
            assert w.isVisible() and w.geometry().bottom() <= win.rail.height(), (h, a.text())


def test_more_catalog_filters(win):
    view = win.devices.catalog
    models = lambda: {view.list.item(i).data(Qt.ItemDataRole.UserRole).model for i in range(view.list.count())}
    view.chips["ptrz"].setChecked(True)
    assert "Q3628-VE" in models() and view.list.count() == 9
    assert not view.forms["ptz"].isEnabled() and view.chips["außen"].isEnabled()  # sonst wäre die Liste leer
    view.chips["motorzoom"].setChecked(True)
    view.limits["min_mp"].setCurrentIndex(view.limits["min_mp"].findData(8))
    assert view.more_btn.text() == "Filter (3)"
    assert models() == {"Q3628-VE", "P3408-VE", "P3748-PLVE"}
    view.chips["ohnemikrofon"].setChecked(True)
    assert view.chips["mikrofon"].isEnabled() is False and "P3408-VE" not in models()
    view.clear()
    assert view.list.count() == len(products.all_products()) and view.more_btn.text() == "Filter"
    assert all(b.isEnabled() for b in view.chips.values())


def test_filters_are_remembered_per_place(win, qtbot):
    from buildwatch.ui.devices import CatalogView, DevicePanel, ProductDialog
    a = ProductDialog(win, "", "iec")
    qtbot.addWidget(a)
    a.view.chips["außen"].setChecked(True)
    a.view.limits["min_mp"].setCurrentIndex(2)
    a.view.forms["dome"].setChecked(True)
    a.view.sort.setCurrentIndex(a.view.sort.findData("ir"))
    a.view.flip.setChecked(True)
    a.view.angle[0].setValue(90)
    a.view.zones[500].setValue(5)
    a.search.setText("P32")  # Suchtext ist kein Filter
    a.reject()
    b = ProductDialog(win, "", "iec")
    qtbot.addWidget(b)
    v = b.view
    assert v.chips["außen"].isChecked() and v.limits["min_mp"].currentData() == 5 and v.forms["dome"].isChecked()
    assert v.sort.currentData() == "ir" and v.flip.isChecked()
    assert v.angle[0].value() == 90 and v.zones[500].value() == 5 and b.search.text() == ""
    assert v.more_btn.text() == "Filter (5)" and v.clear_all.isEnabled()
    side = DevicePanel([])
    qtbot.addWidget(side)
    assert side.catalog.list.count() == len(products.all_products())  # linke Liste hat eigene Filter
    v.clear()
    c = CatalogView("modellwechsel")
    qtbot.addWidget(c)
    assert c.list.count() == len(products.all_products())
    for junk in ("{", "[1]", '{"chips": 3}', '{"chips": ["gibtsnicht"], "limits": {"min_mp": 7}, "reach": {"a": 1}}', '{"angle": [null]}',
                 '{"chips": ["außen", "innen"], "form": "alt"}',
                 '{"lines": ["X"], "series": "P99", "forms": [3], "sort": "alt", "flip": 1}'):
        QSettings().setValue("katalog/modellwechsel", junk)
        c = CatalogView("modellwechsel")
        qtbot.addWidget(c)
        assert c.list.count() == len(products.all_products()), junk


def test_saved_filter_never_swaps_model_silently(win, qtbot):
    from buildwatch.ui.devices import ProductDialog
    QSettings().setValue("katalog/modellwechsel", '{"form": "ptz"}')
    d = ProductDialog(win, "Axis P3285-LVE 29 mm")
    qtbot.addWidget(d)
    assert d.product() is None and not d.ok.isEnabled() and "P3285-LVE" in d.missing.text()
    d.view.list.setCurrentRow(0)
    assert d.ok.isEnabled()
    d.view.clear()
    assert not d.missing.text()


def test_zone_filter_sets_lens_and_follows_norm(win, qtbot):
    from buildwatch import coverage, optics
    with_plan(win)
    view = win.devices.catalog
    view.zones[500].setValue(6)
    row = next(i for i in range(view.list.count()) if view.list.item(i).data(Qt.ItemDataRole.UserRole).name == "Axis Q1728-LE 13 mm")
    assert view.list.item(row).data(Qt.ItemDataRole.UserRole + 1) == "Ermessen bis 8 m"
    view.picked.emit(view.list.item(row).data(Qt.ItemDataRole.UserRole))
    click(qtbot, win, 300, 300)
    d = win.doc.sheet.devices[0]
    assert d.product == "Axis Q1728-LE 13 mm" and 49 < d.hfov < 108
    assert coverage.ground(optics.distance_for(500, d.res_w, d.hfov, d.lens), d.height - 1.6) >= 6  # wie im Plan angezeigt
    win.doc.project.settings.norm = "en"
    win.doc.touch()
    assert list(view.zones) == [250, 125, 62.5, 25] and view.list.count() == len(products.all_products())  # Ermessen gibt es dort nicht
    win.doc.project.settings.norm = "iec"
    win.doc.touch()
    assert view.zones[500].value() == 6


def test_zone_help(win, qtbot):
    from PySide6.QtWidgets import QLabel
    from buildwatch.ui.zonehelp import ZoneHelp
    for norm, levels in ((k, v[1]) for k, v in catalog.NORMS.items()):
        w = ZoneHelp(norm)
        qtbot.addWidget(w)
        text = " ".join(x.text() for x in w.findChildren(QLabel))
        assert all(v.name in text and v.more and v.more in text for v in levels)


def test_filter_popup_stays_inside_window(win, qtbot):
    win.resize(960, 600)
    win.devices.tabs.setCurrentIndex(1)
    QApplication.processEvents()
    v = win.devices.catalog
    v._show_more()
    QApplication.processEvents()
    top = win.mapToGlobal(QPoint(0, 0))
    assert v.more.x() >= top.x() and v.more.x() + v.more.width() <= top.x() + win.width()
    assert v.more.y() >= top.y() and v.more.y() + v.more.height() <= top.y() + win.height() + 4  # Rahmen der Testumgebung
    v.more.hide()
    from buildwatch.ui.devices import ProductDialog
    d = ProductDialog(win)
    qtbot.addWidget(d)
    d.show()
    assert not d.view.more.isWindow() and d.view.more.isVisible() and d.view.list.width() > 250


# --- Geschosse ---
def with_house(win):
    s = with_plan(win, 0.05)  # 50 x 40 m
    s.obstacles.append(Obstacle(kind="building", points=[(300, 300), (600, 300), (600, 500), (300, 500)], height=6, closed=True, solid=True))
    win.doc.touch()
    win.doc.commit()
    return s


def test_camera_in_a_building_offers_a_floor(win, qtbot):
    from PySide6.QtWidgets import QPushButton
    s = with_house(win)
    d = win.canvas.place_device("cam_bullet", 400, 400)
    b = next(b for b in win.inspector.findChildren(QPushButton) if b.text().startswith("Innenraum anlegen"))
    assert not b.isHidden() and win.doc.coverages()[d.id].visible.is_empty
    b.click()
    qtbot.waitUntil(lambda: bool(s.floors))
    assert d.floor == s.floors[0].id == win.doc.floor and win.doc.selection == {d.id}
    assert not win.doc.coverages()[d.id].visible.is_empty
    assert win.floorbar.buttons[d.floor].isChecked()


def test_floors_draw_select_undo_and_delete(win, qtbot, monkeypatch):
    s = with_house(win)
    out = win.canvas.place_device("cam_bullet", 100, 400)
    f = win.doc.add_floor("Balkon 1. Etage", 3.0, False)
    assert not win.doc.selection and win.doc.floor == f.id
    win.tool_actions["area"].trigger()
    for x, y in ((320, 500), (500, 500), (500, 560)):
        click(qtbot, win, x, y)
    click(qtbot, win, 320, 560)
    qtbot.keyClick(win.canvas, Qt.Key.Key_Return)
    area = s.obstacles[-1]
    assert (area.kind, area.floor, area.closed, area.solid) == ("area", f.id, True, False)
    d = win.canvas.place_device("cam_bullet", 340, 520)
    assert d.floor == f.id and not win.doc.coverages()[d.id].visible.is_empty
    # Das Gebäude liegt auf einer anderen Ebene und fängt keine Klicks ab
    win.canvas.set_tool("select")
    click(qtbot, win, 450, 350)
    assert not win.doc.selection and win.doc.floor == f.id
    click(qtbot, win, out.x, out.y)  # ein Gerät draußen wechselt die Ebene
    assert win.doc.selection == {out.id} and win.doc.floor == ""
    win.floorbar.others.setChecked(False)
    click(qtbot, win, d.x, d.y)
    assert win.doc.selection != {d.id}
    win.floorbar.others.setChecked(True)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    from buildwatch.ui import floorbar
    floorbar.remove(win, win.doc, f.id)
    assert not s.floors and [e.id for e in s.devices] == [out.id] and len(s.obstacles) == 1
    win.doc.undo()
    s = win.doc.sheet
    assert [g.id for g in s.floors] == [f.id] and len(s.devices) == 2


def test_paste_goes_to_the_chosen_floor(win):
    s = with_house(win)
    win.canvas.place_device("cam_bullet", 100, 400)
    win.copy()
    f = win.doc.add_floor("Innenraum EG", 0, True)
    win.paste()
    assert [d.floor for d in s.devices] == ["", f.id]


def test_floors_in_pdf_and_lists(win, tmp_path):
    import pypdfium2
    s = with_house(win)
    win.canvas.place_device("cam_bullet", 100, 400)
    f = win.doc.add_floor("Innenraum EG", 0, True)
    win.canvas.place_device("cam_bullet", 400, 400)
    win.doc.project.prints.toc = False
    out = tmp_path / "plan.pdf"
    report.write_pdf(win.doc, str(out), win.canvas.opt)
    pdf = pypdfium2.PdfDocument(str(out))
    text = [p.get_textpage().get_text_range() for p in pdf]
    pdf.close()
    assert "alle Geschosse" in text[0] and "2 ×" in text[0]
    assert "EG, Außen" in text[1] and "1 ×" in text[1] and "EG, Innenraum EG" in text[2]
    assert "EG, Innenraum EG" in report.csv_text(win.doc) and s.views() == [None, "", f.id]


def listed(view):
    return [view.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(view.list.count())]


def test_product_lines_series_and_counts(win):
    view = win.devices.catalog
    total = {k: b.n for k, b in view.lines.items()}
    assert sum(total.values()) == len(products.all_products()) and all(total.values())
    view.lines["P"].setChecked(True)
    assert {p.line for p in listed(view)} == {"P"} and view.list.count() == total["P"] and view.lines["M"].n == total["M"]
    view.lines["Q"].setChecked(True)
    assert view.list.count() == total["P"] + total["Q"]  # mehrere Linien ergänzen sich
    assert view.series.findData("P32") > 0 > view.series.findData("M10")
    view.series.setCurrentIndex(view.series.findData("P32"))
    assert {p.series for p in listed(view)} == {"P32"}
    view.lines["P"].setChecked(False)  # die Serie gehört nicht mehr dazu
    assert not view.series.currentData() and view.list.count() == total["Q"]
    view.clear()
    view.forms["dome"].setChecked(True)
    n = view.forms["bullet"].n
    view.forms["bullet"].setChecked(True)
    assert sum(p.form == "bullet" for p in listed(view)) == n and {p.form for p in listed(view)} == {"dome", "bullet"}


def test_active_filters_show_as_tags(win):
    from PySide6.QtWidgets import QPushButton
    view = win.devices.catalog
    assert not view.tags.items and view.clear_btn.isHidden()
    view.lines["M"].setChecked(True)
    view.chips["außen"].setChecked(True)
    view.angle[0].setValue(90)
    view.zones[500].setValue(4)
    tags = [w for w in view.tags.items if isinstance(w, QPushButton)]
    assert [b.text() for b in tags] == ["M-Linie  ×", "Außen  ×", "ab 90°  ×", "Ermessen 4 m  ×"]
    assert view.tabs.tabText(0) == "Modell (2)" and view.tabs.tabText(1) == "Bild, Reichweite (2)"
    n = view.list.count()
    tags[2].click()
    assert view.angle[0].value() == 0 and view.list.count() >= n and len(view.tags.items) == 3
    view.tags.items[0].click()
    assert not view.lines["M"].isChecked()


def test_sort_catalog(win):
    from buildwatch.ui.catalogview import SORTS, facts
    view = win.devices.catalog
    start = listed(view)
    for key, _, value, down, _ in SORTS:
        view.sort.setCurrentIndex(view.sort.findData(key))
        got = listed(view)
        assert sorted(p.name for p in got) == sorted(p.name for p in start)
        if value:
            v = [value(p) for p in got]
            known = [x for x in v if x is not None]
            assert v[:len(known)] == known == sorted(known, reverse=down), key
            view.flip.setChecked(True)
            v = [value(p) for p in listed(view)]
            assert v[:len(known)] == sorted(known, reverse=not down), key
    view.sort.setCurrentIndex(0)
    assert listed(view) == start and not view.flip.isChecked()
    names = {"dome": "Dome", "bullet": "Bullet", "box": "Box", "ptz": "PTZ", "fisheye": "Fisheye", "pano": "Panorama",
             "multi": "Mehrfachsensor", "modular": "Modular"}
    assert all(facts(p, long, "IK10").split(", ")[0].endswith(names[p.form]) for p in start for long in (False, True))


def test_filters_of_older_versions_still_apply(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView
    for old in ('{"form": "ptz", "chips": ["außen"]}', '{"form": "", "chips": ["ptz", "außen"]}'):
        QSettings().setValue("katalog/alt", old)
        v = CatalogView("alt")
        qtbot.addWidget(v)
        assert {p.form for p in listed(v)} == {"ptz"} and v.chips["außen"].isChecked()


def test_suggestion_ignores_and_keeps_saved_filters(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView
    saved = '{"forms": ["ptz"], "chips": ["außen", "4k"], "limits": {"min_mp": 8}, "sort": "name", "flip": true}'
    QSettings().setValue("katalog/modellwechsel", saved)
    v = CatalogView("modellwechsel")
    qtbot.addWidget(v)
    assert v.has_saved() and {p.form for p in listed(v)} == {"ptz"}
    assert v.suggest("cam_dome")
    assert [p.form for p in listed(v)] == ["dome"] * DOMES
    assert v.sort.currentData() == "name" and v.flip.isChecked()  # Sortierung ist kein Filter
    v.add_saved()
    assert v.forms["dome"].isChecked() and not v.forms["ptz"].isChecked()
    assert v.chips["außen"].isChecked() and v.limits["min_mp"].currentData() == 8
    assert 0 < v.list.count() < 56 and {p.form for p in listed(v)} == {"dome"}
    v.clear()
    assert v.list.count() == len(products.all_products())
    assert QSettings().value("katalog/modellwechsel") == saved


def test_adding_saved_filters_keeps_what_is_set_now(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView
    QSettings().setValue("katalog/modellwechsel", '{"chips": ["außen", "ir"], "limits": {"min_mp": 8}, "angle": [90, 0], "reach": {"500": 4}}')
    v = CatalogView("modellwechsel")
    qtbot.addWidget(v)
    v.suggest("cam_dome")
    v.chips["innen"].setChecked(True)
    v.limits["min_mp"].setCurrentIndex(1)
    v.zones[125].setValue(3)
    v.add_saved()
    assert v.chips["innen"].isChecked() and not v.chips["außen"].isChecked() and v.chips["ir"].isChecked()
    assert v.limits["min_mp"].currentData() == 4 and v.angle[0].value() == 90
    assert v.zones[125].value() == 3 and v.zones[500].value() == 4


def test_suggestion_for_tele_and_door_station(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView
    v = CatalogView("modellwechsel")
    qtbot.addWidget(v)
    v.sort.setCurrentIndex(1)
    assert not v.has_saved() and not v.suggest("cam_door") and v.list.count() == len(products.all_products())
    v.chips["außen"].setChecked(True)  # ohne Vorschlag wird weiter gespeichert
    assert v.has_saved()
    assert v.suggest("cam_tele") and v.chips["tele"].isChecked() and not any(b.isChecked() for b in v.forms.values())
    assert listed(v) and all(p.hfov[1] <= 35 for p in listed(v))


def test_rough_plan_is_suggested_in_the_model_dialog(win, qtbot, monkeypatch):
    from buildwatch.ui import window
    QSettings().setValue("katalog/modellwechsel", '{"forms": ["ptz"], "chips": ["außen"]}')
    with_plan(win)
    d = win.canvas.place_device("cam_dome", 300, 300)
    d.product = "Dome Eingang"
    seen = []

    class Dialog(window.ProductDialog):
        def exec(self):
            seen.append(self)
            return True
    monkeypatch.setattr(window, "ProductDialog", Dialog)
    win.pick_product()
    dlg = seen[0]
    assert dlg.plan_note.text() == "Geplant ist „Dome-Kamera“. Gespeicherte Filter sind aus."
    assert not dlg.missing.text() and not dlg.saved_btn.isHidden() and dlg.view.list.count() == DOMES
    assert products.find(d.product).form == "dome"  # erstes Modell ist vorgewählt und wurde übernommen
    dlg.saved_btn.click()
    assert dlg.plan_note.text().endswith("Gespeicherte Filter sind dazugenommen.") and dlg.saved_btn.isHidden()
    assert dlg.view.forms["dome"].isChecked() and dlg.view.chips["außen"].isChecked()
    win.pick_product()  # Modell steht fest: gespeicherte Filter wie bisher
    assert not seen[1].plan_note.text() and seen[1].view.forms["ptz"].isChecked()


def test_model_dialog_for_door_station_and_empty_combination(win, qtbot):
    from buildwatch.ui.devices import ProductDialog
    door = ProductDialog(win, planned="cam_door")
    qtbot.addWidget(door)
    assert door.plan_note.text() == "Für „Türstation mit Kamera“ hat der Katalog keine Modelle."
    assert door.saved_btn.isHidden() and door.view.list.count() == len(products.all_products())
    QSettings().setValue("katalog/modellwechsel", '{"chips": ["radar"]}')
    dome = ProductDialog(win, planned="cam_dome")
    qtbot.addWidget(dome)
    assert dome.ok.isEnabled()
    dome.saved_btn.click()
    assert dome.view.list.count() == 0 and not dome.view.none.isHidden() and not dome.ok.isEnabled()


def test_door_station_never_gets_a_camera_preselected(win, qtbot):
    from buildwatch.ui.devices import ProductDialog
    door = ProductDialog(win, planned="cam_door")
    qtbot.addWidget(door)
    assert door.product() is None and not door.ok.isEnabled() and not door.missing.text()
    door.view.list.setCurrentRow(0)
    assert door.ok.isEnabled()


def test_plan_note_is_never_a_window_of_its_own(win, qtbot):
    from PySide6.QtCore import QEvent, QObject
    from buildwatch.ui.devices import ProductDialog
    QSettings().setValue("katalog/modellwechsel", '{"chips": ["außen"]}')
    stray = []

    class Watch(QObject):
        def eventFilter(self, o, e):
            if e.type() == QEvent.Type.Show and o.isWidgetType() and o.isWindow():
                stray.append(o)
            return False
    watch = Watch()
    QApplication.instance().installEventFilter(watch)
    try:
        dlg = ProductDialog(win, planned="cam_dome")
        qtbot.addWidget(dlg)
    finally:
        QApplication.instance().removeEventFilter(watch)
    assert dlg.plan_note not in stray and dlg.saved_btn not in stray and not dlg.saved_btn.isHidden()


def test_plan_note_stays_true_after_reset(win, qtbot):
    from buildwatch.ui.devices import ProductDialog
    QSettings().setValue("katalog/modellwechsel", '{"forms": ["ptz"], "chips": ["außen"]}')
    dlg = ProductDialog(win, planned="cam_dome")
    qtbot.addWidget(dlg)
    dlg.saved_btn.click()
    dlg.view.clear()
    assert dlg.plan_note.text().endswith("Gespeicherte Filter sind aus.") and not dlg.saved_btn.isHidden()
    dlg.saved_btn.click()  # die geplante Art gilt wieder, nicht die gespeicherte Bauform
    assert {p.form for p in listed(dlg.view)} == {"dome"} and dlg.view.chips["außen"].isChecked()
    QSettings().setValue("katalog/modellwechsel", '{"forms": ["ptz"]}')  # hier gibt es nichts dazuzunehmen
    dlg = ProductDialog(win, planned="cam_dome")
    qtbot.addWidget(dlg)
    assert dlg.saved_btn.isHidden() and dlg.plan_note.text() == "Geplant ist „Dome-Kamera“."


def test_adding_saved_filters_keeps_the_chosen_series(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView
    QSettings().setValue("katalog/modellwechsel", '{"lines": ["M"], "chips": ["außen"]}')
    v = CatalogView("modellwechsel")
    qtbot.addWidget(v)
    v.suggest("cam_dome")
    v.series.setCurrentIndex(v.series.findData("P32"))
    v.add_saved()
    assert v.series.currentData() == "P32" and not v.lines["M"].isChecked() and v.chips["außen"].isChecked()


def test_cut_buildings_from_a_zone(win, qtbot, tmp_path):
    from PySide6.QtWidgets import QCheckBox
    s = with_plan(win, 0.1)
    z = Zone(name="Hof", points=[(100, 100), (600, 100), (600, 500), (100, 500)])
    s.zones.append(z)
    s.obstacles.append(Obstacle(kind="building", points=[(200, 200), (300, 200), (300, 300), (200, 300)], closed=True, solid=True))
    win.doc.touch()
    win.doc.commit()
    win.doc.select([z.id])

    def boxes():
        return {c.text(): c for c in win.inspector.findChildren(QCheckBox) if c.text().startswith("Gebäude")}
    assert list(boxes()) == ["Gebäude 1, 100,0 m²"]
    s.obstacles.append(Obstacle(kind="building", points=[(400, 200), (450, 200), (450, 300), (400, 300)], closed=True, solid=True))
    win.doc.touch()
    win.doc.commit()
    boxes()["Gebäude 2, 50,0 m²"].click()
    assert z.cut == [s.obstacles[1].id]
    qtbot.waitUntil(lambda: [r.area for r in win.doc.zone_results] == [pytest.approx(1950)])
    assert "Ohne Gebäude 2 (50,0 m²)" in report.zone_text(win.doc, z, win.doc.zone_results[0])
    win.grab()
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    win.doc.undo()
    assert win.doc.sheet.zones[0].cut == []


def test_reset_single_filter_fields_and_all(win):
    from buildwatch.ui.widgets import FieldReset
    view = win.devices.catalog

    def x(field):
        return field.findChild(FieldReset)
    fields = [*view.limits.values(), view.series, *view.angle, *view.zones.values()]
    assert all(x(f).isHidden() for f in fields) and not view.clear_all.isEnabled()
    for f in fields:
        f.setCurrentIndex(1) if hasattr(f, "setCurrentIndex") else f.setValue(5)
    assert not any(x(f).isHidden() for f in fields)
    for i, f in enumerate(fields):  # jedes leert nur sich selbst
        x(f).click()
        assert x(f).isHidden() and not any(x(g).isHidden() for g in fields[i + 1:])
    assert not view._active() and view.list.count() == len(products.all_products())
    for f in fields:
        f.setCurrentIndex(1) if hasattr(f, "setCurrentIndex") else f.setValue(5)
    for b in (*view.lines.values(), *view.forms.values(), *view.chips.values()):
        b.setChecked(True)
    view.reach[62.5] = 7  # gemerkt für die andere Norm
    win.devices.search.setText("P32")
    view.sort.setCurrentIndex(3)
    view.clear_all.click()
    assert not view._active() and not view.reach and win.devices.search.text() == "" and view.sort.currentIndex() == 3
    assert view.list.count() == len(products.all_products()) and all(x(f).isHidden() for f in fields) and not view.clear_all.isEnabled()


def test_exclude_criteria(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView
    view = win.devices.catalog
    everything = listed(view)
    dome = view.forms["dome"]
    dome.click()
    only = listed(view)
    dome.click()  # zweiter Klick schließt aus
    assert dome.banned and not dome.isChecked() and dome.isEnabled() and dome.n == len(only)
    assert listed(view) == [p for p in everything if p.form != "dome"]
    view.lines["Q"].click()
    view.lines["Q"].click()
    view.chips["innen"].click()
    view.chips["innen"].click()
    left = listed(view)
    assert left == [p for p in everything if p.form != "dome" and p.line != "Q" and p.outdoor]
    assert all(b.n >= 0 for b in view.forms.values()) and view.forms["bullet"].n == sum(p.form == "bullet" for p in left)
    assert [b.text() for b in view.tags.items] == ["ohne Q-Linie  ×", "ohne Dome  ×", "ohne Innen  ×"]
    again = CatalogView("liste")
    qtbot.addWidget(again)
    assert listed(again) == left  # bleibt gespeichert
    view.tags.items[1].click()
    assert not dome.banned and any(p.form == "dome" for p in listed(view))
    view.chips["außen"].click()  # hebt den Ausschluss des Gegenstücks auf
    assert not view.chips["innen"].banned
    view.clear_all.click()
    assert listed(view) == everything and not view._active()
    view.series.setCurrentIndex(view.series.findData("P32"))
    view.series_out.setChecked(True)
    assert listed(view) == [p for p in everything if p.series != "P32"] and view.tags.items[0].text() == "ohne Serie P32  ×"
    assert view.lines["P"].n == sum(p.line == "P" and p.series != "P32" for p in everything)
    view.series.setCurrentIndex(0)
    assert listed(view) == everything and not view.series_out.isChecked() and not view.series_out.isEnabled()
    QSettings().setValue("katalog/liste", '{"forms": ["dome"], "out": {"forms": ["dome", "alt"], "chips": 3}}')
    assert len(listed(CatalogView("liste"))) == len(products.all_products())
    QSettings().setValue("katalog/liste", '{"forms": ["dome"], "out": {"forms": ["dome", "alt"]}}')
    assert {p.form for p in listed(CatalogView("liste"))} == {"dome"}


def test_model_dialog_resets_in_the_filter_panel(win):
    from buildwatch.ui.devices import ProductDialog
    from buildwatch.ui.widgets import FieldReset
    d = ProductDialog(win, "")
    d.show()
    d.view.zones[500].setValue(8)
    assert d.view.clear_btn.isHidden() and d.view.clear_all.isEnabled()
    d.view.zones[500].findChild(FieldReset).click()
    assert d.view.zones[500].value() == 0 and not d.view.clear_all.isEnabled()
    d.close()


def test_painter_is_closed_after_an_error(win, monkeypatch):
    """Ein offener QPainter lässt Qt nach einem Rechenfehler abstürzen."""
    ended = []

    class Painter:
        def __init__(self, widget): pass
        def end(self): ended.append(1)
    monkeypatch.setattr("buildwatch.ui.canvas.QPainter", Painter)
    monkeypatch.setattr(win.canvas, "_paint", lambda p: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        win.canvas.paintEvent(None)
    assert ended == [1]
    monkeypatch.undo()


def test_scale_dialog(win, qtbot):
    s = with_plan(win, None)

    def answer():
        dlg = QApplication.activeModalWidget()
        dlg.findChild(QDoubleSpinBox).setValue(10)
        dlg.accept()
    QTimer.singleShot(100, answer)
    win.ask_length((100, 100), (600, 100))
    assert s.m_per_px == pytest.approx(0.02)


def test_adding_saved_filters_respects_exclusions(win, qtbot):
    from buildwatch.ui.catalogview import CatalogView

    def view(saved, plan="cam_dome"):
        QSettings().setValue("katalog/modellwechsel", json.dumps(saved))
        v = CatalogView("modellwechsel")
        qtbot.addWidget(v)
        v.suggest(plan)
        assert not v._out()["chips"] and not v._out()["lines"]  # der Vorschlag beginnt ohne Ausschlüsse
        return v
    v = view({"out": {"forms": ["dome"]}})  # „ohne Dome“ widerspricht der geplanten Art
    assert not v.has_saved()
    v.add_saved()
    assert {p.form for p in listed(v)} == {"dome"} and not v.forms["dome"].banned
    v = view({"out": {"lines": ["M"], "chips": ["außen"]}})
    assert v.has_saved()
    v.add_saved()
    assert listed(v) and all(p.line != "M" and not p.outdoor and p.form == "dome" for p in listed(v))
    v = view({"series": "P32", "out": {"series": True}})
    assert v.has_saved()
    v.add_saved()
    assert listed(v) and all(p.series != "P32" for p in listed(v))
    v = view({"chips": ["außen"], "lines": ["M"], "forms": ["ptz"]})  # gerade ausgeschlossen geht vor
    v.apply_state({"out": {"chips": ["außen"], "lines": ["M"], "forms": ["dome"]}})
    v.add_saved()
    assert v.chips["außen"].banned and v.lines["M"].banned and v.forms["dome"].banned
    v = view({"out": {"lines": ["P"], "chips": ["innen", "tele"]}}, "cam_tele")
    v.series.setCurrentIndex(v.series.findData("P32"))
    v.chips["innen"].setChecked(True)
    v.add_saved()
    assert v.chips["innen"].isChecked() and v.chips["tele"].isChecked() and not v.lines["P"].banned and v.series.currentData() == "P32"
