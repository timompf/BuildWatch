"""Modelle der Brand- und Einbruchmeldetechnik. Die Bauarten stehen in catalog.py, die Modelle in data/melder.txt."""
from __future__ import annotations

from dataclasses import dataclass
from functools import cache

from . import catalog
from .hardware import _rows
from .model import Device
from .products import _norm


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
