"""Ähnliche Modelle zu einem Katalogmodell: Reihenfolge nach technischem Abstand, dazu die Unterschiede in Worten."""
from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from math import log2

from . import alarm, products

LIMIT = 12  # mehr hilft beim Auswählen nicht
# Bauformen, die sich gegenseitig ersetzen können, mit ihrem Abstand. Alle anderen Paare gelten nicht als ähnlich.
_FORMS = {frozenset({"box", "bullet"}): 1.0, frozenset({"box", "modular"}): 2.0, frozenset({"multi", "pano"}): 2.0}
_FLAGS = {"kennzeichen": "Kennzeichen", "radar": "Radar", "weisslicht": "Weißlicht", "edelstahl": "Edelstahl", "fahrzeug": "Fahrzeug",
          "eis": "Bildstabilisierung", "ki": "KI im Gerät"}
_BUS = {"ring", "stich", "bus1", "bus2", "konv", "funk"}  # Anschlussarten aus alarm.MARKS
_MARKS = {k: name for _, group in alarm.MARKS for k, name, *_ in group}


@dataclass(frozen=True)
class Match:
    item: products.Product | alarm.Model
    distance: float
    differs: tuple[str, ...]  # Unterschiede zum Ausgangsmodell, der größte zuerst, leer = in den verglichenen Werten gleich


def _num(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def _ratio(a: float, b: float) -> float:
    return abs(log2(a / b))


def _camera(a: products.Product, b: products.Product) -> Match | None:
    """Abstand von `b` zu `a`. Je Merkmal zählt, wie stark es Einsatzort und Bild ändert."""
    form = 0.0 if a.form == b.form else _FORMS.get(frozenset({a.form, b.form}))
    if form is None:
        return None
    parts = [(form, products.FORMS[b.form]), (2.0 * (a.outdoor != b.outdoor), "außen" if b.outdoor else "innen")]
    if a.heads != b.heads:
        parts.append((2 * _ratio(a.heads, b.heads), f"{b.heads} statt {a.heads} Sensoren" if b.heads > 1 else "1 Sensor"))
    if a.res != b.res:
        text = f"{b.megapixels} statt {a.megapixels} MP" if a.megapixels != b.megapixels else f"{b.res[0]} × {b.res[1]}"
        parts.append((1.2 * _ratio(b.res[0] * b.res[1], a.res[0] * a.res[1]), text))
    angle = 1.5 * _ratio(a.hfov[0], b.hfov[0]) + 1.5 * _ratio(a.hfov[1], b.hfov[1])
    if a.hfov != b.hfov:
        lo, hi = b.hfov
        parts.append((angle, f"{_num(lo)}°" if lo == hi else f"{_num(lo)}–{_num(hi)}°"))
    if a.ir != b.ir:
        if b.ir == 0 or a.ir == 0:
            parts.append((1.5, "ohne IR" if b.ir == 0 else f"IR {_num(b.ir)} m" if b.ir else "mit IR"))
        elif a.ir and b.ir:
            parts.append((0.5 * _ratio(a.ir, b.ir), f"IR {_num(b.ir)} statt {_num(a.ir)} m"))
        else:  # Reichweite bei einem der beiden nicht genannt
            parts.append((0.2, f"IR {_num(b.ir)} m" if b.ir else "IR-Reichweite nicht genannt"))
    s, t = a.traits, b.traits
    if s.remote != t.remote:
        parts.append((0.5, {"ptrz": "PTRZ", "ptr": "PTRZ ohne Zoom", "pt": "Schwenken und Neigen aus der Ferne"}.get(t.remote, "ohne Fernausrichtung")))
    if s.mic != t.mic:
        parts.append((0.4, {"ja": "Mikrofon", "optional": "Mikrofon als Variante", "akustik": "Akustiksensor"}.get(t.mic, "ohne Mikrofon")))
    if s.ik != t.ik:
        parts.append((0.4, f"IK{t.ik:02d}" if t.ik else "ohne IK-Angabe"))
    for f in _FLAGS:
        if (f in s.flags) != (f in t.flags):
            parts.append((1.0 if f in ("radar", "fahrzeug", "edelstahl") else 0.4, _FLAGS[f] if f in t.flags else f"ohne {_FLAGS[f]}"))
    if a.poe_class != b.poe_class:
        parts.append((0.2 * abs(a.poe_class - b.poe_class), f"PoE-Klasse {b.poe_class}"))
    if a.line != b.line:
        parts.append((0.3, f"{b.line}-Linie"))
    return _match(b, parts)


def _detector(a: alarm.Model, b: alarm.Model) -> Match | None:
    """Nur dieselbe Bauart. Anschluss und Vermerk zählen am meisten, sie entscheiden, ob das Modell überhaupt infrage kommt."""
    if a.type_key != b.type_key:
        return None
    parts = [(0.8, b.maker)] if a.maker != b.maker else []
    s, t = alarm.marks(a), alarm.marks(b)
    if s & _BUS and t & _BUS and not s & t & _BUS:
        parts.append((2.0, " und ".join(n for k, n in _MARKS.items() if k in t & _BUS)))
        s, t = s - _BUS, t - _BUS
    # Fehlt ein Merkmal, ist es nur nicht genannt. Deshalb wird Fehlendes nicht als Unterschied behauptet.
    parts += [(0.5, _MARKS[k]) for k in _MARKS if k in t - s]
    parts += [(0.5, "") for _ in s - t]
    for x, y, unit in ((a.range_m, b.range_m, " m"), (a.hfov, b.hfov, "°")):
        if x and y and x != y:
            parts.append((1.5 * _ratio(x, y), f"{_num(y)} statt {_num(x)}{unit}"))
        elif bool(x) != bool(y):
            parts.append((0.3, ""))
    if a.vds_class and b.vds_class and a.vds_class != b.vds_class:
        parts.append((1.0, f"VdS-Klasse {b.vds_class} statt {a.vds_class}"))
    if b.remark:
        parts.append((3.0, "nicht mehr lieferbar") if b.remark == "eingestellt" else (0.5, "Angaben nicht bestätigt"))
    words = [set(products._norm(m.text).replace(",", " ").split()) for m in (a, b)]
    if union := words[0] | words[1]:  # trennt Modelle, die sich nur in der Beschreibung unterscheiden
        parts.append((1 - len(words[0] & words[1]) / len(union), ""))
    return _match(b, parts)


def _match(item, parts: list[tuple[float, str]]) -> Match:
    known = sorted((p for p in parts if p[0] > 0 and p[1]), key=lambda p: -p[0])
    return Match(item, sum(d for d, _ in parts), tuple(text for _, text in known))


@cache
def similar(item: products.Product | alarm.Model) -> tuple[Match, ...]:
    """Die ähnlichsten Modelle, das ähnlichste zuerst. Gleich weit entfernte bleiben in der Reihenfolge des Katalogs."""
    camera = isinstance(item, products.Product)
    pool, measure = (products.all_products(), _camera) if camera else (alarm.all_models(), _detector)
    found = [m for x in pool if x != item and (m := measure(item, x))]
    return tuple(sorted(found, key=lambda m: m.distance)[:LIMIT])
