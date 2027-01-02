"""Strom und Leitungen je Bus-System."""
import math

import pytest

from buildwatch import alarm, calc, power
from buildwatch.model import Cable, Device, Project, Sheet


class Plan:
    """1 Bildpunkt = 1 m, keine Reserve."""
    def __init__(self):
        self.s = Sheet(name="EG", width=5000, height=5000, m_per_px=1.0)
        self.p = Project(sheets=[self.s])
        self.p.settings.cable_reserve = 0

    def add(self, type_, name, product="", **kw):
        d = Device(type=type_, name=name, product=product, **kw)
        self.s.devices.append(d)
        return d

    def wire(self, a, b, m, kind="alarm", cores=1):
        c = Cable(kind=kind, name=f"L{len(self.s.cables) + 1}", points=[(0, 0), (m, 0)], start=a.id, end=b.id, cores=cores)
        self.s.cables.append(c)
        return c

    @property
    def x(self):
        return power.analyse(self.p)


def ring(n=3, m=100.0, panel="Hekatron Integral CX", product="Hekatron MTD 533X"):
    q = Plan()
    z = q.add("fire_panel", "BMZ", panel)
    ds = [q.add("multi", f"RM{i + 1}", product) for i in range(n)]
    for a, b in zip([z, *ds], [*ds, z]):
        q.wire(a, b, m)
    return q, z, ds


# --- Daten ---
def test_jedes_modell_hat_strom_oder_versorgung():
    for m in alarm.all_models():
        src = power._supplies() if m.type_key in power.SOURCES else power._draws()
        assert m.name in src, m.name
    names = {m.name for m in alarm.all_models()}
    assert {*power._supplies(), *power._draws()} == names


def test_daten_sind_stimmig():
    for name, rows in power._draws().items():
        for x in rows:
            assert x.system in power.systems() and set(x.feeds) <= set(power.systems()), name
            assert x.rest is None or x.rest >= 0, name
            assert x.alarm is None or x.rest is None or x.alarm >= x.rest, name
            assert x.u_min is None or x.u_min < x.u_max, name
            assert not x.source or x.source in power.sources(), name
            assert x.rest is None or x.source or x.rest == 0, f"{name}: Wert ohne Quelle"
    for name, s in power._supplies().items():
        assert set(s.feeds or ()) <= set(power.systems()) and (not s.source or s.source in power.sources()), name
    assert all(y.source in power.sources() for y in power.systems().values() if y.max_n)


# --- Ring ---
def test_ring_mit_drei_meldern():
    q, z, ds = ring()
    (c,) = q.x.circuits
    assert c.closed and c.system.key == "xline" and c.source is z and len(c.members) == 3 and c.total_m == 400 and c.ok
    assert c.rest == pytest.approx(0.36) and c.alarm == pytest.approx(7.86)
    # Trennung an der Zentrale: 300 m bis zum letzten Melder, je 100 m fließen 3, 2 und 1 mal 2,62 mA
    assert c.drop == pytest.approx(2 * 3.66 * 0.00262 * 6) and c.u_end == pytest.approx(29.1 - c.drop)
    assert c.name == "BMZ, X-LINE, Ring 1"


def test_stich_statt_ring():
    q, *_ = ring()
    q.s.cables.pop()
    (c,) = q.x.circuits
    assert not c.closed and c.far_m == 300 and "Linie" in c.name


def test_grenzen_des_rings():
    q, *_ = ring(3, 1000)
    assert any("4000 m Leitung, möglich sind 3500 m" in t for t in q.x.circuits[0].problems)
    q, *_ = ring(251, 1)
    assert any("251 Teilnehmer, möglich sind 250" in t for t in q.x.circuits[0].problems)
    q, *_ = ring(3, 1000, "Esser IQ8Control C", "Esser IQ8Quad O")
    assert any("Ω je Ader" in t for t in q.x.circuits[0].problems)


def test_loopstrom_apollo():
    for n in (40, 62):
        q = Plan()
        z = q.add("fire_panel", "BMZ", "Hertek Penta 5418")
        ds = [q.add("fire_combi", f"SG{i}", "Hertek Soteria Sirene mit Signalleuchte BIM850") for i in range(n)]
        for a, b in zip([z, *ds], [*ds, z]):
            q.wire(a, b, 1)
        (c,) = q.x.circuits
        assert c.system.key == "apollo" and c.alarm == pytest.approx(8.2 * n)
        assert any("im Alarm, möglich sind 500 mA" in t for t in c.problems) == (n == 62)


def test_lastfaktor_esserbus():
    q, z, _ = ring(0, 1, "Esser IQ8Control C")
    q.s.cables.clear()
    ds = [q.add("fire_sounder", f"SG{i}", "Esser IQ8Alarm Plus/So rot") for i in range(19)]
    for a, b in zip([z, *ds], [*ds, z]):
        q.wire(a, b, 100)
    (c,) = q.x.circuits
    assert (c.load, c.load_max) == (57, 48) and any("Lastfaktor 57 bei 2000 m" in t for t in c.problems)
    assert len(c.open_alarm) == 19


def test_zu_viele_ringe():
    q = Plan()
    z = q.add("fire_panel", "BMZ", "Hekatron Integral BX")
    for i in range(2):
        d = q.add("multi", f"RM{i}", "Hekatron MTD 533X")
        q.wire(z, d, 10), q.wire(d, z, 10)
    assert any("2 Linien an BMZ, möglich ist 1" in t for c in q.x.circuits for t in c.problems)


# --- Bus mit Versorgung ---
def test_bus1_spannungsabfall_und_adern():
    """Telenot: höchstens 0,5 V Abfall."""
    q = Plan()
    z = q.add("panel", "EMZ", "Telenot complex 400H S8")
    pir = [q.add("pir", f"BM{i}", "Telenot comstar pro C15 BUS") for i in range(10)]
    q.wire(z, pir[0], 150)
    for a, b in zip(pir, pir[1:]):
        q.wire(a, b, 1)
    (c,) = q.x.circuits
    assert c.system.key == "bus1" and c.u0 == pytest.approx(10.8)
    assert c.drop == pytest.approx(0.0341 * 1.5 * 7.32, rel=0.05) and c.ok
    q.s.cables[0].points = [(0, 0), (900, 0)]
    (c,) = q.x.circuits
    assert c.drop > 0.5 and c.cores >= 2 and any("zulässig sind 0,50 V" in t for t in c.problems)
    for w in q.s.cables:
        w.cores = c.cores
    assert q.x.circuits[0].ok


def test_modul_reicht_den_strom_weiter():
    q = Plan()
    z = q.add("panel", "EMZ", "Telenot complex 400H S8")
    m = q.add("intrusion_module", "MO", "Telenot 1-MGMV aP")
    pir = q.add("pir", "BM", "Telenot comstar pro C15")
    q.wire(z, m, 50), q.wire(m, pir, 20)
    by = {c.system.key: c for c in q.x.circuits}
    assert by["dc12"].source is m and by["dc12"].rest == 1 and by["bus1"].rest == pytest.approx(5)
    assert q.x.feed(z.id).rest == pytest.approx(55)


def test_zwei_systeme_je_modell_richten_sich_nach_der_zentrale():
    q = Plan()
    z = q.add("panel", "EMZ", "Honeywell MB-Secure 2000")
    d = q.add("pir", "BM", "Honeywell Viewguard PIR BUS-2/BUS-1")
    q.wire(z, d, 50)
    assert q.x.circuits[0].system.key == "bus2" and q.x.circuits[0].rest == 0.6
    d.bus = "hbus1"
    assert q.x.circuits[0].system.key == "hbus1" and q.x.circuits[0].rest == 3


# --- Passt nicht ---
def test_fremder_bus_wird_gemeldet():
    q = Plan()
    z = q.add("fire_panel", "BMZ", "Esser IQ8Control C")
    d = q.add("multi", "RM", "Hekatron MTD 533X")
    q.wire(z, d, 10)
    x = q.x
    assert not x.circuits and "RM arbeitet mit X-LINE, BMZ bietet das nicht" in x.clashes[0][0]
    assert any("X-LINE" in i.text and i.must for i in calc.check(q.p))


def test_bus_auf_stromleitung():
    q, *_ = ring()
    q.s.cables[0].kind = "power"
    assert any("Stromleitung" in t for t in q.x.circuits[0].problems)


# --- 24 V ---
def sirens(m, n=1, kind="alarm_e30"):
    q = Plan()
    nt = q.add("fire_psu", "NT", "Hekatron BE-PSE02")
    ds = [q.add("fire_sounder", f"SG{i}", "Hekatron Symphoni HO W") for i in range(n)]
    for a, b in zip([nt, *ds], ds):
        q.wire(a, b, m, kind)
    return q, nt, ds


def test_signalgeber_spannung():
    q, nt, ds = sirens(100)
    (c,) = q.x.circuits
    assert c.u0 == pytest.approx(21.6) and c.drop == pytest.approx(0.24 * 7.32) and c.ok
    assert c.spare_m == pytest.approx(100 * 12.6 / (0.24 * 7.32))  # 9 V sind nötig
    q, *_ = sirens(800)
    (c,) = q.x.circuits
    assert c.worst is not None and any("nötig sind 9 V" in t for t in c.problems) and c.cores == 2


def test_netzteil_ueberlastet():
    q, nt, _ = sirens(1, 9)
    f = q.x.feed(nt.id)
    assert f.ext_alarm == pytest.approx(2160) and any("2160 mA im Alarm" in t for t in f.problems)


def test_netzteil_ueber_modul():
    """Das Modul am Ring schaltet, der Strom kommt vom Netzteil."""
    q, z, ds = ring()
    m = q.add("fire_module", "KO", "Hekatron BX-OI3")
    nt, sg = q.add("fire_psu", "NT", "Hekatron BE-PSE02"), q.add("fire_sounder", "SG", "Hekatron Symphoni HO W")
    q.wire(ds[0], m, 5), q.wire(m, sg, 50), q.wire(nt, m, 50)
    by = {c.system.key: c for c in q.x.circuits}
    assert by["dc24"].source is nt and by["dc24"].drop == pytest.approx(0.24 * 7.32)
    assert len(by["xline"].members) == 4
    q.s.cables.pop()
    by = {c.system.key: c for c in q.x.circuits}
    assert by["dc24"].source is m and any("Kein Netzteil" in t for t in by["dc24"].hints)


# --- Akku ---
def test_akku_einbruch():
    q = Plan()
    z = q.add("panel", "EMZ", "Telenot complex 400H S8")
    si = q.add("siren", "SI", "Telenot hiflac")
    q.wire(z, si, 10)
    f = q.x.feed(z.id)
    assert f.rest == 50 and f.alarm == 690
    assert f.need_ah == pytest.approx((50 * 60 + 690 / 60) * 1.25 / 1000) and not f.problems
    q.p.settings.intrusion_hours = 200
    assert any("Akku zu klein" in t for t in q.x.feed(z.id).problems)
    z.battery_ah = 17
    assert not q.x.feed(z.id).problems


def test_netzteil_speist_zentrale():
    q = Plan()
    z, nt = q.add("panel", "EMZ", "Honeywell MB-Secure 2000"), q.add("intrusion_psu", "NT", "Honeywell Netz- und Ladeteil 12 V/26 Ah")
    assert any("Kein Netz- und Ladeteil" in t for t in q.x.feed(z.id).hints)
    q.wire(nt, z, 1)
    x = q.x
    assert x.feed(z.id).fed_by is nt and x.feed(nt.id).rest == 305
    assert x.feed(nt.id).need_ah == pytest.approx((305 * 60 + 305 / 60) * 1.25 / 1000)


def test_unbekanntes_bleibt_offen():
    q, z, ds = ring(2, 10, product="Hekatron ORS 533X")
    c, f = q.x.circuits[0], q.x.feed(z.id)
    assert c.open_rest == ["RM1", "RM2"] and c.rest == 0
    assert f.open[0] == "Eigenverbrauch BMZ" and "RM1" in f.open
    ds[0].i_rest, ds[0].i_alarm = 0.2, 3.0
    c = q.x.circuits[0]
    assert c.open_rest == ["RM2"] and c.rest == 0.2 and c.alarm == 3


def test_geraete_ohne_modell_und_ohne_massstab():
    q = Plan()
    z = q.add("fire_panel", "BMZ")
    a, b = q.add("smoke", "RM1"), q.add("smoke", "RM2")
    q.wire(z, a, 10), q.wire(a, b, 10)
    assert q.x.circuits == [] and not q.x.clashes  # ohne Modell ist das Bus-System unbekannt
    a.product = "Esser IQ8Quad O"
    assert q.x.circuits[0].system.key == "esserbus" and q.x.circuits[0].open_rest == ["RM2"]
    q.s.m_per_px = None
    assert q.x.circuits[0].total_m is None and q.x.circuits[0].drop is None
    calc.check(q.p)


# --- PoE ---
def test_poe():
    cls, u, lo, loss = power.poe(12.95, 90)
    assert cls == 3 and lo == 37 and u == pytest.approx((44 + math.sqrt(44 ** 2 - 4 * 11.25 * 12.95)) / 2) and u > lo and loss == pytest.approx((44 - u) * 12.95 / u)
    assert all(power.poe(w, 100)[1] >= power.poe(w, 100)[2] - 0.15 for w in (3.84, 6.49, 12.95, 25.5, 40, 51, 62, 71.3))
    assert power.poe(25.5, 2000)[1] is None
    q = Plan()
    sw, k = q.add("switch", "SW"), q.add("cam_dome", "K1", poe_w=25.5)
    q.wire(sw, k, 80, "cat7")
    (w,) = q.x.poe
    assert w.ok and w.cls == 4
    q.s.cables[0].points = [(0, 0), (160, 0)]
    assert not q.x.poe[0].ok and any("zu wenig Spannung" in i.text for i in calc.check(q.p))


def test_alte_projekte_und_speichern():
    d = Device.from_dict({"type": "pir"})
    assert d.i_rest is None and d.bus == "" and Cable.from_dict({}).cores == 1
    d.i_rest, d.bus = 1.5, "bus2"
    assert Device.from_dict(d.to_dict()) == d


def test_texte():
    assert [power.ma(v) for v in (None, 0, 0.05, 0.45, 12.5, 240, 12000)] == ["offen", "0 mA", "0,05 mA", "0,45 mA", "12,5 mA", "240 mA", "12 A"]
    for m in alarm.all_models():
        assert power.device_facts(m.name), m.name
