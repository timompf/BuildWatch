"""PDF-Ausgabe mit Blattauswahl, Planarten und Maßstab."""
import pypdfium2
import pytest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from buildwatch import notes, plansets
from buildwatch.model import Cable
from buildwatch.ui import render, report
from buildwatch.ui.printdialog import PrintDialog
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


def test_one_file_per_sheet(floors3, tmp_path):
    win, s = floors3
    s.floors[0].name = s.floors[1].name = "EG/Halle"
    for out, ext in (("pdfs", ".pdf"), ("pngs", ".png")):
        win.doc.project.prints.out = out
        got = report.write_each(win.doc, str(tmp_path), win.canvas.opt)
        assert len({p.name.lower() for p in got}) == 4 and all(p.suffix == ext and p.stat().st_size > 1000 for p in got)
        assert any("EG-Halle" in p.name for p in got)


def test_existing_files_are_not_replaced_unasked(floors3, tmp_path, monkeypatch):
    win, s = floors3
    win.doc.project.prints.out = "pdfs"
    first = tmp_path / report.names(win.doc.project, ".pdf")[0]
    first.write_text("alt")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(tmp_path))
    monkeypatch.setattr(PrintDialog, "exec", lambda self: 1)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    win.export_pdf()
    assert first.read_text() == "alt" and len(list(tmp_path.glob("*.pdf"))) == 1


def test_a_failing_sheet_is_named_and_the_rest_stays(floors3, tmp_path):
    win, s = floors3
    win.doc.project.prints.out = "pdfs"
    names = report.names(win.doc.project, ".pdf")
    (tmp_path / names[2]).mkdir()  # dort lässt sich keine Datei anlegen
    with pytest.raises(OSError, match="1. Etage"):
        report.write_each(win.doc, str(tmp_path), win.canvas.opt)
    assert (tmp_path / names[1]).is_file() and not (tmp_path / names[3]).exists()


def test_long_and_odd_names_become_valid_files(floors3):
    win, s = floors3
    win.doc.project.name, s.name = 'A:B*?"<>|\\\n', "x" * 300
    for n in report.names(win.doc.project, ".pdf"):
        assert len(n) <= 124 and not set(n) & set('/\\:*?"<>|\n')


def test_one_pdf_goes_through_the_window(floors3, tmp_path, monkeypatch):
    win, s = floors3
    asked = []
    monkeypatch.setattr(PrintDialog, "exec", lambda self: asked.append(1) or 0)
    win.export_pdf()
    assert asked and not list(tmp_path.iterdir())
    monkeypatch.setattr(PrintDialog, "exec", lambda self: 1)
    monkeypatch.setattr(win, "_ask_file", lambda *a: str(tmp_path / "a.pdf"))
    win.export_pdf()
    assert len(read(tmp_path / "a.pdf")) == 5


def test_long_project_name_keeps_the_files_apart(floors3, tmp_path):
    win, s = floors3
    win.doc.project.name = "Neubau " * 25
    win.doc.project.prints.out = "pdfs"
    report.write_each(win.doc, str(tmp_path), win.canvas.opt)
    got = [p.name for p in tmp_path.iterdir()]
    assert len(got) == 4 and all(len(n) <= 124 for n in got) and any("1. Etage" in n for n in got)


def test_notes_travel_with_every_single_sheet(floors3, tmp_path, monkeypatch):
    win, s = floors3
    pr = win.doc.project.prints
    s.devices[0].note = "Mast fehlt"
    pr.out = "pdfs"
    first = report.write_each(win.doc, str(tmp_path), win.canvas.opt)[0]
    assert "Mast fehlt" in read(first)[-1][2]
    seen = []
    plan = report.Page.plan
    monkeypatch.setattr(report.Page, "plan", lambda self, *a, **k: seen.append(k.get("how")) or plan(self, *a, **k))
    pr.out = "pngs"
    report.write_each(win.doc, str(tmp_path), win.canvas.opt)
    assert set(seen) == {notes.PLAN}


def test_without_list_no_annex_is_promised(floors3, tmp_path):
    win, s = floors3
    s.devices[0].note = "Mast fehlt"
    for lists, there in ((["notes"], True), ([], False)):
        win.doc.project.prints.lists = lists
        report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
        assert ("Anhang" in read(tmp_path / "a.pdf")[1][2]) == there


def test_the_plan_with_too_many_parts_is_named(floors3):
    win, s = floors3
    s.name, win.doc.project.prints.ratio = "Lageplan", 10
    with pytest.raises(OSError, match="Lageplan.*60 Teile"):
        report.shots(win.doc.project)


def test_cable_list_without_devices(floors3, tmp_path):
    win, s = floors3
    s.devices.clear()
    s.cables.append(Cable(name="W77", points=[(10, 10), (100, 10)]))
    win.doc.touch()
    win.doc.project.prints.lists = ["devices", "cables", "tech"]
    report.write_pdf(win.doc, str(tmp_path / "a.pdf"), win.canvas.opt)
    last = read(tmp_path / "a.pdf")[-1][2]
    assert "W77" in last and "Technik" in last and "Geräteliste" not in last


def test_one_existing_file_is_counted_as_one(floors3, tmp_path, monkeypatch):
    win, s = floors3
    win.doc.project.prints.out = "pdfs"
    (tmp_path / report.names(win.doc.project, ".pdf")[0]).write_text("alt")
    asked = []
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(tmp_path))
    monkeypatch.setattr(PrintDialog, "exec", lambda self: 1)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or QMessageBox.StandardButton.No)
    win.export_pdf()
    assert asked[0].startswith("Eine Datei")


def test_symbols_print_smaller_than_on_screen(floors3, monkeypatch):
    from buildwatch.ui import icons
    win, s = floors3
    pr = win.doc.project.prints
    assert pr.symbols == "mittel" and render.Options().symbol == 1
    sizes = []
    monkeypatch.setattr(icons, "draw_device", lambda p, key, size, *a: sizes.append(size))
    shot = report.shots(win.doc.project)[0]
    got = {}
    for name in plansets.SYMBOLS:
        pr.symbols = name
        sizes.clear()
        report.shot_image(win.doc, shot, win.canvas.opt, pr, 1, 1, 1)
        got[name] = max(sizes)
    assert got["klein"] < got["mittel"] < got["gross"] == render.SYMBOL


def test_documents_use_the_same_symbol_size(floors3, monkeypatch):
    from buildwatch.ui import pages
    win, s = floors3
    win.doc.project.prints.symbols = "klein"
    assert pages.plan_options(win.doc).symbol == plansets.SYMBOLS["klein"][1]
