"""Herstellerkatalog. Weitere Hersteller kommen als zusätzliche Datei im gleichen Format dazu."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from . import catalog, optics
from .model import Device

DATA = Path(__file__).parent / "data"
FILES = {"Axis": "axis.txt"}
FORMS = {"dome": "Dome", "bullet": "Bullet", "box": "Box", "ptz": "PTZ", "fisheye": "360° Fisheye",
         "pano": "180° Panorama", "multi": "Mehrfachsensor", "modular": "Modular"}
_TYPE = {"dome": "cam_dome", "bullet": "cam_bullet", "box": "cam_bullet", "ptz": "cam_ptz", "fisheye": "cam_fisheye",
         "pano": "cam_pano", "multi": "cam_multi", "modular": "cam_bullet"}
# Höchste Leistung am Gerät je PoE-Klasse nach IEEE 802.3
POE_W = {0: 0.0, 1: 3.84, 2: 6.49, 3: 12.95, 4: 25.5, 5: 40.0, 6: 51.0, 7: 62.0, 8: 71.3}


@dataclass(frozen=True)
class Product:
    maker: str
    form: str
    model: str
    variant: str
    res: tuple[int, int]
    sensor: str
    focal: tuple[float, float]
    hfov: tuple[float, float]  # weit, tele
    ir: float | None  # 0 = keine, None = keine Angabe
    poe_class: int
    heads: int

    @property
    def name(self) -> str:
        return f"{self.maker} {self.model}" + (f" {self.variant}" if self.variant else "")

    @property
    def type_key(self) -> str:
        return _TYPE[self.form]

    @property
    def outdoor(self) -> bool:
        """Axis kennzeichnet Außenkameras mit einem E im Zusatz."""
        return bool(re.search(r"-[A-Z]*E\b", self.model))

    @property
    def summary(self) -> str:
        a, b = self.hfov
        angle = f"{a:g}°" if a == b else f"{a:g}–{b:g}°"
        ir = "ohne IR" if self.ir == 0 else "mit IR" if self.ir is None else f"IR {self.ir:g} m"
        heads = f"{self.heads} × " if self.heads > 1 else ""
        return f"{heads}{self.res[0]} × {self.res[1]}, {angle}, {ir}".replace(".", ",")


def _span(text: str) -> tuple[float, float]:
    v = [float(x) for x in text.split("-")]
    return v[0], v[-1]


@cache
def all_products() -> tuple[Product, ...]:
    out = []
    for maker, file in FILES.items():
        for line in (DATA / file).read_text("utf-8").splitlines():
            if not line or line.startswith("#"):
                continue
            form, model, variant, res, sensor, focal, hfov, ir, poe, heads = line.split("|")
            w, h = res.split("x")
            out.append(Product(maker, form, model, variant, (int(w), int(h)), sensor, _span(focal), _span(hfov),
                               None if ir == "?" else 0.0 if ir == "-" else float(ir), int(poe), int(heads)))
    return tuple(out)


def find(name: str) -> Product | None:
    return next((p for p in all_products() if p.name == name), None)


def search(text: str) -> list[Product]:
    words = text.lower().replace("-", "").split()
    return [p for p in all_products()
            if all(w in f"{p.name} {FORMS[p.form]}".lower().replace("-", "") for w in words)]


def apply(p: Product, d: Device) -> Device:
    """Technische Daten übernehmen. Lage, Name, Höhe und Ausrichtung bleiben."""
    d.type = p.type_key
    d.product = p.name
    d.res_w, d.res_h = p.res
    d.sensor = p.sensor
    d.focal, d.hfov = p.focal[0], p.hfov[0]
    d.zoom = [*p.focal, *p.hfov]
    d.fov_locked = p.hfov[0] == p.hfov[1]
    d.lens = "ftheta" if p.form in ("fisheye", "pano") else "rect"
    d.ir_m = p.ir
    d.range_m = None
    d.poe_w = POE_W[p.poe_class]
    d.pan_range = 360.0 if p.form == "ptz" else 0.0
    d.heads = {1: [0.0], 2: [-45.0, 45.0], 4: [0.0, 90.0, 180.0, 270.0]}[p.heads]
    if p.form == "fisheye":
        d.tilt, d.tilt_auto = 90.0, False
    else:
        d.tilt_auto = True
    return d


def create(p: Product, x: float, y: float) -> Device:
    return apply(p, catalog.create(p.type_key, x, y))


def set_focal(d: Device, focal: float) -> None:
    """Brennweite setzen, der Winkel folgt der Datenblattkurve oder dem Sensor."""
    if d.zoom:
        d.focal = min(max(focal, d.zoom[0]), d.zoom[1])
        d.hfov = round(optics.zoom_hfov(d.focal, *d.zoom), 1)
    else:
        d.focal = focal
        if not d.fov_locked:
            d.hfov = round(optics.hfov_from_focal(focal, optics.SENSORS.get(d.sensor, 5.6)), 1)


def set_hfov(d: Device, hfov: float) -> None:
    if d.zoom:
        d.hfov = round(min(max(hfov, d.zoom[3]), d.zoom[2]), 1)
        d.focal = round(optics.zoom_focal(d.hfov, *d.zoom), 2)
    else:
        d.hfov = round(hfov, 1)
        if not d.fov_locked and hfov < 170:
            d.focal = round(optics.focal_from_hfov(hfov, optics.SENSORS.get(d.sensor, 5.6)), 2)
