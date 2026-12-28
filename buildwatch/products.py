"""Herstellerkatalog. Weitere Hersteller kommen als zusätzliche Datei im gleichen Format dazu."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from . import catalog, optics
from .model import Device, Settings

DATA = Path(__file__).parent / "data"
FILES = {"Axis": "axis.txt"}
TRAIT_FILES = {"Axis": "axis-merkmale.txt"}
SPEC_FILES = {"Axis": "axis-datenblatt.txt"}
HEAD_FILES = {"Axis": "axis-sensoren.txt"}
FORMS = {"dome": "Dome", "bullet": "Bullet", "box": "Box", "ptz": "PTZ", "fisheye": "360° Fisheye",
         "pano": "180° Panorama", "multi": "Mehrfachsensor", "modular": "Modular"}
_TYPE = {"dome": "cam_dome", "bullet": "cam_bullet", "box": "cam_bullet", "ptz": "cam_ptz", "fisheye": "cam_fisheye",
         "pano": "cam_pano", "multi": "cam_multi", "modular": "cam_bullet"}
# Filter zu einer im Plan nur grob gesetzten Kameraart, im Format der gespeicherten Filter.
# Nicht aus _TYPE abgeleitet: Dort zählen auch Box und Modular als Bullet. Türstationen hat der Katalog nicht.
SUGGEST = {"cam_bullet": {"forms": ["bullet"]}, "cam_dome": {"forms": ["dome"]}, "cam_ptz": {"forms": ["ptz"]},
           "cam_fisheye": {"forms": ["fisheye"]}, "cam_pano": {"forms": ["pano"]}, "cam_multi": {"forms": ["multi"]},
           "cam_tele": {"chips": ["tele"]}}
# Produktlinien, wie Axis sie im „Product naming structure guide“ beschreibt:
# https://www.axis.com/dam/public/permalink/203732/product-naming-structure--guide-en-US_203732.pdf
LINES = {"M": ("Günstig und einfach", "Affordable, intuitive video products"),
         "P": ("Vielseitig und fortschrittlich", "Versatile and advanced video products"),
         "Q": ("Höchste Ansprüche, kritische Anlagen", "Most advanced video products for mission-critical systems"),
         "V": ("Live-Übertragung für Profis", "Live-streaming cameras for professional use")}
# Höchste Leistung am Gerät je PoE-Klasse nach IEEE 802.3
POE_W = {0: 0.0, 1: 3.84, 2: 6.49, 3: 12.95, 4: 25.5, 5: 40.0, 6: 51.0, 7: 62.0, 8: 71.3}


@dataclass(frozen=True)
class Traits:
    """Merkmale, die den Sichtbereich nicht ändern, aber bei der Auswahl zählen."""
    remote: str = "-"  # Ausrichten aus der Ferne: ptrz, ptr (ohne Zoom), pt, -
    motor_zoom: bool = False
    mic: str = "-"  # ja, optional (eigene Variante), akustik (nur Akustiksensor), -
    ik: int = 0
    ip: tuple[str, ...] = ()
    temp: tuple[int, int] | None = None
    flags: frozenset[str] = frozenset()  # kennzeichen, radar, weisslicht, edelstahl, fahrzeug, eis, ki


@dataclass(frozen=True)
class Spec:
    """Einstellmöglichkeiten laut Datenblatt. Bedeutung der Kürzel: Kopf von axis-datenblatt.txt."""
    vfov: tuple[float, float] | None = None  # senkrecht, weit und tele
    zoom: str = "?"  # betrieb, fern, hand, fest, ?
    pan: float | None = None  # ± Grad, 180 und endlos sind alles
    endless: bool = False
    tilt: tuple[float, float] | None = None  # Werte des Datenblatts
    tilt_ref: str = "-"
    roll: str = "-"
    speed: tuple[int, int] | None = None  # Schwenken, Neigen in °/s
    fps: int = 0
    codecs: tuple[str, ...] = ()
    audio: bool = True
    corridor: bool = False
    max_w: float | None = None
    focus_m: float | None = None
    weight_g: int | None = None

    @property
    def pan_range(self) -> float:
        return 360.0 if self.endless or self.pan is None else min(2 * self.pan, 360.0)

    @property
    def vzoom(self) -> list | None:
        return [*self.vfov] if self.vfov else None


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
    traits: Traits = Traits()
    spec: Spec = Spec()
    solo: frozenset[str] = frozenset()  # je Sensor einzeln einstellbar: zoom, richtung, neigung
    home: tuple[float, ...] = (0.0,)  # Grundrichtung je Sensor, bezogen auf das Gehäuse
    rail: bool = False  # Köpfe auf gemeinsamer Schiene, sie kommen nicht aneinander vorbei

    @property
    def megapixels(self) -> int:
        return round(self.res[0] * self.res[1] / 1e6)

    @property
    def name(self) -> str:
        return f"{self.maker} {self.model}" + (f" {self.variant}" if self.variant else "")

    @property
    def line(self) -> str:
        """Produktlinie, der erste Buchstabe des Modells."""
        return self.model[0]

    @property
    def url(self) -> str:
        """Produktseite mit dem Datenblatt des Herstellers, am 27.12.2026 für jedes Modell geprüft."""
        return f"https://www.axis.com/de-de/products/axis-{self.model.lower().replace(' ', '-')}"

    @property
    def series(self) -> str:
        """Serie nach Axis: Linie und zwei Ziffern, etwa P32."""
        return self.model[:3]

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
def _traits(maker: str) -> dict[tuple[str, str], Traits]:
    out = {}
    for line in (DATA / TRAIT_FILES[maker]).read_text("utf-8").splitlines():
        if line and not line.startswith("#"):
            model, variant, remote, zoom, mic, ik, ip, lo, hi, flags = line.split("|")
            out[model, variant] = Traits(remote, zoom == "ja", mic, int(ik[2:]) if ik != "-" else 0,
                                         tuple(ip.split(",")) if ip != "-" else (), (int(lo), int(hi)),
                                         frozenset(flags.split(",")) - {"-"})
    return out


@cache
def _specs(maker: str) -> dict[tuple[str, str], Spec]:
    out = {}
    opt = lambda text, kind: None if text == "-" else kind(text)
    pair = lambda text: tuple(float(x) for x in text.split(".."))
    for line in (DATA / SPEC_FILES[maker]).read_text("utf-8").splitlines():
        if line and not line.startswith("#"):
            model, variant, vfov, zoom, pan, tilt, ref, roll, speed, fps, codecs, audio, corridor, watt, focus, weight = line.split("|")
            out[model, variant] = Spec(opt(vfov, _span), zoom, None if pan in ("-", "endlos") else float(pan), pan == "endlos",
                                       opt(tilt, pair), ref, roll, opt(speed, lambda s: tuple(int(x) for x in s.split("/"))), int(fps),
                                       tuple(codecs.split(",")), audio == "ja", corridor == "ja", opt(watt, float), opt(focus, float), opt(weight, int))
    return out


@cache
def _heads(maker: str) -> dict[str, tuple[frozenset[str], tuple[float, ...], bool]]:
    out = {}
    for line in (DATA / HEAD_FILES[maker]).read_text("utf-8").splitlines():
        if line and not line.startswith("#"):
            model, solo, home, guide = line.split("|")
            out[model] = frozenset(solo.split(",")) - {"-"}, tuple(float(x) for x in home.split(",")), guide == "schiene"
    return out


@cache
def all_products() -> tuple[Product, ...]:
    out = []
    for maker, file in FILES.items():
        traits, specs, single = _traits(maker), _specs(maker), _heads(maker)
        for line in (DATA / file).read_text("utf-8").splitlines():
            if not line or line.startswith("#"):
                continue
            form, model, variant, res, sensor, focal, hfov, ir, poe, heads = line.split("|")
            w, h = res.split("x")
            out.append(Product(maker, form, model, variant, (int(w), int(h)), sensor, _span(focal), _span(hfov),
                               None if ir == "?" else 0.0 if ir == "-" else float(ir), int(poe), int(heads),
                               traits.get((model, variant)) or traits.get((model, "")) or Traits(),
                               specs.get((model, variant), Spec()),
                               *single.get(model, (frozenset(), tuple(i * 360 / int(heads) for i in range(int(heads))), False))))
    return tuple(out)


@cache
def _by_name() -> dict[str, Product]:
    return {p.name: p for p in all_products()}


def find(name: str) -> Product | None:
    return _by_name().get(name)


def planned_type(devices: list[Device]) -> str:
    """Gemeinsame Kameraart, solange für keines der Geräte ein Katalogmodell gewählt ist, sonst leer."""
    kinds = {d.type for d in devices}
    if len(kinds) != 1 or any(find(d.product) for d in devices):
        return ""
    key = kinds.pop()
    return key if catalog.get(key).coverage == "camera" else ""


_WORDS = {
    "dome": "kuppel domekamera",
    "bullet": "bulletkamera röhre",
    "box": "boxkamera gehäuse kastenkamera",
    "ptz": "schwenkbar schwenkkamera schwenken neigen speeddome",
    "fisheye": "fischauge fisheye rundum rundumsicht deckenkamera",
    "pano": "panoramakamera panorama",
    "multi": "multisensor mehrfachkamera mehrere sensoren",
    "modular": "verdeckt versteckt einbau sensoreinheit",
}


_FLAG_WORDS = {
    "kennzeichen": "kennzeichen kennzeichenerkennung nummernschild lpr anpr",
    "radar": "radar radarfusion", "weisslicht": "weisslicht weißlichtled", "edelstahl": "edelstahl v4a korrosionsschutz",
    "fahrzeug": "fahrzeug fahrzeugkamera bus bahn mobil en50155", "eis": "bildstabilisierung eis stabilisierung",
    "ki": "ki dlpu objekterkennung",
}


def _norm(text: str) -> str:
    """Schreibweisen angleichen: Groß- und Kleinschreibung, Umlaute, ß, Bindestriche."""
    text = text.lower().replace("-", "").replace("ß", "ss").replace("×", "x")
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue")):
        text = text.replace(a, b)
    return text


@cache
def keywords(p: Product) -> frozenset[str]:
    """Schlagwörter aus den technischen Daten, nach denen neben dem Namen gesucht werden kann."""
    w, h = p.res
    wide, tele = p.hfov
    k = _WORDS[p.form] + f" {p.line}serie {p.line}linie {p.series}serie" + (" guenstig" if p.line == "M" else "") + f" {p.megapixels}mp {w}x{h} poe poe{p.poe_class} klasse{p.poe_class}"
    if (w, h) == (3840, 2160):
        k += " 4k uhd ultrahd 2160p"
    if (w, h) == (1920, 1080):
        k += " fullhd fhd hd 1080p"
    k += " ohneir" if p.ir == 0 else " ir irled infrarot nacht nachtsicht beleuchtung"
    k += " aussen aussenkamera aussenbereich outdoor wetterfest" if p.outdoor else " innen innenkamera innenbereich indoor"
    t = p.traits
    if t.ik >= 10 or re.search(r"-[A-Z]*V[A-Z]*\b", p.model):  # V im Zusatz: schlagfestes Gehäuse
        k += " vandalismus vandalismusschutz schlagfest"
    if wide >= 100:
        k += " weitwinkel"
    if tele <= 35:
        k += " tele teleobjektiv"
    k += " festbrennweite" if wide == tele else " zoom varifokal"
    k += "".join(f" ik{n:02d}" for n in range(8, t.ik + 1)) + "".join(" " + i for i in t.ip)
    k += {"ptrz": " ptrz ptr fernausrichtung", "ptr": " ptrz ptr fernausrichtung", "pt": " fernausrichtung"}.get(t.remote, "")
    k += " motorzoom" if t.motor_zoom or p.form == "ptz" else ""
    k += {"ja": " mikrofon ton audio", "optional": " mikrofon ton audio ohnemikrofon", "akustik": " akustiksensor audioanalyse",
          "-": " ohnemikrofon"}[t.mic]
    if t.temp and t.temp[0] <= -40:
        k += " frost frostfest winterfest kälte"
    k += "".join(" " + _FLAG_WORDS[f] for f in sorted(t.flags))
    if p.heads > 1:
        k += f" {p.heads}fach {p.heads}sensoren"
    return frozenset(_norm(k).split())


@cache
def _title(p: Product) -> str:
    return _norm(f"{p.name} {FORMS[p.form]}")


def fits(p: Product, w: str) -> bool:
    """Ein normalisiertes Suchwort. Kurze Angaben wie 4k, 8mp oder ir gelten nur als ganzes Wort, sonst träfe 2mp auch 12mp."""
    w = _norm(w)
    return w in _title(p) or any(k == w or len(w) > 3 and k.startswith(w) for k in keywords(p))


def lens(p: Product) -> str:
    return "ftheta" if p.form in ("fisheye", "pano") else "rect"


def reach(p: Product, px_m: float, hfov: float | None = None) -> float:
    """Entfernung am Boden in m, bis zu der das Modell px_m schafft. Ohne Winkel gilt die engste Einstellung.

    Gerechnet mit der Montagehöhe, die BuildWatch beim Einsetzen vorgibt, damit Filter und Plan dasselbe zeigen.
    """
    slant = optics.distance_for(px_m, p.res[0], p.hfov[1] if hfov is None else hfov, lens(p))
    drop = create(p, 0, 0).height - Settings().target_h
    return math.sqrt(max(slant**2 - drop**2, 0.0))


def aim(p: Product, angle: tuple[float, float] = (0, 0), zones: dict[float, float] | None = None) -> float | None:
    """Weitester Bildwinkel, der den Öffnungswinkel (von, bis) und alle Zonen {px/m: m} einhält. None, wenn keiner passt.

    0 heißt beliebig. Alle Zonen gelten bei derselben Einstellung, wie später an der Kamera.
    """
    lo, hi = angle
    if hi and lo > hi:
        lo, hi = hi, lo
    wide, tele = p.hfov
    wide, tele = min(wide, hi or wide), max(tele, lo)
    if tele > wide:
        return None
    ok = lambda a: all(reach(p, px, a) >= m for px, m in (zones or {}).items())
    if ok(wide):
        return wide
    if not ok(tele):
        return None
    a, b = tele, wide  # a passt, b nicht
    for _ in range(30):
        mid = (a + b) / 2
        a, b = (mid, b) if ok(mid) else (a, mid)
    return max(int(a * 10) / 10, tele)  # auf die sichere Seite runden


def search(text: str, min_mp: int = 0, min_ir: float = 0, max_poe: int = 0, angle: tuple[float, float] = (0, 0),
           zones: dict[float, float] | None = None) -> list[Product]:
    """Alle Wörter müssen passen: als Teil von Modell und Bauform oder als Anfang eines Schlagworts."""
    text = re.sub(r"\b(\d+)\s+(mp|megapixel|mpx?|fach|sensoren)\b", r"\1\2", _norm(text))
    text = re.sub(r"\b([mpqv]\d*)\s+(serie|linie)\b", r"\1\2", text)
    text = re.sub(r"(\d)(megapixel|mpx)\b", r"\1mp", text)
    text = re.sub(r"(\d)\s*x\s*(\d)", r"\1x\2", text)
    text = re.sub(r"\b(ohne|klasse|poe|ik|ip)\s+(ir|mikrofon|\d+k?)\b", r"\1\2", text)
    words = text.replace(",", " ").replace("°", "").split()

    return [p for p in all_products()
            if p.megapixels >= min_mp and (not min_ir or (p.ir or 0) >= min_ir) and (not max_poe or p.poe_class <= max_poe)
            and aim(p, angle, zones) is not None
            and all(fits(p, w) for w in words)]


def apply(p: Product, d: Device) -> Device:
    """Technische Daten übernehmen. Lage, Name, Höhe und Ausrichtung bleiben."""
    d.type = p.type_key
    d.product = p.name
    d.res_w, d.res_h = p.res
    d.sensor = p.sensor
    d.focal, d.hfov = p.focal[0], p.hfov[0]
    d.zoom = [*p.focal, *p.hfov]
    d.vzoom = p.spec.vzoom
    d.fov_locked = p.hfov[0] == p.hfov[1]
    d.lens = lens(p)
    d.ir_m = p.ir
    d.range_m = None
    d.poe_w = POE_W[p.poe_class]
    d.pan_range = p.spec.pan_range if p.form == "ptz" else 0.0
    if p.spec.tilt_ref == "lot":  # Domes hängen meist, an der Wand haben sie einen anderen Neigebereich
        d.mounting = d.mounting or "decke"
    else:
        d.mounting = ""
    d.audio = d.audio and p.spec.audio
    if p.spec.fps:
        d.fps = min(d.fps, p.spec.fps)
    if len(d.heads) != p.heads or "richtung" not in p.solo:  # sonst bleiben die Richtungen der Sensoren
        d.heads = [*p.home]
    d.head_hfov, d.head_tilt = [], []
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
