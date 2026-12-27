"""Was ein Modell laut Datenblatt kann und welche Einstellungen dadurch gesperrt oder begrenzt sind.

Fehlt eine Angabe oder ist sie nicht eindeutig, wird nichts gesperrt. Werte in vorhandenen Projekten ändert nur `conform`.
"""
from __future__ import annotations

from . import optics, products
from .model import Device
from .products import Product

MOUNTS = {"": "Nicht festgelegt", "decke": "Decke oder Ausleger", "wand": "Wand"}


def _g(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",").replace("-", "−")


def tilt_for(p: Product, mount: str) -> tuple[float, float] | None:
    """Mögliche Neigung in BuildWatch-Grad: 0 waagerecht, 90 senkrecht nach unten. None = nicht bekannt."""
    s = p.spec
    if s.tilt_ref == "fest":
        return 90.0, 90.0
    if not s.tilt:
        return None
    if s.tilt_ref == "unten":
        return s.tilt
    if s.tilt_ref == "lot":
        most = max(abs(v) for v in s.tilt)  # die Kuppel lässt sich drehen, daher zählt der größere Weg nach jeder Seite
        return {"decke": (90 - most, 90.0), "wand": (-most, most)}.get(mount)
    return None


def tilt(d: Device) -> tuple[float, float] | None:
    p = products.find(d.product)
    return tilt_for(p, d.mounting) if p else None


def pan_max(p: Product) -> float:
    """Schwenkbereich im Betrieb. Nur PTZ-Kameras schwenken von selbst."""
    return p.spec.pan_range if p.form == "ptz" else 0.0


def locks(d: Device) -> dict[str, str]:
    """Feld -> Grund, warum es an diesem Modell nichts einzustellen gibt."""
    p = products.find(d.product)
    if not p:
        return {}
    out = {k: "Steht durch das Modell fest" for k in ("sensor", "lens", "fov_locked")}
    if p.focal[0] == p.focal[1]:
        out |= dict.fromkeys(("focal", "hfov"), "Festbrennweite: Zoom und Öffnungswinkel sind nicht verstellbar")
    if p.form != "ptz":
        out["pan_range"] = "Kein Schwenkantrieb für den Betrieb"
    if p.spec.tilt_ref == "fest":
        out |= dict.fromkeys(("tilt", "tilt_auto"), "Fisheye: blickt fest senkrecht zur Montagefläche")
    if p.spec.tilt_ref != "lot":
        out["mounting"] = "Ändert bei diesem Modell den Neigebereich nicht oder das Datenblatt nennt ihn nicht"
    if p.ir == 0:
        out["ir_m"] = "Keine IR-Beleuchtung eingebaut"
    if not p.spec.audio:
        out["audio"] = "Weder Mikrofon noch Audioeingang"
    return out


ZOOMS = {"betrieb": ("optisch, per Motor", "im laufenden Betrieb"), "fern": ("optisch, per Motor", "beim Einrichten aus der Ferne"),
         "hand": ("optisch, am Objektiv", "von Hand bei der Montage"), "fest": ("kein optischer Zoom", "Festbrennweite"),
         "?": ("optisch", "Datenblatt nennt für dieses Objektiv kein eindeutiges Verfahren")}


def _span(lo: float, hi: float) -> str:
    return f"{_g(lo)}° bis {_g(hi)}°"


def abilities(p: Product) -> list[tuple[str, str, str]]:
    """Was sich bewegen lässt: (Achse, Bereich, wie). Für Datenblatt und Dokumente."""
    s, ptz = p.spec, p.form == "ptz"
    remote = p.traits.remote != "-"
    how = "per Motor im laufenden Betrieb" if ptz else "per Motor aus der Ferne" if remote else "von Hand bei der Montage"
    none = "keine Angabe im Datenblatt"
    zoom, when = ZOOMS[s.zoom]
    if s.zoom != "fest":
        zoom = f"{_g(round(p.focal[1] / p.focal[0], 1))}-fach {zoom}"
    out = [("Zoom", zoom, when)]
    if s.tilt_ref == "fest":
        return out + [("Schwenken", "fest", "rundum im Bild, digital"), ("Neigen", "fest", "blickt senkrecht zur Montagefläche"), ("Drehen", "±180°", "nur digital im Bild")]
    out.append(("Schwenken", "360° endlos" if s.endless else f"±{_g(s.pan)}°" if s.pan else none, how if s.endless or s.pan else ""))
    if not s.tilt:
        out.append(("Neigen", none, ""))
    elif s.tilt_ref == "unten":
        out.append(("Neigen", _span(*s.tilt) + " (0° waagerecht, 90° senkrecht nach unten)", how))
    elif s.tilt_ref == "lot":
        out.append(("Neigen, Decke", _span(*tilt_for(p, "decke")) + " (0° waagerecht, 90° senkrecht nach unten)", how))
        out.append(("Neigen, Wand", _span(*tilt_for(p, "wand")), how))
    elif s.tilt_ref == "gehaeuse":
        out.append(("Neigen", _span(*s.tilt) + ", bezogen auf das Gehäuse", how))
    else:
        out.append(("Neigen", _span(*s.tilt) + ", Nullpunkt im Datenblatt nicht genannt", how))
    out.append(("Drehen", s.roll.replace("..", "° bis ").replace("-", "−") + "°" if s.roll != "-" else none, how if s.roll != "-" else ""))
    return out


def tilt_stops(d: Device, now: float, reach: float, target_h: float) -> bool:
    """Endet die Sicht nur deshalb bei `reach`, weil sich das Modell nicht flacher neigen lässt?"""
    lim = tilt(d)
    if not lim or not d.tilt_auto or now > lim[0] + 0.05:
        return False
    seen = optics.vertical_limits(d.height, target_h, now, optics.device_vfov(d))
    return bool(seen) and seen[1] <= reach + 0.1


def resolution_ok(p: Product, w: int, h: int) -> bool:
    """Kleinere Auflösungen nur im selben Seitenverhältnis: Andere Formate schneiden das Bild zu und ändern den Winkel."""
    return (w, h) == p.res or w <= p.res[0] and h <= p.res[1] and abs(w / h / (p.res[0] / p.res[1]) - 1) < 0.03


def deviations(d: Device) -> list[str]:
    """Gespeicherte Werte, die das Modell laut Datenblatt nicht kann."""
    p = products.find(d.product)
    if not p:
        return []
    out = []
    if not resolution_ok(p, d.res_w, d.res_h):
        out.append(f"Auflösung {d.res_w} × {d.res_h}, möglich {p.res[0]} × {p.res[1]}")
    wide, tele = p.hfov
    if not tele - 0.06 <= d.hfov <= wide + 0.06:
        out.append(f"Öffnungswinkel {_g(d.hfov)}°, möglich {_g(wide)}°" + (f" bis {_g(tele)}°" if tele != wide else ""))
    elif d.zoom != [*p.focal, *p.hfov]:
        out.append("Zoombereich des Objektivs")
    if d.sensor != p.sensor or d.lens != products.lens(p):
        out.append("Sensor oder Objektiv")
    if d.pan_range > pan_max(p):
        out.append(f"Schwenkbereich {_g(d.pan_range)}°, möglich {_g(pan_max(p))}°" if pan_max(p) else "Schwenkbereich, das Modell hat keinen Schwenkantrieb")
    lim = tilt_for(p, d.mounting)
    if lim and not d.tilt_auto and not lim[0] <= d.tilt <= lim[1]:
        out.append(f"Neigung {_g(d.tilt)}°, möglich {_g(lim[0])}° bis {_g(lim[1])}°" if lim[0] != lim[1] else f"Neigung {_g(d.tilt)}°, das Modell blickt fest senkrecht")
    if p.ir == 0 and d.ir_m:
        out.append("IR-Reichweite, das Modell hat keine IR-Beleuchtung")
    if d.audio and not p.spec.audio:
        out.append("Tonaufnahme, das Modell hat keinen Ton")
    if p.spec.fps and d.fps > p.spec.fps:
        out.append(f"Bildrate {d.fps} B/s, möglich {p.spec.fps}")
    return out


def clamp(d: Device) -> None:
    """Einzelwerte in den Bereich des Modells holen."""
    p = products.find(d.product)
    if not p:
        return
    if lim := tilt_for(p, d.mounting):
        d.tilt = min(max(d.tilt, lim[0]), lim[1])
    d.pan_range = min(d.pan_range, pan_max(p))
    if p.spec.fps:
        d.fps = min(d.fps, p.spec.fps)


def outdated(d: Device) -> bool:
    """Gerät aus einem Projekt ohne Angaben aus dem Datenblatt: senkrechter Winkel nur geschätzt oder Montage offen."""
    p = products.find(d.product)
    return bool(p) and (d.vzoom != p.spec.vzoom or p.spec.tilt_ref == "lot" and not d.mounting)


def conform(d: Device) -> None:
    """Technische Werte an das Datenblatt anpassen. Winkel und Neigung bleiben, soweit das Modell sie kann."""
    p = products.find(d.product)
    if not p:
        return
    hfov, res, pan, ir, auto, tilt_ = d.hfov, (d.res_w, d.res_h), d.pan_range, d.ir_m, d.tilt_auto, d.tilt
    range_m, poe = d.range_m, d.poe_w
    products.apply(p, d)
    products.set_hfov(d, hfov)
    if resolution_ok(p, *res):
        d.res_w, d.res_h = res
    if p.form == "ptz" and pan:
        d.pan_range = pan
    if p.ir != 0:
        d.ir_m = ir
    d.range_m, d.poe_w = range_m, poe
    if p.spec.tilt_ref != "fest":
        d.tilt_auto, d.tilt = auto, tilt_
    clamp(d)
