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
    d["prints"] |= {"paper": "B7", "symbols": "riesig", "orient": "schief", "ratio": 77, "out": "doc", "lists": ["x", "tech"], "pages": {"a": "b", "weg/*": ["all"]}}
    q = Project.from_dict(d).prints
    assert (q.paper, q.symbols, q.orient, q.ratio, q.out, q.lists, q.pages) == ("A3", "mittel", "auto", 0, "pdf", ["tech"], {})


def test_filled_knows_what_a_kind_shows():
    s = house()
    cam(s, 250, 250, "in")
    assert plansets.filled(s, "in", "video") and not plansets.filled(s, "in", "cables") and not plansets.filled(s, "", "all")


def test_tiles_cover_the_plan_and_overlap():
    assert plansets.tiles(500, 300, 500, 300) == [("", 0.0, 0.0)]
    got = plansets.tiles(900, 300, 500, 300, 20)
    assert [n for n, *_ in got] == ["A1", "A2"] and got[1][1] == 480
    got = plansets.tiles(1400, 1400, 500, 500, 50)
    assert len(got) == 9 and got[-1][0] == "C3"
    for axis in (1, 2):
        spots = sorted({t[axis] for t in got})
        assert spots[0] == 0 and spots[-1] + 500 >= 1400 and all(b - a <= 450 for a, b in zip(spots, spots[1:]))


def test_wrong_types_do_not_lock_the_project():
    base = Project(sheets=[house()]).to_dict()
    for name, v in (("ratio", None), ("ratio", "x"), ("paper", 5), ("lists", [1]), ("pages", []), ("toc", "ja"), ("pages", {"a": [[1]]})):
        d = Project.from_dict(base | {"prints": base["prints"] | {name: v}})
        assert getattr(d.prints, name) == getattr(Project.from_dict(base).prints, name)
    for name, v in (("hidden", None), ("hidden", [1]), ("locked", {}), ("order", [])):
        s = Project.from_dict(base | {"sheets": [base["sheets"][0] | {name: v}]}).sheets[0]
        assert not getattr(s, name)


def test_counting_parts_is_cheap():
    assert plansets.grid(5e7, 5e7, 900, 700) == (57363, 74444)
