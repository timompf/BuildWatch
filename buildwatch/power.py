"""Strom und Leitungen je Bus-System, gerechnet mit den Angaben der Hersteller.

- `strom.txt`: Strom und Spannung je Modell, `versorgung.txt`: Zentralen und Netzteile, `bussysteme.txt`: Grenzen der Systeme.
- Ein Strang sind alle Geräte desselben Systems, die über Kabel zusammenhängen, ab Zentrale oder Netzteil. Zurück zur Zentrale = Ring.
- Ein Ring wird auch mit getrennter Leitung an der Zentrale gerechnet, es gilt der ungünstigste Fall.
- Fehlt eine Angabe, steht das Gerät unter „offen“ und das Ergebnis ist ein Mindestwert. Nichts zählt still als 0.
"""
from __future__ import annotations

import heapq
import math
from collections import deque
from dataclasses import dataclass, field, replace
from functools import cache

import numpy as np

from . import alarm, calc, catalog, strang
from .calc import _num
from .hardware import _rows
from .model import Cable, Device, Project

OHM_KM = {"alarm": 36.6, "alarm4": 36.6, "alarm_e30": 36.6, "alarm4_e30": 36.6, "power": 12.1, "power_e30": 12.1}  # je Ader: 0,8 mm und 1,5 mm²
WIRES = {"alarm": 4, "alarm4": 8, "alarm_e30": 4, "alarm4_e30": 8, "power": 2, "power_e30": 2}  # nutzbare Adern
NET = ("cat7", "cat6a", "fiber")
PANELS, SUPPLIES = {"fire_panel", "panel"}, strang.SUPPLIES
SOURCES = PANELS | SUPPLIES
FLAT = 0.9  # Akku am Ende der Überbrückung: 1,8 V je Zelle, also 10,8 V und 21,6 V
CONVERTER = 0.85  # angenommener Wirkungsgrad der Spannungswandler für Ringleitungen
LEDS = 10  # so viele Melder einer Buslinie zeigen zugleich Alarm an, die fernsten
AGING = 1.25  # Zuschlag für die Alterung des Akkus
PASSIVE = {"contact", "bolt", "shutter", "mat"}
DC24 = {"fire_sounder", "fire_strobe", "fire_combi", "fbl", "remote_led", "aspirating", "beam", "line_heat", "flame"}
DC12 = PASSIVE | {"glass_sensor", "siren", "siren_out", "siren_in", "dialer", "lock_element", "holdup", "reader", "lock"}
FIRE_BRIGADE = {"fat", "fbf", "fibs", "fsd", "sda", "fse", "fire_ue", "fire_operator"}
# Größter Lastfaktor eines esserbus-Rings je Länge, Esser-Katalog 2023
LOAD = ((700, 96), (800, 90), (900, 84), (1000, 78), (1100, 72), (1300, 66), (1500, 60), (1700, 54), (2000, 48), (2500, 42), (3000, 36), (3500, 30))


# --- Angaben der Hersteller ---
@dataclass(frozen=True)
class System:
    key: str
    name: str
    u: float | None  # None = nach der Zentrale
    max_n: int = 0
    total_m: float = 0.0
    far_m: float = 0.0
    ohm: float = 0.0
    drop: float = 0.0
    ma: float = 0.0  # größter Strom je Linie
    source: str = ""
    note: str = ""

    @property
    def bus(self) -> bool:
        return bool(self.max_n)


@dataclass(frozen=True)
class Draw:
    """Stromaufnahme eines Geräts in mA an seinem System."""
    system: str
    u_min: float | None = None
    u_max: float | None = None
    rest: float | None = None
    alarm: float | None = None
    load: float = 0.0
    supply_rest: float | None = None
    supply_alarm: float | None = None
    aux_rest: float | None = None
    aux_alarm: float | None = None
    feeds: tuple[str, ...] | None = ()  # None = unbekannt, alles möglich
    source: str = ""
    note: str = ""


@dataclass(frozen=True)
class Supply:
    u: float
    cont: float | None = None
    short: float | None = None
    own_rest: float | None = None
    own_alarm: float | None = None
    ah: float | None = None  # 0 = kein eigenes Netzteil
    feeds: tuple[str, ...] | None = None
    lines: int | None = None
    source: str = ""
    note: str = ""


def _f(t: str) -> float | None:
    return float(t) if t not in ("", "?") else None


def _list(t: str) -> tuple[str, ...]:
    return tuple(x for x in t.split(",") if x)


@cache
def systems() -> dict[str, System]:
    return {k: System(k, name, _f(u) if u != "Q" else None, int(n or 0), *(_f(x) or 0.0 for x in (total, far, ohm, drop, most)), q, note)
            for k, name, u, n, total, far, ohm, drop, most, q, note in _rows("bussysteme.txt")}


@cache
def _draws() -> dict[str, tuple[Draw, ...]]:
    out: dict[str, list[Draw]] = {}
    for mk, mo, sy, lo, hi, r, a, load, sr, sa, hr, ha, feeds, q, note in _rows("strom.txt"):
        out.setdefault(f"{mk} {mo}", []).append(
            Draw(sy, _f(lo), _f(hi), _f(r), _f(a), _f(load) or 0.0, _f(sr), _f(sa), _f(hr), _f(ha), _list(feeds), q, note))
    return {k: tuple(v) for k, v in out.items()}


@cache
def _supplies() -> dict[str, Supply]:
    return {f"{mk} {mo}": Supply(float(u), _f(c), _f(s), _f(r), _f(a), _f(ah), _list(feeds) or None, int(n) if n not in ("", "?") else None, q, note)
            for mk, mo, u, c, s, r, a, ah, feeds, n, q, note in _rows("versorgung.txt")}


@cache
def sources() -> dict[str, str]:
    """Kürzel der Quellen aus dem Kopf von strom.txt."""
    from .hardware import DATA
    out = {}
    for line in (DATA / "strom.txt").read_text("utf-8").splitlines():
        k, _, t = line.removeprefix("#   ").partition(": ")
        if line.startswith("#   ") and t and k.isalnum() and len(k) <= 3:
            out[k] = t
    return out


def draws(product: str) -> tuple[Draw, ...]:
    return _draws().get(product, ())


def default_supply(d: Device) -> Supply:
    return Supply(24.0 if catalog.get(d.type).group == "fire" else 12.0, feeds=("dc24",) if d.type == "fire_psu" else ("dc12",) if d.type == "intrusion_psu" else None)


def supply(d: Device) -> Supply:
    """Angaben zur Zentrale oder zum Netzteil, eigene Werte am Gerät gehen vor."""
    s = _supplies().get(d.product) or default_supply(d)
    return replace(s, own_rest=s.own_rest if d.i_rest is None else d.i_rest, own_alarm=s.own_alarm if d.i_alarm is None else d.i_alarm,
                   cont=s.cont if d.psu_ma is None else d.psu_ma, short=s.short if d.psu_ma is None else max(d.psu_ma, s.short or 0))


def draw(d: Device, offered: tuple[str, ...] | None = None) -> Draw:
    """Stromaufnahme am gewählten System. `offered`: Systeme, die an dieser Stelle anliegen."""
    rows = draws(d.product)
    if rows:
        x = next((r for r in rows if r.system == d.bus), None) if d.bus else next((r for r in rows if r.system in (offered or ())), rows[0])
        x = x or Draw(d.bus, feeds=rows[0].feeds)
    else:
        known = alarm.find(d.product) is not None
        sy = d.bus or ("dc24" if d.type in DC24 else "dc12" if d.type in DC12 else "fw" if d.type in FIRE_BRIGADE else "ohne" if d.type == "plan_box"
                       else offered[0] if offered else "")
        still = 0.0 if d.type in PASSIVE and not known else None
        x = Draw(sy, rest=still, alarm=still, feeds=None if d.type in strang.MODULES else ())
    if d.i_rest is not None or d.i_alarm is not None:
        x = replace(x, rest=x.rest if d.i_rest is None else d.i_rest, alarm=x.alarm if d.i_alarm is None else d.i_alarm,
                    supply_rest=x.supply_rest if d.i_rest is None else None)
    return x


# --- Verbindungen ---
@dataclass
class Wire:
    cable: Cable
    a: str
    b: str
    length: float | None  # None = Plan ohne Maßstab
    system: str = ""

    def other(self, i: str) -> str:
        return self.b if i == self.a else self.a


@dataclass
class Circuit:
    system: System
    source: Device | None
    members: list[Device]
    wires: list[Wire]
    name: str = ""
    closed: bool = False
    total_m: float | None = None
    far_m: float | None = None
    rest: float = 0.0  # mA
    alarm: float = 0.0
    open_rest: list[str] = field(default_factory=list)
    open_alarm: list[str] = field(default_factory=list)
    u0: float | None = None
    drop: float | None = None
    worst: Device | None = None  # Gerät mit der geringsten Reserve
    u_end: float | None = None
    spare_m: float | None = None  # rechnerisch mögliche Länge bei gleicher Belegung
    cores: int | None = None  # nötige Adern je Pol, None = reicht wie geplant oder nicht lösbar
    load: float = 0.0
    load_max: float = 0.0
    problems: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


@dataclass
class Feed:
    """Bilanz einer Zentrale oder eines Netzteils."""
    device: Device
    data: Supply
    circuits: list[Circuit] = field(default_factory=list)
    children: list[Device] = field(default_factory=list)  # gespeiste Zentralen
    ext_rest: float = 0.0
    ext_alarm: float = 0.0
    hours: float = 0.0
    alarm_min: float = 0.0
    need_ah: float = 0.0
    have_ah: float | None = None
    fed_by: Device | None = None
    open: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)

    @property
    def rest(self) -> float:
        return self.ext_rest + (self.data.own_rest or 0.0)

    @property
    def alarm(self) -> float:
        return self.ext_alarm + (self.data.own_alarm if self.data.own_alarm is not None else self.data.own_rest or 0.0)


@dataclass
class Poe:
    cable: Cable
    device: Device
    length: float
    power_w: float
    cls: int
    u_pd: float | None  # None = Leitung überträgt die Leistung nicht
    u_min: float
    loss_w: float

    @property
    def ok(self) -> bool:
        return self.u_pd is not None and self.u_pd >= self.u_min


@dataclass
class Analysis:
    circuits: list[Circuit] = field(default_factory=list)
    feeds: list[Feed] = field(default_factory=list)
    poe: list[Poe] = field(default_factory=list)
    clashes: list[tuple[str, str]] = field(default_factory=list)  # (Text, Geräte-ID)
    draws: dict[str, Draw] = field(default_factory=dict)

    def of(self, id_: str) -> list[Circuit]:
        return [c for c in self.circuits if any(d.id == id_ for d in c.members) or c.source and c.source.id == id_]

    def feed(self, id_: str) -> Feed | None:
        return next((f for f in self.feeds if f.device.id == id_), None)

    def by_cable(self, id_: str) -> Circuit | None:
        return next((c for c in self.circuits if any(w.cable.id == id_ for w in c.wires)), None)


# --- PoE nach IEEE 802.3 ---
PD_CLASS = ((1, 3.84, 44.0, 37.0, 2), (2, 6.49, 44.0, 37.0, 2), (3, 12.95, 44.0, 37.0, 2), (4, 25.5, 50.0, 42.5, 2),  # Klasse, W am Gerät, V am Switch, V am Gerät, Adernpaare
            (5, 40.0, 50.0, 44.3, 4), (6, 51.0, 50.0, 42.5, 4), (7, 62.0, 52.0, 42.9, 4), (8, 71.3, 52.0, 41.1, 4))
PAIRS_OHM = {2: 12.5, 4: 6.25}  # Schleife je 100 m


def poe(watts: float, length: float) -> tuple[int, float | None, float, float]:
    """Klasse, Spannung am Gerät, Mindestspannung und Verlust in W. None: Die Leitung überträgt die Leistung nicht."""
    cls, _, u0, u_min, pairs = next((c for c in PD_CLASS if watts <= c[1]), PD_CLASS[-1])
    r = PAIRS_OHM[pairs] * length / 100
    root = u0 * u0 - 4 * r * watts
    if root < 0:
        return cls, None, u_min, 0.0
    u = (u0 + math.sqrt(root)) / 2
    return cls, u, u_min, (u0 - u) * watts / u


# --- Rechnung ---
def _solve(nodes: list[str], src: str, wires: list[Wire], amps: dict[str, float], cores: int = 0) -> dict[str, float] | None:
    """Spannungsabfall je Gerät in V, None wenn Geräte abgehängt sind. `cores` rechnet mit so vielen Adern je Pol statt mit den geplanten."""
    idx = {n: i for i, n in enumerate(n for n in nodes if n != src)}
    if not idx:
        return {}
    g, seen, todo = np.zeros((len(idx), len(idx))), {src}, [src]
    links: dict[str, list[str]] = {}
    for w in wires:
        y = 1 / (2 * OHM_KM[w.cable.kind] * max(w.length or 0, 0.01) / 1000 / (cores or max(w.cable.cores, 1)))
        links.setdefault(w.a, []).append(w.b)
        links.setdefault(w.b, []).append(w.a)
        for p, q in ((w.a, w.b), (w.b, w.a)):
            if p in idx:
                g[idx[p], idx[p]] += y
                if q in idx:
                    g[idx[p], idx[q]] -= y
    while todo:
        for n in links.get(todo.pop(), ()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    if not seen.issuperset(idx):
        return None
    v = np.linalg.solve(g, np.array([amps.get(n, 0.0) for n in idx]))
    return {n: float(v[i]) for n, i in idx.items()}


def _distances(src: str, wires: list[Wire]) -> dict[str, float]:
    links: dict[str, list[tuple[str, float]]] = {}
    for w in wires:
        links.setdefault(w.a, []).append((w.b, w.length or 0.0))
        links.setdefault(w.b, []).append((w.a, w.length or 0.0))
    out, heap = {}, [(0.0, src)]
    while heap:
        d, n = heapq.heappop(heap)
        if n not in out:
            out[n] = d
            for m, k in links.get(n, ()):
                if m not in out:
                    heapq.heappush(heap, (d + k, m))
    return out


def _source_u(s: System, src: Device | None) -> float | None:
    if s.u:
        return s.u
    if s.key in ("gruppe", "funk", "ohne", "poe", "") or src is None:
        return None
    if src.type in SOURCES:
        return supply(src).u * FLAT
    return (24.0 if catalog.get(src.type).group == "fire" else 12.0) * FLAT


class _Run:
    def __init__(self, p: Project):
        self.p, self.out = p, Analysis()
        self.dev = {d.id: d for d in p.devices()}
        _, resolve = strang.rack_ends(p, self.dev)
        self.wires: list[Wire] = []
        for s in p.sheets:
            for c in s.cables:
                n = calc.cable_length(s, c, p.settings.cable_reserve)
                if c.kind in NET:
                    self.add_poe(c, n)
                    continue
                a, b = resolve(c.start, c.kind), resolve(c.end, c.kind)
                if a in self.dev and b in self.dev and a != b and c.kind in OHM_KM and all(self.takes(self.dev[i]) for i in (a, b)):
                    self.wires.append(Wire(c, a, b, n))
        self.wires.sort(key=lambda w: strang._key(w.cable.name))
        self.links: dict[str, list[Wire]] = {}
        for w in self.wires:
            self.links.setdefault(w.a, []).append(w)
            self.links.setdefault(w.b, []).append(w)
        self.supplies = {i: supply(d) for i, d in self.dev.items() if d.type in SOURCES}
        self.find_systems()
        self.parents: dict[str, str] = {}  # Zentrale -> Netzteil
        self.extra: dict[str, list[tuple[float, float, list[str], list[str]]]] = {}  # Modul -> Last seiner Abgänge
        for w in self.wires:
            w.system = self.system_of(w)
        self.build()
        self.balance()

    @staticmethod
    def takes(d: Device) -> bool:
        return catalog.get(d.type).group in ("fire", "intrusion", "access")

    def add_poe(self, c: Cable, n: float | None) -> None:
        d = next((self.dev[i] for i in (c.start, c.end) if i in self.dev and self.dev[i].poe_w > 0 and self.dev[i].type not in ("switch", "nvr")), None)
        if d and n and c.kind != "fiber":
            cls, u, lo, loss = poe(d.poe_w, n)
            self.out.poe.append(Poe(c, d, n, d.poe_w, cls, u, lo, loss))

    def feeds(self, i: str) -> tuple[str, ...] | None:
        return self.supplies[i].feeds if i in self.supplies else self.draw[i].feeds if i in self.draw else ()

    def find_systems(self) -> None:
        """Ab den Zentralen vorwärts: Was an der Stelle anliegt, bestimmt das System von Modellen mit mehreren und von Geräten ohne Modell."""
        self.draw: dict[str, Draw] = {}
        order = sorted(self.supplies, key=lambda i: self.dev[i].type in SUPPLIES)
        todo = deque((i, None) for i in order)
        seen = set(order)
        main = {"fire": ("xline", "esserbus", "apollo", "notifier", "stich"), "intrusion": ("bus1", "bus2", "hbus1")}
        for i, s in self.supplies.items():  # Zentrale ohne Modell: das System ergibt sich aus den Geräten
            if s.feeds is None:
                fam = main.get(catalog.get(self.dev[i].type).group, ())
                use = [r[0].system for d in self.dev.values() if (r := draws(d.product)) and r[0].system in fam]
                self.supplies[i] = replace(s, feeds=None)
                self.guess = getattr(self, "guess", {}) | {i: (max(fam, key=use.count),) if use else ()}
        while todo:
            i, here = todo.popleft()
            if i in self.supplies:
                here = self.supplies[i].feeds if self.supplies[i].feeds is not None else self.guess[i]
            else:
                here = (*(x for x in (self.draw[i].system,) if x), *(self.draw[i].feeds or ()), *(here or ()))
            for w in self.links.get(i, ()):
                if (o := w.other(i)) not in seen:
                    seen.add(o)
                    self.draw[o] = draw(self.dev[o], here)
                    todo.append((o, here))
        for i, d in self.dev.items():
            if i not in self.supplies and i not in self.draw and self.takes(d):
                self.draw[i] = draw(d)
        self.out.draws = self.draw

    def clash(self, w: Wire, text: str, id_: str) -> str:
        self.out.clashes.append((f"{w.cable.name or 'Kabel'}: {text}", id_))
        return ""

    def system_of(self, w: Wire) -> str:
        a, b = self.dev[w.a], self.dev[w.b]
        label = lambda k: systems()[k].name if k in systems() else "unbekanntes System"
        if w.a in self.supplies and w.b in self.supplies:
            psu, other = (a, b) if a.type in SUPPLIES else (b, a)
            if psu.type in SUPPLIES and other.type in PANELS:
                if self.supplies[psu.id].u != self.supplies[other.id].u and self.dev[other.id].product and psu.product:
                    return self.clash(w, f"{psu.name} liefert {_num(self.supplies[psu.id].u)} V, {other.name} braucht {_num(self.supplies[other.id].u)} V", other.id)
                self.parents[other.id] = psu.id
            return ""
        if w.a in self.supplies or w.b in self.supplies:
            s, d = (a, b) if w.a in self.supplies else (b, a)
            have, x = self.feeds(s.id), self.draw[d.id]
            if have is None or x.system in have or not x.system:
                return x.system
            if s.type in SUPPLIES and (d.type in strang.MODULES or x.aux_rest is not None):
                return have[0]  # Hilfsspannung eines Moduls
            return self.clash(w, f"{d.name} arbeitet mit {label(x.system)}, {s.name} bietet das nicht", d.id)
        x, y = self.draw[a.id], self.draw[b.id]
        if x.system == y.system or not (x.system and y.system):
            return x.system or y.system
        for m, o in ((x, y), (y, x)):
            if m.feeds is None or o.system in m.feeds:
                return o.system
        return self.clash(w, f"{a.name} arbeitet mit {label(x.system)}, {b.name} mit {label(y.system)}", b.id)

    # --- Stränge ---
    def parts(self, wires: list[Wire], ends) -> list[list[Wire]]:
        """Zusammenhängende Kabel, `ends` trennt."""
        at: dict[str, list[int]] = {}
        for k, w in enumerate(wires):
            for i in (w.a, w.b):
                if not ends(i):
                    at.setdefault(i, []).append(k)
        seen, out = set(), []
        for k in range(len(wires)):
            if k in seen:
                continue
            seen.add(k)
            part, todo = [], [k]
            while todo:
                j = todo.pop()
                part.append(j)
                for i in (wires[j].a, wires[j].b):
                    for n in at.get(i, ()):
                        if n not in seen:
                            seen.add(n)
                            todo.append(n)
            out.append([wires[j] for j in sorted(part)])
        return out

    def build(self) -> None:
        by: dict[str, list[Wire]] = {}
        for w in self.wires:
            if w.system:
                by.setdefault(w.system, []).append(w)
        found: list[Circuit] = []
        for key, wires in by.items():
            sy = systems()[key]
            feeder = lambda i: i not in self.supplies and self.draw[i].system != key and i in self.draw
            for part in self.parts(wires, lambda i: i in self.supplies):
                ids = {i for w in part for i in (w.a, w.b)}
                if ids & set(self.supplies):
                    found.append(self.circuit(sy, part, ids))
                else:  # Abgänge eines Moduls
                    for sub in self.parts(part, feeder):
                        found.append(self.circuit(sy, sub, {i for w in sub for i in (w.a, w.b)}, feeder))
        waiting = {c.source.id for c in found if c.source and c.source.id not in self.supplies}
        done: set[int] = set()
        for _ in range(len(found) + 1):  # erst die Abgänge, dann der Strang, an dem das Modul hängt
            ready = [k for k, c in enumerate(found) if k not in done and not any(
                found[j].source and found[j].source.id == d.id for d in c.members for j in range(len(found)) if j not in done and j != k)]
            for k in ready or [k for k in range(len(found)) if k not in done]:
                done.add(k)
                self.compute(found[k])
                c = found[k]
                if c.source and c.source.id in waiting and c.system.key != "dc24":
                    self.extra.setdefault(c.source.id, []).append((c.rest, c.alarm, c.open_rest, c.open_alarm))
        count: dict[tuple, int] = {}
        for c in found:
            k = (c.source.id if c.source else "", c.system.key)
            count[k] = count.get(k, 0) + 1
            kind = "Ring" if c.closed else "Linie" if c.system.bus else "Strang"
            c.name = f"{c.source.name + ', ' if c.source else ''}{c.system.name}, {kind} {count[k]}"
        for i, s in self.supplies.items():
            buses = [c for c in found if c.source and c.source.id == i and s.feeds and c.system.key == s.feeds[0]]
            if s.lines is not None and s.feeds and systems()[s.feeds[0]].bus and len(buses) > s.lines:
                buses[-1].problems.append(f"{len(buses)} Linien an {self.dev[i].name}, möglich {'ist' if s.lines == 1 else 'sind'} {s.lines}")
        self.out.circuits = sorted(found, key=lambda c: strang._key(c.name))

    def circuit(self, sy: System, wires: list[Wire], ids: set[str], feeder=None) -> Circuit:
        roots = [i for i in ids if i in self.supplies]
        src = next((i for i in sorted(roots, key=lambda i: self.dev[i].type in PANELS)), None)  # Netzteil vor Zentrale
        if src is None and feeder:
            src = next((i for i in sorted(ids) if feeder(i)), None)
        members = sorted((self.dev[i] for i in ids if i != src and i not in self.supplies), key=lambda d: strang._key(d.name))
        return Circuit(sy, self.dev.get(src), members, wires)

    def current(self, c: Circuit, d: Device) -> tuple[float | None, float | None]:
        x = self.draw[d.id]
        if x.system == c.system.key or not x.system:
            r, a = x.rest, x.alarm
        elif c.system.key == "gruppe":
            return 0.0, 0.0
        else:
            r, a = x.aux_rest, x.aux_alarm
            if r is None and d.type in strang.MODULES and x.rest is not None:
                r = a = 0.0  # lebt vom Bus und schaltet hier nur
        return r, a

    def compute(self, c: Circuit) -> None:
        sy, src = c.system, c.source.id if c.source else ""
        rest, alarm = {}, {}
        for d in c.members:
            r, a = self.current(c, d)
            if r is None:
                c.open_rest.append(d.name)
            if a is None:
                c.open_alarm.append(d.name)
            er = ea = 0.0
            if self.draw[d.id].system == sy.key:
                for xr, xa, o1, o2 in self.extra.get(d.id, ()):
                    er, ea = er + xr, ea + xa
                    c.open_rest += o1
                    c.open_alarm += o2
            rest[d.id] = (r or 0.0) + er
            alarm[d.id] = (a if a is not None else r or 0.0) + ea
        scaled = all(w.length is not None for w in c.wires)
        dist = _distances(src, c.wires) if src else {}
        if sy.bus:  # viele Melder zugleich im Alarm kommen nicht vor
            quiet = [d.id for d in c.members if strang.role(d) == "melder"]
            for i in sorted(quiet, key=lambda i: (-dist.get(i, 0.0), i))[LEDS:]:
                alarm[i] = rest[i]
        c.rest, c.alarm = sum(rest.values()), sum(alarm.values())
        if sy.ma and c.alarm > sy.ma:
            c.problems.append(f"{ma(c.alarm)} im Alarm, möglich sind {ma(sy.ma)}")
        self.limits(c, scaled, dist)
        if not src:
            c.hints.append("Keine Zentrale und kein Netzteil am Strang")
            return
        if c.source.id not in self.supplies and sy.key == "dc24":
            c.hints.append(f"Kein Netzteil am Strang, {c.source.name} schaltet nur. Netzteil verbinden")
        c.u0 = _source_u(sy, c.source)
        if scaled and c.u0 and c.alarm:
            self.voltage(c, src, {k: v / 1000 for k, v in alarm.items()})
        c.open_rest, c.open_alarm = (list(dict.fromkeys(x)) for x in (c.open_rest, c.open_alarm))

    def limits(self, c: Circuit, scaled: bool, dist: dict[str, float]) -> None:
        sy, src = c.system, c.source.id if c.source else ""
        ids = [src, *(d.id for d in c.members)]
        tails = [w for w in c.wires if src and src in (w.a, w.b)]
        c.closed = len(tails) > 1 and all(_solve(ids, src, [w for w in c.wires if w is not t], {}) is not None for t in tails)
        n = sum(self.draw[d.id].system in (sy.key, "") for d in c.members)
        if sy.max_n and n > sy.max_n:
            c.problems.append(f"{n} Teilnehmer, möglich sind {sy.max_n}")
        wrong = [w.cable.name for w in c.wires if sy.bus and w.cable.kind.startswith("power")]
        if wrong:
            c.problems.append(f"{sy.name} auf einer Stromleitung: {', '.join(wrong)}. Meldeleitung J-Y(St)Y nehmen")
        if not scaled:
            c.hints.append("Plan ohne Maßstab, Länge und Spannung sind nicht gerechnet")
            return
        c.total_m = sum(w.length for w in c.wires)
        c.far_m = max(dist.values(), default=None) if src else None
        if sy.total_m and c.total_m > sy.total_m:
            c.problems.append(f"{_num(c.total_m, 0)} m Leitung, möglich sind {_num(sy.total_m, 0)} m")
        if sy.far_m and c.far_m and c.far_m > sy.far_m:
            c.problems.append(f"{_num(c.far_m, 0)} m bis zum fernsten Gerät, möglich sind {_num(sy.far_m, 0)} m")
        if sy.ohm:
            way = c.total_m if sy.total_m else c.far_m or 0.0
            r = way * OHM_KM["alarm"] / 1000
            if r > sy.ohm:
                c.problems.append(f"{_num(r, 0)} Ω je Ader, zulässig sind {_num(sy.ohm, 0)} Ω")
        c.load = sum(self.draw[d.id].load for d in c.members if self.draw[d.id].system == sy.key)
        if c.load:
            c.load_max = next((f for m, f in LOAD if c.total_m <= m), 0)
            if c.load > c.load_max:
                c.problems.append(f"Lastfaktor {_num(c.load)} bei {_num(c.total_m, 0)} m, zulässig sind {_num(c.load_max)}")

    def voltage(self, c: Circuit, src: str, amps: dict[str, float]) -> None:
        ids = [src, *(d.id for d in c.members)]
        tails = [w for w in c.wires if src in (w.a, w.b)]
        cases = [c.wires] + [[w for w in c.wires if w is not t] for t in tails] * c.closed
        by = {d.id: d for d in c.members}

        def worst(cores=0):
            drops = [v for w in cases if (v := _solve(ids, src, w, amps, cores)) is not None]
            return {i: max(v[i] for v in drops) for i in by} if drops else {}

        def may(i):  # zulässiger Abfall am Gerät
            lo = self.draw[i].u_min if self.draw[i].system == c.system.key else None
            return min([x for x in (c.system.drop or None, c.u0 - lo if lo else None) if x is not None], default=None)
        v = worst()
        if not v:
            return
        c.drop = max(v.values())
        bound = {i: m for i in v if (m := may(i)) is not None}
        last = min(bound, key=lambda i: (bound[i] - v[i], i), default=max(v, key=v.get))
        c.worst, c.u_end = by[last], c.u0 - v[last]
        factor = min((max(m, 0) / v[i] for i, m in bound.items() if v[i] > 1e-9), default=None)
        limit = c.system.total_m / c.total_m if c.system.total_m and c.total_m else c.system.far_m / c.far_m if c.system.far_m and c.far_m else None
        if c.total_m and (f := min((x for x in (factor, limit) if x is not None), default=None)) is not None:
            c.spare_m = c.total_m * f
        bad = [i for i, m in bound.items() if v[i] > m + 1e-9]
        if not bad:
            return
        if c.system.drop and v[last] > c.system.drop:
            c.problems.append(f"{_num(v[last], 2)} V Abfall bis {by[last].name}, zulässig sind {_num(c.system.drop, 2)} V")
        else:
            c.problems.append(f"An {by[last].name} bleiben {_num(max(c.u_end, 0))} V, nötig sind {_num(self.draw[last].u_min)} V")
        data = 2 if c.system.bus and c.system.u is None else 0  # Busadern neben der Versorgung
        most = min(((WIRES[w.cable.kind] - data) // 2 for w in c.wires), default=1)
        for k in range(2, 9):
            u = worst(k)
            if all(u[i] <= m for i, m in bound.items()):
                c.cores = k
                wire = "" if k <= most else " (Kabel mit mehr Adern)"
                c.hints.append(f"Es reicht mit {k} Adern je Pol{wire} oder mit einem Netzteil näher am Gerät")
                return
        c.hints.append("Mehr Adern reichen nicht. Strang teilen oder ein Netzteil näher setzen")

    # --- Zentralen und Netzteile ---
    def balance(self) -> None:
        feeds = {i: Feed(self.dev[i], s) for i, s in self.supplies.items()}
        for i, up in self.parents.items():
            feeds[i].fed_by = self.dev[up]
            feeds[up].children.append(self.dev[i])
        for c in self.out.circuits:
            if c.source and c.source.id in feeds:
                feeds[c.source.id].circuits.append(c)
        for i in sorted(feeds, key=lambda i: self.dev[i].type in SUPPLIES):  # Zentralen zuerst, Netzteile speisen sie
            self.feed(feeds[i], feeds)
        self.out.feeds = sorted(feeds.values(), key=lambda f: strang._key(f.device.name))

    def feed(self, f: Feed, feeds: dict[str, Feed]) -> None:
        s, d, st = f.data, f.device, self.p.settings
        fire = catalog.get(d.type).group == "fire"
        f.hours, f.alarm_min = (st.fire_hours, st.fire_alarm_min) if fire else (st.intrusion_hours, st.intrusion_alarm_min)
        for c in f.circuits:
            conv = c.system.u / (s.u * CONVERTER) if c.system.u else 1.0
            given = sum(self.draw[m.id].rest or 0.0 for m in c.members if self.draw[m.id].supply_rest is not None and self.draw[m.id].system == c.system.key)
            direct = sum(self.draw[m.id].supply_rest for m in c.members if self.draw[m.id].supply_rest is not None and self.draw[m.id].system == c.system.key)
            r = direct + (c.rest - given) * conv
            f.ext_rest += r
            f.ext_alarm += r + max(c.alarm - c.rest, 0.0) * conv
            f.open = list(dict.fromkeys([*f.open, *c.open_rest, *c.open_alarm]))
        for k in f.children:
            x = feeds[k.id]
            f.ext_rest, f.ext_alarm = f.ext_rest + x.rest, f.ext_alarm + x.alarm
            f.open += [n for n in x.open if n not in f.open]
        if s.own_rest is None:
            f.open.insert(0, f"Eigenverbrauch {d.name}")
        f.need_ah = (f.rest * f.hours + f.alarm * f.alarm_min / 60) * AGING / 1000
        f.have_ah = d.battery_ah if d.battery_ah is not None else s.ah
        if f.fed_by:
            f.have_ah = None
            return
        if s.ah == 0 and not d.battery_ah:
            f.hints.append("Kein Netz- und Ladeteil verbunden. Netzteil setzen und mit der Zentrale verbinden")
            f.have_ah = None
            return
        if f.have_ah is not None and f.need_ah > f.have_ah:
            f.problems.append(f"Akku zu klein: {_num(f.need_ah)} Ah nötig, {_num(f.have_ah)} Ah {'geplant' if d.battery_ah is not None else 'möglich'}")
        if s.cont is not None and f.ext_rest > s.cont:
            f.problems.append(f"{_num(f.ext_rest, 0)} mA in Ruhe für externe Geräte, möglich sind {_num(s.cont, 0)} mA")
        if s.short is not None and f.ext_alarm > s.short:
            f.problems.append(f"{_num(f.ext_alarm, 0)} mA im Alarm für externe Geräte, möglich sind {_num(s.short, 0)} mA")


def analyse(p: Project) -> Analysis:
    return _Run(p).out


def issues(p: Project) -> list[tuple[str, str, bool]]:
    """(Text, Geräte-ID, Fehler) für die Planungsprüfung."""
    x = analyse(p)
    out = [(t, i, True) for t, i in x.clashes]
    for c in x.circuits:
        id_ = (c.worst or c.source or c.members[0]).id
        out += [(f"{c.name}: {t}", id_, True) for t in c.problems] + [(f"{c.name}: {t}", id_, False) for t in c.hints]
    for f in x.feeds:
        out += [(f"{f.device.name}: {t}", f.device.id, True) for t in f.problems] + [(f"{f.device.name}: {t}", f.device.id, False) for t in f.hints if f.circuits]
    out += [(f"{w.cable.name}: {w.device.name} bekommt über {_num(w.length, 0)} m zu wenig Spannung für {_num(w.power_w)} W", w.device.id, True) for w in x.poe if not w.ok]
    return out


# --- Texte ---
LAWS = ("Gerechnet mit 73,2 Ω je km Schleife (0,8 mm) und 24,2 Ω je km (1,5 mm²), am Ende des Akkubetriebs: 10,8 V und 21,6 V. Ringe auch mit getrennter Leitung an der Zentrale.",
        f"Im Alarm zählen alle Signalgeber und an Buslinien die {LEDS} fernsten Melder. Akku mit {_num((AGING - 1) * 100)} % Zuschlag für die Alterung.",
        "„Mindestens“ und „offen“: Für diese Geräte ist kein Herstellerwert hinterlegt. Eigene Werte rechts am Gerät unter „Strom und Leitung“ eintragen.",
        "Planungshilfe. Verbindlich sind die Rechenwerkzeuge und Anleitungen der Hersteller.")


def circuit_row(c: Circuit) -> list[str]:
    """Strang, Geräte, Leitung, Strom in Ruhe, im Alarm, Spannung, längstens, Bewertung."""
    n, most = len(c.members), c.system.max_n
    u = ("" if c.u_end is None else f"{_num(c.u_end)} V an {c.worst.name}") or "offen"
    if c.drop is not None and c.system.drop:
        u = f"{_num(c.drop, 2)} von {_num(c.system.drop, 2)} V Abfall"
    return [c.name, f"{n} von {most}" if most else str(n), "offen" if c.total_m is None else f"{_num(c.total_m, 0)} m",
            least(c.rest, bool(c.open_rest)), least(c.alarm, bool(c.open_alarm)), u,
            "offen" if c.spare_m is None else f"{_num(c.spare_m, 0)} m", "passt nicht" if c.problems else "offen" if c.open_alarm or c.total_m is None else "passt"]


def feed_row(f: Feed) -> list[str]:
    """Gerät, Ruhe, Alarm, Überbrückung, nötiger Akku, Akku, Bewertung."""
    some = bool(f.open)
    have = f"über {f.fed_by.name}" if f.fed_by else "offen" if f.have_ah is None else f"{_num(f.have_ah)} Ah"
    return [f.device.name, least(f.rest, some), least(f.alarm, some), f"{_num(f.hours)} h + {_num(f.alarm_min)} min",
            "" if f.fed_by else ("mindestens " if some else "") + f"{_num(f.need_ah)} Ah", have,
            "passt nicht" if f.problems else "offen" if some or f.have_ah is None and not f.fed_by else "passt"]


def poe_row(w: Poe) -> list[str]:
    return [w.cable.name, w.device.name, f"{_num(w.power_w)} W", str(w.cls), f"{_num(w.length, 0)} m",
            f"{_num(w.u_pd)} V, nötig {_num(w.u_min)} V" if w.u_pd is not None else "zu wenig", f"{_num(w.loss_w, 2)} W", "passt" if w.ok else "passt nicht"]


def cable_text(p: Project, c: Cable) -> tuple[list[str], bool]:
    """Zeilen zum Kabel und ob es passt."""
    x = analyse(p)
    if w := next((w for w in x.poe if w.cable is c), None):
        r = poe_row(w)
        return [f"PoE Klasse {r[3]}, {r[2]}: {r[5]}", f"Verlust {r[6]}"], w.ok
    wrong = [t for t, _ in x.clashes if t.startswith(f"{c.name or 'Kabel'}: ")]
    if wrong:
        return wrong, False
    if k := x.by_cable(c.id):
        r = circuit_row(k)
        return [*k.problems, f"{k.name}: {r[1]} Geräte, {r[2]}", f"Ruhe {r[3]}, Alarm {r[4]}", f"Spannung: {r[5]}", f"Möglich bis {r[6]}"], k.ok
    return [], True


CIRCUIT_HEAD = ["Strang", "Geräte", "Leitung", "Ruhe", "Alarm", "Spannung im Alarm", "Längstens", ""]
FEED_HEAD = ["Zentrale, Netzteil", "Ruhe", "Alarm", "Überbrückung", "Akku nötig", "Akku", ""]
POE_HEAD = ["Kabel", "Gerät", "Leistung", "Klasse", "Länge", "Spannung am Gerät", "Verlust", ""]


def ma(v: float | None) -> str:
    """1,25 mA. Kleine Werte mit mehr Stellen."""
    if v is None:
        return "offen"
    if v >= 10000:
        return f"{_num(v / 1000, 1)} A"
    t = f"{v:.{0 if v >= 100 else 1 if v >= 10 else 3 if 0 < v < 0.1 else 2}f}"
    return (t.rstrip("0").rstrip(".") if "." in t else t).replace(".", ",") + " mA"


def least(v: float, open_: bool) -> str:
    return ("mindestens " if open_ else "") + ma(v)


def device_facts(product: str) -> list[tuple[str, str]]:
    """Zeilen für das Datenblatt."""
    out = []
    span = lambda lo, hi: f"{_num(lo)} bis {_num(hi)} V" if lo and hi is not None else ""
    rows = draws(product)
    for x in rows:
        pre = f"{systems()[x.system].name}: " if len(rows) > 1 else ""
        if len(rows) == 1:
            out.append(("System", systems()[x.system].name))
        if x.system in ("funk", "ohne"):
            continue
        out.append((pre + "Strom in Ruhe", "kein Eigenverbrauch" if x.rest == 0 == x.alarm else ma(x.rest)))
        if not x.rest == 0 == x.alarm:
            out.append((pre + "Strom im Alarm, höchstens", ma(x.alarm)))
        if t := span(x.u_min, x.u_max) if x.u_max != 99 else "":
            out.append((pre + "Betriebsspannung", t))
        if x.load:
            out.append(("Lastfaktor", _num(x.load)))
        if x.aux_rest is not None:
            out.append(("Strom aus der Hilfsspannung", f"{ma(x.aux_rest)}, höchstens {ma(x.aux_alarm)}"))
        if x.feeds:
            out.append(("Abgänge", ", ".join(systems()[k].name for k in x.feeds)))
    if s := _supplies().get(product):
        out += [("Versorgung", f"{_num(s.u)} V DC"), ("Strom für externe Geräte, dauernd", ma(s.cont)), ("Strom für externe Geräte, kurz", ma(s.short)),
                ("Eigenverbrauch", ma(s.own_rest)), ("Größter Akku", "externes Netzteil" if s.ah == 0 else f"{_num(s.ah)} Ah" if s.ah else "offen")]
        if s.feeds:
            out.append(("Anschlüsse", ", ".join(systems()[k].name for k in s.feeds)))
        if s.lines:
            out.append(("Ring- oder Buslinien", str(s.lines)))
    return out


def device_source(product: str) -> str:
    """Quelle und Vermerk, leer wenn keine Angabe vorliegt."""
    rows = [*draws(product), *([s] if (s := _supplies().get(product)) else [])]
    notes = dict.fromkeys(t for x in rows for t in (x.note,) if t)
    srcs = dict.fromkeys(sources()[x.source] for x in rows if x.source in sources())
    return ". ".join([*notes, *(f"Quelle: {s}" for s in srcs)])
