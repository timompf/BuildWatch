"""Abgleich eines Rekorders mit seinen Kameras: wie viele gehen in welcher Auflösung und Bildrate.

Grenzen des Rekorders und Bildraten der Kameras kommen aus den Datenblättern (hardware.py). Die Datenrate je Kamera nennt
kein Datenblatt, weil sie von der Szene abhängt: Es gilt der Eintrag an der Kamera, sonst der Richtwert aus calc.CODECS.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from . import calc, catalog, hardware, products
from .calc import _num
from .model import Device, Project

CAPS = ((None, "volle Auflösung"), (2688 * 1512, "höchstens 4 MP"), (1920 * 1080, "höchstens 1080p (2 MP)"))
SAME = 1.01  # 2688 × 1520 und 2688 × 1512 gelten beide als 4 MP
RATES = (None, 25, 15, 10)  # None = höchste Bildrate ohne WDR


@dataclass
class Limit:
    name: str
    used: float
    most: float  # 0 = keine Angabe
    unit: str

    @property
    def ok(self) -> bool:
        return not self.most or self.used <= self.most * (1 + 1e-9)


@dataclass
class Step:
    """Eine Qualität, auf alle Kameras angewendet. Kameras, die weniger können, laufen mit ihrem höchsten Wert."""
    res: str
    fps: str
    mbit: float
    tb: float
    fits: bool
    count: int | None  # so viele Kameras dieser Mischung gehen, None = nicht begrenzt
    by: str  # was zuerst begrenzt


@dataclass
class Group:
    """Gleiche Kameras mit gleicher Einstellung."""
    devices: list[Device]
    maker: str  # höchste Qualität laut Datenblatt
    planned: str
    mbit: float  # je Kamera wie geplant
    count: int | None  # so viele gehen wie geplant, wenn nur sie am Rekorder hängen
    top_mbit: float | None  # je Kamera in höchster Qualität mit WDR
    top_count: int | None

    @property
    def name(self) -> str:
        d = self.devices[0]
        return d.product or catalog.get(d.type).label


@dataclass
class Result:
    recorder: Device
    cameras: list[Device]
    assigned: bool  # False = noch keine zugeordnet, gerechnet mit allen ohne Rekorder
    limits: list[Limit] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)  # erste Zeile: wie geplant
    groups: list[Group] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    verdict: str = ""
    live: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _full(d: Device) -> int:
    p = products.find(d.product)
    w, h = p.res if p else (d.res_w, d.res_h)
    return w * h


def _top(d: Device, px: float) -> tuple[float, float] | None:
    r = hardware.rates(d.product)
    return r.at(px) if r else None


def _at(d: Device, cap: int | None, fps: float | None) -> tuple[float, float]:
    """Bildpunkte je Sensor und Bildrate, die die Kamera bei dieser Vorgabe liefert."""
    full = _full(d)
    px = cap if cap and full > cap * SAME else full
    top = _top(d, px)
    if fps is None:
        return px, top[1] if top else d.fps
    return px, min(fps, top[0]) if top else fps


def _factor(d: Device, px: float, fps: float) -> float:
    """Datenrate im Verhältnis zur geplanten: Sie wächst mit Bildpunkten und Bildrate."""
    return px * fps / (d.res_w * d.res_h * d.fps) if d.fps else 1.0


def members(p: Project, rec: Device) -> tuple[list[Device], bool]:
    """Kameras am Rekorder. Ist noch keine zugeordnet, alle ohne Rekorder."""
    cams = [d for d in p.devices() if catalog.is_camera(d)]
    got = [d for d in cams if d.recorder == rec.id]
    return (got, True) if got else ([d for d in cams if not d.recorder and d.rec_mode != "live"], False)


def _count(n: int, limits: list[Limit]) -> tuple[int | None, str]:
    """Wie viele Kameras dieser Mischung in alle Grenzen passen, und welche zuerst erreicht ist."""
    got = [(int(n * x.most / x.used + 1e-6), x.name) for x in limits if x.most and x.used]
    return min(got, key=lambda g: g[0]) if got else (None, "")


def _limits(p: Project, rec: Device, ds: list[Device], factors: list[float]) -> list[Limit]:
    usable = calc.usable_tb(rec.disks, rec.disk_tb, rec.raid)
    return [Limit("Kanäle", sum(len(d.heads) for d in ds), rec.channels, ""),
            Limit("Datenrate", sum(calc.bitrate_mbit(d) * f for d, f in zip(ds, factors)), rec.max_mbit, "Mbit/s"),
            Limit("Speicher", sum(calc.storage_tb(p, d) * f for d, f in zip(ds, factors)), usable, "TB")]


def _step(p: Project, rec: Device, ds: list[Device], res: str, fps: str, factors: list[float]) -> Step:
    lim = _limits(p, rec, ds, factors)
    count, by = _count(len(ds), lim)
    return Step(res, fps, lim[1].used, lim[2].used, all(x.ok for x in lim), count, by)


def _steps(p: Project, rec: Device, ds: list[Device]) -> list[Step]:
    out = [_step(p, rec, ds, "wie geplant", "wie geplant", [1.0] * len(ds))]
    before = None
    for cap, res in CAPS:
        if cap and all(_full(d) <= cap * SAME for d in ds):
            continue  # ändert an keiner Kamera etwas
        for fps in RATES:
            if fps is None and (cap or not any(hardware.rates(d.product) for d in ds)):
                continue
            at = [_at(d, cap, fps) for d in ds]
            if at == before:  # höchste Bildrate und 25 B/s sind bei vielen Modellen dasselbe
                continue
            before = at
            name = f"höchste, {_span([f for _, f in at])} B/s" if fps is None else f"{fps} B/s"
            out.append(_step(p, rec, ds, res, name, [_factor(d, *v) for d, v in zip(ds, at)]))
    return out


def _span(v: list[float]) -> str:
    return _num(min(v)) + (f" bis {_num(max(v))}" if max(v) > min(v) else "")


def _maker(d: Device) -> str:
    p = products.find(d.product)
    top = _top(d, _full(d))
    if not p or not top:
        return "kein Katalogmodell, keine Herstellerangabe"
    wdr, most = top
    return (f"{len(d.heads)} × " if len(d.heads) > 1 else "") + f"{p.res[0]} × {p.res[1]}, {_num(wdr)} B/s" + (f" mit WDR, {_num(most)} ohne" if most > wdr else "")


def _groups(p: Project, rec: Device, ds: list[Device]) -> list[Group]:
    found: dict[tuple, list[Device]] = {}
    for d in ds:
        key = (d.product or d.type, d.res_w, d.res_h, d.fps, d.codec, d.bitrate, len(d.heads), calc.retention(p, d), d.record_share)
        found.setdefault(key, []).append(d)
    out = []
    for same in found.values():
        d = same[0]
        rate = calc.bitrate_mbit(d)
        planned = f"{d.res_w} × {d.res_h}, {d.fps} B/s, {d.codec}"
        g = Group(same, _maker(d), planned, rate, _count(1, _limits(p, rec, [d], [1.0]))[0], None, None)
        if top := _top(d, _full(d)):
            f = _factor(d, _full(d), top[0])
            g.top_mbit, g.top_count = rate * f, _count(1, _limits(p, rec, [d], [f]))[0]
        out.append(g)
    return out


def _verdict(r: Result) -> str:
    n = len(r.cameras)
    who = "Die Kamera läuft" if n == 1 else f"Alle {n} Kameras laufen"
    best: dict[str, str] = {}
    for s in r.steps[1:]:
        if s.fits and s.res not in best:
            best[s.res] = s.fps.replace("höchste, ", "")
    if best:
        return f"{who} in: " + "; ".join(f"{res} mit {fps}" for res, fps in best.items()) + "."
    return f"Auch in der kleinsten Stufe {'passt die Kamera' if n == 1 else f'passen die {n} Kameras'} nicht: {r.steps[-1].by}."


def _live(rec: Device, channels: int) -> str:
    x = hardware.recorder(rec.product)
    if not x:
        return ""
    if not x.layouts:
        return "Kein Monitorausgang. Das Livebild zeigt ein PC oder eine App im Netz."
    fit = next((s for s in x.layouts if s.count >= channels), None)
    s = fit or x.layouts[-1]
    what = f"{s.res[0]} × {s.res[1]} mit {s.fps} B/s" + (", nur auf einem Monitor" if s.single else "")
    if not fit:
        return f"Livebild am Rekorder: höchstens {s.count} Bilder zugleich, je {what}."
    return "Livebild am Rekorder: " + (f"ein Bild, {what}." if s.count == 1 else f"alle zugleich in der {s.count}er-Ansicht, je {what}.")


def _notes(rec: Device, ds: list[Device], free: int) -> list[str]:
    out = []
    h = hardware.find(rec.product)
    if not h:
        out.append("Kein Axis-Modell gewählt: Es zählen die Werte, die am Rekorder eingetragen sind.")
    elif (rec.channels, rec.max_mbit) != (h.channels, h.max_mbit):
        out.append(f"Am Rekorder geändert. Datenblatt: {h.channels} Kanäle, {_num(h.max_mbit)} Mbit/s.")
    if none := [n for n, v in (("Kanäle", rec.channels), ("höchste Datenrate", rec.max_mbit), ("Festplatten", rec.disks and rec.disk_tb)) if not v]:
        out.append(f"Nicht geprüft, weil am Rekorder die Angabe fehlt: {', '.join(none)}.")
    guess = [d.name for d in ds if d.bitrate is None]
    out.append(("Datenrate je Kamera ist ein Richtwert" if guess else "Datenrate je Kamera wie eingetragen") + ", hochgerechnet nach Bildpunkten und Bildrate."
               + (" Der Hersteller nennt keine, weil sie von der Szene abhängt. Genauer: unter „Aufzeichnung“ an der Kamera eintragen, etwa aus dem AXIS Site Designer." if guess else ""))
    if any(hardware.rates(d.product) for d in ds):
        out.append("Bildraten der Kameras laut Datenblatt bei 50 Hz. Kameras, die eine Stufe nicht schaffen, zählen mit ihrem höchsten Wert.")
    for d in ds:
        if (top := _top(d, d.res_w * d.res_h)) and d.fps > top[1]:
            out.append(f"{d.name}: geplant sind {d.fps} B/s, bei 50 Hz schafft sie laut Datenblatt höchstens {_num(top[1])}.")
    if any(len(d.heads) > 1 for d in ds):
        out.append("Kameras mit mehreren Sensoren belegen je Sensor einen Kanal.")
    if free:
        out.append("1 weitere Kamera hat noch keinen Rekorder." if free == 1 else f"{free} weitere Kameras haben noch keinen Rekorder.")
    return out


def compare(p: Project, rec: Device) -> Result:
    ds, assigned = members(p, rec)
    r = Result(rec, ds, assigned)
    r.limits = _limits(p, rec, ds, [1.0] * len(ds))
    if not ds:
        r.verdict = "Noch keine Kamera ohne Rekorder im Projekt."
        r.notes = _notes(rec, ds, 0)[:-1]
        return r
    r.steps, r.groups = _steps(p, rec, ds), _groups(p, rec, ds)
    fed = calc.switch_load(p, rec)
    if fed.members:
        r.limits += [Limit("PoE-Anschlüsse", len(fed.members), rec.ports, ""), Limit("PoE-Leistung", fed.poe_w, rec.poe_budget, "W")]
    for x in r.limits:
        if not x.ok:
            r.problems.append(f"{x.name}: {_num(x.used, 2 if x.unit == 'TB' else 1)} von {_num(x.most)}{' ' + x.unit if x.unit else ''}")
    if rec.disks and not calc.usable_tb(rec.disks, rec.disk_tb, rec.raid):
        r.problems.append(f"{rec.raid} braucht mehr Festplatten")
        for s in r.steps:
            s.fits, s.count, s.by = False, 0, "Speicher"
        for g in r.groups:
            g.count, g.top_count = 0, None if g.top_count is None else 0
    for codec, n in Counter(d.codec for d in ds if not hardware.records(rec.product, d.codec)).items():
        r.problems.append(f"{codec} zeichnet der Rekorder laut Datenblatt nicht auf ({n} {'Kamera' if n == 1 else 'Kameras'})")
    free = sum(catalog.is_camera(d) and not d.recorder and d.rec_mode != "live" for d in p.devices()) if assigned else 0
    r.verdict, r.live, r.notes = _verdict(r), _live(rec, int(r.limits[0].used)), _notes(rec, ds, free)
    return r
