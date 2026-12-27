"""Optik: Öffnungswinkel, Pixeldichte und Entfernungsgrenzen.

Zwei Objektivmodelle:
  rect    verzeichnungsfreies Objektiv, übliche Planungsformel  Breite = 2·d·tan(HFOV/2)
  ftheta  Fisheye/Panorama, gleich viele Pixel je Grad
Oberhalb von 130° ist die Formel für `rect` nicht mehr sinnvoll, dann gilt immer `ftheta`.
"""
from __future__ import annotations

import math

RECT_MAX = 130.0

SENSORS = {  # Bezeichnung -> aktive Breite in mm (16:9)
    '1/3"': 4.80,
    '1/2.9"': 5.20,
    '1/2.8"': 5.60,
    '1/2.7"': 5.37,
    '1/2.5"': 5.76,
    '1/2.3"': 6.20,
    '1/2"': 6.40,
    '1/1.8"': 7.68,
    '1/1.7"': 7.60,
    '1/1.6"': 8.10,
    '1/1.2"': 11.14,
    '4/3"': 17.30,
}


def effective_lens(lens: str, hfov: float) -> str:
    return "ftheta" if lens == "ftheta" or hfov > RECT_MAX else "rect"


def hfov_from_focal(focal_mm: float, sensor_w_mm: float) -> float:
    return math.degrees(2 * math.atan(sensor_w_mm / (2 * max(focal_mm, 0.1))))


def focal_from_hfov(hfov: float, sensor_w_mm: float) -> float:
    return sensor_w_mm / (2 * math.tan(math.radians(min(max(hfov, 0.5), 170) / 2)))


def zoom_hfov(focal: float, f_min: float, f_max: float, wide: float, tele: float) -> float:
    """Winkel eines Zoomobjektivs zwischen den beiden Datenblattwerten.

    Die wirksame Sensorbreite 2·f·tan(w/2) ändert sich durch Verzeichnung, dazwischen gleitend.
    """
    if f_max <= f_min:
        return wide
    a, b = (2 * f * math.tan(math.radians(w) / 2) for f, w in ((f_min, wide), (f_max, tele)))
    t = math.log(min(max(focal, f_min), f_max) / f_min) / math.log(f_max / f_min)
    return math.degrees(2 * math.atan((a * (b / a) ** t) / (2 * min(max(focal, f_min), f_max))))


def zoom_focal(hfov: float, f_min: float, f_max: float, wide: float, tele: float) -> float:
    lo, hi = f_min, f_max
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if zoom_hfov(mid, f_min, f_max, wide, tele) > hfov else (lo, mid)
    return (lo + hi) / 2


def _pixels_per_unit(res_w: float, hfov: float, lens: str) -> float:
    """Pixel je Meter in 1 m Abstand."""
    if hfov >= 360:  # Deckenkamera: der Bildkreis zeigt 180° von Rand zu Rand
        hfov = 180.0
    if effective_lens(lens, hfov) == "ftheta":
        return res_w / math.radians(hfov)
    return res_w / (2 * math.tan(math.radians(hfov) / 2))


def density(res_w: float, hfov: float, dist_m: float, lens: str = "rect") -> float:
    return _pixels_per_unit(res_w, hfov, lens) / max(dist_m, 1e-6)


def distance_for(px_per_m: float, res_w: float, hfov: float, lens: str = "rect") -> float:
    return _pixels_per_unit(res_w, hfov, lens) / px_per_m


def vfov(hfov: float, res_w: float, res_h: float, lens: str = "rect") -> float:
    """Senkrechter Bildwinkel. Datenblätter folgen dem Seitenverhältnis fast genau, auch im Weitwinkel."""
    return min(hfov * res_h / res_w, 180.0)


def device_vfov(d) -> float:
    """Senkrechter Bildwinkel eines Geräts bei der eingestellten Brennweite, wenn möglich nach Datenblatt."""
    if not d.vzoom or not d.zoom:
        return vfov(d.hfov, d.res_w, d.res_h, d.lens)
    f0, f1, wide, tele = d.zoom
    if f1 <= f0 or d.hfov >= wide:
        return min(d.vzoom[0], 180.0)
    return zoom_hfov(zoom_focal(max(d.hfov, tele), *d.zoom), f0, f1, *d.vzoom)


def vertical_limits(h: float, t: float, tilt: float, vfov_deg: float) -> tuple[float, float] | None:
    """Waagerechte Entfernungen, in denen ein Ziel der Höhe t im Bild liegt.

    h Kamerahöhe, tilt Neigung nach unten in Grad. None, wenn es nie im Bild liegt.
    """
    dh = h - t
    lo, hi = tilt - vfov_deg / 2, tilt + vfov_deg / 2  # Blickwinkel nach unten
    if abs(dh) < 1e-9:
        return (0.0, math.inf) if lo <= 0 <= hi else None
    if dh < 0:  # Ziel über der Kamera: an der Waagerechten spiegeln
        dh, lo, hi = -dh, -hi, -lo
    if hi <= 0 or lo >= 90:
        return None
    near = 0.0 if hi >= 90 else dh / math.tan(math.radians(hi))
    far = math.inf if lo <= 0 else dh / math.tan(math.radians(lo))
    return near, far


def auto_tilt(h: float, t: float, vfov_deg: float, reach: float) -> float:
    """Neigung, bei der die obere Bildkante in Entfernung `reach` genau auf Höhe t liegt."""
    if h <= t:
        return 0.0
    return min(90.0, math.degrees(math.atan((h - t) / max(reach, 0.1))) + vfov_deg / 2)
