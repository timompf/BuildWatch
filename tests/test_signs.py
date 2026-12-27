import json

import pytest
from test_docs import book, field, sample, text
from test_ui import win  # noqa: F401

from buildwatch import calc, catalog, signs
from buildwatch.docs import auto, engine, forms
from buildwatch.docs.engine import Context
from buildwatch.ui.widgets import Combo


def plan(use=signs.FIRMA, who=None, land="Bremen", sign=True):
    p = sample()
    b = book(p)
    b.values.update({"schild.nutzung": use, "ds.land": land, **({"schild.wer": who} if who else {})})
    if sign:
        d = catalog.create("sign", 90, 90)
        d.name, d.mount = "HS01", "Zaun am Tor"
        p.sheets[0].devices.append(d)
    return p, b


@pytest.mark.parametrize("use", signs.NUTZUNG)
def test_duty_depends_on_use(use):
    p, b = plan(use)
    assert signs.duty(p) is (use != signs.EIGEN)
    t = text(b.blocks(forms.BY_KEY["begehung"]))
    assert signs.reason(p) in t and "Zaun am Tor" in t


def test_unknown_use_leaves_the_duty_open():
    p = sample()
    b = book(p)
    assert signs.duty(p) is None and signs.planned(p)
    assert any("Art der Nutzung fehlt" in i.text and i.must for i in calc.check(p))
    assert any(m.text == "Art der Nutzung" for m in b.missing(forms.BY_KEY["begehung"]))
    p.docs["werte"]["schild.nutzung"] = ["kaputt"]
    assert signs.duty(p) is None


def test_lower_saxony_asks_for_a_reason_after_48_hours():
    p, b = plan(land="Niedersachsen")
    assert sum("über 48 Stunden" in i.text for i in calc.check(p)) == 2
    assert sum("Begründung" in m.text for m in b.missing(forms.BY_KEY["anforderungen"])) == 2
    assert "48 Stunden" in text(b.blocks(forms.BY_KEY["merkblatt"]))
    b.values["ds.land"] = "Bremen"
    assert not any("Speicherdauer" in i.text for i in calc.check(p))
    assert "72 Stunden" in text(b.blocks(forms.BY_KEY["merkblatt"]))


def test_operator_takes_over():
    p, b = plan(who="Betreiber")
    t = text(b.blocks(forms.BY_KEY["uebergabe"]))
    assert "übergibt die Aufgabe an den Betreiber" in t and "übernimmt der Betreiber diese Aufgabe" in t
    assert "Anzubringen bis" in t and "Angebracht am" not in t
    assert "Aufgabe des Betreibers" in next(x for x in auto.tests(b) if x.id == "anlage.hinweis").soll
    assert not any(x.kind == "Hinweisschild" for x in calc.bom(p))
    p, b = plan()
    b.values["schild.stand"] = "Angebracht"
    t = text(b.blocks(forms.BY_KEY["uebergabe"]))
    assert "Der Errichter liefert" in t and "Angebracht am" in t and "Anzubringen bis" not in t
    assert any(x.name == "Hinweisschild" for x in calc.bom(p))


def test_no_sign_only_where_none_is_required():
    p, b = plan(signs.FIRMA, "Kein Schild", sign=False)
    assert any("vorgesehen ist keines" in i.text and i.must for i in calc.check(p))
    assert any("vorgesehen ist keines" in m.text for m in b.missing(forms.BY_KEY["begehung"]))
    assert "schild" in auto.handover_docs(b) and any(x.id == "anlage.hinweis" for x in auto.tests(b))
    p, b = plan(signs.EIGEN, "Kein Schild", sign=False)
    assert not any("childer" in i.text or "schild" in i.text for i in calc.check(p))
    assert "schild" not in auto.handover_docs(b) and not any(x.id == "anlage.hinweis" for x in auto.tests(b))
    t = text(b.blocks(forms.BY_KEY["uebergabe"]))
    assert "kein Hinweisschild vereinbart" in t and "Stand bei Übergabe" not in t


def test_whole_document_says_it_once():
    p, b = plan(who="Betreiber")
    t = "".join(text(x) for _, _, x in engine.bundle(b))
    assert t.count(signs.reason(p)) <= 2 and t.count("Zaun am Tor") == 1
    assert "Hinweisschilder angebracht" not in t


@pytest.mark.parametrize("use", ["", *signs.NUTZUNG])
@pytest.mark.parametrize("land", ["", "Niedersachsen", "Schleswig-Holstein"])
def test_leaflet_builds(use, land):
    _, b = plan(use, land=land)
    t = text(b.blocks(forms.BY_KEY["merkblatt"], Context()))
    assert signs.STAND in t and "Datenschutzkonferenz" in t


def test_vague_purpose_is_named():
    p, _ = plan()
    list(p.devices())[2].purpose = "Zu Ihrer Sicherheit"
    assert any("zu allgemein" in i.text for i in calc.check(p))


def test_old_legal_frame_survives():
    b = book(sample())
    b.values["vds.rahmen"] = "Nicht öffentlich"
    assert "Nicht öffentlich" in text(auto.blocks(b, "auto.rahmen", Context()))
    assert field("uebergabe", "schild.wer").quiet


def test_choose_in_the_side_panel(win):  # noqa: F811
    win.doc.select([])
    before = json.dumps(win.doc.project.docs)
    win.inspector.rebuild()
    assert json.dumps(win.doc.project.docs) == before
    for name, value in (("Nutzung", signs.AMT), ("Bundesland", "Niedersachsen"), ("Übernimmt", "Betreiber")):
        w = next(c for c in win.inspector.findChildren(Combo) if c.accessibleName() == name)
        w.setCurrentIndex(w.findData(value))
    p = win.doc.project
    assert (signs.use(p), signs.land(p), signs.who(p)) == (signs.AMT, "Niedersachsen", "Betreiber")
    assert "NDSG" in signs.reason(p)


@pytest.mark.parametrize("use", signs.NUTZUNG)
def test_leaflet_stays_short(win, use):  # noqa: F811
    from buildwatch.ui import pages
    _, b = plan(use, land="Niedersachsen")
    assert len(pages.single(win.doc, b, forms.BY_KEY["merkblatt"]).pages) <= 2


def test_heading_never_stands_alone(win):  # noqa: F811
    from buildwatch.docs.engine import Heading, Pairs
    from buildwatch.ui import pages
    _, b = plan()
    for y in range(600, 790, 5):
        lay = pages.Layout(win.doc, b)
        lay.page("x")
        lay.y = y
        lay.head(Heading("Hinweisschild", 2), Pairs([("Aufgabe", "Wort " * 60)]))
        at = len(lay.pages)
        lay.need(3 * 9.5 * 1.36 + 5)  # so viel verlangt die erste Zeile
        assert len(lay.pages) == at, y
