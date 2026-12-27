"""Blattauswahl für die PDF-Ausgabe."""
from buildwatch import plansets
from buildwatch.model import Floor, Project, Sheet
from test_floors import cam, house


def test_every_floor_is_a_page_even_when_empty():
    s = house()
    p = Project(sheets=[s, Sheet(name="Hof")])
    assert [(x.sheet.name, x.floor, x.kind) for x in plansets.leaves(p)] == [
        ("Plan", None, "all"), ("Plan", "", "all"), ("Plan", "in", "all"), ("Plan", "ba", "all"), ("Hof", None, "all")]
    assert s.views() == [None]  # Dokumente wie bisher


def test_choice_is_saved_and_new_floors_join():
    s = house()
    p = Project(sheets=[s])
    p.prints.pages = {plansets.row(s, None): [], plansets.row(s, "in"): ["cables", "video"]}
    p = Project.from_dict(p.to_dict())
    p.sheets[0].floors.append(Floor("Dach", 6, False, "da"))
    assert [(x.floor, x.kind) for x in plansets.leaves(p)] == [("", "all"), ("in", "video"), ("in", "cables"), ("ba", "all"), ("da", "all")]


def test_nonsense_in_a_file_falls_back():
    d = Project(sheets=[house()]).to_dict()
    d["prints"] |= {"paper": "B7", "orient": "schief", "ratio": 77, "out": "doc", "lists": ["x", "tech"], "pages": {"a": "b", "weg/*": ["all"]}}
    q = Project.from_dict(d).prints
    assert (q.paper, q.orient, q.ratio, q.out, q.lists, q.pages) == ("A3", "auto", 0, "pdf", ["tech"], {})


def test_filled_knows_what_a_kind_shows():
    s = house()
    cam(s, 250, 250, "in")
    assert plansets.filled(s, "in", "video") and not plansets.filled(s, "in", "cables") and not plansets.filled(s, "", "all")
