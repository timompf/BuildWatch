"""Fenster „Ausgeben“: Blattauswahl mit Vorschau."""
import pytest
from PySide6.QtWidgets import QPushButton

from buildwatch import plansets
from buildwatch.ui.printdialog import PrintDialog
from buildwatch.ui.widgets import Slot, Trimmed
from test_print import floors3  # noqa: F401
from test_raster import moved, places
from test_ui import win  # noqa: F401


@pytest.fixture
def dlg(floors3, qtbot):  # floors3 aus test_print
    win, s = floors3
    d = PrintDialog(win, win.doc, win.canvas.opt)
    qtbot.addWidget(d)
    return win, s, d


def test_all_floors_are_offered_and_checked(dlg):
    win, s, d = dlg
    assert [k for k, w in d.checks.items() if w.isChecked()] == [(plansets.row(s, f), "all") for f in s.views(True)]
    d.pick("none")
    assert not d.ok.isEnabled()
    d.pick("filled")
    on = {k for k, w in d.checks.items() if w.isChecked()}
    assert (plansets.row(s, s.floors[0].id), "video") in on and not any(r == plansets.row(s, s.floors[1].id) for r, _ in on)


def test_cancel_keeps_and_accept_saves(dlg):
    win, s, d = dlg
    was = win.doc.project.prints.to_dict()
    d.pick("none")
    d.reject()
    assert win.doc.project.prints.to_dict() == was
    d = PrintDialog(win, win.doc, win.canvas.opt)
    d.checks[plansets.row(s, None), "all"].setChecked(False)
    d.accept()
    assert [x.floor for x in plansets.leaves(win.doc.project)] == ["", s.floors[0].id, s.floors[1].id]


def test_choices_do_not_shift_the_window(dlg):
    win, s, d = dlg
    d.show()
    spots = places(d)
    for which in ("none", "filled", "all"):
        d.pick(which)
        assert not moved(spots, places(d))


def test_preview_steps_through_the_sheets(dlg):
    win, s, d = dlg
    d.refresh()
    assert d.where.text().startswith("Blatt 1 von 4") and not d.view.pixmap().isNull() and not d.back.isEnabled()
    d.step(1)
    assert "Außen" in d.where.text() and d.back.isEnabled()
    d.checks[plansets.row(s, s.floors[0].id), "video"].click()
    assert "1. Etage" in d.where.text() and "Kameraplan" in d.where.text()


def test_too_many_parts_are_refused_before_writing(dlg):
    win, s, d = dlg
    d.ratio.setCurrentIndex(d.ratio.findData(10))
    assert not d.ok.isEnabled() and "60 Teile" in d.count.text()
    d.ratio.setCurrentIndex(0)
    assert d.ok.isEnabled()


def test_untouched_rows_follow_later_floors(dlg):
    win, s, d = dlg
    d.checks[plansets.row(s, ""), "cables"].setChecked(True)
    d.accept()
    assert win.doc.project.prints.pages == {plansets.row(s, ""): ["all", "cables"]}


def test_window_fits_a_small_screen(dlg):
    win, s, d = dlg
    d.show()
    assert d.width() <= 1240 and d.height() <= 680 and d.minimumSizeHint().height() <= 680


def test_long_names_end_with_an_ellipsis(floors3, qtbot):
    win, s = floors3
    s.name, s.floors[0].name = "Lageplan " * 30, "Etage " * 30
    d = PrintDialog(win, win.doc, win.canvas.opt)
    qtbot.addWidget(d)
    d.show()
    slot = next(w for w in d.findChildren(Slot) if w.text() == s.name)
    assert slot.cut
    assert any(isinstance(b, Trimmed) and b.full == s.floors[0].name for b in d.findChildren(QPushButton))


def test_symbol_size_is_chosen_and_kept(dlg):
    win, s, d = dlg
    d.symbols.setCurrentIndex(d.symbols.findData("klein"))
    d.accept()
    assert win.doc.project.prints.symbols == "klein"
