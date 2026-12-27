"""Notizen an Geräten und frei im Plan. Die Nummer ist der Bezug zwischen Plan und Notizliste."""
from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass

from .model import Project

LISTE, PLAN, AUS = MODES = ("Nummer, Text im Anhang", "Text im Plan", "Nicht ausgeben")


@dataclass(frozen=True)
class Item:
    nr: int
    id: str  # Gerät oder Notiz
    sheet: str  # ID
    ref: str
    place: str
    text: str
    device: bool


def mode(p: Project) -> str:
    v = p.docs.get("werte")
    v = v.get("plan.notizen") if isinstance(v, dict) else None
    return v if v in MODES else LISTE


def doc_mode(p: Project) -> str:
    """Für die Dokumente: Ohne Notizliste dürfen auch keine Nummern im Plan stehen."""
    a = p.docs.get("aufbau")
    a = a.get("system") if isinstance(a, dict) else None
    off = a.get("aus") if isinstance(a, dict) else None
    return AUS if isinstance(off, list) and {"notizen", "auto.notizen", "plan.notizen"} & {x for x in off if isinstance(x, str)} else mode(p)


def _key(name: str):
    return [(0, int(t), "") if t.isdecimal() else (1, 0, t) for t in re.split(r"(\d+)", name) if t]


def items(p: Project) -> list[Item]:
    """Durchgehend nummeriert: je Plan erst die Geräte nach Kennzeichen, dann die freien Notizen."""
    out: list[Item] = []
    for s in p.sheets:
        for d in sorted((d for d in s.devices if d.note.strip()), key=lambda d: _key(d.name)):
            out.append(Item(len(out) + 1, d.id, s.id, d.name or "Gerät", s.place(d), d.note.strip(), True))
        for n in s.notes:
            if n.numbered and n.text.strip():
                out.append(Item(len(out) + 1, n.id, s.id, "Stelle im Plan", s.place(n), n.text.strip(), False))
    return out


def numbers(p: Project) -> dict[str, int]:
    return {x.id: x.nr for x in items(p)}


def wrapped(text: str, width: int = 38) -> str:
    return "\n".join(t for line in text.strip().split("\n") for t in textwrap.wrap(line, width) or [""])
