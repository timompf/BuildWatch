// node --test app/tests/
import test from "node:test";
import assert from "node:assert/strict";
import * as m from "../web/model.js";
import * as zip from "../web/zip.js";
import * as geo from "../web/geo.js";
import D from "../web/daten.js";

test("ZIP: geschrieben und wieder gelesen, Fehler werden gemeldet", async () => {
  const bild = crypto.getRandomValues(new Uint8Array(5000)), json = new TextEncoder().encode('{"name":"Müller"}'.repeat(200));
  const b = new Uint8Array(await (await zip.schreiben([["projekt.json", json], ["plan/ä.png", bild]])).arrayBuffer());
  const z = await zip.lesen(b);
  assert.deepEqual(z.get("projekt.json"), json); assert.deepEqual(z.get("plan/ä.png"), bild);
  await assert.rejects(zip.lesen(b.subarray(0, b.length - 30)), /beschädigt/);
  await assert.rejects(zip.lesen(new Uint8Array(10)), /beschädigt/);
  const k = b.slice(); k[k.length - 22 - 200 - 2000] ^= 1;
  await assert.rejects(zip.lesen(k), /beschädigt/);
});

test("Notizen: natürliche Reihenfolge der Geräte, dann freie Notizen", () => {
  const p = m.neuesProjekt("P", "", ""), s = m.neuerPlan({});
  p.sheets.push(s);
  s.devices.push({ id: "a", name: "K10", note: "zehn" }, { id: "b", name: "K2", note: "zwei" }, { id: "c", name: "K1", note: " " });
  s.notes.push({ ...m.neueNotiz(1, 1, ""), text: "frei" }, m.neueNotiz(1, 1, ""), { ...m.neueNotiz(1, 1, ""), numbered: false, text: "Schrift" });
  assert.deepEqual(m.notizen(p).map(n => [n.nr, n.text]), [[1, "zwei"], [2, "zehn"], [3, "frei"]]);
});

test("Prüfung: ergänzt Listen, lehnt Unsinn ab, lässt Unbekanntes stehen", () => {
  const p = m.pruefe({ name: "x", sheets: [{ id: "a1", neu: 7 }] });
  assert.equal(p.sheets[0].neu, 7); assert.deepEqual(p.sheets[0].zones, []);
  for (const x of [null, [], { sheets: 3 }, { sheets: [{ id: "../x" }] }, { sheets: [{ id: "a", notes: [{ id: "n", x: "1", y: 2 }] }] }, { sheets: [{ id: "a", m_per_px: 0 }] }])
    assert.throws(() => m.pruefe(x), /beschädigt/);
});

test("Ausrichten: rechter Winkel zur schrägen Kante und zum Anfang", () => {
  const a = [0, 0], b = [100, 50], q = m.ausrichten([a, b], [73, 98], 5);
  assert.ok(Math.abs((q[0] - 100) * 100 + (q[1] - 50) * 50) < 1e-6);
  const c = [100 - 50, 50 + 100], d = m.ausrichten([a, b, c], [-48, 99], 14); // vierte Ecke schließt das Rechteck
  assert.ok(m.abstand(d, [-50, 100]) < 1e-6);
  assert.deepEqual(m.ausrichten([a, b], [130, 90], 5), [130, 90]); // weit weg vom Winkel: unverändert
});

test("Fläche, Lage und Beschriftung", () => {
  const l = [[0, 0], [10, 0], [10, 2], [2, 2], [2, 10], [0, 10]];
  assert.equal(m.flaeche(l), 36);
  assert.ok(m.innen(m.beschriftung(l), l)); assert.ok(!m.innen([5, 5], l));
});

test("Bäume, Hindernisse und Leuchten", () => {
  const b = m.neuesHindernis("tree", m.ring([50, 40], 10), "");
  assert.ok(m.istBaum(b) && b.solid && b.closed); assert.ok(m.abstand(m.stamm(b), [50, 40]) < 1e-9 && Math.abs(m.krone(b) - 10) < 1e-9);
  assert.ok(!m.istBaum({ ...b, points: b.points.map(([x, y], i) => i ? [x, y] : [x + 3, y]) }));
  const w = m.neuesHindernis("wall", [[0, 0], [3, 4]], "", false);
  assert.ok(!w.closed && !w.solid); assert.equal(m.laenge(w), 5); assert.equal(m.laenge({ points: [[0, 0], [3, 0], [3, 4]], closed: true }), 12);
  const p = m.neuesProjekt("P", "", ""); p.sheets.push(m.neuerPlan({}));
  p.sheets[0].devices.push({ id: "a", name: "L07" }, { id: "b", name: "LS9" });
  assert.equal(m.neueLeuchte(p, 1, 2, "").name, "L08");
});

test("Karte: Umrechnung, Kachel und Umrisse mit Innenhof", () => {
  const [x, y] = geo.hin(53.08, 8.8), [lat, lon] = geo.her(x, y);
  assert.ok(Math.abs(lat - 53.08) < 1e-9 && Math.abs(lon - 8.8) < 1e-9);
  assert.ok(D.karten.filter(q => q.wms).every(q => !/[{}]/.test(geo.kachelUrl(q, 1, 2, 3))));
  const p = (a, b) => ({ lat: 53 + a / 1e4, lon: 8 + b / 1e4 }), lage = [...geo.hin(53.001, 8), 1];
  const r = geo.umrisse({ elements: [
    { type: "relation", tags: { "building:levels": "2" }, members: [{ role: "outer", geometry: [p(0, 0), p(0, 9), p(9, 9)] }, { role: "outer", geometry: [p(0, 0), p(9, 0), p(9, 9)] }, { role: "inner", geometry: [p(3, 3), p(3, 6), p(6, 6), p(3, 3)] }] },
    { type: "way", tags: { building: "garage" }, geometry: [p(0, 10), p(0, 12), p(2, 12), p(0, 10)] }] }, lage);
  assert.deepEqual(r.map(([a, h, l]) => [a.length, h, l.length]), [[4, 7.5, 1], [3, 3, 0]]);
  assert.throws(() => geo.umrisse({ remark: "runtime error", elements: [] }, lage));
});

test("Karte: jedes Land findet sein Luftbild, auch Stadtstaaten in anderen Ländern", () => {
  const orte = { "DE-NI": [52.373, 9.738], "DE-HB": [53.55, 8.58], "DE-HH": [53.55, 9.993], "DE-BE": [52.517, 13.389], "DE-BB": [52.397, 13.058], "DE-SH": [54.905, 8.31], "DE-BW": [47.66, 9.175], "DE-BY": [47.58, 12.99], "DE-MV": [54.43, 13.43],
    "DE-NW": [51.226, 6.776], "DE-RP": [49.999, 8.273], "DE-HE": [50.082, 8.243], "DE-SL": [49.234, 6.996], "DE-SN": [51.15, 14.99], "DE-ST": [52.125, 11.632], "DE-TH": [50.978, 11.029] };
  for (const [land, ort] of Object.entries(orte)) { assert.equal(geo.land(...ort), land); assert.ok(D.karten.some(q => q.laender.includes(land)), land); }
  assert.equal(geo.land(48.2, 16.37), ""); assert.equal(geo.land(54.5, 7), "");
});
