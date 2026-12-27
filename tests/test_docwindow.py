import json

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QCheckBox, QLineEdit, QMessageBox

from buildwatch.docs.forms import BY_KEY, DOCUMENTS
from buildwatch.ui import docwindow
from buildwatch.ui.doc import Doc
from test_docs import sample, field


@pytest.fixture
def win(qtbot, tmp_path, monkeypatch):
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    QSettings().clear()
    d = Doc()
    d.reset(sample())
    w = docwindow.DocWindow(d)
    qtbot.addWidget(w)
    w.show()
    yield w
    QSettings().clear()


def edit(w, name):
    return next(x for x in w.scroll.widget().findChildren(QLineEdit) if x.accessibleName() == name)


def test_every_form_opens_and_exports(win, tmp_path):
    for d in DOCUMENTS:
        if d.multi:
            win.book.add_run(d)
        win.open(d.key)
        assert win.view.lay.pages
        win.write(str(tmp_path / f"{d.key}.pdf"), "pdf", d.title)
        win.write(str(tmp_path / f"{d.key}.odt"), "odt", d.title)
        assert (tmp_path / f"{d.key}.pdf").read_bytes()[:4] == b"%PDF" and (tmp_path / f"{d.key}.odt").stat().st_size > 500
    win.open("gesamt")
    win.write(str(tmp_path / "g.pdf"), "pdf", "x")
    assert (tmp_path / "g.pdf").stat().st_size > 20000


def test_typing_reaches_project_and_undo(win, qtbot):
    w = edit(win, "Firma")
    qtbot.keyClicks(w, "Meine Firma")
    assert win.doc.project.docs["werte"]["errichter.firma"] == "Meine Firma"
    win.doc.commit()
    win.doc.undo()
    assert edit(win, "Firma").text() == ""
    other = Doc()
    other.reset(sample())
    w2 = docwindow.DocWindow(other)
    qtbot.addWidget(w2)
    assert other.project.docs["werte"]["errichter.firma"] == "Meine Firma"  # Vorgabe für neue Projekte


def test_optional_points_can_be_dropped_and_must_cannot(win):
    win.open("system")
    boxes = {c.text(): c for c in win.scroll.widget().findChildren(QCheckBox)}
    assert "Kabel" in boxes and "Geräte" not in boxes and "Lagepläne" not in boxes
    boxes["Kabel"].setChecked(False)
    assert win.book.hidden(BY_KEY["system"], "kabel")


def test_results_table_writes_and_hides(win):
    win.open("pruefung")
    t = win.scroll.widget().findChildren(docwindow.ResultsField)[0]
    row = next(i for i, k in enumerate(t.keys) if k and k.endswith(".bild"))
    t.cellWidget(row, t.cols.index("r")).setCurrentIndex(1)
    t.item(row, t.cols.index("w")).setText("wie geplant")
    assert win.book.values["pruefung.punkte"][t.keys[row]] == {"r": "ok", "w": "wie geplant"}
    row = next(i for i, k in enumerate(t.keys) if k and k.endswith(".sitz"))
    t.item(row, 0).setCheckState(Qt.CheckState.Unchecked)
    assert win.book.hidden(BY_KEY["pruefung"], t.keys[row])


def test_rows_grow_and_shrink(win, qtbot):
    win.open("uebergabe")
    r = next(x for x in win.scroll.widget().findChildren(docwindow.RowsField) if x.f.key == "uebergabe.teilnehmer")
    r.grid.item(0, 0).setText("A. Beispiel")
    qtbot.waitUntil(lambda: r.grid.rowCount() == 2)
    assert win.book.values["uebergabe.teilnehmer"] == [{"name": "A. Beispiel"}]
    r._drop(0)
    assert win.book.values["uebergabe.teilnehmer"] == []


def test_layout_template_moves_to_another_project(win, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    d = BY_KEY["uebergabe"]
    win.open("uebergabe")
    win._layout(lambda b: b.add_section(d, "Extras"))
    monkeypatch.setattr(win, "_ask", lambda *a: "Standard")
    win.save_layout()
    win.doc.reset(sample())
    assert "Extras" not in [s.title for s in win.book.sections(d)]
    win.use_layout(win._templates()["Standard"])
    assert "Extras" in [s.title for s in win.book.sections(d)]


def test_missing_camera_link(win, qtbot):
    d = next(d for d in win.doc.project.devices() if d.name == "K01")
    d.purpose = ""
    win.open("anforderungen")
    note = next(x for x in win.scroll.widget().findChildren(docwindow.Note) if "K01: Zweck fehlt" in x.toPlainText())
    with qtbot.waitSignal(win.show_device) as s:
        note.anchorClicked.emit(QUrl(d.id))
    assert s.args == [d.id] and d.id in note.html


def test_service_records(win):
    win.open("wartung")
    assert win.make() is None
    run = win.book.add_run(BY_KEY["wartung"])
    win.open("wartung", run)
    win.set_value(field("wartung", "w.datum"), "2027-03-01")
    assert "01.03.2027" in docwindow.pages.run_title(win.book, win.d, run)
