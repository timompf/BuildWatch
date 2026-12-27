"""Welche Blätter die PDF-Ausgabe druckt: je Plan die Übersicht und jedes Geschoss, jeweils in mehreren Planarten."""
from __future__ import annotations

from dataclasses import dataclass

from . import catalog, layers
from .model import Project, Sheet, floors_of

KINDS = {"all": "Gesamtplan", "video": "Kameraplan", "zones": "Zonenplan", "cables": "Kabelplan", "mount": "Montageplan",
         "alarm": "Einbruch, Brand, Zutritt"}
PAPERS = ("A4", "A3", "A2", "A1", "A0")
ORIENTS = {"auto": "Automatisch", "quer": "Querformat", "hoch": "Hochformat"}
OUTS = {"pdf": "Eine PDF", "pdfs": "Eine PDF je Blatt", "pngs": "Ein Bild (PNG) je Blatt"}
LISTS = {"notes": "Notizliste", "devices": "Geräteliste", "cables": "Kabelliste", "tech": "Technik"}
RATIOS = (10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000, 1500, 2000, 2500, 5000)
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
