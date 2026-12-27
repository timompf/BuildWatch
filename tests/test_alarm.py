"""Bauarten und Modelle der Brand- und Einbruchmeldetechnik."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolButton

from buildwatch import alarm, calc, catalog, store
from buildwatch.model import Project, Sheet
from test_ui import click, win, with_plan  # noqa: F401

ALARM = [t for t in catalog.TYPES.values() if t.group in ("fire", "intrusion")]


def test_models_fit_their_types():
    assert len({m.name for m in alarm.all_models()}) == len(alarm.all_models())
    for m in alarm.all_models():
        t = catalog.TYPES[m.type_key]
        assert m.maker in (("Hekatron", "Esser") if t.group == "fire" else ("Telenot", "Honeywell")), m
        assert m.vds_class in ("", "A", "B", "C") and m.remark in ("", "unsicher", "eingestellt"), m
        assert not m.vds or m.vds.startswith("G "), m
        assert t.coverage == "sector" or m.type_key in ("glassbreak",) or not (m.range_m or m.hfov), m


def test_vds_class_follows_number():
    """VdS vergibt bei Einbruch 0xx/1xx für Klasse C, 5xx/6xx für B und 7xx für A."""
    for m in alarm.all_models():
        if m.vds and m.vds_class:
            assert {"0": "C", "1": "C", "5": "B", "6": "B", "7": "A"}[m.vds[-3]] == m.vds_class, m


def test_types_have_symbol_and_old_keys_stay():
    assert all(t.symbol for t in ALARM)
    old = {"panel", "pir", "curtain", "contact", "glassbreak", "siren", "keypad", "smoke", "callpoint"}
    assert old <= {t.key for t in ALARM}


def test_apply_keeps_place_and_sets_area():
    d = catalog.create("pir", 5, 6)
    d.name, d.bearing = "BM01", 200
    alarm.apply(alarm.find("Honeywell Viewguard PIR EMK"), d)
    assert (d.name, d.bearing, d.range_m, d.hfov) == ("BM01", 200, 15, 80)
    d = alarm.apply(alarm.find("Telenot MK5"), catalog.create("contact", 0, 0))
    assert d.product == "Telenot MK5" and d.range_m is None


def test_bom_names_article_once():
    p = Project(sheets=[Sheet(name="A", width=100, height=100)])
    for key, name in (("smoke", "Esser IQ8Quad-ST O"), ("smoke", ""), ("shutter", "Honeywell Rolltorkontakt 031065")):
        d = catalog.create(key, 1, 1)
        d.product = name
        p.sheets[0].devices.append(d)
    names = {x.name for x in calc.bom(p)}
    assert names == {"Esser IQ8Quad-ST O, Art.-Nr. 802371-ST", "Rauchmelder, optisch", "Honeywell Rolltorkontakt 031065"}


def test_search_and_place_model(win, qtbot):  # noqa: F811
    with_plan(win)
    find = lambda t: win.devices.palette.findItems(t, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive)
    for text in ("comstar pro c15 bus", "100033812", "G114109"):
        win.devices.search.setText(text)
        assert win.devices.tabs.currentWidget() is win.devices.palette and len(find("comstar pro C15 BUS, Telenot")) == 1, text
    win.devices.palette._pick(find("comstar pro C15 BUS, Telenot")[0])
    click(qtbot, win, 400, 400)
    d = win.doc.sheet.devices[0]
    assert (d.type, d.product, d.range_m, d.hfov, d.name) == ("pir", "Telenot comstar pro C15 BUS", 15, 90, "BM01")
    win.devices.search.setText("")
    assert find("Rauchmelder, optisch")[0].childCount() == len(alarm.models("smoke"))


def test_choose_model_in_inspector(win):  # noqa: F811
    with_plan(win)
    d = win.canvas.place_device("callpoint", 100, 100)
    b = next(b for b in win.inspector.findChildren(QToolButton) if b.text() == "Modell wählen")
    maker = next(a.menu() for a in b.menu().actions() if a.text() == "Hekatron")
    next(a for a in maker.actions() if a.text() == "MCP 535X-1").trigger()
    assert d.product == "Hekatron MCP 535X-1"
    assert any("G 210095" in getattr(w, "text", str)() for w in win.inspector.findChildren(type(win.pos_label)))


@pytest.mark.parametrize("t", ALARM, ids=lambda t: t.key)
def test_every_type_can_be_saved(t, tmp_path):
    p = Project(sheets=[Sheet(name="A", width=100, height=100)])
    d = catalog.create(t.key, 1, 1)
    d.name = catalog.next_name(p, t.key)
    p.sheets[0].devices.append(d)
    store.save(p, tmp_path / "a.buildwatch")
    assert store.load(tmp_path / "a.buildwatch").sheets[0].devices[0].type == t.key
