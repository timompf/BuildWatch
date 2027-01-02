"""Festes Raster: Werte ändern sich, die Anordnung bleibt stehen."""
import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QWidget

from buildwatch import catalog, products
from buildwatch.model import Sheet, Zone
from buildwatch.ui.widgets import Fold, Slot
from test_ui import win  # noqa: F401


def places(root: QWidget) -> dict:
    """Lage aller sichtbaren Bausteine in `root`, ohne das Innere von Listen."""
    for _ in range(3):
        QApplication.processEvents()
    out = {}
    for w in root.findChildren(QWidget):
        if w.isVisibleTo(root) and not w.objectName().startswith("qt_") and w.width() > 0:
            at = w.mapTo(root, QPoint(0, 0))
            out[id(w)] = (type(w).__name__, w.accessibleName()[:40], at.x(), at.y(), w.width(), w.height())
    return out


def moved(before: dict, after: dict, shared: bool = False) -> list:
    """Was sich verschoben hat oder dazukam oder verschwand. Der Name zählt nicht.

    `shared`: Nur Bausteine, die beide Male sichtbar sind, etwa wenn ein Knopf in seiner freigehaltenen Zelle erscheint.
    """
    if shared:
        before, after = ({k: v for k, v in x.items() if k in before and k in after} for x in (before, after))
    cut = lambda v: v and (v[0], *v[2:])
    return [(before.get(k), after.get(k)) for k in {**before, **after} if cut(before.get(k)) != cut(after.get(k))]


@pytest.fixture
def cam(win):  # noqa: F811
    s = Sheet(name="Plan", width=2000, height=1500, m_per_px=0.03)
    win.doc.add_sheet(s)
    d = catalog.create("cam_bullet", 700, 700)
    d.name = "K01"
    s.devices.append(d)
    win.doc.touch()
    win.doc.select([d.id])
    for f in win.inspector.findChildren(Fold):
        f.head.setChecked(True)
    return win, d


def change(win, d, **values):
    for k, v in values.items():
        setattr(d, k, v)
    win.doc.touch()


CHANGES = [
    dict(bearing=200), dict(hfov=12.0), dict(hfov=140.0), dict(height=0.2, tilt_auto=False, tilt=80), dict(height=55),
    dict(ir_m=None), dict(range_m=3), dict(goal=250.0, goal_dist=90), dict(goal=25.0, goal_dist=2),
    dict(lpr=True, lpr_dist=150, lpr_angle=80), dict(lpr=True, lpr_dist=3), dict(audio=True), dict(retention_days=90),
    dict(bitrate=8), dict(accessories=[f"T91 Halter mit langem Namen {i}" for i in range(9)]),
    dict(accessories=["Halter"], accessory_notes={"Halter": "RAL 7016 " * 40}), dict(price=99999, poe_w=200),
    dict(purpose="Schutz vor Einbruch " * 9, area="x" * 200, mount="Fassade " * 40),
]


@pytest.mark.parametrize("values", CHANGES, ids=lambda v: ",".join(v))
def test_camera_values_keep_layout(cam, values):
    win, d = cam
    before = places(win)
    change(win, d, **values)
    assert not moved(before, places(win))


def test_night_scale_and_norm_keep_layout(cam):
    win, d = cam
    before = places(win)
    win.a_night.setChecked(True)
    assert not moved(before, places(win))
    win.doc.sheet.m_per_px = None
    win.doc.touch()
    assert not moved(before, places(win))


def test_model_change_keeps_layout_and_position(cam):
    win, d = cam
    bar = win.inspector.verticalScrollBar()
    places(win)
    bar.setValue(400)
    products.apply(products.search("P3288-LVE")[0], d)
    before = sorted(v[2:4] for v in places(win.inspector).values() if v[0] == "Fold")
    win.doc.touch()
    win.inspector.rebuild()
    assert bar.value() == 400
    assert sorted(v[2:4] for v in places(win.inspector).values() if v[0] == "Fold") == before


def test_columns_keep_width(cam):
    win, d = cam
    wide = (win.left.width(), win.canvas.geometry(), win.right.width())
    for t in catalog.TYPES:
        e = catalog.create(t, 100, 100)
        e.name = e.product = "Sehr langer Name " * 8
        win.doc.sheet.devices.append(e)
        win.doc.select([e.id])
        places(win)
        assert (win.left.width(), win.canvas.geometry(), win.right.width()) == wide, t
    for i in range(win.side.count()):
        win.side.setCurrentIndex(i)
        places(win)
        assert (win.left.width(), win.canvas.geometry(), win.right.width()) == wide


def test_first_plan_does_not_move_canvas(win):  # noqa: F811
    places(win)
    before = win.canvas.geometry()
    win.doc.add_sheet(Sheet(name="Plan", width=2000, height=1500, m_per_px=0.03))
    places(win)
    assert win.canvas.geometry() == before


def test_zone_result_keeps_layout(cam):
    win, d = cam
    z = Zone(name="Tor", points=[[600, 200], [900, 200], [900, 600], [600, 600]])
    win.doc.sheet.zones.append(z)
    win.doc.touch()
    win.doc.select([z.id])
    before = places(win)
    z.level = len(catalog.levels("iec")) - 1
    win.doc.touch()
    d.bearing = 180
    win.doc.touch()
    assert not moved(before, places(win))


def test_slot_keeps_height_and_full_text(qtbot):
    s = Slot(2)
    qtbot.addWidget(s)
    s.resize(200, s.sizeHint().height())
    s.show()
    h = s.sizeHint().height()
    for t in ("", "kurz", "Ein langer Satz, der sicher nicht in zwei Zeilen passt. " * 5, "a\nb\nc\nd"):
        s.setText(t)
        assert s.text() == t and s.sizeHint().height() == h and s.minimumSizeHint().height() == h
        assert s.toolTip() == (t if s.cut else "")
    assert s.cut


def test_catalog_filters_keep_layout(win):  # noqa: F811
    v = win.devices.catalog
    win.devices.show_catalog("Axis")
    before = places(win)
    for b in [*v.lines.values(), *v.forms.values(), *v.chips.values()]:
        if b.isEnabled():
            b.toggle()
            assert not moved(before, places(win), True), b.text()
    v.clear()
    before = places(win)
    win.devices.search.setText("P3288-LVE")
    after = places(win)
    assert not moved(before, after, True)


def test_dialog_keeps_layout_without_hits(win, qtbot):  # noqa: F811
    from buildwatch.ui.devices import ProductDialog
    dlg = ProductDialog(win, "Axis P3288-LVE")
    qtbot.addWidget(dlg)
    dlg.show()
    before = places(dlg)
    dlg.search.setText("gibtsnicht")
    assert not moved(before, places(dlg), True)
    dlg.search.clear()
    for b in [*dlg.view.lines.values(), *dlg.view.forms.values(), *dlg.view.chips.values()]:
        if b.isEnabled():
            b.toggle()
            assert not moved(before, places(dlg), True), b.text()


def test_documents_keep_layout(cam, qtbot):
    win, d = cam
    win.open_docs()
    w = win.docs
    for key in ("projektdaten", "uebergabe", "anforderungen"):
        w.open(key)
        qtbot.wait(20)
        before = places(w.scroll.widget())
        for e in w.scroll.widget().findChildren(QWidget):
            if type(e).__name__ == "LongText" and e.isEnabled():
                e.setPlainText("Zeile\n" * 30)
            elif type(e).__name__ == "DateField" and e.isEnabled():
                e._today()
        after = places(w.scroll.widget())
        assert not moved(before, after, True), key


def test_unticked_section_stays_in_place(cam, qtbot):
    """Abwählen sperrt Felder, statt sie zu entfernen."""
    from PySide6.QtWidgets import QCheckBox
    win, d = cam
    win.open_docs("anforderungen")
    w = win.docs
    w.stale.blockSignals(True)  # ein verzögerter Aufbau ersetzt den Inhalt sonst mitten in der Messung
    shape = lambda: sorted(v[2:] for v in places(w.scroll.widget()).values())
    before = shape()
    box = next(c for c in w.scroll.widget().findChildren(QCheckBox) if c.isEnabled() and c.isChecked() and "entfällt der" in c.toolTip())
    box.setChecked(False)
    w.rebuild()
    assert shape() == before


def test_floors_keep_layout(cam):
    win, d = cam
    before = places(win)
    f = win.doc.add_floor("Erdgeschoss", 0.0, True)
    after = places(win)
    keep = lambda p: {k: v for k, v in p.items() if v[0] not in ("Trimmed",)}
    win.doc.set_floor("")
    win.doc.select([d.id])
    assert win.canvas.geometry().height() == next(v for v in before.values() if v[0] == "Canvas")[5]
    assert not moved({k: v for k, v in before.items() if v[0] in ("Canvas", "FloorBar", "QTabBar", "Tabs", "QToolBar")},
                     {k: v for k, v in keep(after).items() if v[0] in ("Canvas", "FloorBar", "QTabBar", "Tabs", "QToolBar")})
    win.doc.select([])
    row = lambda: sorted(v[2:] for v in places(win.inspector.widget()).values())
    ground = row()
    win.doc.set_floor(f.id)
    assert row() == ground


def test_long_text_is_not_squeezed(win):  # noqa: F811
    from PySide6.QtWidgets import QPlainTextEdit
    win.show_project()
    places(win)
    assert {w.height() for w in win.project.findChildren(QPlainTextEdit) if w.isVisible()} == {72}


def test_buildings_in_zone_keep_layout(cam):
    from PySide6.QtWidgets import QCheckBox, QScrollArea

    from buildwatch.model import Obstacle
    win, d = cam
    z = Zone(name="Hof", points=[(100, 100), (900, 100), (900, 600), (100, 600)])
    win.doc.sheet.zones.append(z)
    win.doc.touch()
    win.doc.select([z.id])
    lists = [x.widget() for x in win.inspector.findChildren(QScrollArea)]  # deren Inhalt darf wachsen, er rollt
    look = lambda: {k: v for k, v in places(win).items() if k not in map(id, lists)}
    before = look()
    for n in range(6):
        x = 120 + n * 100
        win.doc.sheet.obstacles.append(Obstacle(kind="building", points=[(x, 200), (x + 60, 200), (x + 60, 300), (x, 300)], closed=True, solid=True))
    win.doc.touch()
    assert not moved(before, look(), True)
    next(c for c in win.inspector.findChildren(QCheckBox) if c.text().startswith("Gebäude")).click()
    assert z.cut and not moved(before, look(), True)


def test_notes_keep_layout(cam):
    from PySide6.QtWidgets import QCheckBox, QScrollArea

    from buildwatch.model import Note
    win, d = cam
    before = places(win)
    change(win, d, note="Halter fehlt noch " * 40)
    assert not moved(before, places(win))

    n = Note(text="Steigleitung", x=300, y=300)
    win.doc.sheet.notes.append(n)
    win.doc.touch()
    win.doc.select([n.id])
    before = places(win.inspector.widget())
    next(c for c in win.inspector.findChildren(QCheckBox) if c.text() == "Notiz mit Nummer").click()
    assert n.numbered and not moved(before, places(win.inspector.widget()))

    win.show_project()
    fold = next(f for f in win.project.findChildren(Fold) if f.title == "Notizen")
    fold.head.setChecked(True)
    before = places(win.project.widget())
    area = fold.findChild(QScrollArea).widget()  # dessen Inhalt darf wachsen, er rollt
    inner = {id(area), *map(id, area.findChildren(QWidget))}
    win.doc.sheet.notes += [Note(text=f"Notiz {i} " * 12, x=i, y=i, numbered=True) for i in range(12)]
    win.doc.touch()
    after = places(win.project.widget())
    assert not moved({k: v for k, v in before.items() if k not in inner}, {k: v for k, v in after.items() if k not in inner})


def test_exclude_and_reset_keep_layout(win, qtbot):  # noqa: F811
    from buildwatch.ui.devices import ProductDialog
    dlg = ProductDialog(win, "Axis P3288-LVE")
    qtbot.addWidget(dlg)
    dlg.show()
    v = dlg.view
    before = places(dlg)
    for b in (v.forms["dome"], v.lines["M"], v.chips["außen"]):
        for _ in range(2):  # auswählen, ausschließen
            b.click()
            assert not moved(before, places(dlg), True), b.text()
    v.series.setCurrentIndex(2)
    v.series_out.click()
    assert v.series_out.isChecked() and not moved(before, places(dlg), True)
    v.clear_all.click()
    assert not moved(before, places(dlg), True)


def test_planned_type_line_keeps_layout(win, qtbot):  # noqa: F811
    from buildwatch.ui.devices import ProductDialog
    dlg = ProductDialog(win, "Axis P3288-LVE")
    qtbot.addWidget(dlg)
    dlg.show()
    dlg.view.chips["außen"].click()  # gespeicherter Filter
    def place(d):  # ohne Fensterhöhe, die begrenzt unter Windows der Bildschirm
        places(d)
        return d.view.pos(), d.view.width(), d.search.geometry(), d.plan_note.geometry()
    plain = place(dlg)
    dlg.close()
    dlg = ProductDialog(win, planned="cam_dome")
    qtbot.addWidget(dlg)
    dlg.show()
    before = places(dlg)
    assert dlg.saved_btn.isVisible() and place(dlg) == plain
    dlg.saved_btn.click()
    assert not dlg.saved_btn.isVisible() and not moved(before, places(dlg), True)
