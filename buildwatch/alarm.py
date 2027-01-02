"""Modelle der Brand- und Einbruchmeldetechnik. Die Bauarten stehen in catalog.py, die Modelle in data/melder.txt."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache

from . import catalog
from .hardware import _rows
from .model import Device
from .products import _norm

# Hersteller in der Reihenfolge der Kataloge: Gewerk, Herkunft der Angaben, Seite des Herstellers
MAKERS = {
    "Hekatron": ("fire", "Herstellerkatalog 2024 und Produktseiten von Hekatron Brandschutz",
                 "https://www.hekatron-brandschutz.de/produkte/brandmeldesysteme/brandmelder"),
    "Esser": ("fire", "Herstellerkatalog 2023 und Datenblatt IQ8Quad-ST (02/2025)", "https://esser-systems.com"),
    "Hertek": ("fire", "Herstellerkatalog Brandmeldesysteme 2024", "https://www.hertek.de"),
    "Notifier": ("fire", "Herstellerkatalog Brandmeldetechnik 2025 (Stand 12/2024)", "https://www.notifier.de"),
    "Telenot": ("intrusion", "Produktseiten von Telenot und Katalogauszüge ohne Datum", "https://www.telenot.com/produktloesungen/einbruchschutz"),
    "Honeywell": ("intrusion", "Katalog 2026-2027, Datenblätter Viewguard und MB-Secure (04/2022), Katalogauszüge ohne Datum und Händlerangaben", ""),
}
STAND = "02.01.2027"
# Merkmale zum Filtern. Sie stehen nur in Modellname und Beschreibung, ein eigenes Datenfeld gibt es nicht.
# Überschrift, dann Schlüssel, Beschriftung, Muster, Erklärung
MARKS = [
    ("Anschluss", [("ring", "Ringleitung", r"ringbus|ringleitung\b(?!en)|ringleitungs", "Teilnehmer auf der Ringleitung"),
                   ("stich", "Stichleitung", r"stichleitung", "Für Stichleitungen und Modernisierungen"),
                   ("bus1", "BUS-1", r"\bbus-1\b", "Anschluss an BUS-1"), ("bus2", "BUS-2", r"\bbus-2\b", "Anschluss an BUS-2"),
                   ("konv", "Konventionell", r"konventionell", "Anschluss an eine Meldergruppe ohne Bus"),
                   ("funk", "Funk", r"\bfunk\b", "Funkübertragung")]),
    ("Ausführung", [("rot", "Rot", r"\brot(er|es)?\b(?! blitz)", "Gehäuse rot"), ("weiss", "Weiß", r"\bweiß(er|es)?\b(?! blitz)", "Gehäuse weiß"),
                    ("ap", "Aufputz", r"\baufputz\b|\baP\b|, aufbau\b", "Aufputz oder Aufbau"),
                    ("up", "Unterputz", r"\bunterputz\b|\buP\b|, einbau\b", "Unterputz oder Einbau"),
                    ("aussen", "Außen", r"\baußen\b|\bIP(5[4-9]|6\d)", "Für außen genannt oder Gehäuse ab IP54"),
                    ("blitz", "Mit Blitz", r"blitz", "Blitzleuchte oder Signalgeber mit Blitz")]),
    ("Überwachung", [("abdeck", "Abdecküberwachung", r"abdecküberwachung", "Meldet, wenn der Melder abgedeckt wird"),
                     ("selbst", "Selbsttest", r"selbsttest", "Prüft sich selbst"), ("trenner", "Trenner", r"\btrenner\b", "Mit Leitungstrenner für die Ringleitung")]),
]


@dataclass(frozen=True)
class Model:
    type_key: str
    maker: str
    model: str
    text: str
    article: str
    vds: str
    vds_class: str  # nur Einbruch: A, B, C
    range_m: float | None
    hfov: float | None
    remark: str  # unsicher | eingestellt | leer

    @property
    def name(self) -> str:
        return f"{self.maker} {self.model}"

    @property
    def label(self) -> str:
        """Bauart, wie sie im Plan heißt."""
        return catalog.get(self.type_key).label

    @property
    def facts(self) -> str:
        """Bestellangaben in einer Zeile."""
        vds = " ".join(t for t in ("VdS", self.vds, f"Klasse {self.vds_class}" if self.vds_class else "") if t)
        return ", ".join(t for t in (f"Art.-Nr. {self.article}" if self.article else "Art.-Nr. offen", vds if vds != "VdS" else "",
                                     {"unsicher": "Angaben nicht bestätigt"}.get(self.remark, self.remark)) if t)

    @property
    def template(self) -> dict:
        """Werte für ein neues oder vorhandenes Gerät."""
        t = {"product": self.name}
        if catalog.get(self.type_key).coverage == "sector":
            t |= {k: v for k, v in (("range_m", self.range_m), ("hfov", self.hfov)) if v}
        return t


@cache
def all_models() -> tuple[Model, ...]:
    num = lambda t: float(t) if t else None
    return tuple(Model(*r[:7], num(r[7]), num(r[8]), r[9]) for r in _rows("melder.txt"))


@cache
def _by_name() -> dict[str, Model]:
    return {m.name: m for m in all_models()}


def find(name: str) -> Model | None:
    return _by_name().get(name)


def models(type_key: str) -> list[Model]:
    return [m for m in all_models() if m.type_key == type_key]


@cache
def by_maker(maker: str) -> tuple[Model, ...]:
    return tuple(m for m in all_models() if m.maker == maker)


@cache
def marks(m: Model) -> frozenset[str]:
    """Merkmale, die Name oder Beschreibung nennen. Fehlt eines, heißt das nur: nicht genannt."""
    text = f"{m.model}, {m.text}"
    skip = {"ring"} if m.type_key == "fire_panel" else set()  # eine Zentrale hat Ringleitungen, sie hängt nicht daran
    return frozenset(k for _, group in MARKS for k, _, pattern, _ in group if k not in skip and re.search(pattern, text, re.IGNORECASE))


def search(maker: str, text: str = "") -> list[Model]:
    """Modelle eines Herstellers, zu denen alle Suchwörter passen."""
    words = text.replace(",", " ").split()
    return [m for m in by_maker(maker) if fits(m, words)]


@cache
def _haystack(m: Model) -> str:
    t = catalog.get(m.type_key)
    return _norm(f"{m.name} {m.text} {t.label} {catalog.GROUPS[t.group]} {m.article} {m.vds} {m.vds.replace(' ', '')}")


def fits(m: Model, words: list[str]) -> bool:
    return all(_norm(w) in _haystack(m) for w in words)


def apply(m: Model, d: Device) -> Device:
    """Modell übernehmen. Lage, Name, Höhe und Ausrichtung bleiben."""
    for k, v in m.template.items():
        setattr(d, k, v)
    return d


def article(name: str) -> str:
    """Artikelnummer zu einem Produktnamen, leer, wenn unbekannt."""
    return m.article if (m := find(name)) else ""
