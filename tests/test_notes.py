import json

import pypdfium2
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QInputDialog
from test_docs import book, sample, text
from test_ui import win  # noqa: F401

from buildwatch import notes
from buildwatch.docs import engine, forms
from buildwatch.docs.engine import Context
from buildwatch.model import Floor, Note, Project
from buildwatch.ui import pages, report


def noted(how=None):
    p = sample()
    s = p.sheets[0]
    cams = [d for d in s.devices if d.name.startswith("K")]
    cams[0].note, cams[1].note = "Leiter nötig", "Kabel von oben"
    s.notes += [Note(text="Parkplatz", x=50, y=50), Note(text="Baum im Sommer dicht", x=400, y=300, numbered=True)]
    if how:
        p.docs["werte"] = {"plan.notizen": how}
    return p


def pdf_text(path):  # ohne Leerzeichen: Je nach Schrift erkennt pypdfium2 sie im Plan nicht zuverlässig
    return ["".join(t.get_textpage().get_text_range().split()) for t in pypdfium2.PdfDocument(str(path))]


def test_numbers_run_through_and_plain_text_has_none():
    p = noted()
    assert [(x.nr, x.ref, x.text) for x in notes.items(p)] == [
        (1, "K01", "Leiter nötig"), (2, "K02", "Kabel von oben"), (3, "Stelle im Plan", "Baum im Sommer dicht")]
    p.sheets[0].devices[-1].name = "K10"
    p.sheets[0].devices[-2].name = "K9"
    assert [x.ref for x in notes.items(p)][:2] == ["K9", "K10"]


def test_note_survives_saving_and_old_text_stays_text():
    p = Project.from_dict(json.loads(json.dumps(noted().to_dict())))
    assert [n.numbered for n in p.sheets[0].notes] == [False, True]
    old = noted().to_dict()
    for n in old["sheets"][0]["notes"]:
        n.pop("numbered", None)
    assert not any(n.numbered for n in Project.from_dict(old).sheets[0].notes)


@pytest.mark.parametrize("how", notes.MODES)
def test_plan_pdf(win, tmp_path, how):  # noqa: F811
    win.doc.reset(noted(how))
    f = tmp_path / "a.pdf"
    report.write_pdf(win.doc, str(f), win.canvas.opt)
    got = pdf_text(f)
    first, rest = got[0], "".join(got[1:])
    assert "Parkplatz" in first
    assert ("Leiternötig" in first) == (how == notes.PLAN)
    assert ("NotizenzumPlan" in rest and "Leiternötig" in rest and "BaumimSommer" in rest) == (how == notes.LISTE)
    assert "".join(got).count("Leiternötig") == (how != notes.AUS)


def test_hidden_layer_leaves_nothing_behind(win, tmp_path):  # noqa: F811
    win.doc.reset(noted())
    win.canvas.opt.notes = False
    f = tmp_path / "a.pdf"
    report.write_pdf(win.doc, str(f), win.canvas.opt)
    assert "Leiternötig" not in "".join(pdf_text(f)) and "NotizenzumPlan" not in "".join(pdf_text(f))


def test_image_carries_the_list_below(win):  # noqa: F811
    win.doc.reset(noted())
    s = win.doc.sheet
    tall = report.sheet_image(win.doc, s, win.canvas.opt).height()
    win.doc.project.docs["werte"] = {"plan.notizen": notes.PLAN}
    assert tall > report.sheet_image(win.doc, s, win.canvas.opt).height() == round(2400 * 0.8)


@pytest.mark.parametrize("how", notes.MODES)
def test_documents_follow_the_choice(how):
    b = book(noted(how))
    assert ("Leiter nötig" in text(b.blocks(forms.BY_KEY["system"]))) == (how == notes.LISTE)
    assert "Leiter nötig" in text(b.blocks(forms.BY_KEY["montage"]))
    assert "".join(text(x) for _, _, x in engine.bundle(b)).count("Leiter nötig") == (how == notes.LISTE)


def test_hidden_list_means_no_numbers_either():
    p = noted()
    b = book(p)
    assert notes.doc_mode(p) == notes.LISTE
    b.set_hidden(forms.BY_KEY["system"], "notizen", True)
    assert notes.doc_mode(p) == notes.AUS
    p.docs["aufbau"] = {"system": {"aus": [["kaputt"], 3]}}
    assert notes.doc_mode(p) == notes.LISTE


def test_document_pages_and_odt(win):  # noqa: F811
    win.doc.reset(noted())
    b = book(win.doc.project)
    d = forms.BY_KEY["system"]
    assert pages.single(win.doc, b, d).pages
    html, _ = pages.to_html(win.doc, [("x", b.blocks(d, Context()))])
    assert "Leiter nötig" in html


@pytest.mark.parametrize("how", notes.MODES)
def test_note_can_be_clicked_whatever_the_output(win, how):  # noqa: F811
    p = noted(how)
    p.sheets[0].floors.append(Floor(name="EG"))
    win.doc.reset(p)
    win.canvas.fit()
    n = p.sheets[0].notes[1]
    q = win.canvas.to_win(n.x, n.y)
    assert win.canvas._hit(QPointF(q.x() + 3, q.y() + 3)) is win.doc.sheet.notes[1]
    win.grab()


def test_tool_places_a_note(win, monkeypatch):  # noqa: F811
    win.doc.reset(sample())
    monkeypatch.setattr(QInputDialog, "getMultiLineText", lambda *a: ("Hier Steigleitung", True))
    win.canvas.note_placed.emit(Note(x=5, y=5, numbered=True))
    assert notes.items(win.doc.project)[0].text == "Hier Steigleitung"
    win.doc.select([win.doc.sheet.notes[0].id])
    win.inspector.refresh()
    win.doc.select([])
    win.inspector.refresh()


def test_export_asks_only_with_notes(win, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: (asked.append(1), (notes.PLAN, True))[1])
    win.doc.reset(sample())
    assert win.ask_notes() and not asked
    win.doc.reset(noted())
    assert win.ask_notes() and asked and notes.mode(win.doc.project) == notes.PLAN
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: ("", False))
    assert not win.ask_notes()


def test_csv_lists_free_notes(win):  # noqa: F811
    win.doc.reset(noted())
    t = report.csv_text(win.doc)
    assert t.count("Leiter nötig") == 1 and "Baum im Sommer dicht" in t and "Parkplatz" not in t


def test_device_note_from_the_menu(win, monkeypatch):  # noqa: F811
    win.doc.reset(sample())
    d = win.doc.sheet.devices[2]
    win.doc.select([d.id])
    monkeypatch.setattr(QInputDialog, "getMultiLineText", lambda *a: (" Leiter ", True))
    win.edit_device_note(d)
    assert d.note == "Leiter" and win.doc.can_undo
