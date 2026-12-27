"""Welche Blätter die PDF-Ausgabe druckt: je Plan die Übersicht und jedes Geschoss, jeweils in mehreren Planarten."""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import catalog, layers
from .model import Project, Sheet, floors_of

KINDS = {"all": "Gesamtplan", "video": "Kameraplan", "zones": "Zonenplan", "cables": "Kabelplan", "mount": "Montageplan",
         "alarm": "Einbruch, Brand, Zutritt"}
PAPERS = ("A4", "A3", "A2", "A1", "A0")
ORIENTS = {"auto": "Automatisch", "quer": "Querformat", "hoch": "Hochformat"}
OUTS = {"pdf": "Eine PDF", "pdfs": "Eine PDF je Blatt", "pngs": "Ein Bild (PNG) je Blatt"}
SYMBOLS = {"klein": ("Klein, 3 mm", 0.45), "mittel": ("Mittel, 4 mm", 0.62), "gross": ("Groß, 7 mm", 1.0)}  # Anteil der Größe am Bildschirm
LISTS = {"notes": "Notizliste", "devices": "Geräteliste", "cables": "Kabelliste", "tech": "Technik"}
RATIOS = (10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000, 1500, 2000, 2500, 5000)
LIMIT = 60  # Teile je Planblatt bei festem Maßstab
ALARM = frozenset({"intrusion", "fire", "access"})


@dataclass
class Leaf:
    """Ein Planblatt. Ohne `floor` zeigt es alle Geschosse zusammen."""
    sheet: Sheet
    floor: str | None
    kind: str


def row(sheet: Sheet, floor: str | None) -> str:
    return f"{sheet.id}/{'*' if floor is None else floor}"


def leaves(project: Project, prints=None) -> list[Leaf]:
    """Die gewählten Blätter in der Folge Plan, Geschoss, Planart. Zeilen ohne Eintrag gelten als Gesamtplan."""
    pages = (prints or project.prints).pages
    return [Leaf(s, f, k) for s in project.sheets for f in s.views(True) for k in KINDS if k in pages.get(row(s, f), ["all"])]


def filled(sheet: Sheet, floor: str | None, kind: str) -> bool:
    """Gibt es dort etwas, das diese Planart zeigt? Gebäude allein zählen nicht."""
    part = sheet if floor is None else sheet.on_floor(floor)
    groups = {catalog.get(d.type).group for d in part.devices if not d.rack}
    return {"all": any(layers.of(e) != "buildings" for e in part.elements()), "video": "video" in groups, "zones": bool(part.zones),
            "cables": bool(part.cables), "mount": bool(groups), "alarm": bool(groups & ALARM)}[kind]


def grid(w: float, h: float, room_w: float, room_h: float, overlap: float = 28.35) -> tuple[int, int]:
    """Spalten und Zeilen, auf die sich ein Plan verteilt."""
    def count(length, room):
        return 1 if length <= room + 0.5 else math.ceil((length - overlap - 0.5) / (room - overlap))
    return count(w, room_w), count(h, room_h)


def tiles(w: float, h: float, room_w: float, room_h: float, overlap: float = 28.35) -> list[tuple[str, float, float]]:
    """Teilt einen Plan auf Blätter auf: Name (Zeile als Buchstabe, Spalte als Zahl) und linke obere Ecke, alles in Punkten."""
    cols, rows = grid(w, h, room_w, room_h, overlap)
    if cols * rows == 1:
        return [("", 0.0, 0.0)]
    xs, ys = [i * (room_w - overlap) for i in range(cols)], [i * (room_h - overlap) for i in range(rows)]
    return [(f"{'' if i < 26 else chr(64 + i // 26)}{chr(65 + i % 26)}{j + 1}", x, y) for i, y in enumerate(ys) for j, x in enumerate(xs)]
