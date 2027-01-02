"""Kataloge je Hersteller, Modellwahl für Brand und Einbruch, Breite der linken Leiste."""
import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from buildwatch import alarm, catalog
from buildwatch.ui import datasheet, details, theme
from buildwatch.ui.devices import DevicePanel, MakerDialog
from buildwatch.ui.makerview import MakerView, facts, type_catalogs
from buildwatch.ui.widgets import Raster
from test_raster import moved, places
from test_ui import click, win, with_plan  # noqa: F401

ROLE = Qt.ItemDataRole.UserRole


@pytest.fixture
def fonts(qapp):
    """Mitgelieferte Schrift, die Ersatzschrift ist breiter und schneidet sonst Texte ab."""
    theme.load_fonts()


def listed(view):
    return [view.list.item(i).data(ROLE) for i in range(view.list.count())]


def test_every_maker_has_a_catalog(win):  # noqa: F811
    c = win.devices.catalogs
    assert list(c.views) == ["Axis", *alarm.MAKERS] and {m.maker for m in alarm.all_models()} == set(alarm.MAKERS)
    for maker in alarm.MAKERS:
        c.buttons[maker].click()
        assert c.maker == maker and listed(c.view) == list(alarm.by_maker(maker))


def test_search_finds_and_places_model(win, qtbot):  # noqa: F811
    with_plan(win)
    d = win.devices
    for text in ("comstar pro c15 bus", "100033812", "G114109"):
        d.show_catalog("Axis")
        d.search.setText(text)
        assert d.tabs.currentWidget() is d.catalogs and d.catalogs.maker == "Telenot", text
        assert "Telenot comstar pro C15 BUS" in [m.name for m in listed(d.catalogs.view)], text
    view = d.catalogs.view
    view.list.itemClicked.emit(view.list.item([m.name for m in listed(view)].index("Telenot comstar pro C15 BUS")))
    click(qtbot, win, 400, 400)
    x = win.doc.sheet.devices[0]
    assert (x.type, x.product, x.range_m, x.hfov, x.name) == ("pir", "Telenot comstar pro C15 BUS", 15, 90, "BM01")


def test_hits_are_told_for_every_maker(win):  # noqa: F811
    d = win.devices
    d.search.setText("Magnetkontakt")
    c = d.catalogs
    assert c.buttons["Hekatron"].accessibleDescription() == "0 Treffer" and c.buttons["Telenot"].accessibleDescription() == "10 Treffer"
    assert sum(b.n for b in c.buttons.values()) == int(d.tabs.tabText(1).split("(")[1][:-1])
    d.search.clear()
    assert all(b.accessibleDescription() == "" and b.text() == m for m, b in c.buttons.items())


@pytest.mark.parametrize("maker", alarm.MAKERS)
def test_counts_match_the_list(maker, qtbot):
    v = MakerView(maker, "zahlen")
    qtbot.addWidget(v)
    for group in v._groups().values():
        for b in group.values():
            n = b.n
            assert n > 0, b.title  # keine Auswahl ohne Modelle
            b.click()
            assert v.list.count() == n, b.title
            b.click()
            assert b.banned and v.list.count() == len(v.pool) - n and b.n == n, b.title
            b.click()
            assert not b.banned and v.list.count() == len(v.pool)


def test_filters_combine_and_reset(win):  # noqa: F811
    v = win.devices.catalogs.views["Telenot"]
    v.types["pir"].setChecked(True)
    v.types["curtain"].setChecked(True)
    v.marks["bus1"].setChecked(True)
    assert {m.type_key for m in listed(v)} == {"pir", "curtain"} and all("bus1" in alarm.marks(m) for m in listed(v))
    v.classes["C"].setChecked(True)
    assert listed(v) and {m.vds_class for m in listed(v)} == {"C"} and v.more_btn.text() == "Filter (4)"
    v.limits["min_range"].setCurrentIndex(1)
    assert all(m.range_m >= 10 for m in listed(v))
    v.sort.setCurrentIndex(v.sort.findData("weite"))
    far = [m.range_m for m in listed(v)]
    assert far == sorted(far, reverse=True)
    v.clear()
    assert v.list.count() == len(v.pool) and v.more_btn.text() == "Filter" and v.sort.currentData() == "weite"


def test_filters_and_maker_are_remembered(win, qtbot):  # noqa: F811
    c = win.devices.catalogs
    c.buttons["Esser"].click()
    c.view.types["smoke"].setChecked(True)
    c.view.marks["selbst"].nextCheckState()
    c.view.marks["selbst"].nextCheckState()
    again = DevicePanel([])
    qtbot.addWidget(again)
    assert again.catalogs.maker == "Esser" and listed(again.catalogs.view) == listed(c.view)
    assert again.catalogs.view.marks["selbst"].banned and again.catalogs.views["Hekatron"].more_btn.text() == "Filter"
    QSettings().setValue("katalog/liste/Esser", '{"types": 3, "limits": []')
    broken = MakerView("Esser")
    qtbot.addWidget(broken)
    assert broken.list.count() == len(alarm.by_maker("Esser"))


def test_marks_come_from_the_text():
    m = lambda name: alarm.marks(alarm.find(name))
    assert "ring" not in m("Hekatron Integral BX") and "ring" in m("Hekatron BX-SOL-CT-W")
    assert "rot" not in m("Esser IQ8Alarm Plus/F rot") or "rot" in alarm.find("Esser IQ8Alarm Plus/F rot").model
    assert "aussen" not in m("Telenot RK 15") and "aussen" in m("Honeywell IRS 509 O 100 cm")
    assert {"ap"} <= m("Telenot ISS 200 aP") and {"up"} <= m("Telenot ISS 200 uP")


def test_row_says_nothing_twice():
    assert facts(alarm.find("Telenot MK5")) == "Magnetkontakt, Aufbau"
    assert facts(alarm.find("Telenot comstar pro C15 BUS"), lead="15 m").startswith("Bewegungsmelder, 15 m, ")


@pytest.mark.parametrize("maker", ["Esser", "Honeywell"])
def test_filters_keep_layout(win, maker):  # noqa: F811
    win.devices.show_catalog(maker)
    v = win.devices.catalogs.view
    before = places(win)
    for group in v._groups().values():
        for b in group.values():
            if b.isEnabled():
                b.toggle()
                assert not moved(before, places(win), True), b.title
    v.clear()
    win.devices.search.setText("gibtsnicht")
    assert not moved(before, places(win), True)


def test_filter_pages_show_everything(fonts, win):  # noqa: F811
    for maker in alarm.MAKERS:
        win.devices.show_catalog(maker)
        v = win.devices.catalogs.view
        v._show_more()
        for i in range(v.sheets.count()):
            v.tabs.setCurrentIndex(i)
            QApplication.processEvents()
            for w in v.sheets.widget(i).findChildren(QWidget):
                if w.isVisible() and w.parentWidget():
                    assert w.parentWidget().rect().contains(w.geometry()) and (not isinstance(w, Raster) or w.height() >= w.sizeHint().height()), (maker, w)
        v.more.hide()


def test_choose_model_in_inspector(win, monkeypatch):  # noqa: F811
    with_plan(win)
    d = win.canvas.place_device("callpoint", 100, 100)
    text = lambda t: next(b for b in win.inspector.findChildren(QPushButton) if b.text() == t and not b.isHidden())
    assert not text("Datenblatt").isEnabled()

    class Dialog(MakerDialog):
        def exec(self):
            self.catalogs.show_maker("Hekatron")
            self.catalogs.view.select("Hekatron MCP 535X-1")
            return 1
    monkeypatch.setattr(details, "MakerDialog", Dialog)
    monkeypatch.setattr(details, "_later", lambda f: f())
    text("Modell wählen …").click()
    assert d.product == "Hekatron MCP 535X-1"
    assert any("G 210095" in getattr(w, "text", str)() for w in win.inspector.findChildren(type(win.pos_label)))
    seen = []
    monkeypatch.setattr(datasheet, "show", lambda parent, p, norm: seen.append(p.name))
    text("Datenblatt").click()
    assert seen == ["Hekatron MCP 535X-1"] and text("Modell wechseln …")


def test_dialog_offers_only_the_same_type(win, qtbot):  # noqa: F811
    dlg = MakerDialog(win, "smoke", "Esser IQ8Quad O")
    qtbot.addWidget(dlg)
    dlg.show()
    assert list(dlg.catalogs.views) == ["Hekatron", "Esser", "Hertek", "Notifier"] and dlg.product().name == "Esser IQ8Quad O" and dlg.ok.isEnabled()
    assert all(m.type_key == "smoke" for v in dlg.catalogs.views.values() for m in listed(v))
    dlg.search.setText("gibtsnicht")
    assert dlg.product() is None and not dlg.ok.isEnabled()
    dlg.catalogs.view.clear()
    before = QSettings().allKeys()
    next(iter(dlg.catalogs.view.marks.values())).toggle()
    assert QSettings().allKeys() == before  # hier gesetzte Filter ändern die linke Liste nicht


def test_every_type_with_models_has_a_dialog(qtbot):
    for key in {m.type_key for m in alarm.all_models()}:
        c = type_catalogs(key)
        qtbot.addWidget(c)
        assert sum(v.list.count() for v in c.views.values()) == len(alarm.models(key)), key


def test_datasheet_of_every_model(qtbot, tmp_path):
    for m in alarm.all_models():
        text = datasheet.document(m, "iec", theme.LIGHT).toPlainText()
        assert m.name in text and catalog.get(m.type_key).label in text and (m.article or "nicht bekannt") in text, m
        assert "nicht mehr lieferbar" in text or m.remark != "eingestellt"
    assert datasheet.write_pdf(alarm.find("Telenot MK5"), "iec", str(tmp_path / "a.pdf")) and (tmp_path / "a.pdf").stat().st_size > 1000


# --- Breite der linken Leiste ---
def drag(grip, dx):
    at = QPoint(grip.width() // 2, 100)
    QTest.mousePress(grip, Qt.MouseButton.LeftButton, pos=at)
    left = grip.mapTo(grip.window(), at).x()
    for x in (dx // 2, dx):  # der Griff wandert mit, gemessen wird im Fenster
        QTest.mouseMove(grip, QPoint(left + x - grip.mapTo(grip.window(), QPoint(0, 0)).x(), 100))
        QApplication.processEvents()
    QTest.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=at)


def test_panel_width_by_mouse(win, qtbot):  # noqa: F811
    win.resize(1480, 900)
    QApplication.processEvents()  # die Namen der Werkzeuge nehmen sich ihren Platz
    d = win.devices
    assert d.width() == theme.LEFT_W
    plan = win.canvas.width()
    drag(d.grip, 40)  # mehr Platz ist auf einem Bildschirm mit 1024 px nicht
    QApplication.processEvents()
    assert d.width() == theme.LEFT_W + 40 and win.canvas.width() == plan - 40
    again = DevicePanel([])
    qtbot.addWidget(again)
    assert again.wanted == theme.LEFT_W + 40
    drag(d.grip, -900)
    assert d.width() == theme.LEFT_MIN
    QTest.mouseDClick(d.grip, Qt.MouseButton.LeftButton)
    assert d.width() == theme.LEFT_W


def test_panel_width_by_keyboard_and_in_small_windows(fonts, win):  # noqa: F811
    win.resize(1480, 900)
    d = win.devices
    assert d.grip.focusPolicy() & Qt.FocusPolicy.TabFocus and d.grip.accessibleName()
    QTest.keyClick(d.grip, Qt.Key.Key_Right)
    assert d.width() == theme.LEFT_W + d.grip.STEP
    QTest.keyClick(d.grip, Qt.Key.Key_End)
    wide = d.width()
    assert wide == win.width() - theme.RIGHT_W - d.PLAN  # kleine Bildschirme begrenzen das Fenster
    win.resize(win.width() - 40, 900)
    QApplication.processEvents()
    assert d.width() < wide
    win.resize(1480, 900)
    QApplication.processEvents()
    assert d.width() == wide  # der Wunsch bleibt erhalten
    QTest.keyClick(d.grip, Qt.Key.Key_Home)
    tabs = d.tabs.tabBar()
    d.search.setText("a")
    assert d.width() == theme.LEFT_MIN and sum(tabs.tabRect(i).width() for i in range(2)) <= d.tabs.width()


def test_unreadable_width_falls_back(qtbot):
    QSettings().setValue("ansicht/katalogbreite", "breit")
    d = DevicePanel([])
    qtbot.addWidget(d)
    assert d.wanted == theme.LEFT_W


def test_one_tab_stop_for_the_makers(win):  # noqa: F811
    c = win.devices.catalogs
    c.show_maker("Telenot")
    assert [m for m, b in c.buttons.items() if b.focusPolicy() & Qt.FocusPolicy.TabFocus] == ["Telenot"]
