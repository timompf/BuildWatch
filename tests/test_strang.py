import hashlib
import json
from pathlib import Path

import pytest

from buildwatch import blockbild, calc, catalog, strang
from buildwatch.model import Cable, Floor, Project, Sheet

REF = json.loads((Path(__file__).parent / "data" / "blockschaltbild.json").read_text("utf-8"))


class Plan:
    def __init__(self):
        self.p = Project(name="Halle")
        self.s = Sheet(name="Plan", width=2000, height=1400, floors=[Floor(id="eg", name="EG"), Floor(id="og", name="OG")])
        self.p.sheets.append(self.s)

    def dev(self, *types, floor=""):
        out = []
        for t in types:
            d = catalog.create(t, 10 * len(self.s.devices), 0)
            d.name, d.floor = catalog.next_name(self.p, t), floor
            self.s.devices.append(d)
            out.append(d)
        return out if len(out) > 1 else out[0]

    def run(self, *devices, kind="alarm"):
        for a, b in zip(devices, devices[1:]):
            self.s.cables.append(Cable(kind=kind, name=f"W{len(self.s.cables) + 1:02d}", points=[(a.x, a.y), (b.x, b.y)], start=a.id, end=b.id))

    def schema(self, scope=""):
        x = strang.build(self.p, scope)
        self.names = {k["id"]: k.get("adresse") or k.get("zusatz") or k.get("name") for k in x.bild["knoten"]}
        return x

    def lines(self, scope=""):
        x = self.schema(scope)
        return [(r["name"], [self.names[t] for t in r["teilnehmer"]]) for r in x.bild["ringe"]]


@pytest.fixture
def plan():
    return Plan()


def node(x, name):
    return next(k for k in x.bild["knoten"] if name in (k.get("adresse"), k.get("zusatz"), k.get("name")))


def test_drawing_equals_the_original():
    """Prüfsummen der Blätter, die das Prüfbuch 1.27.0 (mit Einlesefunktion) aus derselben Datei zeichnet."""
    got = blockbild.blaetter(REF["datei"]["bild"], REF["kopf"])
    assert [b["titel"] for b in got] == [b["titel"] for b in REF["blaetter"]]
    assert [hashlib.sha256(b["svg"].encode()).hexdigest() for b in got] == [b["sha256"] for b in REF["blaetter"]]
    assert all(blockbild.konflikte(b["inhalt"]) == ([], []) for b in got)


def test_every_alarm_device_has_a_symbol():
    missing = {t.symbol for t in catalog.TYPES.values() if t.group in ("fire", "intrusion")} - set(blockbild.symbols())
    assert missing == {"FIBS", "LKD"}  # im Prüfbuch beschriftete Kästen
    assert set(strang.CABLES) == set(catalog.CABLES)


def test_ring_and_open_line(plan):
    z = plan.dev("fire_panel")
    a, b, c = plan.dev("smoke", "callpoint", "multi")
    d, e = plan.dev("fire_sounder", "fire_sounder")
    plan.run(z, d, e)  # steht im Plan vor dem Ring
    plan.run(z, a, b, c, z)
    assert plan.lines() == [("Ring 1", ["RM01", "HM01", "MM01"]), ("Stich 2", ["SG01", "SG02"])]
    x = plan.schema()
    ring, stich = x.bild["ringe"]
    assert "offen" not in ring and stich["offen"] and ring["id"] == "1|1"
    assert [k.get("rueck", False) for k in x.bild["kanten"] if k.get("ring") == "1|1"] == [False, False, False, True]
    assert not any(k.get("rueck") for k in x.bild["kanten"] if k.get("ring") == stich["id"])
    assert x.bild["teil"] == "ringe" and [s["titel"] for s in blockbild.blaetter(x.bild)] == ["Ring 1, Stich 2"]


def test_direction_of_cables_does_not_matter(plan):
    z = plan.dev("fire_panel")
    a, b, c = plan.dev("smoke", "smoke", "smoke")
    plan.run(z, a, b, c, z)
    for w in plan.s.cables[1:3]:
        w.start, w.end = w.end, w.start
    assert plan.lines() == [("Ring 1", ["RM01", "RM02", "RM03"])]


def test_branches_and_power_supply_at_a_ring(plan):
    z = plan.dev("fire_panel")
    a, m, c = plan.dev("smoke", "fire_module", "smoke")
    plan.run(z, a, m, c, z)
    door, psu, led = plan.dev("lock", "fire_psu", "remote_led")
    plan.run(m, door)
    plan.run(psu, m)
    plan.run(a, led)
    x = plan.schema()
    assert node(x, "KO01")["ports"] == [{"art": "aus", "text": "TO01, Türöffner / Motorschloss"}]
    assert node(x, "NT01")["netzAn"] == node(x, "KO01")["id"]
    assert node(x, "RM01")["ports"][0]["text"].startswith("PA01")
    assert not x.loose and blockbild.blaetter(x.bild)


def test_star_at_a_module_stays_a_tree(plan):
    z, m = plan.dev("panel", "intrusion_module")
    plan.run(z, m)
    for t in ("contact", "contact", "glassbreak"):
        plan.run(m, plan.dev(t))
    x = plan.schema()
    assert not x.bild["ringe"]
    parents, *_ = blockbild.baum(x.bild)
    assert [parents[node(x, n)["id"]] for n in ("MK01", "MK02", "GB01")] == [node(x, "MO01")["id"]] * 3


def test_floors_become_sections_unless_the_line_jumps(plan):
    z = plan.dev("fire_panel")
    low, high = plan.dev("smoke", "smoke", floor="eg"), plan.dev("smoke", "smoke", floor="og")
    plan.run(z, *low, *high, z)
    x = plan.schema()
    assert [node(x, f"RM0{i}").get("abschnitt") for i in range(1, 5)] == ["EG", None, "OG", None]


def test_scope_and_central_without_panel(plan):
    f, s1 = plan.dev("fire_panel", "smoke")
    plan.run(f, s1)
    sw, cam, nvr = plan.dev("switch", "cam_dome", "nvr")
    plan.run(cam, sw, kind="cat7")
    assert {k["zart"] for k in plan.schema().bild["knoten"] if k["rolle"] == "zentrale"} == {"BMA", "SONST"}
    only = plan.schema("BMA")
    assert [k["rolle"] for k in only.bild["knoten"]] == ["zentrale", "melder"] and only.scopes == ["BMA", "SONST"]
    plan.run(sw, nvr, kind="cat7")
    assert node(plan.schema("SONST"), "NVR01" if nvr.name == "NVR01" else nvr.name)["rolle"] == "zentrale"


def test_rack_joins_switch_and_recorder(plan):
    rack, sw, nvr, cam = plan.dev("rack", "switch", "nvr", "cam_dome")
    sw.rack = nvr.rack = rack.id
    plan.s.cables.append(Cable(name="W01", start=cam.id, end=rack.id, points=[(0, 0), (1, 1)]))
    x = plan.schema()
    assert [k["text"] for k in x.bild["kanten"]] == [f"im Schrank {rack.name}", "W01"]
    assert node(x, nvr.name)["rolle"] == "zentrale"


def test_missing_cables_are_named(plan):
    z, a, _ = plan.dev("fire_panel", "smoke", "smoke")
    plan.run(z, a)
    plan.s.cables.append(Cable(name="W99", points=[(0, 0), (5, 5)], start=a.id))
    x = plan.schema()
    assert (x.loose, x.open_ends) == (["RM02"], ["W99"])
    assert strang.build(Project()).empty


def test_file_has_only_plain_references(plan):
    z = plan.dev("fire_panel")
    plan.run(z, *plan.dev("smoke", "smoke"), z)
    x = json.loads(json.dumps(plan.schema().export()))
    assert (x["format"], x["version"]) == ("buildwatch-blockschaltbild", 1)
    ids = {k["id"] for k in x["bild"]["knoten"]}
    assert all({k["von"], k["nach"]} <= ids for k in x["bild"]["kanten"])


def test_usual_cable(plan):
    z, m, sw, cam, reader, rack, psu = plan.dev("panel", "pir", "switch", "cam_dome", "reader", "rack", "fire_psu")
    kind = lambda a, b: calc.usual_cable(plan.s, a, b)
    assert [kind(z, m), kind(psu, m), kind(cam, sw), kind(z, sw), kind(reader, z), kind(cam, None)] == ["alarm", "alarm", "cat7", "cat7", "alarm", "cat7"]
    z.rack = rack.id
    c = Cable(points=[(m.x, m.y), (rack.x, rack.y)])
    calc.attach_cable(plan.s, c, 2, guess=True)
    assert (c.kind, c.start, c.end) == ("alarm", m.id, z.id)
