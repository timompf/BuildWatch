import json

import pypdfium2
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QFileDialog

from buildwatch import catalog
from buildwatch.ui.strangdialog import SchemaDialog
from test_ui import win, with_plan  # noqa: F401


def fire(win):  # noqa: F811
    s = with_plan(win)
    out = []
    for i, t in enumerate(["fire_panel", "smoke", "callpoint", "multi"]):
        d = catalog.create(t, 200 + 180 * i, 200 + 150 * (i % 2))
        d.name = catalog.next_name(win.doc.project, t)
        s.devices.append(d)
        out.append(d)
    win.doc.touch()
    win.doc.commit()
    return out


def at(win, x, y):  # noqa: F811
    q = win.canvas.to_win(x, y)
    return QPoint(round(q.x()), round(q.y()))


def click(win, qtbot, *devices):  # noqa: F811
    for d in devices:
        qtbot.mouseClick(win.canvas, Qt.MouseButton.LeftButton, pos=at(win, d.x, d.y))


def test_clicking_devices_joins_them(win, qtbot):  # noqa: F811
    z, a, b, c = fire(win)
    win._pick_tool("cable")
    click(win, qtbot, z, a)
    qtbot.mouseClick(win.canvas, Qt.MouseButton.LeftButton, pos=at(win, 400, 600))  # Ecke
    click(win, qtbot, b, c, z)
    qtbot.keyClick(win.canvas, Qt.Key.Key_Return)
    w = win.doc.sheet.cables
    assert [(x.start, x.end, x.kind) for x in w] == [(z.id, a.id, "alarm"), (a.id, b.id, "alarm"), (b.id, c.id, "alarm"), (c.id, z.id, "alarm")]
    assert [len(x.points) for x in w] == [2, 3, 2, 2]
    assert win.doc.selection == {x.id for x in w}, "die Kette ist ausgewählt, die Art gilt für alle"
    win.doc.undo()
    assert len(win.doc.sheet.cables) == 3


def test_escape_keeps_finished_cables(win, qtbot):  # noqa: F811
    z, a, *_ = fire(win)
    win._pick_tool("cable")
    click(win, qtbot, z, a)
    qtbot.keyClick(win.canvas, Qt.Key.Key_Escape)
    assert len(win.doc.sheet.cables) == 1 and win.canvas.points == []


def test_double_click_on_a_device_ends_the_line(win, qtbot):  # noqa: F811
    z, a, *_ = fire(win)
    win._pick_tool("cable")
    click(win, qtbot, z)
    qtbot.mouseClick(win.canvas, Qt.MouseButton.LeftButton, pos=at(win, a.x, a.y))
    qtbot.mouseDClick(win.canvas, Qt.MouseButton.LeftButton, pos=at(win, a.x, a.y))
    assert len(win.doc.sheet.cables) == 1 and win.canvas.points == []


def test_dialog_shows_and_writes(win, qtbot, tmp_path, monkeypatch):  # noqa: F811
    d = SchemaDialog(win)
    qtbot.addWidget(d)
    assert not d.pdf.isEnabled() and "Noch keine Kabel" in d.hint.text()
    z, a, b, c = fire(win)
    win._pick_tool("cable")
    click(win, qtbot, z, a, b, z)
    qtbot.keyClick(win.canvas, Qt.Key.Key_Return)
    d = SchemaDialog(win)
    qtbot.addWidget(d)
    d.show()
    assert "Ring 1" in d.where.text() and "MM01" in d.hint.text()
    assert not d.view.grab().toImage().isNull()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(tmp_path / "s.pdf"), ""))
    d.save_pdf()
    pdf = pypdfium2.PdfDocument(tmp_path / "s.pdf")
    try:
        assert len(pdf) == len(d.sheets) == 1 and pdf[0].get_width() > pdf[0].get_height()
        assert "RM01" in pdf[0].get_textpage().get_text_range()
    finally:
        pdf.close()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(tmp_path / "s.json"), ""))
    d.save_file()
    x = json.loads((tmp_path / "s.json").read_text("utf-8"))
    assert x["bild"]["ringe"][0]["name"] == "Ring 1"
