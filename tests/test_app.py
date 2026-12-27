"""Vor-Ort-App: gleiche Stammdaten wie das Programm, Projektdateien gehen hin und zurück."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from buildwatch import catalog, notes, store, trees
from buildwatch.model import Device, Floor, Note, Photo, Project, Sheet, Variant, Zone

APP = Path(__file__).parent.parent / "app"
pytestmark = pytest.mark.skipif(not APP.exists(), reason="ohne Quellordner")
node = pytest.mark.skipif(not shutil.which("node") or sys.platform == "win32", reason="braucht Node.js")


def test_stammdaten_sind_aktuell():
    sys.path.insert(0, str(APP))
    try:
        import daten
    finally:
        sys.path.pop(0)
    for name, text in daten.files().items():
        assert (APP / "web" / name).read_text(encoding="utf-8") == text, "python app/daten.py ausführen"


def test_versionshinweis_passt_zur_version():
    neu = (APP / "web/neu.js").read_text(encoding="utf-8")
    assert re.search(r'version: "([^"]+)"', neu)[1] == (APP / "VERSION").read_text().strip(), "app/web/neu.js ergänzen"


@node
def test_app_rechnet_richtig():
    r = subprocess.run(["node", "--test", "app/tests/app.test.mjs"], cwd=APP.parent, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


BEARBEITEN = """
import { readFileSync, writeFileSync } from "node:fs";
import * as m from "%(web)s/model.js";
import * as zip from "%(web)s/zip.js";
const d = await zip.lesen(new Uint8Array(readFileSync(process.argv[2]))), j = JSON.parse(new TextDecoder().decode(d.get("projekt.json")));
const p = m.pruefe(j.projekt), s = p.sheets[0], g = s.floors[0].id;
s.obstacles.push(m.neuesHindernis("building", [[0, 0], [50, 0], [50, 40]], ""));
s.obstacles.push(m.neuesHindernis("tree", m.ring([40, 30], 12), ""), m.neuesHindernis("object", [[1, 1], [9, 1], [9, 9]], g), m.neuesHindernis("hedge", [[1, 1], [9, 1]], "", false));
s.devices.push(m.neueLeuchte(p, 20, 30, g));
s.zones.push(m.neueZone(s, "watch", [[5, 5], [30, 5], [30, 20]], g), m.neueZone(s, "private", [[60, 5], [80, 5], [80, 20]], ""));
s.notes.push({ ...m.neueNotiz(12.5, 9, g), text: "Kabelweg prüfen" });
const f = { id: m.neueId(), device: "", kind: "ort", caption: "Kabelweg prüfen", image_ext: "jpg", note: s.notes.at(-1).id };
p.photos.push(f); d.set(m.fotoPfad(f), new Uint8Array([1, 2, 3]));
p.sheets.push(m.neuerPlan({ name: "Neu", width: 10, height: 10 }));
d.set("projekt.json", new TextEncoder().encode(JSON.stringify(j)));
writeFileSync(process.argv[3], new Uint8Array(await (await zip.schreiben(d)).arrayBuffer()));
console.log(JSON.stringify(m.notizen(p).map(n => [n.nr, n.id])));
"""


@node
def test_projekt_geht_zur_app_und_zurueck(tmp_path):
    eg = Floor(name="Innenraum EG")
    s = Sheet(name="Hof", image=b"plan", width=100, height=80, m_per_px=0.1, floors=[eg], notes=[Note(text="alt", numbered=True)],
              devices=[Device(name="K10", note="zehn"), Device(name="K2", note="zwei", product="Axis P3285-LVE")], zones=[Zone(name="Tor")])
    p = Project(name="Müller & Söhne", sheets=[s], photos=[Photo(image=b"foto")], variants=[Variant(sheets=[Sheet(image=b"alt")])], docs={"werte": {"a": 1}})
    store.save(p, tmp_path / "a.buildwatch")
    (tmp_path / "x.mjs").write_text(BEARBEITEN % {"web": (APP / "web").as_uri()}, encoding="utf-8")
    r = subprocess.run(["node", "x.mjs", "a.buildwatch", "b.buildwatch"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    q = store.load(tmp_path / "b.buildwatch")
    t = q.sheets[0]
    assert [[n.nr, n.id] for n in notes.items(q)] == json.loads(r.stdout)  # gleiche Nummern in App und Programm
    hedge, thing, tree = (t.obstacles.pop() for _ in range(3))
    assert (hedge.kind, hedge.closed, hedge.solid, hedge.height) == ("hedge", False, False, 1.8)
    assert (thing.kind, thing.closed, thing.solid, thing.floor) == ("object", True, True, eg.id)
    assert trees.is_ring(tree) and tree.solid and trees.radius(tree) == pytest.approx(12) and trees.trunk(tree) == pytest.approx((40, 30))
    lamp, want = t.devices.pop(), catalog.create("lamp", 20, 30)  # genau wie im Programm gesetzt
    want.id, want.floor, want.name = lamp.id, eg.id, "L01"
    assert lamp == want
    assert (t.obstacles[-1].kind, t.obstacles[-1].solid, t.obstacles[-1].closed, t.obstacles[-1].height) == ("building", True, True, 6.0)
    assert [(z.name, z.kind, z.floor) for z in t.zones] == [("Tor", "watch", ""), ("Zone 2", "watch", eg.id), ("Privat 1", "private", "")]
    assert t.notes[-1].numbered and t.notes[-1].floor == eg.id
    assert (q.photos[-1].caption, q.photos[-1].image) == ("Kabelweg prüfen", b"\x01\x02\x03")
    # alles andere bleibt, wie es war
    t.obstacles.pop(), t.zones.pop(), t.zones.pop(), t.notes.pop(), q.photos.pop(), q.sheets.pop()
    assert q.to_dict() == p.to_dict()
    assert {n: b for n, (b, _) in q.images().items()} == {n: b for n, (b, _) in p.images().items()}
