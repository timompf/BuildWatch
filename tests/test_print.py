"""PDF-Ausgabe mit Blattauswahl, Planarten und Maßstab."""
import pypdfium2
import pytest

from buildwatch import notes, plansets
from buildwatch.ui import render, report
from test_ui import win, with_house  # noqa: F401


def read(path):
    pdf = pypdfium2.PdfDocument(str(path))
    out = [(round(p.get_width()), round(p.get_height()), p.get_textpage().get_text_range()) for p in pdf]
    pdf.close()
    return out


@pytest.fixture


def floors3(win):
    s = with_house(win)
    win.canvas.place_device("cam_bullet", 100, 400)
    win.doc.add_floor("1. Etage", 3, True)
    win.canvas.place_device("cam_bullet", 400, 400)
    win.doc.add_floor("Dach", 6, False)  # leer
    win.doc.project.prints.lists = []
    return win, s


def test_directory_and_one_page_per_floor(floors3, tmp_path):
    win, s = floors3
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    got = read(tmp_path / "a.pdf")
    assert len(got) == 5 and "Blattverzeichnis" in got[0][2] and "Dach" in got[0][2]
    for page, name in zip(got[1:], ("alle Geschosse", "Außen", "1. Etage", "Dach")):
        assert name in page[2]
    assert "5 von 5" in got[4][2]


def test_kinds_get_their_own_sheet(floors3, tmp_path):
    win, s = floors3
    win.doc.project.prints.pages = {plansets.row(s, f): [] for f in s.views(True)} | {plansets.row(s, None): ["video", "cables"]}
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    _, video, cables = read(tmp_path / "a.pdf")
    assert "Kameraplan" in video[2] and "Bildqualität" in video[2]
    assert "Kabelplan" in cables[2] and "Bildqualität" not in cables[2]


def test_paper_and_orientation(floors3, tmp_path):
    win, s = floors3
    pr = win.doc.project.prints
    pr.toc, pr.paper, pr.orient = False, "A4", "hoch"
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    assert {(w, h) for w, h, _ in read(tmp_path / "a.pdf")} == {(595, 842)}
    s.width, s.height = 400, 2000
    assert not report.fit(s, "A3", "auto")[0]
    s.width, s.height = 2000, 400
    assert report.fit(s, "A3", "auto")[0]


def test_nothing_chosen_writes_no_file(floors3, tmp_path):
    win, s = floors3
    win.doc.project.prints.pages = {plansets.row(s, f): [] for f in s.views(True)}
    with pytest.raises(OSError):
        report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    assert not (tmp_path / "a.pdf").exists()


def test_fixed_ratio_without_scale_is_fitted(floors3, tmp_path):
    win, s = floors3
    s.m_per_px = None
    win.doc.project.prints.ratio = 50
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    assert len(read(tmp_path / "a.pdf")) == 5


def test_fixed_ratio_prints_in_parts(floors3, tmp_path):
    win, s = floors3  # 50 x 40 m
    pr = win.doc.project.prints
    pr.toc, pr.ratio, pr.paper = False, 50, "A3"
    pr.pages = {plansets.row(s, f): [] for f in s.views(True)} | {plansets.row(s, ""): ["all"]}
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    got = read(tmp_path / "a.pdf")
    assert len(got) > 1 and all("1:50" in t for *_, t in got) and "Teil A1" in got[0][2]
    pr.ratio = 10
    with pytest.raises(OSError, match="60 Teile"):
        report.write_pdf(win.doc, str(tmp_path / "b.pdf"), win.canvas.opt)


def test_kinds_draw_only_their_devices(floors3):
    win, s = floors3
    win.canvas.place_device("smoke", 200, 100)
    smoke, cam = s.devices[-1], s.devices[0]
    shown = {k: [render._shown(d, report.kind_options(k, render.Options(other=False))) for d in (cam, smoke)] for k in plansets.KINDS}
    assert shown == {"all": [True, False], "video": [True, False], "zones": [True, False], "cables": [True, True],
                     "mount": [True, True], "alarm": [False, True]}


def test_note_list_holds_only_printed_numbers(floors3, tmp_path):
    win, s = floors3
    pr = win.doc.project.prints
    pr.lists, pr.toc = ["notes"], False
    s.devices[0].note, s.devices[1].note = "steht außen", "steht innen"
    pr.pages = {plansets.row(s, f): [] for f in s.views(True)} | {plansets.row(s, ""): ["all"]}
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    got = read(tmp_path / "a.pdf")
    assert len(got) == 2 and "steht außen" in got[1][2] and "steht innen" not in got[1][2]


def test_hidden_layers_print_on_request(floors3, tmp_path):
    win, s = floors3
    pr = win.doc.project.prints
    pr.toc = False
    pr.pages = {plansets.row(s, f): [] for f in s.views(True)} | {plansets.row(s, None): ["mount"]}
    win.doc.set_hidden([s.devices[0].id], True)
    for hidden, n in ((False, "1 ×"), (True, "2 ×")):
        pr.hidden = hidden
        report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
        assert n in read(tmp_path / "a.pdf")[0][2]


def test_portrait_puts_the_legend_below(floors3):
    win, s = floors3  # 1000 x 800 Bildpunkte
    s.m_per_px = None
    assert report.fit(s, "A4", "hoch")[1] > 0.5
