"""Kennzeichen der Geräte: doppelte finden, neu durchnummerieren."""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import catalog, racks
from .model import Device, Project, Sheet
from .notes import _key as natural

ORDERS = {"lage": "Nach Lage im Plan, von links oben", "nummer": "Wie bisher, Lücken schließen"}
ROW = 0.05  # Geräte, deren Höhe im Plan sich um höchstens diesen Anteil der Planbreite unterscheidet, stehen in einer Reihe


def key(name: str) -> str:
    """Vergleichsform: Groß- und Kleinschreibung und Leerzeichen unterscheiden zwei Kennzeichen nicht."""
    return "".join(name.split()).casefold()


def number(d: Device) -> int | None:
    """Laufende Nummer eines fortlaufenden Kennzeichens wie K03. None bei leeren und eigenen wie „Einfahrt“."""
    m = re.fullmatch(re.escape(catalog.get(d.type).prefix.casefold()) + r"([0-9]+)", key(d.name))
    return int(m[1]) if m else None


def doubles(p: Project) -> list[list[Device]]:
    """Geräte mit gleichem Kennzeichen, je Kennzeichen eine Gruppe. Leere zählen nicht."""
    groups: dict[str, list[Device]] = {}
    for d in p.devices():
        if k := key(d.name):
            groups.setdefault(k, []).append(d)
    return [g for g in groups.values() if len(g) > 1]


def twins(p: Project, d: Device) -> list[Device]:
    """Die anderen Geräte mit demselben Kennzeichen."""
    k = key(d.name)
    return [e for e in p.devices() if k and e.id != d.id and key(e.name) == k]


def _by_place(s: Sheet, items: list[Device]) -> list[Device]:
    """Je Geschoss in Reihen von oben nach unten, darin von links nach rechts. Eingebautes folgt an der Stelle seines Schranks."""
    floors = ["", *(f.id for f in s.floors)]
    step = max(s.width, s.height) * ROW
    out: list[Device] = []
    for f in floors:
        row: list[Device] = []
        rows = [row]
        for d in sorted((d for d in items if d.floor == f), key=lambda d: d.y):
            if row and d.y - row[0].y > step:
                rows.append(row := [])
            row.append(d)
        for row in rows:
            out += sorted(row, key=lambda d: (d.x, d.y, natural(d.name)))
    return out


def ordered(p: Project, ids: set[str], order: str) -> list[Device]:
    out = [d for s in p.sheets for d in _by_place(s, [d for d in s.devices if d.id in ids])]
    if order == "nummer":
        out.sort(key=lambda d: (not d.name.strip(), number(d) is None, natural(d.name)))
    return out


@dataclass(frozen=True)
class Change:
    device: Device
    new: str

    @property
    def differs(self) -> bool:
        return self.new != self.device.name


def _variant(name: str, taken: set[str]) -> str:
    """„Einfahrt“ wird zu „Einfahrt 2“."""
    n = 2
    while key(f"{name.strip()} {n}") in taken:
        n += 1
    return f"{name.strip()} {n}"


def renumber(p: Project, ids: set[str], order: str = "lage", start: int = 1, own: bool = False) -> list[Change]:
    """Geräte je Kürzel fortlaufend nummerieren. Nummern der übrigen Geräte werden übersprungen.

    `own`: auch eigene Kennzeichen wie „Einfahrt“ ersetzen. Sonst bleiben sie, doppelte bekommen einen Zusatz.
    """
    items = ordered(p, ids, order)
    fresh = {d.id for d in items if own or number(d) is not None or not d.name.strip()}
    rest = [d for d in p.devices() if d.id not in ids]
    taken = {key(d.name) for d in rest}
    used = {(catalog.get(d.type).prefix, number(d)) for d in rest}
    names: dict[str, str] = {}
    for d in items:  # zuerst die eigenen, damit keine Nummer darauf fällt
        if d.id not in fresh:
            names[d.id] = _variant(d.name, taken | {key(e.name) for e in items if e.id not in fresh}) if key(d.name) in taken else d.name
            taken.add(key(names[d.id]))
    nr: dict[str, int] = {}
    for d in items:
        if d.id in fresh:
            prefix = catalog.get(d.type).prefix
            n = nr.get(prefix, start)
            while (prefix, n) in used or key(f"{prefix}{n:02d}") in taken:
                n += 1
            names[d.id] = f"{prefix}{n:02d}"
            nr[prefix] = n + 1
            taken.add(key(names[d.id]))
    return [Change(d, names[d.id]) for d in items]


def repair(p: Project) -> list[Change]:
    """Nur doppelte und leere Kennzeichen ändern. Das erste Gerät behält seines, die anderen bekommen die nächste freie Nummer.

    Liefert je doppeltem Kennzeichen alle Geräte, auch das unveränderte, danach die leeren.
    """
    devices = list(p.devices())
    taken = {key(d.name) for d in devices}
    top: dict[str, int] = {}
    for d in devices:
        prefix = catalog.get(d.type).prefix
        top[prefix] = max(top.get(prefix, 0), number(d) or 0)
    seen: set[str] = set()
    names: dict[str, str] = {}
    for d in devices:
        k = key(d.name)
        if k and k not in seen:
            seen.add(k)
            continue
        if k and number(d) is None:
            new = _variant(d.name, taken)
        else:
            prefix = catalog.get(d.type).prefix
            new = ""
            while not new or key(new) in taken:
                top[prefix] += 1
                new = f"{prefix}{top[prefix]:02d}"
        taken.add(key(new))
        names[d.id] = new
    return [Change(d, names.get(d.id, d.name)) for g in doubles(p) for d in g] + [Change(d, names[d.id]) for d in devices if not key(d.name)]


def with_racks(p: Project, items: list) -> set[str]:
    """IDs der Geräte unter `items`, samt Inhalt der Schränke."""
    return {d.id for s in p.sheets for d in racks.with_contents(s, [e for e in items if isinstance(e, Device) and s.find(e.id) is e])
            if isinstance(d, Device)}


def peers(p: Project, d: Device | None) -> list[Device]:
    """Geräte gleicher Art im ganzen Projekt nach Kennzeichen. Ohne Gerät alle Kameras, sonst alles."""
    all_ = list(p.devices())
    if d is None:
        got = [e for e in all_ if catalog.is_camera(e)] or all_
    else:
        got = [e for e in all_ if (catalog.is_camera(e) if catalog.is_camera(d) else e.type == d.type)]
    return sorted(got, key=lambda e: natural(e.name))
