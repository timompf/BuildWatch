"""Kennzeichen: doppelte finden und melden, neu durchnummerieren."""
import pytest

from buildwatch import calc, naming
from buildwatch.model import Device, Floor, Project, Sheet
from buildwatch.ui.finder import functions
from buildwatch.ui.numberdialog import NumberDialog
from test_ui import win, with_plan  # noqa: F401


def dev(name, x=0.0, y=0.0, type="cam_bullet", **kw):
    return Device(type=type, name=name, x=x, y=y, **kw)


def project(*sheets):
    return Project(sheets=[Sheet(name=f"P{i}", width=1000, height=800, devices=list(ds)) for i, ds in enumerate(sheets, 1)])


def every(p):
    return {d.id for d in p.devices()}


def result(changes):
    return [(c.device.name, c.new) for c in changes]


# --- Doppelte ---
def test_doubles_ignore_case_and_spaces_but_not_empty_names():
    p = project([dev("K01"), dev("k 01"), dev(""), dev(" "), dev("K02")], [dev("K02", type="cam_dome"), dev("K03")])
    assert [[d.name for d in g] for g in naming.doubles(p)] == [["K01", "k 01"], ["K02", "K02"]]
    assert naming.twins(p, p.sheets[0].devices[2]) == []
    texts = [i.text for i in calc.check(p)]
    assert "Kennzeichen K01 ist 2-mal vergeben" in texts and "Kennzeichen K02 ist 2-mal vergeben" in texts


def test_repair_keeps_the_first_and_never_reuses_a_number():
    p = project([dev("K01"), dev("K01"), dev("K05"), dev("Tor"), dev("tor"), dev("")], [dev("K01")])
    assert result(naming.repair(p)) == [("K01", "K01"), ("K01", "K06"), ("K01", "K08"), ("Tor", "Tor"), ("tor", "tor 2"), ("", "K07")]


# --- Nummerieren ---
def test_by_place_goes_row_by_row_over_floors_and_plans():
    a = [dev("K09", 500, 110), dev("K08", 100, 120), dev("K07", 50, 600), dev("SW04", 10, 10, "switch"), dev("K01", 0, 0, floor="og")]
    p = project(a, [dev("K02", 5, 5)])
    p.sheets[0].floors = [Floor(name="OG", id="og")]
    got = naming.renumber(p, every(p))
    assert result(got) == [("SW04", "SW01"), ("K08", "K01"), ("K09", "K02"), ("K07", "K03"), ("K01", "K04"), ("K02", "K05")]


def test_by_number_closes_gaps_in_numeric_order():
    p = project([dev("K10"), dev("K2"), dev("K100"), dev("")])
    assert result(naming.renumber(p, every(p), "nummer")) == [("K2", "K01"), ("K10", "K02"), ("K100", "K03"), ("", "K04")]


def test_own_names_stay_unless_asked():
    p = project([dev("Tor", 0), dev("K07", 10), dev("Tor", 20)])
    assert result(naming.renumber(p, every(p))) == [("Tor", "Tor"), ("K07", "K01"), ("Tor", "Tor 2")]
    assert result(naming.renumber(p, every(p), own=True)) == [("Tor", "K01"), ("K07", "K02"), ("Tor", "K03")]


def test_partial_numbering_skips_the_others():
    p = project([dev("K05", 0), dev("K06", 10)], [dev("K1", 0), dev("K03", 10)])
    ids = {d.id for d in p.sheets[0].devices}
    assert result(naming.renumber(p, ids)) == [("K05", "K02"), ("K06", "K04")]
    assert result(naming.renumber(p, ids, start=101)) == [("K05", "K101"), ("K06", "K102")]


@pytest.mark.parametrize("order", naming.ORDERS)
@pytest.mark.parametrize("own", (False, True))
def test_result_is_always_unique(order, own):
    names = ["K01", "K1", "k01", "", "", "K02", "Tor", "Tor", "Tor 2", "K 3", "NVR01", "X"]
    p = project([dev(n, i * 37 % 200, i * 91 % 700, "nvr" if n == "NVR01" else "cam_dome") for i, n in enumerate(names)], [dev("K02"), dev("Tor")])
    for c in naming.renumber(p, every(p), order, 1, own):
        c.device.name = c.new
    assert not naming.doubles(p) and all(d.name for d in p.devices())
    assert not any(c.differs for c in naming.renumber(p, every(p), order, 1, own))  # ein zweiter Lauf ändert nichts


# --- Oberfläche ---
def cams(win, *names):  # noqa: F811
    out = []
    for i, n in enumerate(names):
        d = win.canvas.place_device("cam_bullet", 200 + 150 * i, 300)
        d.name = n
        out.append(d)
    win.doc.touch()
    win.doc.commit()
    return out


def accept(monkeypatch, set_up=lambda dlg: None):
    monkeypatch.setattr(NumberDialog, "exec", lambda self: (set_up(self), 1)[1])


def test_doubles_are_shown_everywhere(win, qtbot):  # noqa: F811
    with_plan(win)
    a, b = cams(win, "K01", "K02")
    assert not win.doubles_btn.isVisible()
    place = win.scale_label.pos()
    win.doc.select([b.id])
    from PySide6.QtWidgets import QLineEdit
    field = next(w for w in win.inspector.findChildren(QLineEdit) if w.accessibleName() == "Kennzeichen")
    before = win.canvas.grab().toImage()
    win.activateWindow()
    field.setFocus()
    qtbot.waitUntil(field.hasFocus)
    field.selectAll()
    qtbot.keyClicks(field, "K01")
    assert b.name == "K01"
    assert win.doubles_btn.isVisible() and "1 Kennzeichen" in win.doubles_btn.text() and win.scale_label.pos() == place
    from buildwatch.ui.widgets import Slot
    hint = next(w for w in win.inspector.findChildren(Slot) if w.text().startswith("Doppelt"))
    assert hint.objectName() == "bad" and "EG, Bullet-Kamera" in hint.text()

    def red(img):
        dots = [img.pixelColor(x, y) for x in range(0, img.width(), 2) for y in range(0, img.height(), 2)]
        return sum(c.red() > 160 and c.green() < 80 and c.blue() < 80 for c in dots)
    assert red(win.canvas.grab().toImage()) > red(before)
    from buildwatch.ui import report
    assert red(report.sheet_image(win.doc, win.doc.sheet, win.canvas.shown())) == 0  # die Ausgabe bleibt ohne Warnfarbe


def test_button_repairs_and_undo_restores(win, monkeypatch):  # noqa: F811
    with_plan(win)
    cams(win, "K01", "K01", "K07")
    accept(monkeypatch)
    win.doubles_btn.click()
    assert [d.name for d in win.doc.project.devices()] == ["K01", "K08", "K07"]
    assert not win.doubles_btn.isVisible()
    win.doc.undo()
    assert [d.name for d in win.doc.project.devices()] == ["K01", "K01", "K07"]


def test_dialog_scopes_kinds_and_preview(win, monkeypatch):  # noqa: F811
    with_plan(win)
    a, b, c = cams(win, "K07", "K08", "K09")
    win.canvas.place_device("switch", 100, 100).name = "SW05"
    win.doc.select([b.id, c.id])
    seen = []

    def look(dlg):
        seen.append((dlg.scope.currentData(), result(dlg.changes), dlg.table.rowCount(), dlg.ok.isEnabled()))
        dlg.scope.setCurrentIndex(dlg.scope.findData("projekt"))
        dlg.kind.setCurrentIndex(dlg.kind.findData("K"))
        seen.append(result(dlg.changes))
        dlg.start.setValue(11)
        dlg.what.setCurrentIndex(1)
        assert not dlg.order.isEnabled() and not dlg.ok.isEnabled()
        dlg.what.setCurrentIndex(0)
    accept(monkeypatch, look)
    win.renumber()
    assert seen == [("auswahl", [("K08", "K01"), ("K09", "K02")], 2, True), [("K07", "K01"), ("K08", "K02"), ("K09", "K03")]]
    assert [d.name for d in win.doc.project.devices()] == ["K11", "K12", "K13", "SW05"]


def test_references_survive(win, monkeypatch):  # noqa: F811
    s = with_plan(win)
    a, b = cams(win, "K05", "K06")
    sw = win.canvas.place_device("switch", 100, 100)
    rack = win.canvas.place_device("rack", 700, 700)
    a.switch = sw.id
    win.doc.put_in_rack([sw], rack)
    accept(monkeypatch)
    win.doc.select([])
    win.renumber()
    assert a.name == "K01" and s.find(a.switch) is sw and sw.rack == rack.id


def test_reachable_and_safe_without_a_plan(win, monkeypatch):  # noqa: F811
    assert any("neu nummerieren" in a.text() and path == ("Bearbeiten",) for a, path in functions(win.menuBar()))
    accept(monkeypatch, lambda dlg: None)
    win.renumber()
    win.renumber(True)
    assert not win.doc.can_undo
