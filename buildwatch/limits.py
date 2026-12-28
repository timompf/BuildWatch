"""Was ein Modell laut Datenblatt kann und welche Einstellungen dadurch gesperrt oder begrenzt sind.

Fehlt eine Angabe oder ist sie nicht eindeutig, wird nichts gesperrt. Werte in vorhandenen Projekten ändert nur `conform`.
"""
from __future__ import annotations

import math
from dataclasses import replace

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
    if s.tilt_ref in ("unten", "minus"):  # über die Senkrechte hinaus blickt der Sensor zur Gegenseite, das ist hier eine andere Richtung
        lo, hi = sorted(abs(v) for v in s.tilt) if s.tilt_ref == "minus" else s.tilt
        return lo, min(hi, 90.0)
    if s.tilt_ref == "lot":
        most = max(abs(v) for v in s.tilt)  # die Kuppel lässt sich drehen, daher zählt der größere Weg nach jeder Seite
        return {"decke": (90 - most, 90.0), "wand": (-most, most)}.get(mount)
    return None


def tilt(d: Device) -> tuple[float, float] | None:
    """Neigebereich, bei mehreren Sensoren der, den alle in ihrer jetzigen Richtung können."""
    p = products.find(d.product)
    lim = tilt_for(p, d.mounting) if p else None
    if lim and p.heads > 1 and _cone(p, d.mounting):  # je weiter zur Seite, desto weniger bleibt nach oben und unten
        k = math.cos(math.radians(lim[1])) / max(math.cos(math.radians(max(abs(_half(a)) for a in d.heads))), 1e-9)
        most = math.degrees(math.acos(k)) if k < 1 else 0.0
        return -most, most
    return lim


def _half(a: float) -> float:
    """Winkel von -180 bis 180°."""
    return (a + 180) % 360 - 180


def _cone(p: Product, mount: str) -> bool:
    """An der Wand kippen Kuppelsensoren aus der Senkrechten zur Wand. Zur Seite und nach unten teilen sie sich denselben Weg."""
    return p.spec.tilt_ref == "lot" and mount == "wand"


def turn(d: Device, i: int) -> tuple[float, float, float] | None:
    """Mögliche Blickrichtung des Sensors `i`, bezogen auf das Gehäuse: (Mitte, von, bis). None = jede oder nicht bekannt."""
    p = products.find(d.product)
    if not p or p.heads < 2 or len(d.heads) != p.heads:
        return None
    if _cone(p, d.mounting) and p.spec.tilt:
        most = max(abs(v) for v in p.spec.tilt)
        return 0.0, -most, most
    # Kuppelsensoren kippen nach beiden Seiten, ab ±90° Schwenken erreichen sie so jede Richtung
    if p.spec.pan is None or p.spec.pan >= 180 or p.spec.tilt_ref == "lot" and p.spec.pan >= 90:
        return None
    lo, hi = -p.spec.pan, p.spec.pan
    if p.rail:
        before, after = (_half(p.home[k] - p.home[i]) + _half(d.heads[k] - p.home[k]) for k in (i - 1, (i + 1) % p.heads))
        if max(lo, before) <= min(hi, after):
            lo, hi = max(lo, before), min(hi, after)
    return p.home[i], lo, hi


def turned(d: Device, i: int, off: float) -> float:
    """Nächste mögliche Blickrichtung zu `off`, beides bezogen auf das Gehäuse."""
    if not (lim := turn(d, i)):
        return round(off % 360, 1)
    return round((lim[0] + min(max(_half(off - lim[0]), lim[1]), lim[2])) % 360, 1)


def _in_order(p: Product, heads: list[float]) -> list[float]:
    """Richtungen auf der Schiene, notfalls so verschoben, dass kein Kopf am anderen vorbei ist."""
    at = [h + min(max(_half(a - h), -p.spec.pan), p.spec.pan) for a, h in zip(heads, p.home)]
    for i in range(1, len(at)):
        at[i] = max(at[i], at[i - 1])
    return [round(min(a, at[0] + 360) % 360, 1) for a in at]


def _alone(d: Device, i: int) -> Device:
    return replace(d, heads=[d.heads[i]], head_hfov=[], head_tilt=[])


SOLO = {"bearing": ("richtung", "Richtung"), "hfov": ("zoom", "Zoom"), "focal": ("zoom", "Zoom"), "tilt": ("neigung", "Neigung"), "tilt_auto": ("neigung", "Neigung")}


def head_locks(d: Device) -> dict[str, str]:
    """Wie `locks`, für einen einzelnen Sensor."""
    p = products.find(d.product)
    return {k: f"{name}: bei diesem Modell nur für alle Sensoren gemeinsam" for k, (what, name) in SOLO.items() if p and what not in p.solo}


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
    if p.heads > 1:
        names = [n for k, n in (("richtung", "Richtung"), ("neigung", "Neigung"), ("zoom", "Zoom")) if k in p.solo]
        out.append((f"{p.heads} Sensoren", "einzeln einstellbar: " + ", ".join(names) if names else "nur gemeinsam einstellbar", how if names else ""))
    if s.tilt_ref == "fest":
        return out + [("Schwenken", "fest", "rundum im Bild, digital"), ("Neigen", "fest", "blickt senkrecht zur Montagefläche"), ("Drehen", "±180°", "nur digital im Bild")]
    out.append(("Schwenken", "360° endlos" if s.endless else f"±{_g(s.pan)}°" if s.pan else none, how if s.endless or s.pan else ""))
    if not s.tilt:
        out.append(("Neigen", none, ""))
    elif s.tilt_ref in ("unten", "minus"):
        out.append(("Neigen", _span(*sorted(abs(v) for v in s.tilt) if s.tilt_ref == "minus" else s.tilt) + " (0° waagerecht, 90° senkrecht nach unten)", how))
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
    if len(d.heads) > 1:
        out += _head_deviations(p, d)
    elif lim and not d.tilt_auto and not lim[0] <= d.tilt <= lim[1]:
        out.append(f"Neigung {_g(d.tilt)}°, möglich {_g(lim[0])}° bis {_g(lim[1])}°" if lim[0] != lim[1] else f"Neigung {_g(d.tilt)}°, das Modell blickt fest senkrecht")
    if p.ir == 0 and d.ir_m:
        out.append("IR-Reichweite, das Modell hat keine IR-Beleuchtung")
    if d.audio and not p.spec.audio:
        out.append("Tonaufnahme, das Modell hat keinen Ton")
    if p.spec.fps and d.fps > p.spec.fps:
        out.append(f"Bildrate {d.fps} B/s, möglich {p.spec.fps}")
    return out


def _head_deviations(p: Product, d: Device) -> list[str]:
    out = []
    if len(d.heads) != p.heads:
        return [f"{len(d.heads)} Sensoren, möglich {p.heads}"]
    for i, off in enumerate(d.heads):
        name = f"Sensor {i + 1}: "
        if abs(_half(turned(d, i, off) - off)) > 0.06:
            mid, lo, hi = turn(d, i)
            out.append(f"{name}Richtung {_g(round(_half(off - mid), 1))}° aus der Grundrichtung, möglich {_g(lo)}° bis {_g(hi)}°")
        if d.head_hfov and not p.hfov[1] - 0.06 <= d.head_hfov[i] <= p.hfov[0] + 0.06:
            out.append(f"{name}Öffnungswinkel {_g(d.head_hfov[i])}°, möglich {_g(p.hfov[0])}° bis {_g(p.hfov[1])}°")
        now, lim = d.head_tilt[i] if d.head_tilt else None if d.tilt_auto else d.tilt, tilt(_alone(d, i))
        if lim and now is not None and not lim[0] - 0.06 <= now <= lim[1] + 0.06:
            out.append(f"{name}Neigung {_g(now)}°, möglich {_g(lim[0])}° bis {_g(lim[1])}°" + (" in dieser Richtung" if _cone(p, d.mounting) else ""))
    if p.rail and not out and any(abs(_half(a - b)) > 0.06 for a, b in zip(d.heads, _in_order(p, d.heads))):
        out.append("Sensoren in dieser Reihenfolge, die Köpfe kommen auf ihrer Schiene nicht aneinander vorbei")
    if d.head_hfov and "zoom" not in p.solo or d.head_tilt and "neigung" not in p.solo:
        out.append("Zoom und Neigung sind nur für alle Sensoren gemeinsam einstellbar")
    return out


def clamp(d: Device) -> None:
    """Einzelwerte in den Bereich des Modells holen."""
    p = products.find(d.product)
    if not p:
        return
    if len(d.heads) > 1 and len(d.heads) == p.heads:
        fit = _in_order(p, d.heads) if p.rail else [turned(d, i, a) for i, a in enumerate(d.heads)]
        d.heads = [b if abs(_half(a - b)) > 0.06 else a for a, b in zip(d.heads, fit)]
        d.head_hfov = [min(max(v, p.hfov[1]), p.hfov[0]) for v in d.head_hfov] if "zoom" in p.solo else []
        if "neigung" not in p.solo:
            d.head_tilt = []
        spans = [tilt(_alone(d, i)) for i in range(len(d.heads))]
        d.head_tilt = [v if v is None or not lim else min(max(v, lim[0]), lim[1]) for v, lim in zip(d.head_tilt, spans)]
    if lim := tilt(d):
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
    heads = (d.heads, d.head_hfov, d.head_tilt) if len(d.heads) == p.heads else None
    products.apply(p, d)
    products.set_hfov(d, hfov)
    if heads:
        d.heads, d.head_hfov, d.head_tilt = heads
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
