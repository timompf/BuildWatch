import math

import pytest
from PySide6.QtWidgets import QApplication, QListWidget, QMenu

from buildwatch import calc, catalog, notes, racks, store
from buildwatch.docs.engine import Book
from buildwatch.docs.forms import BY_KEY
from buildwatch.model import Cable, Floor, Project, Sheet
from buildwatch.ui import details, render, report
from buildwatch.ui.widgets import Combo
from test_details import named
from test_raster import moved, places
from test_ui import drag, win, with_plan  # noqa: F401


def dev(key, x, y, name, **kw):
    d = catalog.create(key, x, y)
    d.name = name
    for k, v in kw.items():
        setattr(d, k, v)
    return d


def fill(s: Sheet):
    """Schrank bei (800, 600), Technik einzeln daneben, eine Kamera."""
    ns, sw, nvr, ups = dev("rack", 800, 600, "NS01"), dev("switch", 860, 600, "SW01"), dev("nvr", 900, 600, "NVR01"), dev("ups", 860, 660, "USV01")
    cam = dev("cam_bullet", 200, 200, "K01", switch=sw.id, recorder=nvr.id, port=3)
    sw.ups = nvr.ups = ups.id
    s.devices += [ns, sw, nvr, ups, cam]
    return ns, sw, nvr, ups, cam


@pytest.fixture
def sheet():
    return Sheet(name="EG", width=1000, height=800, m_per_px=0.02)


def text(blocks) -> str:
    return "\n".join(repr(b) for b in blocks)


def test_figures_stay_the_same(sheet):
    ns, sw, nvr, ups, _ = fill(sheet)
    p = Project(sheets=[sheet])
    facts = lambda: (calc.switch_load(p, sw).poe_w, calc.recorder_load(p, nvr).need_tb, calc.ups_load_w(p, ups), calc.ups_minutes(p, ups),
                     [(x.name, x.qty, x.used) for x in calc.bom(p)], calc.summary(p))
    before = facts()
    racks.put(sheet, [sw, nvr, ups], ns)
    assert facts() == before
    assert all((d.x, d.y) == (800, 600) for d in (sw, nvr, ups))
    assert sheet.place(sw) == "EG, Schrank NS01" and sheet.place(ns) == "EG"


def test_file_round_trip_and_older_files(sheet, tmp_path):
    ns, sw, *_ = fill(sheet)
    p = Project(sheets=[sheet])
    racks.put(sheet, [sw], ns)
    f = str(tmp_path / "a.buildwatch")
    store.save(p, f)
    assert store.load(f).device(sw.id).rack == ns.id
    old = p.to_dict()
    for d in old["sheets"][0]["devices"]:
        del d["rack"]
    assert not any(d.rack for d in Project.from_dict(old).devices())


def test_unknown_rack_puts_the_device_back_into_the_plan(sheet):
    ns, sw, nvr, *_ = fill(sheet)
    racks.put(sheet, [sw, nvr], ns)
    d = sheet.to_dict()
    d["devices"] = [x for x in d["devices"] if x["id"] != ns.id]
    got = Sheet.from_dict(d)
    a, b = got.find(sw.id), got.find(nvr.id)
    assert not a.rack and not b.rack and math.dist((a.x, a.y), (b.x, b.y)) > 20


def test_existing_cable_moves_to_the_rack_and_patch_cables_go(sheet):
    ns, sw, nvr, _, cam = fill(sheet)
    w1 = Cable(name="W01", points=[(200, 200), (500, 500), (861, 601)], start=cam.id, end=sw.id)
    w2 = Cable(name="W02", points=[(860, 600), (900, 600)], start=sw.id, end=nvr.id)
    far = Cable(name="W03", points=[(200, 200), (300, 100)], start=cam.id, end=sw.id)  # von Hand zugeordnet
    sheet.cables += [w1, w2, far]
    assert racks.put(sheet, [sw], ns) == []
    assert w1.points[-1] == (800, 600) and w1.end == sw.id and far.points[-1] == (300, 100)
    assert racks.put(sheet, [nvr], ns) == [w2] and sheet.cables == [w1, far]


def test_new_cable_to_the_rack_ends_at_its_switch(sheet):
    ns, sw, nvr, ups, cam = fill(sheet)
    two = dev("switch", 700, 700, "SW02")
    sheet.devices.append(two)
    racks.put(sheet, [sw, nvr, ups, two], ns)
    c = Cable(points=[(200, 200), (800, 600)])
    calc.attach_cable(sheet, c, 10)
    assert (c.start, c.end) == (cam.id, sw.id)
    cam.switch = ""
    sw.ports = 1
    sheet.devices.append(dev("cam_dome", 300, 300, "K02", switch=sw.id))  # SW01 ist voll
    calc.attach_cable(sheet, c, 10)
    assert c.end == two.id and cam.switch == two.id
    power = Cable(kind="power", points=[(200, 200), (800, 600)])
    calc.attach_cable(sheet, power, 10)
    assert power.end == ns.id


def test_documents_name_the_rack(sheet):
    ns, sw, nvr, ups, cam = fill(sheet)
    sheet.cables.append(Cable(name="W01", points=[(200, 200), (860, 600)], start=cam.id, end=sw.id))
    racks.put(sheet, [sw, nvr, ups], ns)
    b = Book(Project(sheets=[sheet]))
    t = text(b.blocks(BY_KEY["system"]))
    assert "EG, Schrank NS01" in t and "SW01 (NS01)" in t and "eingebaut in NS01" in t
    t = text(b.blocks(BY_KEY["montage"]))
    assert "Schränke bestücken" in t and "NVR01" in t


def test_accessory_notes_stay_internal(sheet):
    ns, sw, *_, cam = fill(sheet)
    racks.put(sheet, [sw], ns)
    cam.accessories = ns.accessories = ["Halter"]
    cam.accessory_notes, ns.accessory_notes = {"Halter": "RAL 7016"}, {"Halter": "liegt beim Kunden"}
    b = Book(Project(sheets=[sheet]))
    t = text(b.blocks(BY_KEY["montage"]))
    assert "Halter (RAL 7016)" in t and "Halter (liegt beim Kunden)" in t
    t = text(b.blocks(BY_KEY["system"]))
    assert "('Zubehör', 'Halter')" in t and "Halter (" not in t


def test_drag_onto_the_rack_and_back_with_undo(win, qtbot):  # noqa: F811
    s = with_plan(win)
    ns, sw, nvr, ups, _ = fill(s)
    nvr.x, ups.x = 300, 500  # bei kleinem Fenster lägen die Symbole übereinander, und die Maus griffe das oberste
    win.resize(700, 420)
    QApplication.processEvents()
    win.canvas.fit()
    win.doc.touch()
    win.doc.commit()
    drag(qtbot, win, (860, 600), (801, 601))
    assert sw.rack == ns.id and not render._shown(sw, win.canvas.opt)
    assert win.canvas._hit(win.canvas.to_win(800, 600)) is ns
    w = named(win, "Schrank", Combo)
    assert w.currentText() == "NS01"
    w.setCurrentIndex(0)
    w.activated.emit(0)
    qtbot.waitUntil(lambda: not sw.rack)
    assert math.dist((sw.x, sw.y), (ns.x, ns.y)) > 20
    win.doc.undo()
    assert win.doc.project.device(sw.id).rack == ns.id


def test_cables_follow_a_device_dragged_from_far_away(win, qtbot):  # noqa: F811
    s = with_plan(win)
    ns, sw, nvr, ups, cam = fill(s)
    sw.x, sw.y = 500, 200
    s.cables += [Cable(name="W01", points=[(200, 200), (500, 200)], start=cam.id, end=sw.id)]
    win.resize(700, 420)
    QApplication.processEvents()
    win.canvas.fit()
    win.doc.touch()
    win.doc.commit()
    drag(qtbot, win, (500, 200), (801, 601))
    assert sw.rack == ns.id and tuple(s.cables[0].points[-1]) == (800, 600)
    win.doc.undo()
    s = win.doc.sheet
    assert not s.devices[1].rack and tuple(s.cables[0].points[-1]) == (500, 200)


def test_moving_the_rack_takes_everything_along(win):  # noqa: F811
    s = with_plan(win)
    s.floors.append(Floor(name="Keller", id="k"))
    ns, sw, nvr, *_ = fill(s)
    win.doc.put_in_rack([sw, nvr], ns)
    ns.x = 400
    win.doc.touch()
    assert sw.x == nvr.x == 400
    win.doc.move_to_floor([ns], "k")
    assert sw.floor == nvr.floor == "k"


def test_new_devices_go_straight_into_the_rack(win):  # noqa: F811
    s = with_plan(win)
    ns = win.canvas.place_device("rack", 500, 400)
    d = win.canvas.place_device("switch", 502, 401)
    assert d.rack == ns.id
    assert not win.canvas.place_device("cam_dome", 502, 401).rack
    win.doc.select([ns.id])
    menu = details.rack_menu(win.inspector, ns, QMenu())
    next(a for a in menu.actions() if a.text() == "USV").trigger()
    assert [x.type for x in racks.contents(s, ns)] == ["switch", "ups"]
    lst = next(w for w in win.inspector.widget().findChildren(QListWidget) if w.accessibleName() == "Eingebaute Geräte")
    assert [lst.item(n).text() for n in range(lst.count())] == ["SW01, PoE-Switch", "USV01, USV"]


def test_page_of_the_rack_keeps_its_places(win):  # noqa: F811
    s = with_plan(win)
    ns = win.canvas.place_device("rack", 500, 400)
    before = places(win.inspector.widget())
    for _ in range(9):
        racks.add(win.doc.project, s, ns, "switch")
        win.doc.touch()
    assert not moved(before, places(win.inspector.widget()))


def test_duplicate_and_paste_copy_the_contents(win):  # noqa: F811
    s = with_plan(win)
    ns, sw, nvr, ups, cam = fill(s)
    win.doc.put_in_rack([sw, nvr, ups], ns)
    ids = win.doc.duplicate([ns], 24)
    new = s.find(next(iter(ids)))
    got = {d.type: d for d in racks.contents(s, new)}
    assert len(ids) == 1 and new.name == "NS02" and {d.name for d in got.values()} == {"SW02", "NVR02", "USV02"}
    assert got["switch"].ups == got["ups"].id and cam.switch == sw.id
    win.doc.select([ns.id])
    win.copy()
    win.paste()
    assert len(racks.all_racks(s)) == 3 and len(s.devices) == 13
    win.doc.duplicate([sw], 24)
    assert len(racks.contents(s, ns)) == 4


@pytest.mark.parametrize("answer, left", [(True, 4), (False, 1), (None, 5)])
def test_deleting_a_rack_asks_for_its_contents(win, monkeypatch, answer, left):  # noqa: F811
    s = with_plan(win)
    ns, sw, nvr, ups, _ = fill(s)
    win.doc.put_in_rack([sw, nvr, ups], ns)
    win.doc.select([ns.id])
    monkeypatch.setattr(win.inspector, "_ask_contents", lambda inside: answer)
    win.delete()
    assert len(s.devices) == left
    assert not answer or not any(d.rack for d in s.devices)


def test_note_of_a_built_in_device_stays_readable(win, tmp_path):  # noqa: F811
    s = with_plan(win)
    ns, sw, nvr, *_ = fill(s)
    sw.note, nvr.note = "Uplink Glasfaser", "Zugang nur mit Schlüssel"
    win.doc.put_in_rack([sw, nvr], ns)
    assert [x.ref for x in report.shown_notes(win.doc, win.canvas.opt)] == ["NVR01", "SW01"]
    for how in notes.MODES:
        s_img = report.sheet_image(win.doc, s, win.canvas.opt, how=how)
        assert not s_img.isNull()
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    assert "SW01;PoE-Switch;;EG, Schrank NS01;;" in report.csv_text(win.doc)
