

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QInputDialog, QLineEdit, QPushButton

from buildwatch import catalog, products
from buildwatch.model import Project, Variant
from buildwatch.ui import details
from buildwatch.ui.widgets import Combo, Spin
from test_ui import plan, win, with_plan  # noqa: F401


def named(win, name, cls):
    return next(w for w in win.inspector.widget().findChildren(cls) if w.accessibleName() == name)


def planned(win):
    s = with_plan(win)
    for key, x, name in (("switch", 800, "SW01"), ("nvr", 850, "NVR01"), ("ups", 900, "USV01")):
        d = catalog.create(key, x, 700)
        d.name = name
        s.devices.append(d)
    for i in (1, 2):
        d = products.create(products.find("Axis P3288-LVE"), 150 * i, 200)
        d.name = f"K0{i}"
        s.devices.append(d)
    win.doc.touch()
    return s


def test_every_device_type_has_a_working_form(win):
    s = with_plan(win)
    for key in catalog.TYPES:
        d = catalog.create(key, 100, 100)
        s.devices.append(d)
        win.doc.select([d.id])
        win.inspector.refresh()


def test_camera_fields_reach_all_selected(win):
    s = planned(win)
    cams = [d for d in s.devices if catalog.is_camera(d)]
    win.doc.select([d.id for d in cams])
    w = named(win, "Rekorder", Combo)
    w.setCurrentIndex(w.findData(s.devices[1].id))
    assert {d.recorder for d in cams} == {s.devices[1].id}
    w = named(win, "Zielstufe", Combo)
    w.setCurrentIndex(w.findData(250.0))
    named(win, "Abstand zum Ziel", Spin).setValue(12)
    assert all(d.goal == 250 and d.goal_dist == 12 for d in cams)
    assert cams[0].retention_days is None


def test_cable_between_devices_assigns_the_switch(win):
    s = planned(win)
    cam, sw = s.devices[3], s.devices[0]
    win.canvas.set_tool("cable")
    win.canvas.points = [(cam.x, cam.y), (400, 500), (sw.x, sw.y)]
    win.canvas.finish()
    c = s.cables[-1]
    assert (c.start, c.end, c.name, cam.switch) == (cam.id, sw.id, "W01", sw.id)


def test_members_and_double_port(win):
    s = planned(win)
    sw, cams = s.devices[0], s.devices[3:]
    details.set_members(cams, sw, "switch", {c.id for c in cams})
    for c in cams:
        c.port = 4
    win.doc.select([cams[0].id])
    assert any("doppelt" in w.text() for w in win.inspector.widget().findChildren(type(details.label(""))))
    details.set_members(cams, sw, "switch", {cams[0].id})
    assert (cams[1].switch, cams[1].port, cams[0].port) == ("", 0, 4)


def test_accessories_fit_the_model(win):
    s = planned(win)
    d = s.devices[3]
    d.accessories = ["Sonderhalter"]
    dlg = details.AccessoryDialog(win, d)
    assert dlg.list.rowCount() > 5 and dlg.chosen() == ["Sonderhalter"]
    dlg.search.setText("sonderhalter")
    assert sum(not dlg.list.isRowHidden(i) for i in range(dlg.list.rowCount())) == 1
    dlg.own.setText("Kabelverschraubung M20")
    dlg._own()
    assert dlg.chosen() == ["Sonderhalter", "Kabelverschraubung M20"]


def test_typed_accessory_note_is_kept(win, qtbot):
    d = planned(win).devices[3]
    dlg = details.AccessoryDialog(win, d)
    dlg.show()
    name = dlg.list.item(2, 0).data(Qt.ItemDataRole.UserRole)
    dlg.list.setCurrentCell(2, 1)
    dlg.list.editItem(dlg.list.item(2, 1))
    qtbot.keyClicks(dlg.list.findChild(QLineEdit), "RAL 7016")
    dlg.accept()  # ohne Eingabetaste
    assert dlg.chosen() == [name] and dlg.notes() == {name: "RAL 7016"}
    dlg.list.item(2, 0).setCheckState(Qt.CheckState.Unchecked)
    assert dlg.notes() == {}


def test_accessory_notes_reach_all_selected(win, tmp_path, monkeypatch):
    from buildwatch import store
    a, b = planned(win).devices[3:5]
    for d in (a, b):
        d.accessories = ["Halter", "Mast"]
    a.accessory_notes, b.accessory_notes = {"Halter": "links"}, {"Halter": "rechts"}
    win.doc.select([a.id, b.id])

    def fill(dlg):
        dlg.list.item(dlg.chosen().index("Mast"), 1).setText("4 m, bauseits")
        return True
    monkeypatch.setattr(details.AccessoryDialog, "exec", fill)
    next(w for w in win.inspector.widget().findChildren(QPushButton) if w.text() == "Zubehör wählen …").click()
    assert a.accessory_notes == {"Halter": "links", "Mast": "4 m, bauseits"}
    assert b.accessory_notes == {"Halter": "rechts", "Mast": "4 m, bauseits"}
    f = tmp_path / "x.buildwatch"
    store.save(win.doc.project, f)
    assert next(d for d in store.load(f).devices() if d.id == a.id).accessory_texts() == ["Halter (links)", "Mast (4 m, bauseits)"]


def test_photo_survives_saving(win, tmp_path, monkeypatch):
    s = planned(win)
    f = tmp_path / "Tor.png"
    plan(3000, 1000).save(str(f))
    data, ext = details.read_photo(str(f))
    assert ext == "jpg" and QImage.fromData(data).width() == 2000
    from buildwatch import store
    from buildwatch.model import Photo
    win.doc.add_photo(Photo(device=s.devices[3].id, kind="tag", image=data, image_ext=ext))
    win.doc.select([s.devices[3].id])
    p = tmp_path / "x.buildwatch"
    store.save(win.doc.project, p)
    assert store.load(p).photos[0].image == data


def test_revision_and_variant(win, monkeypatch):
    planned(win)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Mit PTZ", True))
    b = {w.text(): w for w in win.project.widget().findChildren(type(details.button("", lambda: None)))}
    b["Neuer Stand …"].click()
    b["Kopie als neue Variante …"].click()
    p = win.doc.project
    assert p.revisions[0].index == "A" and p.variant == "Mit PTZ" and len(p.variants) == 1
    p.sheets[0].devices.clear()
    win.doc.use_variant(p.variants[0].id)
    assert len(win.doc.project.sheets[0].devices) == 5
    assert [details.next_index(["x"] * n) for n in (0, 25, 26, 51, 52)] == ["A", "Z", "AA", "AZ", "BA"]


def test_issue_link_selects_the_camera(win):
    s = planned(win)
    win.side.setCurrentWidget(win.report_view)
    assert f"geraet:{s.devices[3].id}" in win.report_view.toHtml()
    win.show_device(s.devices[3].id)
    assert win.doc.selection == {s.devices[3].id} and win.side.currentWidget() is win.inspector


def test_document_window_opens_from_the_toolbar(win, qtbot):
    planned(win)
    win.open_docs("anforderungen")
    assert win.docs.isVisible() and win.docs.key == "anforderungen"
    win.docs.show_device.emit(win.doc.sheet.devices[3].id)
    assert win.doc.selection == {win.doc.sheet.devices[3].id}
    win.docs.close()


def test_rack_plan_has_all_icons(win):
    from buildwatch.ui import icons
    img = {}
    for key in ("ups", "rack", "patch", "lamp", "unknown"):
        img[key] = icons.device_icon(key).pixmap(60, 60).toImage()
    assert len({bytes(i.constBits()) for i in img.values()}) == 5


def test_everything_fits_the_smallest_window(win, qtbot):
    from PySide6.QtWidgets import QToolBar
    from buildwatch.ui import theme
    from buildwatch.ui.widgets import Fold
    theme.load_fonts()
    win._style()
    s = planned(win)
    win.resize(win.minimumSize())
    qtbot.wait(50)
    bar = next(b for b in win.findChildren(QToolBar) if b.objectName() == "bar")
    assert all(bar.widgetForAction(a).isVisible() for a in bar.actions())
    for ids in ([], [s.devices[0].id], [s.devices[1].id], [s.devices[2].id], [s.devices[3].id]):
        win.doc.select(ids)
        for f in win.inspector.widget().findChildren(Fold):
            f.head.setChecked(True)
        qtbot.wait(20)
        body = win.inspector.widget()
        wide = [(type(w).__name__, getattr(w, "title", ""), w.minimumSizeHint().width()) for w in body.findChildren(object) if hasattr(w, "minimumSizeHint") and w.isVisible() and w.minimumSizeHint().width() > 298]
        assert body.minimumSizeHint().width() <= win.inspector.viewport().width() + 1, wide  # Windows rundet Schriftbreiten anders


def test_next_variant_continues_the_letters():
    p = Project()
    assert details.next_variant(p) == "Variante B"
    p.variants, p.variant = [Variant(name="Variante A")], "Variante B"
    assert details.next_variant(p) == "Variante C"
    p.variants, p.variant = [Variant(name="Günstig")], "Mit PTZ"
    assert details.next_variant(p) == "Variante B"
    p.variant = "Variante Z"
    assert details.next_variant(p) == "Variante AA"
