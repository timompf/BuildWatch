"""Stand der Planung: was erledigt ist und was als Nächstes kommt."""
from __future__ import annotations

from dataclasses import dataclass

from . import calc, catalog
from .model import Project


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    done: bool | None  # None: jederzeit möglich, kein Muss
    text: str
    link: str  # Ziel für `MainWindow.follow`


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def steps(p: Project, issues: list[calc.Issue] | None = None, results=()) -> list[Step]:
    """`issues`: Ergebnis von `calc.check`, falls es schon vorliegt. `results`: `ZoneResult` des offenen Plans."""
    devices = list(p.devices())
    cams = [d for d in devices if catalog.is_camera(d)]
    must = [x for x in (calc.check(p) if issues is None else issues) if x.must]
    bare = [s for s in p.sheets if not s.m_per_px]
    zones = [z for s in p.sheets for z in s.zones if z.kind == "watch"]
    out = [Step("plan", "Plan", bool(p.sheets), _count(len(p.sheets), "Plan", "Pläne") if p.sheets else "Haus suchen oder Grundriss laden", "karte:"),
           Step("scale", "Maßstab", bool(p.sheets) and not bare, f"fehlt bei „{bare[0].name}“" if bare else "festgelegt" if p.sheets else "kommt aus der Karte oder einer Strecke",
                f"massstab:{bare[0].id}" if bare else ""),
           Step("devices", "Geräte", bool(devices), ", ".join(t for t in (
               _count(len(cams), "Kamera", "Kameras") if cams else "", _count(len(devices) - len(cams), "weiteres", "weitere") if len(devices) > len(cams) else "") if t)
                or "links wählen und in den Plan setzen", "katalog:")]
    if cams or not devices:
        short = {r.id for r in results if r.area and not r.ok} & {z.id for z in zones}
        text = _count(len(zones), "Zone", "Zonen") + (f", {len(short)} {"in diesem Plan " if len(p.sheets) > 1 else ""}nicht ganz gedeckt" if short else "")
        out.append(Step("zones", "Überwachte Bereiche", bool(zones) and not short, text if zones else "mit „Zone“ einzeichnen, dann zählt die Abdeckung",
                        f"zone:{next(z.id for z in zones if z.id in short)}" if short else "zeichnen:watch"))
    rest = [x for x in must if x.device] or must
    out.append(Step("details", "Pflichtangaben", bool(devices) and not must,
                    f"{len(must)} zu klären" if must else "vollständig" if devices else "folgen mit den Geräten",
                    f"geraet:{rest[0].device}" if rest and rest[0].device else ""))
    out.append(Step("docs", "Dokumente und PDF", None, "ausfüllen und ausgeben", "dokumente:"))
    return out
