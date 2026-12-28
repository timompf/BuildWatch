"""Ähnliche Modelle: Reihenfolge, Unterschiede, Vergleich und Übernehmen."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from buildwatch import alarm, catalog, products
from buildwatch.similar import LIMIT, similar
from buildwatch.ui import comparedialog, details, theme
from buildwatch.ui.comparedialog import CompareDialog, rows
from buildwatch.ui.devices import MakerDialog, ProductDialog
from test_raster import moved, places
from test_ui import click, win, with_plan  # noqa: F401

EVERY = [*products.all_products(), *alarm.all_models()]


def text_of(w, start):
    return next(b for b in w.findChildren(QPushButton) if b.text().startswith(start))


def tick(dlg, i):
    r = dlg.list.visualItemRect(dlg.list.item(i))
    QTest.mouseClick(dlg.list.viewport(), Qt.MouseButton.LeftButton, pos=r.center())


def value(items, name):
    return next(v for _, lines in rows(items, "iec") for k, v in lines if k == name)


def test_similar_is_sorted_and_never_the_model_itself():
    for item in EVERY:
        found = similar(item)
        assert len(found) <= LIMIT and item not in [m.item for m in found]
        assert [m.distance for m in found] == sorted(m.distance for m in found)
        assert all(type(m.item) is type(item) for m in found)


def test_cameras_keep_their_kind():
    for p in products.all_products():
        forms = {m.item.form for m in similar(p)}
        assert forms <= {"box", "bullet", "modular"} or forms <= {"multi", "pano"} or forms == {p.form}, p.name
    best = similar(products.find("Axis P3288-LVE"))
    assert best[0].item.name == "Axis P3278-LVE"
    by = {m.item.name: m.differs for m in best}
    assert by["Axis P3287-LVE"][0] == "5 statt 8 MP" and by["Axis P3288-LV"] == ("innen",)


def test_detectors_stay_in_type_and_prefer_same_connection():
    for m in alarm.all_models():
        assert {x.item.type_key for x in similar(m)} <= {m.type_key}
    names = [m.item.name for m in similar(alarm.find("Telenot comstar pro C15 BUS"))]
    assert names.index("Telenot comstar pro B15 BUS") < names.index("Telenot comstar pro C15")
    assert any(m.item.maker == "Hekatron" and "Hekatron" in m.differs for m in similar(alarm.find("Esser IQ8Quad O")))
    assert not similar(alarm.find("Telenot WM5"))


@pytest.mark.parametrize("norm", ["iec", "din"])
def test_rows_match_for_every_model(norm):
    for item in EVERY:
        items = [item, *(m.item for m in similar(item)[:3])]
        for _, lines in rows(items, norm):
            assert lines and all(len(v) == len(items) and all(v) for _, v in lines), item.name


def test_rows_say_what_is_unknown():
    a, b = products.find("Axis P3288-LVE"), products.find("Axis P3287-LVE")
    assert value([a, b], "Auflösung") == ["3840 × 2160 (8 MP)", "2592 × 1944 (5 MP)"]
    assert value([a, b], "Einsatz") == ["außen", "außen"]
    m = next(m for m in alarm.all_models() if not m.article and similar(m) and similar(m)[0].item.article)
    assert value([m, similar(m)[0].item], "Artikelnummer")[0] == "nicht genannt"


def test_dialog_ticks_and_only_differences(win, qtbot):  # noqa: F811
    theme.load_fonts()
    p = products.find("Axis P3288-LVE")
    dlg = CompareDialog(win, p)
    qtbot.addWidget(dlg)
    dlg.show()
    t = dlg.table
    assert t.columnCount() == 4 and [x.name for x in dlg.chosen()] == ["Axis P3288-LVE", "Axis P3278-LVE", "Axis P3287-LVE"]
    before = places(dlg.list), dlg.note.geometry(), t.geometry()
    tick(dlg, 2)
    assert len(dlg.chosen()) == 4 and t.columnCount() == 5
    tick(dlg, 5)  # voll
    assert len(dlg.chosen()) == 4 and "abwählen" in dlg.note.text()
    assert not moved(before[0], places(dlg.list)) and (dlg.note.geometry(), t.geometry()) == before[1:]
    tick(dlg, 0)
    r = dlg.list.visualItemRect(dlg.list.item(5))
    QTest.mouseClick(dlg.list.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(r.left() + 18, r.center().y()))  # genau ins Kästchen
    assert dlg.chosen()[-1] == dlg.matches[5].item
    dlg.list.setFocus()
    dlg.list.setCurrentRow(5)
    QTest.keyClick(dlg.list, Qt.Key.Key_Space)
    assert len(dlg.chosen()) == 3
    full = t.rowCount()
    dlg.only.setChecked(True)
    assert 1 < t.rowCount() < full
    for r in range(1, t.rowCount()):
        if t.columnSpan(r, 0) == 1:
            assert len({t.item(r, c).text() for c in range(1, t.columnCount())}) > 1


def test_nothing_ticked_still_shows_the_model(win, qtbot):  # noqa: F811
    dlg = CompareDialog(win, products.find("Axis P3288-LVE"))
    qtbot.addWidget(dlg)
    dlg.show()
    tick(dlg, 0)
    tick(dlg, 1)
    assert dlg.chosen() == [dlg.item] and dlg.table.columnCount() == 2


def answer(monkeypatch, name):
    """Der Vergleich übernimmt `name`, ohne ein Fenster zu zeigen."""
    seen = []

    def choose(parent, item, norm, action, placed=False):
        seen.append((item.name, action, placed))
        return products.find(name) or alarm.find(name)
    monkeypatch.setattr(comparedialog, "choose", choose)
    return seen


def test_side_catalog_places_the_other_model(win, qtbot, monkeypatch):  # noqa: F811
    with_plan(win)
    seen = answer(monkeypatch, "Axis P3287-LVE")
    win.devices.show_catalog("Axis")
    v = win.devices.catalog
    assert not v.like_btn.isEnabled()
    v.select("Axis P3288-LVE")
    v.like_btn.click()
    click(qtbot, win, 400, 400)
    assert seen == [("Axis P3288-LVE", "In den Plan setzen", False)]
    assert win.doc.sheet.devices[0].product == "Axis P3287-LVE"


def test_button_is_off_without_a_similar_model(win):  # noqa: F811
    win.devices.show_catalog("Telenot")
    v = win.devices.catalogs.view
    v.select("Telenot WM5")
    assert v.sheet_btn.isEnabled() and not v.like_btn.isEnabled() and "kein weiteres" in v.like_btn.toolTip()


def test_placed_camera_changes_as_one_step(win, monkeypatch):  # noqa: F811
    with_plan(win)
    a, b = (products.create(products.find("Axis P3288-LVE"), x, 100) for x in (100, 300))
    a.bearing = 45
    win.doc.sheet.devices += [a, b]
    win.doc.commit()
    win.doc.select([a.id])
    seen = answer(monkeypatch, "Axis P3287-LVE")
    win.compare_similar()
    assert seen == [("Axis P3288-LVE", "Modell übernehmen", True)]
    a, b = win.doc.sheet.devices
    assert (a.product, a.bearing, a.res_w, b.product) == ("Axis P3287-LVE", 45, 2592, "Axis P3288-LVE")
    win.doc.undo()
    assert win.doc.sheet.devices[0].product == "Axis P3288-LVE"


def test_inspector_offers_it_for_detectors(win, qtbot, monkeypatch):  # noqa: F811
    with_plan(win)
    d = catalog.create("smoke", 100, 100)
    win.doc.sheet.devices.append(d)
    win.doc.select([d.id])
    assert not text_of(win.inspector, "Ähnliche").isEnabled()
    alarm.apply(alarm.find("Esser IQ8Quad O"), d)
    win.inspector.rebuild()
    answer(monkeypatch, "Hekatron ORS 533X")
    text_of(win.inspector, "Ähnliche").click()
    qtbot.waitUntil(lambda: win.doc.sheet.devices[0].product == "Hekatron ORS 533X")


def test_without_a_model_it_says_what_to_do(win, monkeypatch):  # noqa: F811
    seen = answer(monkeypatch, "Axis P3287-LVE")
    win.compare_similar()
    assert not seen and "auswählen" in win.statusBar().currentMessage()


def test_model_dialogs_take_models_outside_the_list(win, qtbot, monkeypatch):  # noqa: F811
    dlg = ProductDialog(win, "Axis P3288-LVE")
    qtbot.addWidget(dlg)
    dlg.search.setText("P3288-LVE")
    answer(monkeypatch, "Axis P3287-LVE")
    dlg.view.like_btn.click()
    assert dlg.result() and dlg.product().name == "Axis P3287-LVE"
    dlg = MakerDialog(win, "smoke", "Esser IQ8Quad O")
    qtbot.addWidget(dlg)
    answer(monkeypatch, "Hekatron ORS 533X")
    dlg.catalogs.view.like_btn.click()
    assert dlg.result() and dlg.product().name == "Hekatron ORS 533X"


def test_current_model_cannot_be_taken_again(win, qtbot):  # noqa: F811
    dlg = CompareDialog(win, products.find("Axis P3288-LVE"), action="Modell übernehmen", placed=True)
    qtbot.addWidget(dlg)
    first, second = (text_of(dlg.table.cellWidget(0, c), "") for c in (1, 2))
    assert not first.isEnabled() and second.isEnabled()
    second.click()
    assert dlg.taken == dlg.matches[0].item and details.similar(dlg.item) == dlg.matches
