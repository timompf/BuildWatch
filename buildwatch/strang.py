"""Strangschema: macht aus den Kabeln des Plans ein Blockschaltbild im Datenmodell des Prüfbuchs.

- Zentralen sind Brand- und Einbruchmelderzentralen sowie Rekorder. Fehlen sie, gilt der Switch, sonst das Gerät mit den meisten Kabeln.
- Ein Weg über mehrere Melder, Module oder Bedienteile zurück zur Zentrale ist ein Ring, ohne Rückweg ein Stich (`offen`).
- Was an einem Teilnehmer abzweigt, steht dort als Ein- oder Ausgang, ein Netzteil als Kasten am Gerät.
- Alles übrige hängt auf dem Blatt „Allgemein“ als Baum an seiner Zentrale.

Gezeichnet wird in `blockbild.py`.
"""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field

from . import catalog
from .blockbild import symbols
from .model import Device, Project

FORMAT, VERSION = "buildwatch-blockschaltbild", 1
CENTRAL = {"fire_panel": "BMA", "panel": "EMA", "nvr": "SONST"}
SCOPES = {"": "Alle Anlagen", "BMA": "Brandmeldeanlage", "EMA": "Einbruchmeldeanlage", "SONST": "Videoanlage"}
CABLES = {  # Kabelart: Name im Prüfbuch, Farbe
    "alarm": ("J-Y(St)Y 2×2×0,8", ""), "alarm4": ("J-Y(St)Y 4×2×0,8", ""), "alarm_e30": ("JE-H(St)H 2×2×0,8 E30", "rot"),
    "alarm4_e30": ("JE-H(St)H 4×2×0,8 E30", "rot"), "cat7": ("Cat. 7 S/FTP", ""), "cat6a": ("Cat. 6A S/FTP", ""), "fiber": ("LWL", ""),
    "power": ("NYM-J 3×1,5", ""), "power_e30": ("NHXH-J 3×1,5 E30", "rot")}
SIGNALS = {"siren", "siren_out", "siren_in", "fire_sounder", "fire_strobe", "fire_combi", "remote_led"}
MODULES = {"fire_module", "intrusion_module"}
OPERATORS = {"keypad", "arming", "arm_reader", "lock_element", "fire_operator"}
SUPPLIES = {"fire_psu", "intrusion_psu"}
PERIPHERY = {"fibs", "fat", "fbf", "fsd", "sda", "fse", "fbl", "plan_box", "fire_ue", "dialer"}
SYMBOLS = {"cam_bullet": "KBU", "cam_dome": "KDO", "cam_ptz": "KPT", "switch": "SWI", "rack": "S19", "reader": "AW"}


def symbol(key: str) -> str:
    """Kürzel des Zeichens einer Geräteart, leer ohne eigenes Zeichen."""
    t = catalog.get(key)
    s = t.symbol or SYMBOLS.get(key) or ("KBX" if t.coverage == "camera" else "")
    return s if s in symbols() else ""


def role(d: Device) -> str:
    for r, keys in (("signalgeber", SIGNALS), ("modul", MODULES), ("bedienteil", OPERATORS), ("versorgung", SUPPLIES), ("standard", PERIPHERY)):
        if d.type in keys:
            return r
    return "melder" if catalog.get(d.type).group in ("fire", "intrusion") and d.type not in CENTRAL else "zusatz"


@dataclass
class Edge:
    a: str
    b: str
    kind: str = ""  # leer: Verbindung im Schrank
    name: str = ""

    def other(self, id_: str) -> str:
        return self.b if id_ == self.a else self.a


@dataclass
class Schema:
    bild: dict
    loose: list[str] = field(default_factory=list)  # Geräte ohne Kabel
    open_ends: list[str] = field(default_factory=list)  # Kabel, bei denen ein Ende offen ist
    scopes: list[str] = field(default_factory=list)  # Anlagen, die im Plan vorkommen

    @property
    def empty(self) -> bool:
        return not self.bild["knoten"]

    def export(self) -> dict:
        """Inhalt der Datei für das Prüfbuch."""
        return {"format": FORMAT, "version": VERSION, "bild": self.bild}


def _key(text: str) -> list:
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.split(r"(\d+)", text) if t]


def rack_ends(p: Project, dev: dict[str, Device]):
    """Inhalt der Schränke und resolve(ID, Kabelart): Ein Kabel am Schrank führt zum passenden Gerät darin."""
    inside: dict[str, list[Device]] = {}
    for d in p.devices():
        if d.rack in dev:
            inside.setdefault(d.rack, []).append(d)

    def resolve(id_: str, kind: str) -> str:
        want = ("switch", "nvr", "patch") if kind in ("cat7", "cat6a", "fiber") else ("panel",)
        return next((d.id for t in want for d in inside.get(id_, []) if d.type == t), id_)
    return inside, resolve


def _edges(p: Project, dev: dict[str, Device]) -> tuple[list[Edge], list[str]]:
    out, open_ends = [], []
    inside, resolve = rack_ends(p, dev)
    for s in p.sheets:
        for c in s.cables:
            a, b = (resolve(i, c.kind) for i in (c.start, c.end))
            if a in dev and b in dev and a != b:
                out.append(Edge(a, b, c.kind, c.name))
            elif a not in dev or b not in dev:
                open_ends.append(c.name or "ohne Name")
    used = {i for e in out for i in (e.a, e.b)}
    for rack, items in inside.items():  # im Schrank verbunden: Switch und Rekorder
        net = [d for d in items if d.type in ("switch", "nvr")]
        hub = next((d for d in net if d.type == "switch"), None)
        if hub and used & {d.id for d in net}:
            out += [Edge(hub.id, d.id, "", f"im Schrank {dev[rack].name}") for d in net if d is not hub]
    out.sort(key=lambda e: _key(e.name))
    return out, open_ends


class _Builder:
    def __init__(self, dev: dict[str, Device], edges: list[Edge], places: dict[str, str]):
        self.dev, self.edges, self.places = dev, edges, places
        self.links: dict[str, list[Edge]] = {}
        for e in edges:
            self.links.setdefault(e.a, []).append(e)
            self.links.setdefault(e.b, []).append(e)
        self.nodes: list[dict] = []
        self.wires: list[dict] = []
        self.rings: list[dict] = []
        self.ids: dict[str, str] = {}
        self.taken: set[str] = set()  # Teilnehmer der Ringe
        self.centrals: list[str] = []

    # --- Aufbau ---
    def components(self) -> list[list[str]]:
        seen, out = set(), []
        for start in sorted(self.links, key=lambda i: _key(self.dev[i].name)):
            if start in seen:
                continue
            part, todo = [], deque([start])
            seen.add(start)
            while todo:
                i = todo.popleft()
                part.append(i)
                for e in self.links[i]:
                    if (o := e.other(i)) not in seen:
                        seen.add(o)
                        todo.append(o)
            out.append(part)
        return out

    def find_centrals(self) -> list[str]:
        out = []
        for part in self.components():
            main = [i for i in part if self.dev[i].type in CENTRAL]
            out += main or [max(part, key=lambda i: (self.dev[i].type == "switch", len(self.links[i])))]
        order = list(CENTRAL)
        return sorted(out, key=lambda i: (order.index(t) if (t := self.dev[i].type) in order else 9, _key(self.dev[i].name)))

    def build(self) -> dict:
        self.centrals = self.find_centrals()
        count: dict[str, int] = {}
        arts = [CENTRAL.get(self.dev[i].type, "SONST") for i in self.centrals]
        for i, art in zip(self.centrals, arts):
            d = self.dev[i]
            node = self.node(i, "zentrale", "z", name=d.product or catalog.get(d.type).label, zart=art, zusatz=d.name)
            if art != "SONST":
                count[art] = count.get(art, 0) + 1
                node["nr"] = str(count[art])
        for i, art in zip(self.centrals, arts):
            if art != "SONST":
                self.lines(i, art)
        self.tree()
        self.branches()
        rest = [k for k in self.nodes if k["rolle"] != "zentrale" and not k.get("ring") and not k.get("netzAn")]
        bild = {"titel": "Strangschema", "form": 2, "knoten": self.nodes, "kanten": self.wires, "ringe": self.rings, "unsicher": False}
        if len(set(arts)) > 1:  # sonst stünde nur die erste Anlage im Schriftfeld
            bild["schrift"] = {"anlage": ", ".join(SCOPES[a] for a in dict.fromkeys(arts))}
        if self.rings and not rest and len(self.centrals) == 1:
            bild["teil"] = "ringe"  # das Blatt „Allgemein“ wäre leer
        return bild

    def node(self, id_: str, rolle: str, prefix: str, **more) -> dict:
        self.ids[id_] = f"{prefix}{len(self.ids) + 1}"
        k = {"id": self.ids[id_], "rolle": rolle, **{a: v for a, v in more.items() if v}}
        self.nodes.append(k)
        return k

    def device(self, id_: str, rolle: str, prefix: str, name: str, **more) -> dict:
        d, t = self.dev[id_], catalog.get(self.dev[id_].type)
        s = symbol(d.type)
        box = not s or symbols()[s].get("kasten")
        typ = {"ÜG": "ÜE"}.get(t.symbol, t.symbol or t.prefix) if box else d.product or t.label
        return self.node(id_, rolle, prefix, name=name, typ=typ, symbol="" if box else s, adresse=d.name, **more)

    def wire(self, e: Edge, a: str, b: str, **more) -> dict:
        cable, color = CABLES.get(e.kind, ("", ""))
        k = {"id": f"k{len(self.wires) + 1}", "von": self.ids[a], "nach": self.ids[b], "kabel": cable, "text": e.name, "linie": "durchgehend", "farbe": color, "art": "zusatz", **more}
        self.wires.append(k)
        return k

    def title(self, id_: str) -> str:
        """Kennzeichen und Gerät. „FAT, Feuerwehr-…“ ohne das Kürzel, das schon im Kasten steht."""
        d = self.dev[id_]
        return f"{d.name}, {d.product or re.sub('^[A-Z]{3,4}, ', '', catalog.get(d.type).label)}"

    # --- Ringe und Stiche ---
    def _free(self, id_: str) -> bool:
        return id_ not in self.centrals and id_ not in self.taken and role(self.dev[id_]) in ("melder", "signalgeber", "modul", "bedienteil")

    def lines(self, z: str, art: str) -> None:
        nr = 0
        for closed in (True, False):  # erst alle Ringe, damit kein Stich einen Ring anschneidet
            for first in self.links.get(z, []):
                if not self._free(p := first.other(z)):
                    continue
                path = self.ring_path(z, p, first) if closed else self.branch_path(z, p, first)
                if len(path) < (3 if closed else 2):
                    continue
                nr += 1
                self.add_line(z, art, nr, path, closed)

    def ring_path(self, z: str, start: str, first: Edge) -> list[tuple[Edge, str]]:
        """Kürzester Weg über freie Teilnehmer zurück zur Zentrale, sonst leer."""
        came, todo = {start: (first, z)}, deque([start])
        while todo:
            i = todo.popleft()
            for e in self.links[i]:
                o = e.other(i)
                if o == z and e is not first:
                    out, at = [(e, z)], i
                    while at != z:
                        out.append((came[at][0], at))
                        at = came[at][1]
                    return out[::-1]
                if o not in came and self._free(o):
                    came[o] = (e, i)
                    todo.append(o)
        return []

    def branch_path(self, z: str, start: str, first: Edge) -> list[tuple[Edge, str]]:
        """Längste offene Linie. Sie endet, wo nur noch einzelne Geräte sternförmig abgehen."""
        order, came, todo = [start], {start: (first, z)}, deque([start])
        while todo:
            i = todo.popleft()
            for e in self.links[i]:
                if (o := e.other(i)) not in came and self._free(o):
                    came[o] = (e, i)
                    order.append(o)
                    todo.append(o)
        depth, kids = dict.fromkeys(order, 1), {i: [] for i in order}
        for i in reversed(order[1:]):
            up = came[i][1]
            kids[up].append(i)
            depth[up] = max(depth[up], depth[i] + 1)
        out, at = [], start
        while True:
            out.append((came[at][0], at))
            if not kids[at] or len(kids[at]) > 1 and depth[at] == 2:
                return out
            at = max(reversed(kids[at]), key=lambda i: depth[i])

    def add_line(self, z: str, art: str, nr: int, path: list[tuple[Edge, str]], closed: bool) -> None:
        zk = next(k for k in self.nodes if k["id"] == self.ids[z])
        rid = f"{'' if art == 'BMA' else 'E'}{zk['nr']}|{nr}"
        members = [i for _, i in path if i != z]
        ring = {"id": rid, "name": f"{'Ring' if closed else 'Stich'} {nr}", "nr": str(nr), "zentrale": zk["id"], "sicher": True, **({} if closed else {"offen": True}), "teilnehmer": []}
        where = [self.places.get(i, "") for i in members]
        change = [i for i in range(len(where)) if i == 0 or where[i] != where[i - 1]]
        mark = 1 < len(change) <= len(set(where)) + 1  # Geschosse als Abschnitte, solange der Weg nicht hin und her springt
        for i, id_ in enumerate(members):
            d = self.dev[id_]
            self.device(id_, role(d), "t", d.product or catalog.get(d.type).label, ring=rid, abschnitt=where[i] if mark and i in change else "")
            ring["teilnehmer"].append(self.ids[id_])
            self.taken.add(id_)
        at = z
        for e, id_ in path:
            k = self.wire(e, at, id_, art="ring", ring=rid, **({"rueck": True} if id_ == z else {}))
            if not k["farbe"]:
                k["linie"] = "gestrichelt"
            at = id_
        self.rings.append(ring)

    # --- Blatt „Allgemein“ ---
    def tree(self) -> None:
        todo, seen, done = deque(self.centrals), set(self.centrals), set()
        while todo:
            i = todo.popleft()
            for e in self.links.get(i, []):
                o = e.other(i)
                if o in self.taken or id(e) in done:
                    continue
                if o not in seen:
                    seen.add(o)
                    todo.append(o)
                    r = role(self.dev[o])
                    self.device(o, "zusatz" if r == "versorgung" else r, "g", self.title(o))
                done.add(id(e))
                self.wire(e, i, o)

    def branches(self) -> None:
        """Abzweige an Teilnehmern: Netzteile als Kasten, alles andere als Ein- oder Ausgang."""
        by_id = {k["id"]: k for k in self.nodes}
        in_line = {frozenset((k["von"], k["nach"])) for k in self.wires if k.get("ring")}
        back = {v: k for k, v in self.ids.items()}
        for i in [back[t] for r in self.rings for t in r["teilnehmer"]]:
            ports, todo = [], deque([(i, e) for e in self.links[i]])
            while todo:
                at, e = todo.popleft()
                o = e.other(at)
                if o in self.ids:
                    if at == i and self.ids[o] != self.ids[i] and frozenset((self.ids[i], self.ids[o])) not in in_line and by_id[self.ids[o]].get("netzAn") != self.ids[i]:
                        ports.append((o, "aus"))
                    continue
                if at == i and self.dev[o].type in SUPPLIES:
                    self.node(o, "versorgung", "n", name=self.dev[o].name, typ=self.dev[o].product or catalog.get(self.dev[o].type).label, netzAn=self.ids[i])
                    by_id[self.ids[o]] = self.nodes[-1]
                    self.wire(e, o, i, art="versorgung")
                else:
                    self.ids[o] = self.ids[i]  # steht als Ein- oder Ausgang am Teilnehmer
                    ports.append((o, "ein" if role(self.dev[o]) == "melder" else "aus"))
                    todo.extend((o, f) for f in self.links[o] if f is not e)
            if ports:
                by_id[self.ids[i]]["ports"] = [{"art": art, "text": self.title(o)[:60]} for o, art in ports]


def build(p: Project, scope: str = "") -> Schema:
    """Schema aus allen Plänen des Projekts, mit `scope` nur eine Art von Anlage."""
    dev = {d.id: d for d in p.devices()}
    edges, open_ends = _edges(p, dev)
    places = {d.id: s.place(d) if len(p.sheets) > 1 or not s.floors else s.floor_name(d.floor) for s in p.sheets for d in s.devices}
    b = _Builder(dev, edges, places)
    kinds = {i: CENTRAL.get(dev[i].type, "SONST") for i in b.find_centrals()}
    if scope:
        away = {i for i, k in kinds.items() if k != scope}
        b = _Builder(dev, [e for e in edges if not {e.a, e.b} & away], places)
        keep = {i for part in b.components() if any(kinds.get(i) == scope for i in part) for i in part}
        b = _Builder(dev, [e for e in b.edges if e.a in keep], places)
    linked = {i for e in edges for i in (e.a, e.b)}
    loose = [d.name for d in dev.values() if d.id not in linked and d.type not in ("rack", "sign", "lamp") and not d.rack]
    return Schema(b.build(), sorted(loose, key=_key), sorted(open_ends, key=_key), [k for k in SCOPES if k in kinds.values()])
