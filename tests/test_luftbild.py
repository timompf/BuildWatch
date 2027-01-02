"""Wechsel zwischen Karte und Luftbild bei geladenen Plänen."""
import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage
from PySide6.QtNetwork import QNetworkReply

from buildwatch import geo, store
from buildwatch.model import Obstacle, Variant
from buildwatch.ui import mapdialog
from test_ui import win, with_plan  # noqa: F401

OSM, BY = geo.source("osm"), geo.source("dop-by")


def filled(color, w=1000, h=800):
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(color)
    return img


@pytest.fixture
def fetched(monkeypatch):
    """Ersetzt den Abruf. Jeder Eintrag ist ein offener Auftrag."""
    jobs = []

    class Fake(QObject):
        done = Signal(object, str, str)

        def __init__(self, net, ref, w, h, aerial, parent=None):
            super().__init__(parent)
            self.args = (ref, w, h, aerial)
            jobs.append(self)
    monkeypatch.setattr(mapdialog, "AltFetch", Fake)
    return jobs


def map_plan(win, source=OSM):  # noqa: F811
    s = with_plan(win)
    x, y = geo.project(48.137, 11.575)
    s.geo, s.attribution = [x, y, geo.merc_per_px(19)], source.attribution
    win.doc.touch()
    win.doc.commit()
    return s


def shown(win):  # noqa: F811
    return win.doc.background(win.doc.sheet).levels[0].toImage().pixelColor(5, 5).name()


def test_only_plans_from_the_map_can_switch(win, fetched):  # noqa: F811
    assert not win.a_aerial.isEnabled()
    with_plan(win)
    assert not win.a_aerial.isEnabled()
    map_plan(win)
    assert win.a_aerial.isEnabled() and not win.a_aerial.isChecked()


def test_switch_there_and_back_loads_once_and_moves_nothing(win, fetched, tmp_path):  # noqa: F811
    s = map_plan(win)
    s.obstacles.append(Obstacle(kind="building", points=[(1, 1), (9, 1), (9, 9)], closed=True))
    size, scale = (s.width, s.height), s.m_per_px
    win.a_aerial.trigger()
    assert fetched[0].args[1:] == (1000, 800, True) and not win.a_aerial.isEnabled() and not win.a_aerial.isChecked()
    fetched[0].done.emit(filled(0xFF336699, 2000, 1600), BY.attribution, "")
    assert win.a_aerial.isChecked() and win.a_aerial.isEnabled() and shown(win) != "#ffffff"
    assert s.shown_attribution == BY.attribution + ", Gebäude © OpenStreetMap-Mitwirkende"
    assert ((s.width, s.height), s.m_per_px) == (size, scale)
    win.a_aerial.trigger()
    assert shown(win) == "#ffffff" and s.shown_attribution == OSM.attribution
    win.a_aerial.trigger()
    assert s.shows_alt and len(fetched) == 1
    store.save(win.doc.project, tmp_path / "a.buildwatch")
    t = store.load(tmp_path / "a.buildwatch").sheets[0]
    assert t.shows_alt and t.alt_image == s.alt_image and t.image == s.image


def test_undo_and_variants_keep_the_picture(win, fetched):  # noqa: F811
    map_plan(win)
    win.a_aerial.trigger()
    fetched[0].done.emit(filled(0xFF336699), BY.attribution, "")
    win.doc.undo()
    assert not win.a_aerial.isChecked() and shown(win) == "#ffffff"
    win.doc.redo()
    assert win.a_aerial.isChecked() and shown(win) != "#ffffff"
    win.doc.store_variant("B")
    assert isinstance(win.doc.project.variants[0], Variant)
    win.a_aerial.trigger()
    win.doc.use_variant(win.doc.project.variants[0].id)
    assert win.a_aerial.isChecked() and shown(win) != "#ffffff"


def test_plan_loaded_as_aerial_switches_to_the_map(win, fetched):  # noqa: F811
    map_plan(win, BY)
    assert win.a_aerial.isChecked()
    win.a_aerial.trigger()
    assert fetched[0].args[3] is False
    fetched[0].done.emit(filled(0xFF00FF00), OSM.attribution, "")
    assert not win.a_aerial.isChecked() and win.doc.sheet.shown_attribution == OSM.attribution


def test_failure_keeps_the_plan_and_offers_a_retry(win, fetched):  # noqa: F811
    s = map_plan(win)
    win.a_aerial.trigger()
    fetched[0].done.emit(None, "", "Keine Verbindung")
    assert not s.alt and not win.a_aerial.isChecked() and win.a_aerial.isEnabled() and win.banner.isVisible()
    win.a_aerial.trigger()
    assert len(fetched) == 2


def test_result_goes_to_its_own_plan(win, fetched):  # noqa: F811
    a = map_plan(win)
    win.a_aerial.trigger()
    b = map_plan(win)
    assert win.a_aerial.isEnabled()
    fetched[0].done.emit(filled(0xFF336699), BY.attribution, "")
    assert a.shows_alt and not b.alt and not win.a_aerial.isChecked()
    win.a_aerial.trigger()
    win.doc.remove_sheet(1)
    fetched[1].done.emit(filled(0xFF336699), BY.attribution, "")  # Plan ist inzwischen weg


def test_file_without_the_second_picture_shows_the_first(win, fetched, tmp_path):  # noqa: F811
    """So kommt sie aus der Android-App zurück."""
    s = map_plan(win)
    s.alt, s.alt_ext, s.alt_attribution = True, "jpg", BY.attribution
    store.save(win.doc.project, tmp_path / "a.buildwatch")
    p = store.load(tmp_path / "a.buildwatch")
    assert p.sheets[0].shown_image == s.image and p.sheets[0].shown_attribution == OSM.attribution
    win.doc.reset(p)
    assert not win.a_aerial.isChecked()
    win.a_aerial.trigger()
    assert len(fetched) == 1


class Reply(QObject):
    finished = Signal()

    def __init__(self, data):
        super().__init__()
        self.data = data

    def readAll(self):
        from PySide6.QtCore import QByteArray
        return QByteArray(self.data)

    def error(self):
        return QNetworkReply.NetworkError.NoError


class FakeNet:
    def __init__(self, answer):
        self.answer, self.replies = answer, []

    def request(self, url):
        return url.toString()

    def get(self, url):
        r = Reply(self.answer(url))
        self.replies.append((url, r))
        return r

    def run(self):
        for _, r in self.replies:  # wächst beim Durchlaufen
            r.finished.emit()


def tile(color, side):
    from PySide6.QtCore import QBuffer
    b = QBuffer()
    filled(color, side, side).save(b, "PNG")
    return bytes(b.data().data())


def fetch(answer, aerial):
    x, y = geo.project(48.137, 11.575)
    net, out = FakeNet(answer), []
    f = mapdialog.AltFetch(net, geo.GeoRef(x, y, geo.merc_per_px(19)), 1000, 800, aerial)
    f.done.connect(lambda *a: out.append(a))
    net.run()
    return net, out


def test_fetch_fills_the_whole_plan(qtbot):
    place = b'{"lat":"48.1","lon":"11.5","display_name":"M","address":{"ISO3166-2-lvl4":"DE-BY"}}'
    net, out = fetch(lambda u: place if "/reverse" in u else tile(0xFF336699, 512), True)
    img, source, error = out[0]
    assert len(out) == 1 and source == BY.attribution and not error and (img.width(), img.height()) == (2000, 1600)
    assert all(img.pixelColor(x, y).name() == "#336699" for x in range(0, 2000, 7) for y in (0, 801, 1599))
    net, out = fetch(lambda u: tile(0xFF336699, 256), False)
    assert out[0][1] == OSM.attribution and out[0][0].width() == 1000 and len(net.replies) <= 30


def test_fetch_reports_errors_once(qtbot):
    net, out = fetch(lambda u: b'{"error":"Unable to geocode"}', True)
    assert len(out) == 1 and out[0][0] is None and "Deutschland" in out[0][2]
    net, out = fetch(lambda u: b"<html>", False)
    assert len(out) == 1 and out[0][0] is None and out[0][2]


def test_sources_are_told_apart():
    assert all(geo.is_aerial(s.attribution + ", Gebäude © X") == bool(s.states) for s in geo.SOURCES)
