"""Zonen der Sichtbereiche ausblenden: betrifft die Zeichnung, nie die Berechnung."""
import copy

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QImage

from buildwatch import catalog, coverage
from buildwatch.model import Project, Sheet, Zone
from buildwatch.ui import render, report
from buildwatch.ui.theme import font
from test_ui import win  # noqa: F401

FERN = [20, 40, 80]


@pytest.fixture
def plan(win):  # noqa: F811
    i = QImage(2000, 1000, QImage.Format.Format_RGB32)
    i.fill(0xFFFFFFFF)
    win.add_image(i, "Plan")
    s = win.doc.sheet
    s.m_per_px = 0.05
    d = catalog.create("cam_bullet", 100, 500)
    d.bearing, d.hfov, d.ir_m = 90, 60, None
    s.devices.append(d)
    s.zones.append(Zone(name="Hof", points=[(150, 400), (900, 400), (900, 600), (150, 600)]))
    win.resize(1200, 800)
    win.show()
    win.doc.touch()
    win.doc.commit()
    win.canvas.fit()
    win.canvas.grab()
    return win, s, d


def test_pick_both_directions():
    assert catalog.farther("iec", 80) == FERN
    assert catalog.closer("iec", 80) == [80, 125, 250, 500, 1500]


def test_area_without_levels(plan):
    win, s, d = plan
    cov = win.doc.coverages()[d.id]
    area, _ = cov.without((0, 1, 2))
    assert area.area == pytest.approx(sum(b.area for b in cov.bands[3:]), rel=1e-3)
    assert cov.without(())[0] is cov.visible
    everything, swivel = cov.without(tuple(range(7)))
    assert everything.is_empty and swivel.is_empty
    near, _ = cov.without((3, 4, 5, 6))  # näher ausgeblendet: Fernes und der Rest darunter bleiben
    assert near.area == pytest.approx(cov.visible.area - area.area, rel=1e-3)


def test_swivel_ends_with_the_drawn_area():
    s = Sheet(width=4000, height=4000, m_per_px=0.05)
    d = catalog.create("cam_ptz", 2000, 2000)
    s.devices.append(d)
    p = Project(sheets=[s])
    cov = coverage.compute(s, d, p.settings)
    _, swivel = cov.without((0, 1, 2))
    assert 0 < swivel.area < cov.swivel.area


def ink(img, s, at):
    """Farbe des Plans in `at` Metern vor der Kamera."""
    k = img.width() / s.width
    return img.pixelColor(int((100 + at / s.m_per_px) * k), int(530 * k))


def test_export_leaves_hidden_levels_out(plan):
    win, s, d = plan
    st = win.doc.project.settings
    s.zones.clear()
    marks = {lev.px_m: g for lev, g, *_ in render.level_marks(d, win.doc.coverages()[d.id], st, s.m_per_px)}
    far, near = (marks[80] + marks[125]) / 2, (marks[250] + marks[500]) / 2
    white = QColor("white")
    img = report.sheet_image(win.doc, s, win.canvas.shown())
    assert ink(img, s, far) != white and ink(img, s, near) != white
    win.hide_levels(catalog.farther("iec", 80))
    img = report.sheet_image(win.doc, s, win.canvas.shown())
    assert ink(img, s, far) == white and ink(img, s, near) != white
    assert ink(report.sheet_image(win.doc, s, render.Options()), s, far) == white  # so zeichnen die Dokumente
    win.hide_levels(catalog.closer("iec", 125))
    img = report.sheet_image(win.doc, s, win.canvas.shown())
    assert ink(img, s, far) != white and ink(img, s, near) == white


def test_calculation_stays(plan):
    win, s, d = plan
    before = copy.deepcopy(win.doc.analyse(s)), win.doc.coverages()[d.id].visible.area
    win.hide_levels(FERN)
    assert (win.doc.analyse(s), win.doc.coverages()[d.id].visible.area) == before


def test_marks_only_for_drawn_levels(plan):
    win, s, d = plan
    win.hide_levels(FERN)
    st = win.doc.project.settings
    assert not {lev.px_m for lev, *_ in render.level_marks(d, win.doc.coverages()[d.id], st, s.m_per_px)} & set(FERN)


def test_click_on_legend(plan, qtbot):
    win, s, d = plan
    st, c = win.doc.project.settings, win.canvas
    rows = list(c._legend)
    assert [px for _, px in rows] == [1500, 500, 250, 125, 80, 40, 20]
    at = rows[4][0].center().toPoint()
    qtbot.mouseClick(c, Qt.MouseButton.LeftButton, pos=at)
    assert st.hidden_levels == [80]
    c.grab()
    assert c._legend == rows  # die Zeilen bleiben stehen
    qtbot.mouseClick(c, Qt.MouseButton.LeftButton, pos=at)
    assert st.hidden_levels == []
    c.set_tool("device:cam_dome")
    n = len(s.devices)
    qtbot.mouseClick(c, Qt.MouseButton.LeftButton, pos=at)
    assert len(s.devices) == n and st.hidden_levels == [80]
    c.opt.legend = False
    c.grab()
    assert c.legend_level(QPointF(at)) is None


def pick(menu, text):
    next(a for a in menu.actions() if a.text() == text).trigger()


def test_menus(plan):
    win, s, d = plan
    st = win.doc.project.settings
    pick(win.level_menu(80), "Ab Verfolgen alles weiter weg ausblenden")
    assert st.hidden_levels == FERN
    pick(win.level_menu(80), "Ab Verfolgen alles näher ausblenden")
    assert st.hidden_levels == [80, 125, 250, 500, 1500]
    pick(win.level_menu(80), "Nur Verfolgen zeigen")
    assert st.hidden_levels == [20, 40, 125, 250, 500, 1500]
    win._fill_levels()
    pick(win.levels, "Umreißen")
    assert 40 not in st.hidden_levels
    win._fill_levels()
    assert [a.isChecked() for a in win.levels.actions()[:7]] == [False, False, False, False, True, True, False]
    sub = next(a for a in win.levels.actions() if a.text() == "Alles weiter weg ausblenden ab").menu()
    pick(sub, "Umreißen")
    assert st.hidden_levels == [20, 40]
    pick(win.levels, "Alle einblenden")
    assert st.hidden_levels == []


def test_saved_undone_and_reset_with_norm(plan):
    win, s, d = plan
    win.hide_levels(FERN)
    win.doc.commit()
    p = win.doc.project
    assert Project.from_dict(p.to_dict()).settings.hidden_levels == FERN
    win.doc.undo()
    assert win.doc.project.settings.hidden_levels == []
    win.hide_levels(FERN)
    catalog.change_norm(win.doc.project, "iec", "en")
    assert win.doc.project.settings.hidden_levels == []


def test_pdf_with_hidden_levels(plan, tmp_path):
    import pypdfium2
    win, s, d = plan
    win.hide_levels(FERN)
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    text = pypdfium2.PdfDocument(tmp_path / "a.pdf")[0].get_textpage().get_text_range()
    assert "Nicht gezeichnet: Verfolgen, Umreißen, Überblicken" in " ".join(text.split())
    assert "Verfolgen, ab" not in text and "Wahrnehmen, ab" in text


def test_legend_describes_the_zones(plan):
    win, s, d = plan
    c = win.canvas
    c.setMinimumSize(680, 700)
    c.resize(680, 700)
    c.grab()
    need = max(QFontMetrics(font(11)).horizontalAdvance(v.hint) for v in catalog.levels("iec"))
    first = c._legend[0][0]
    assert need + 28 < first.width() <= 680 - 312 and first.height() >= 30
    rows = list(c._legend)
    win.hide_levels(FERN)
    c.grab()
    assert c._legend == rows  # ausgeblendete Zonen behalten Zeile und Breite
    c.setMinimumSize(0, 0)
    c.resize(500, 700)
    c.grab()
    assert c._legend[0][0].width() < 200  # im schmalen Fenster nur die Namen, sonst bleibt kein Platz für den Plan


def test_tooltip_explains_the_zone(plan):
    c = plan[0].canvas
    tip = c.legend_tip(80)
    v = next(v for v in catalog.levels("iec") if v.px_m == 80)
    assert tip.startswith("Verfolgen, ab 80 px/m") and v.more in tip and "Rechtsklick" in tip
    assert c.legend_tip(None) == ""


def flat(text):
    """Ohne Leerzeichen, die PDF trennt eng gesetzte Buchstaben."""
    return "".join(text.split())


@pytest.mark.parametrize("norm", catalog.NORMS)
@pytest.mark.parametrize("orient", ["quer", "hoch"])
def test_pdf_describes_the_zones(plan, tmp_path, norm, orient):
    import pypdfium2
    win, s, d = plan
    st, pr = win.doc.project.settings, win.doc.project.prints
    st.norm, pr.paper, pr.orient = norm, "A4", orient
    gone = catalog.levels(norm)[0]
    win.hide_levels([gone.px_m])
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    text = "".join(pypdfium2.PdfDocument(tmp_path / "a.pdf")[0].get_textpage().get_text_range().split())
    assert all(flat(v.hint) in text for v in catalog.levels(norm)[1:])
    assert flat(gone.hint) not in text
    assert "Bewertetin" in text and "1×" in text and "Hof" in text


def test_pdf_counts_zones_without_room(plan, tmp_path):
    import pypdfium2
    win, s, d = plan
    win.doc.project.prints.paper = "A4"
    s.zones += [Zone(name=f"Fläche {i}", points=[(150, 400), (900, 400), (900, 600)]) for i in range(20)]
    win.doc.touch()
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    text = "".join(pypdfium2.PdfDocument(tmp_path / "a.pdf")[0].get_textpage().get_text_range().split())
    shown = text.count("überhauptsichtbar")
    assert 0 < shown < 21 and f"und{21 - shown}weitereZonen" in text
