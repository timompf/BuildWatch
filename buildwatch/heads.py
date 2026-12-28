"""Kameras mit mehreren Sensoren: jeder Sensor als eigene Kamera betrachtet und einzeln eingestellt.

Gespeichert wird in `Device`: `heads` (Richtung), `head_hfov` und `head_tilt`. Sind die beiden letzten leer, gelten
`hfov`, `tilt` und `tilt_auto` des Geräts für alle. Sonst tragen diese die Werte des ersten Sensors.
"""
from __future__ import annotations

from dataclasses import replace

from . import limits, products
from .model import Device


def view(d: Device, i: int) -> Device:
    """Der Sensor `i` als Kamera mit einem Kopf. In `heads` steht weiter sein Versatz zum Gehäuse."""
    v = replace(d, heads=[d.heads[i]], bearing=(d.bearing + d.heads[i]) % 360, head_hfov=[], head_tilt=[])
    if d.head_hfov:
        products.set_hfov(v, d.head_hfov[i])
    if d.head_tilt:
        v.tilt_auto = d.head_tilt[i] is None
        v.tilt = d.tilt if v.tilt_auto else d.head_tilt[i]
    return v


def views(d: Device) -> list[Device]:
    """Je Sensor eine Kamera, bei nur einem das Gerät selbst."""
    return [d] if len(d.heads) < 2 else [view(d, i) for i in range(len(d.heads))]


def mixed(d: Device) -> bool:
    """Weicht ein Sensor von der gemeinsamen Einstellung oder seiner Grundrichtung ab?"""
    if len(d.heads) < 2:
        return False
    p = products.find(d.product)
    home = p.home if p and len(p.home) == len(d.heads) else default(len(d.heads))
    return bool(d.head_hfov or d.head_tilt) or any(abs((a - b + 180) % 360 - 180) > 0.05 for a, b in zip(d.heads, home))


def default(n: int) -> list[float]:
    return [-45.0, 45.0] if n == 2 else [i * 360 / n for i in range(n)]


def reset(d: Device) -> None:
    """Alle Sensoren wie den ersten einstellen und in ihre Grundrichtung drehen."""
    p = products.find(d.product)
    d.heads = [*p.home] if p and len(p.home) == len(d.heads) else default(len(d.heads))
    d.head_hfov, d.head_tilt = [], []
    limits.clamp(d)


class Head:
    """Ein Sensor mit den Feldern einer Kamera. Geänderte Werte landen im Gerät, begrenzt auf das, was das Modell kann."""

    def __init__(self, d: Device, i: int):
        self.d, self.i = d, i

    @property
    def view(self) -> Device:
        return view(self.d, self.i)

    @property
    def bearing(self) -> float:
        return round(self.view.bearing, 1)

    @bearing.setter
    def bearing(self, v: float) -> None:
        d = self.d
        d.heads = [limits.turned(d, self.i, v - d.bearing) if i == self.i else a for i, a in enumerate(d.heads)]
        if not self.view.tilt_auto:  # an der Wand hängt der Neigebereich von der Richtung ab
            self.tilt = self.tilt

    @property
    def hfov(self) -> float:
        return self.view.hfov

    @hfov.setter
    def hfov(self, v: float) -> None:
        self._zoom(products.set_hfov, v)

    @property
    def focal(self) -> float:
        return self.view.focal

    @focal.setter
    def focal(self, v: float) -> None:
        self._zoom(products.set_focal, v)

    def _zoom(self, put, value: float) -> None:
        d, v = self.d, self.view
        put(v, value)
        every = d.head_hfov or [d.hfov] * len(d.heads)
        every = [v.hfov if i == self.i else a for i, a in enumerate(every)]
        if self.i == 0:
            d.hfov, d.focal = v.hfov, v.focal
        d.head_hfov = [] if len(set(every)) == 1 else every

    @property
    def tilt_auto(self) -> bool:
        return self.view.tilt_auto

    @tilt_auto.setter
    def tilt_auto(self, on: bool) -> None:
        self._lean(None if on else self.view.tilt)

    @property
    def tilt(self) -> float:
        return self.view.tilt

    @tilt.setter
    def tilt(self, v: float) -> None:
        self._lean(v)

    def _lean(self, v: float | None) -> None:
        d = self.d
        if v is not None and (lim := limits.tilt(self.view)):
            v = round(min(max(v, lim[0]), lim[1]), 1)
        every = d.head_tilt or [None if d.tilt_auto else d.tilt] * len(d.heads)
        every = [v if i == self.i else a for i, a in enumerate(every)]
        if self.i == 0:
            d.tilt_auto = v is None
            d.tilt = d.tilt if v is None else v
        d.head_tilt = [] if len(set(every)) == 1 else every


def targets(d: Device, i: int | None) -> list:
    """Was eine Eingabe ändert: der Sensor `i`, ohne Auswahl alle, bei nur einem Sensor das Gerät selbst."""
    if len(d.heads) < 2:
        return [d]
    return [Head(d, i)] if i is not None and i < len(d.heads) else [Head(d, k) for k in range(len(d.heads))]
