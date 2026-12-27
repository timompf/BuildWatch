"""Zeichnet ein Blockschaltbild als SVG-Blätter (A4 quer), genau wie das Prüfbuch.

Übertragen aus `web/js/blockschaltbild.js` und `zentralenart.js` des Prüfbuchs 1.27.0. Aufbau des Bildes (`knoten`,
`kanten`, `ringe`) und Zeichnung bleiben gleich, damit ein Strangschema dort dasselbe Bild ergibt. Was BuildWatch nicht
erzeugt, fehlt: von Hand gesetzte Positionen, Gruppen, Stapel sowie Ein- und Ausgänge außerhalb der Ringe.
`tests/test_blockbild.py` vergleicht mit Blättern, die das Prüfbuch selbst gezeichnet hat.
"""
from __future__ import annotations

import json
import math
import re
from functools import cache
from pathlib import Path

ARTEN = {  # Art der Zentrale: Kurzzeichen, Name, Name der Anlage
    "BMA": ("BMZ", "Brandmelderzentrale", "Brandmelderanlage"),
    "EMA": ("EMZ", "Einbruchmelderzentrale", "Einbruchmeldeanlage"),
    "ZK": ("ZKZ", "Zutrittskontrollzentrale", "Zutrittskontrolle"),
    "SONST": ("Z", "Zentrale", ""),
}
FARBEN = {"": "#111", "rot": "#c62828", "gruen": "#2e7d32", "blau": "#1565c0", "orange": "#e65100"}
B, H = 1485, 1050  # 1 Einheit = 0,2 mm
ZX, ZB, OBEN, UNTEN, RX0, RP, RN, SY, PX, EINZUG = 64, 200, 62, 1010, 404, 112, 9, 36, 640, 150
ZR = ZX + ZB
ROLLENSYMBOL = {"steuerung": "STR", "modul": "ANS", "bedienteil": "ABF"}
BOX = {"standard": "S", "modul": "M", "steuerung": "St", "bedienteil": "ABF", "zusatz": "·", "signalgeber": "SG"}


@cache
def symbols() -> dict[str, dict]:
    """Zeichensymbole je Kürzel: Name und SVG-Inhalt in 24 × 24 Einheiten."""
    return json.loads((Path(__file__).parent / "data" / "symbole.json").read_text("utf-8"))


# --- Hilfen ---
def n(v) -> str:
    """Zahl wie in JavaScript."""
    return str(int(v)) if v == int(v) else repr(float(v))


def esc(v) -> str:
    return re.sub(r"[&<>\"']", lambda m: {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[m[0]], str("" if v is None else v))


def kurz(v, limit: int) -> str:
    t = str("" if v is None else v)
    return t[:max(1, limit - 1)] + "…" if len(t) > limit else t


def tx(x, y, v, g=9, a="", f="", w=False) -> str:
    r = lambda q: n(math.floor(q * 10 + 0.5) / 10)
    return (f'<text x="{r(x)}" y="{r(y)}" font-size="{n(g)}"' + (f' text-anchor="{a}"' if a else "") + (f' fill="{f}"' if f else "")
            + (' font-weight="700"' if w else "") + f">{esc(v)}</text>")


def zwei_zeilen(v, limit=18) -> list[str]:
    words = str(v or "").split()
    if not words:
        return []
    a = words.pop(0)
    while words and len(f"{a} {words[0]}") <= limit:
        a += " " + words.pop(0)
    return [kurz(a, limit), kurz(" ".join(words), limit)] if words else [kurz(a, limit)]


def pfeil(x, y, r) -> str:
    dx, dy = {"r": (1, 0), "l": (-1, 0), "o": (0, -1), "u": (0, 1)}[r]
    a, b = 7, 3.2
    return (f'<path d="M{n(x)} {n(y)}L{n(x - dx * a - dy * b)} {n(y - dy * a - dx * b)}L{n(x - dx * a + dy * b)} {n(y - dy * a + dx * b)}z"'
            ' fill="currentColor" stroke="none"/>')


def farbe(k) -> str:
    return FARBEN.get(k.get("farbe") or "", "#111")


def linie(k) -> str:
    return k["linie"] if k.get("linie") in ("durchgehend", "gestrichelt") else "gestrichelt" if k.get("art") == "ring" and not k.get("farbe") else "durchgehend"


def _join(*parts, sep=" · ") -> str:
    return sep.join(str(p) for p in parts if p)


def kabel_svg(k, d, texte="", klasse="") -> str:
    f, tip = farbe(k), _join(k.get("kabel"), k.get("text"))
    dash = ' stroke-dasharray="7 4"' if linie(k) == "gestrichelt" else ""
    return (f'<g class="kante{" " + klasse if klasse else ""}" data-id="{esc(k["id"])}" color="{f}">' + (f"<title>{esc(tip)}</title>" if tip else "")
            + f'<path class="treffer" d="{d}" fill="none" stroke="transparent" stroke-width="13" pointer-events="stroke"/>'
            + f'<path class="sicht" d="{d}" fill="none" stroke="{f}" stroke-width="1.6"{dash}/>{texte}</g>')


def symbol_von(k) -> str:
    if k.get("symbol"):
        return k["symbol"]
    s = symbols().get(k.get("typ") or "")
    if s and not s.get("kasten"):
        return k["typ"]
    return "" if k["rolle"] == "standard" else ROLLENSYMBOL.get(k["rolle"], "")


def _kasten_text(k) -> str:
    return kurz("?" if k["rolle"] == "melder" else k.get("typ") or BOX.get(k["rolle"]) or "·", 5)


def symbol_svg(k, cx, cy) -> str:
    s = symbols().get(symbol_von(k))
    if s:
        return f'<g transform="translate({n(cx - SY / 2)},{n(cy - SY / 2)}) scale(1.5)" color="#111">{s["svg"]}</g>'
    t = _kasten_text(k)
    return (f'<rect x="{n(cx - SY / 2)}" y="{n(cy - SY / 2 + 2)}" width="{SY}" height="{SY - 4}" fill="#fff" stroke="#111" stroke-width="1.5"/>'
            + tx(cx, cy + 4, t, 9 if len(t) > 3 else 11, "middle"))


def titel_text(k) -> str:
    head = _join(f"Adresse {k['adresse']}" if k.get("adresse") else "", k.get("typ"), k.get("name"),
                 *(f"{'Eingang' if p['art'] == 'ein' else 'Ausgang'}: {p['text']}" for p in k.get("ports") or []))
    return _join(head, k.get("info"), sep="\n")


def _rahmen() -> str:
    x0, y0, x1, y1, s = 28, 30, B - 28, H - 28, 20
    bw, bh = (x1 - x0 - s) / 9, (y1 - y0 - s) / 6
    o = (f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="#fff" stroke="#111" stroke-width="2"/>'
         f'<path d="M{x0 + s} {y0}V{y1}M{x0} {y0 + s}H{x1}M{x0} {y0}l{s} {s}" fill="none" stroke="#111" stroke-width="1.2"/>')
    for i in range(9):
        o += (f'<path d="M{n(x0 + s + i * bw)} {y0}v{s}" stroke="#111" stroke-width="1.2"/>' if i else "") + tx(x0 + s + (i + .5) * bw, y0 + 15, "ABCDEFGHI"[i], 13, "middle")
    for i in range(6):
        o += (f'<path d="M{x0} {n(y0 + s + i * bh)}h{s}" stroke="#111" stroke-width="1.2"/>' if i else "") + tx(x0 + s / 2, y0 + s + (i + .5) * bh + 5, i + 1, 13, "middle")
    return o


def _art(z) -> tuple[str, str, str]:
    return ARTEN.get(z.get("zart") or "BMA", ARTEN["BMA"])


def z_label(z) -> str:
    return f"{_art(z)[0]} {z['nr']}" if z.get("nr") not in (None, "") else ""


def _nennt_art(z) -> bool:
    """Nennt der Name die Art schon? Dann keine zweite Überschrift."""
    _, zentrale, anlage = _art(z)
    name = str(z.get("name") or "").lower()
    if not anlage:
        return True
    return name.startswith("brandmelder") if _art(z) is ARTEN["BMA"] else name.startswith((zentrale.lower(), anlage.lower()))


def _zentrale(z, y, h, zusatz=()) -> str:
    x, m = ZX, ZX + ZB / 2
    o = (f'<rect x="{x}" y="{n(y)}" width="{ZB}" height="{n(h)}" fill="#fff" stroke="#111" stroke-width="2.2"/>'
         f'<rect x="{x + 18}" y="{n(y + 16)}" width="{ZB - 36}" height="150" fill="#fff" stroke="#111" stroke-width="1.6"/>'
         f'<rect x="{x + 34}" y="{n(y + 32)}" width="{ZB - 68}" height="46" fill="#fff" stroke="#111" stroke-width="1.3"/>')
    for i in range(4):
        o += f'<rect x="{x + 43 + i * 32}" y="{n(y + 104)}" width="15" height="15" fill="#fff" stroke="#111" stroke-width="1.3"/>'
    ty = y + 196
    if not _nennt_art(z):
        o += tx(m, ty, _art(z)[2], 14, "middle")
        ty += 19
    for t in zwei_zeilen(z.get("name"), 24):
        o += tx(m, ty, t, 14, "middle")
        ty += 19
    if z.get("zusatz"):
        ty += 8
        for t in zwei_zeilen(z["zusatz"], 26):
            o += tx(m, ty, t, 12, "middle")
            ty += 16
    if z_label(z):
        ty += 10
        o += tx(m, ty, z_label(z), 15, "middle", w=True)
        ty += 22
    ty += 14
    for t in zusatz:
        if ty > y + h - 8:
            break
        o += tx(m, ty, t, 14, "middle")
        ty += 20
    return f'<g class="zentrale" data-id="{esc(z["id"])}"><title>{esc(z.get("name"))} {esc(z_label(z))}</title>{o}</g>'


# --- Schriftfeld ---
def _schrift_standard(bild, kopf: dict) -> dict:
    z = next((k for k in bild["knoten"] if k["rolle"] == "zentrale"), None)
    name = (z.get("name") or "") if z else ""
    return {"datum": kopf.get("datum", ""), "name": kopf.get("name", ""), "aendDatum": "", "aendName": "",
            "anlage": "" if not z else name if _nennt_art(z) else f"{_art(z)[2]} {name}".strip(), "objektZeile": kopf.get("objekt", ""),
            "titel": bild.get("titel") or "Blockschaltbild", "kunde": _join(kopf.get("kunde"), kopf.get("kundeAdresse"), sep=", "),
            "objekt": _join(kopf.get("objekt"), kopf.get("objektAdresse"), sep=", "), "kundenNr": kopf.get("kundenNr", ""),
            "auftragsNr": kopf.get("auftragsNr", ""), "firma": kopf.get("firma", "")}


def _schriftfeld(w, titel, i, total) -> str:
    x0, y0, x1, y1 = 930, 912, B - 28, H - 28
    a, c = x0 + 110, x1 - 92
    limits = {"datum": 10, "name": 12, "aendDatum": 10, "aendName": 12, "kunde": 70, "objekt": 69, "kundenNr": 12, "auftragsNr": 11, "firma": 17}

    def feld(k, x, y, b, h, inhalt):
        return f'<g class="sf-feld" data-feld="{k}"><rect x="{x}" y="{y}" width="{b}" height="{h}" fill="transparent" stroke="none"/>{inhalt}</g>'
    klein = lambda k, x, y, h: feld(k, x, y, 55, h, tx(x + 27, y + 13, kurz(w[k], limits[k]), 8.5, "middle"))
    zeile = lambda k, y, v: feld(k, a + 14, y0 + y - 13, c - a - 14, 17, tx(a + 18, y0 + y, kurz(v, 52), 11.5))
    daten = lambda k, y, vor: feld(k, a, y0 + y - 13, c - a, 19, tx(a + 5, y0 + y, vor + kurz(w[k], limits[k]), 8))
    nummer = lambda k, y, vor: feld(k, c, y0 + y - 13, x1 - c, 19, tx(c + 4, y0 + y, vor + kurz(w[k], limits[k]), 8))
    d = (f"M{a} {y0}V{y1}M{c} {y0}V{y1}M{x0} {y0 + 18}H{a}M{x0} {y0 + 34}H{a}M{x0} {y0 + 52}H{a}M{x0} {y0 + 68}H{a}M{x0 + 55} {y0 + 18}V{y0 + 52}"
         f"M{x0 + 55} {y0 + 68}V{y1}M{a} {y0 + 72}H{x1}M{a} {y0 + 91}H{x1}M{c} {y0 + 36}H{x1}M{c} {y0 + 54}H{x1}")
    return "\n".join([
        f'<g class="schriftfeld"><rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="#fff" stroke="#111" stroke-width="1.6"/>',
        f'<path d="{d}" fill="none" stroke="#111" stroke-width="1"/>',
        tx(x0 + 55, y0 + 13, "Erstellt", 8.5, "middle") + tx(x0 + 27, y0 + 30, "Datum", 8, "middle") + tx(x0 + 82, y0 + 30, "Name", 8, "middle")
        + klein("datum", x0, y0 + 34, 18) + klein("name", x0 + 55, y0 + 34, 18) + tx(x0 + 55, y0 + 64, "Änderungen", 8, "middle")
        + klein("aendDatum", x0, y0 + 68, y1 - y0 - 68) + klein("aendName", x0 + 55, y0 + 68, y1 - y0 - 68),
        tx(a + 5, y0 + 12, "Bezeichnung:", 8) + zeile("anlage", 29, w["anlage"]) + zeile("objektZeile", 46, w["objektZeile"])
        + zeile("titel", 64, _join(w["titel"], titel, sep=" / ")),
        daten("kunde", 85, "Kunde:  ") + daten("objekt", 104, "Objekt:  "),
        "<!--bsb-logo-->" + feld("firma", c, y0, x1 - c, 36, tx((c + x1) / 2, y0 + 22, kurz(w["firma"], limits["firma"]), 9.5, "middle", w=True)) + "<!--/bsb-logo-->"
        + tx(c + 4, y0 + 49, "Blatt-Nr.:", 8) + tx(x1 - 6, y0 + 49, f"{i} / {total}", 8.5, "end", w=True) + tx(c + 4, y0 + 67, "Blattzahl:", 8)
        + tx(x1 - 6, y0 + 67, total, 8.5, "end") + nummer("kundenNr", 85, "Kd-Nr.: ") + nummer("auftragsNr", 104, "Auftrag: ") + "</g>"])


# --- Blatt „Allgemein“: Peripherie je Zentrale als Baum ---
def baum(bild) -> tuple[dict, dict, dict]:
    """Eltern, Kinder und Tiefe der Geräte außerhalb der Ringe, Breitensuche ab den Zentralen."""
    Z = [k["id"] for k in bild["knoten"] if k["rolle"] == "zentrale"]
    K = [k for k in bild["kanten"] if not k.get("ring")]
    offen = dict.fromkeys(k["id"] for k in bild["knoten"] if not k.get("ring") and not k.get("netzAn") and k["rolle"] != "zentrale")
    eltern, kinder, tiefe = {}, {}, dict.fromkeys(Z, 0)

    def kind(e, c, t):
        offen.pop(c)
        eltern[c], tiefe[c] = e, t
        kinder.setdefault(e, []).append(c)
    front = Z
    while front:
        neu = []
        for id_ in front:
            for k in K:
                o = k["nach"] if k["von"] == id_ else k["von"] if k["nach"] == id_ else None
                if o in offen:
                    kind(id_, o, tiefe[id_] + 1)
                    neu.append(o)
        front = neu
    if Z:
        for id_ in list(offen):
            kind(Z[0], id_, 1)
    return eltern, kinder, tiefe


def _mass(k, kabel, stiche=0) -> tuple[int, int]:
    return (0, max(20, kabel * 16 + 4)) if k["rolle"] == "versorgung" else (SY, max(SY, kabel * 16 + 8, stiche * 16 + 6))


def _stich(k, ein, text, x, y, lang=34, zeichen=60) -> str:
    """Abgekürztes Kabel: kurzer Pfeil mit dem Namen des anderen Endes statt einer geführten Leitung."""
    return kabel_svg(k, f"M{n(x)} {n(y)}H{n(x + lang)}", (pfeil(x, y, "l") if ein else pfeil(x + lang, y, "r")) + tx(x + lang + 6, y + 3, kurz(text, zeichen), 8, f=farbe(k)), "stich")


def _peripherie(k, x, y, b, h, stiche) -> str:
    cy = y + h / 2
    if k["rolle"] == "versorgung":
        o = tx(x + 8, cy + 3, kurz(k.get("name"), max(6, min(44, math.floor((1440 - x) / 5.2)))), 9.5)
    else:
        o = symbol_svg(k, x + b / 2, cy)
        if h > SY and symbol_von(k) not in symbols():
            o = f'<rect x="{x}" y="{n(y)}" width="{b}" height="{n(h)}" fill="#fff" stroke="#111" stroke-width="1.5"/>' + tx(x + b / 2, cy + 4, _kasten_text(k), 10.5, "middle")
        rx, zeichen = x + b, max(6, min(60, math.floor((1448 - x - b - 40) / 4.7)))
        o += tx(x if stiche else rx + 10, y - 6 if stiche else cy + 3, kurz(k.get("name"), max(6, min(44, math.floor((1440 - rx) / 5.2)))), 9.5)
        for i, (q, ein, text) in enumerate(stiche):
            o += _stich(q, ein, text, rx, y + 11 + i * 16, 34, zeichen)
    return f'<g class="geraet rolle-{esc(k["rolle"])}" data-id="{esc(k["id"])}"><title>{esc(titel_text(k))}</title>{o}</g>'


def _allgemein(bild) -> list[dict]:
    K = [k for k in bild["kanten"] if not k.get("ring")]
    nach = {k["id"]: k for k in bild["knoten"]}
    eltern = baum(bild)[0]
    quer = [k for k in K if eltern.get(k["von"]) != k["nach"] and eltern.get(k["nach"]) != k["von"]
            and all(e in nach and not nach[e].get("ring") for e in (k["von"], k["nach"]))]
    stich = {k["id"] for k in quer if "versorgung" in (nach[k["von"]]["rolle"], nach[k["nach"]]["rolle"])}
    runde = 0
    while True:  # was sich nicht sauber führen lässt, wird abgekürzt und danach neu gesetzt
        blaetter, kuerzen = _setzen(bild, K, nach, quer, stich)
        if not kuerzen or runde > len(quer):
            return blaetter
        stich |= set(kuerzen)
        runde += 1


def _setzen(bild, K, nach, quer, stich):
    luecke = 30
    Z = [k for k in bild["knoten"] if k["rolle"] == "zentrale"]
    eltern, kinder, tiefe = baum(bild)
    paare: dict[frozenset, list] = {}
    for k in K:
        paare.setdefault(frozenset((k["von"], k["nach"])), []).append(k)
    ST: dict[str, list] = {}  # abgekürzte Kabel je Gerät oder Zentrale
    for k in quer:
        if k["id"] in stich:
            for ich, o in ((k["von"], k["nach"]), (k["nach"], k["von"])):
                if nach[ich]["rolle"] != "versorgung":
                    ST.setdefault(ich, []).append((k, o, k["nach"] == ich))
    stiche = lambda id_: ST.get(id_, [])
    blaetter: list[list[dict]] = []
    akt, y = None, OBEN

    def geraete(id_, out):
        todo = list(reversed(kinder.get(id_, [])))
        while todo:
            c = todo.pop()
            kab = paare.get(frozenset((c, eltern[c])), [])
            b, h = _mass(nach[c], len(kab), len(stiche(c)))
            out.append({"k": nach[c], "kab": kab, "b": b, "h": h, "t": tiefe[c]})
            todo += reversed(kinder.get(c, []))
        return out

    def neues_blatt():
        nonlocal akt, y
        akt, y = [], OBEN
        blaetter.append(akt)
    for z in Z:
        rest, erst = geraete(z["id"], []), True
        while True:
            if akt is None or UNTEN - y < 306:
                neues_blatt()
            band = {"z": z, "y": y, "slots": [], "fort": not erst, "verw": None}
            sy = y + 34
            while rest:
                q = rest[0]
                grenze = UNTEN - 14 if q["t"] == 1 and not stiche(q["k"]["id"]) else 896  # nicht ins Schriftfeld
                if sy + q["h"] > grenze and (band["slots"] or y > OBEN):
                    break
                band["slots"].append({**q, "y": sy})
                sy += q["h"] + luecke
                rest.pop(0)
            if not band["slots"] and rest:
                akt = None
                continue
            band["ende"], band["h"] = sy, min(UNTEN - y, max(306, sy - y - 4))
            akt.append(band)
            y += band["h"] + 15
            erst = False
            if not rest:
                break
            akt = None
        if stiche(z["id"]):
            bd, hoch = akt[-1], len(stiche(z["id"])) * 15 + 10
            if bd["ende"] + hoch > UNTEN - 14 and bd["slots"]:
                neues_blatt()
                bd = {"z": z, "y": y, "slots": [], "fort": True, "ende": y + 34, "h": 306, "verw": None}
                akt.append(bd)
            bd["verw"] = bd["ende"]
            bd["ende"] += hoch
            bd["h"] = min(UNTEN - bd["y"], max(bd["h"], bd["ende"] + 16 - bd["y"]))
            y = bd["y"] + bd["h"] + 15
    blaetter = blaetter or [[]]
    lagen = []
    for bl in blaetter:
        pos = {}
        for b in bl:
            pos[b["z"]["id"]] = (ZX, b["y"], ZB, b["h"])
            for q in b["slots"]:
                pos[q["k"]["id"]] = (PX + (min(q["t"], 3) - 1) * EINZUG, q["y"], q["b"], q["h"])
        lagen.append(pos)
    wo: dict[str, int] = {}
    for i, pos in enumerate(lagen):
        for id_ in pos:
            wo.setdefault(id_, i)

    def kurz_name(id_):
        k = nach[id_]
        return kurz((z_label(k) or k.get("name") or _art(k)[0]) if k["rolle"] == "zentrale" else k.get("name") or k.get("typ") or id_, 24)
    kuerzen, fertig = [], []
    for bi, bl in enumerate(blaetter):
        pos = lagen[bi]
        kab = ger = ""

        def mit_text(id_):
            return [(k, ein, _join(_join(k.get("kabel"), k.get("text")), f"{'von' if ein else 'nach'} {kurz_name(o)}"
                                   + (f" · Blatt-Nr. {wo[o] + 1}" if wo.get(o, bi) != bi else ""))) for k, o, ein in stiche(id_)]
        bahn = {}  # Stränge unter einem Gerät: Kabel zu tieferen Zeilen laufen weiter links
        for b in bl:
            je: dict[str, list] = {}
            for q in b["slots"]:
                el = eltern[q["k"]["id"]]
                if q["t"] >= 2 and el in pos and not (q["t"] >= 4 and pos[el][0] == pos[q["k"]["id"]][0]):
                    je.setdefault(el, []).append(q)
            for L in je.values():
                c = 0
                for q in reversed(L):
                    m = len(q["kab"])
                    bahn[q["k"]["id"]] = [min(2, c + m - 1 - j) for j in range(m)]
                    c += m - 1
        for b in bl:
            ger += _zentrale(b["z"], b["y"], b["h"], ["(Fortsetzung)"] if b["fort"] else [])
            if b["verw"] is not None:
                for i, (k, ein, text) in enumerate(mit_text(b["z"]["id"])):
                    kab += _stich(k, ein, text, ZR, b["verw"] + 8 + i * 15, 44, 70)
            for q in b["slots"]:
                id_ = q["k"]["id"]
                px, py, pb, ph = pos[id_]
                el = eltern[id_]
                e, cy, m = pos.get(el), py + ph / 2, len(q["kab"])
                ger += _peripherie(q["k"], px, py, q["b"], q["h"], mit_text(id_))
                for j, k in enumerate(q["kab"]):
                    ky, lab, f = cy + (j - (m - 1) / 2) * 16, _join(k.get("kabel"), k.get("text")), farbe(k)
                    if q["t"] == 1 and e:
                        arrow = "" if q["k"]["rolle"] != "versorgung" else pfeil(ZR, ky, "l") if k["von"] == id_ else pfeil(px, ky, "r")
                        kab += kabel_svg(k, f"M{ZR} {n(ky)}H{px}", tx(ZR + 12, ky - 3.5, kurz(lab, 70), 8, f=f) + arrow)
                    elif e and q["t"] >= 4 and e[0] == px:
                        vx = e[0] + e[2] / 2 + (j - (m - 1) / 2) * 8
                        names = kurz(" + ".join(x["kabel"] for x in q["kab"] if x.get("kabel")), 40)
                        kab += kabel_svg(k, f"M{n(vx)} {n(e[1] + e[3])}V{n(py)}", "" if j else tx(vx - 6 - (m - 1) * 4, (e[1] + e[3] + py) / 2 + 3, names, 8, "end", f))
                    elif e:
                        vx = e[0] + 12 + bahn[id_][j] * 9
                        platz = max(8, math.floor((px - vx - 12) / 4.3))
                        text = (tx(vx + 6, ky - 3.5, kurz(k.get("kabel"), platz), 8, f=f) + "".join(
                            tx(vx + 6, ky + 10 + zi * 9, zl, 8, f=f) for zi, zl in enumerate(zwei_zeilen(k.get("text"), min(30, platz))))
                            if m == 1 else tx(vx + 6, ky - 3.5, kurz(lab, platz), 8, f=f))
                        kab += kabel_svg(k, f"M{n(vx)} {n(e[1] + e[3])}V{n(ky)}H{px}", text)
                    else:  # Elterngerät steht auf einem anderen Blatt
                        ref = kurz(f"{kurz_name(el)} · Blatt-Nr. {wo.get(el, 0) + 1}{' · ' + lab if lab else ''}", 70)
                        kab += kabel_svg(k, f"M{px - 84} {n(ky)}H{px}", pfeil(px - 84, ky, "l") + tx(px - 92, ky + 3, ref, 8, "end", "#111"))
        kab += _quer(quer, stich, nach, pos, wo, kab, ger, kuerzen)
        fertig.append({"art": "allgemein", "titel": f"Allgemein {bi + 1}" if bi else "Allgemein", "inhalt": kab + ger})
    return fertig, kuerzen


def _quer(quer, stich, nach, pos, wo, kab, ger, kuerzen) -> str:
    """Zusätzliche Verbindungen: geführt, wenn sie nichts kreuzen und keine Schrift überdecken, sonst abkürzen."""
    out = ""
    kaesten = [(id_, (x, y, x + b, y + h)) for id_, (x, y, b, h) in pos.items() if b > 0]
    ist_z = lambda id_: nach[id_]["rolle"] == "zentrale"

    def passt(k, teil):
        alt, neu = konflikte(kab + out + ger), konflikte(kab + out + ger + teil)
        if len(neu[0]) > len(alt[0]) or len(neu[1]) > len(alt[1]):
            return False
        return not any(id_ not in (k["von"], k["nach"]) and min(q[0], q[2]) < c[2] - 1 and max(q[0], q[2]) > c[0] + 1
                       and min(q[1], q[3]) < c[3] - 1 and max(q[1], q[3]) > c[1] + 1
                       for q in strecken(re.search(r'class="sicht" d="([^"]*)"', teil)[1]) for id_, c in kaesten)
    zz = qq = 0
    nzz = sum(k["id"] not in stich and k["von"] in pos and k["nach"] in pos and ist_z(k["von"]) and ist_z(k["nach"]) for k in quer)
    for k in quer:
        if k["id"] in stich:
            continue
        a, b = pos.get(k["von"]), pos.get(k["nach"])
        if not a or not b:
            if (a or b) and (k["nach"] if a else k["von"]) in wo:
                kuerzen.append(k["id"])
            continue
        lab, f, za, zb = _join(k.get("kabel"), k.get("text")), farbe(k), ist_z(k["von"]), ist_z(k["nach"])
        o, u = (a, b) if a[1] < b[1] else (b, a)
        if za and zb:
            xb, ya, yb = ZR + 16 + zz * 12, o[1] + o[3] - 12 - zz * 6, u[1] + 14 + zz * 6
            teil = kabel_svg(k, f"M{ZR} {n(ya)}H{xb}V{n(yb)}H{ZR}", tx(ZR + 16 + nzz * 12, o[1] + o[3] - 2 + zz * 10, kurz(lab, 60), 8, f=f))
        elif not za and not zb:
            xb, yo, yu = min(a[0], b[0]) - 26 - qq * 12, o[1] + o[3] - 5, u[1] + 5
            teil = kabel_svg(k, f"M{o[0]} {n(yo)}H{xb}V{n(yu)}H{u[0]}", tx(xb - 5, (yo + yu) / 2 + 3, kurz(lab, 40), 8, "end", f))
        else:
            g = b if za else a
            yu = g[1] + g[3] + 12
            teil = kabel_svg(k, f"M{n(g[0] + g[2] / 2 + 8)} {n(g[1] + g[3])}V{n(yu)}H{ZR}", tx(ZR + 12, yu - 3.5, kurz(lab, 60), 8, f=f))
        if passt(k, teil):
            out += teil
            zz += za and zb
            qq += not za and not zb
        else:
            kuerzen.append(k["id"])
    return out


# --- Ringblätter ---
_port_h = lambda p: 13 + max(0, len(zwei_zeilen(p["text"], 24)) - 1) * 8


def _ports(k, aus: bool) -> list[dict]:
    return [p for p in k.get("ports") or [] if (p["art"] == "aus") == aus]


def _port_zeile(p, x, y) -> str:
    aus = p["art"] == "aus"
    return (f'<g class="port port-{"aus" if aus else "ein"}" color="#111"><path d="M{n(x)} {n(y)}H{n(x + 18)}" stroke="#111" stroke-width="1.3" fill="none"/>'
            + (pfeil(x + 18, y, "r") if aus else pfeil(x, y, "l")) + "".join(tx(x + 23, y + 3 + i * 8, z, 7) for i, z in enumerate(zwei_zeilen(p["text"], 24))) + "</g>")


def _netzteile(N, cx, cy, kanten) -> str:
    o = ""
    for i, t in enumerate(N):
        y, x = cy + SY / 2 + 24 + i * 22, cx + SY / 2 + 4
        k = next(q for q in kanten if q["von"] == t["id"] and q["nach"] == t["netzAn"])
        d, dash = f"M{n(cx + SY / 2)} {n(cy)}H{n(x + 14)}V{n(y)}", ' stroke-dasharray="7 4"' if linie(k) == "gestrichelt" else ""
        o += (f'<g class="netzkante" data-kante="{esc(k["id"])}"><title>{esc(_join("Kabel Netzteil – Modul", k.get("kabel"), k.get("text")))}</title>'
              f'<path class="treffer" d="{d}" fill="none" stroke="transparent" stroke-width="11" pointer-events="stroke"/>'
              f'<path d="{d}" stroke="{farbe(k)}" stroke-width="1.3" fill="none"{dash}/></g>'
              f'<g class="netzteil" data-id="{esc(t["id"])}"><title>{esc(_join("Netzteil", t.get("name"), t.get("typ")))}</title>'
              f'<rect x="{n(x)}" y="{n(y)}" width="58" height="18" fill="#fff" stroke="#111" stroke-width="1.3"/>'
              + tx(x + 29, y + 12.5, kurz(t.get("name") or "Netzteil", 14), 7.5, "middle") + "</g>")
    return o


def _ring_geraet(k, cx, cy) -> str:
    E, A = _ports(k, False), _ports(k, True)
    he, x = sum(map(_port_h, E)), cx - SY / 2
    N = [] if k["rolle"] == "melder" else zwei_zeilen(k.get("name"), 19)
    o = "".join(tx(cx, cy - SY / 2 - 6 - (he + 2 if he else 0) - (len(N) - 1 - i) * 10, t, 8.5, "middle") for i, t in enumerate(N))
    o += symbol_svg(k, cx, cy) + tx(cx, cy + SY / 2 + 14, kurz(k.get("adresse"), 18), 11, "middle")
    if E:
        y0 = py = cy - SY / 2 - he + 4
        teile = ""
        for p in E:
            teile += _port_zeile(p, x, py)
            py += _port_h(p)
        o += f'<path d="M{n(x)} {n(cy - SY / 2)}V{n(y0)}" stroke="#111" stroke-width="1.3" fill="none"/>{teile}'
    if A:
        yl = py = cy + SY / 2 + 24
        teile = ""
        for p in A:
            teile += _port_zeile(p, x, py)
            yl = py
            py += _port_h(p)
        o += f'<path d="M{n(x)} {n(cy + SY / 2)}V{n(yl)}" stroke="#111" stroke-width="1.3" fill="none"/>{teile}'
    return f'<g class="geraet rolle-{esc(k["rolle"])}" data-id="{esc(k["id"])}"><title>{esc(titel_text(k))}</title>{o}</g>'


def _kabel_label(k, x, y, a="middle") -> str:
    head, _, tail = str(k.get("kabel") or "").strip().partition(" ")
    return "".join(tx(x, y + i * 8.5, kurz(t, 16), 7.5, a, farbe(k)) for i, t in enumerate(t for t in (head, tail) if t))


def _kabel_zeigen(r, ein, rueck) -> set[str]:
    """Verbindungen, an denen der Kabeltyp steht: die erste und jede, die von der vorigen abweicht."""
    out, vor = set(), None
    for k in [*(ein[i] for i in r["teilnehmer"] if i in ein), *([rueck[r["id"]]] if r["id"] in rueck else [])]:
        ist = k.get("kabel"), k.get("farbe") or "", linie(k)
        if ist != vor:
            out.add(k["id"])
        vor = ist
    return out


def _wort(r) -> str:
    return "Stich" if r.get("offen") else "Ring"


def _ring_titel(R) -> str:
    groups: dict[str, list] = {}
    for r in R:
        groups.setdefault(_wort(r), []).append(str(r["nr"]))
    return ", ".join(f"{w} {', '.join(v)}" for w, v in groups.items())


def _ringe(bild, ab: int) -> list[dict]:
    K = {k["id"]: k for k in bild["knoten"]}
    ein, rueck = {}, {}
    for k in bild["kanten"]:
        if k.get("ring"):
            if k.get("rueck"):
                rueck[k["ring"]] = k
            else:
                ein[k["nach"]] = k
    netz: dict[str, list] = {}
    for k in bild["knoten"]:
        if k.get("netzAn"):
            netz.setdefault(k["netzAn"], []).append(k)
    blaetter = []
    for z in (k for k in bild["knoten"] if k["rolle"] == "zentrale"):
        akt, y = None, OBEN

        def neu():
            nonlocal akt, y
            akt, y = {"z": z, "teile": []}, OBEN
            blaetter.append(akt)
        for r in (r for r in bild["ringe"] if r["zentrale"] == z["id"]):
            reihen = []
            for id_ in r["teilnehmer"]:
                a = str(K[id_].get("abschnitt") or "").strip()
                if not reihen or len(reihen[-1]["ids"]) >= RN or a:
                    reihen.append({"ids": [], "abschnitt": a})
                reihen[-1]["ids"].append(id_)
            for l in reihen:
                high = lambda aus: max(sum(map(_port_h, _ports(K[i], aus))) for i in l["ids"])
                l["up"] = high(False) + (18 if l["abschnitt"] else 0)
                l["h"] = 128 + l["up"] + high(True) + (28 if any(i in netz for i in l["ids"]) else 0)
            ganz = sum(l["h"] for l in reihen) + 30
            if not akt or (y > OBEN and y + ganz > 900):
                neu()
            teil = {"r": r, "reihen": [], "erster": True, "letzter": False, "ab": 0}
            akt["teile"].append(teil)
            count = 0
            for l in reihen:
                if teil["reihen"] and y + l["h"] > 900:
                    neu()
                    teil = {"r": r, "reihen": [], "erster": False, "letzter": False, "ab": count}
                    akt["teile"].append(teil)
                teil["reihen"].append({**l, "y": y})
                y += l["h"]
                count += len(l["ids"])
            teil["letzter"] = True
            y += 30
    fertig = []
    for bi, bl in enumerate(blaetter):
        kab = ger = ""
        for t in bl["teile"]:
            a, b = _ring_teil(bild, t, K, ein, rueck, netz, bi, ab)
            kab += a
            ger += b
        titel = _ring_titel(list({t["r"]["id"]: t["r"] for t in bl["teile"]}.values()))
        fertig.append({"art": "ring", "titel": titel, "inhalt": kab + ger + _zentrale(bl["z"], OBEN + 8, UNTEN - OBEN - 8, zwei_zeilen(titel, 20))})
    return fertig


def _ring_teil(bild, t, K, ein, rueck, netz, bi, ab) -> tuple[str, str]:
    r, kab, ger = t["r"], "", ""
    vor, gi, lr = None, t["ab"], True
    zeig = _kabel_zeigen(r, ein, rueck)
    h2 = SY / 2
    for ri, reihe in enumerate(t["reihen"]):
        lr = True if ri == 0 or reihe["abschnitt"] else not lr  # Schlangenlinie, ein Abschnitt beginnt wieder links
        cy = reihe["y"] + 62 + reihe["up"]
        if reihe["abschnitt"]:
            ger += (f'<g class="abschnitt"><path d="M{ZR + 74} {reihe["y"] + 6}H1440" stroke="#555" stroke-width="1" stroke-dasharray="2 4" fill="none"/>'
                    + tx(1440, reihe["y"] + 21, kurz(reihe["abschnitt"], 40), 12, "end") + "</g>")
        for i, id_ in enumerate(reihe["ids"]):
            k, e, s = K[id_], ein[id_], 1 if lr else -1
            cx = RX0 + (i if lr else RN - 1 - i) * RP
            xin, f = cx - s * h2, farbe(e)
            ger += _ring_geraet(k, cx, cy) + _netzteile(netz.get(id_, []), cx, cy, bild["kanten"])
            lab = (lambda *p: _kabel_label(e, *p)) if e["id"] in zeig else lambda *p: ""
            komm = kurz(e.get("text"), 22)
            if gi == 0:
                kab += kabel_svg(e, f"M{ZR} {cy}H{n(xin)}", tx(ZR + 8, cy - 5, kurz(_join(e.get("kabel"), e.get("text")), 30), 7.5, f=f))
            elif not vor:
                kab += kabel_svg(e, f"M{ZR + 30} {cy}H{n(xin)}", pfeil(ZR + 30, cy, "l") + tx(ZR + 30, cy - 6, f"Blatt-Nr. {bi + ab}", 8.5, f="#111") + lab(ZR + 96, cy + 11)
                                 + (tx(ZR + 96, cy + 30, komm, 7, "middle", f) if komm else ""))
            elif i == 0 and cx != vor[0]:  # zwischen den Reihen zurückführen
                xo, ym, xl = vor[0] + vor[2] * (h2 + 26) + (2.2 * vor[3] if vor[2] > 0 else 0), reihe["y"] - 2, cx - s * 58
                side = "end" if s > 0 else "start"
                kab += kabel_svg(e, f"M{n(vor[0] + vor[2] * h2)} {vor[1]}H{n(xo)}V{ym}H{xl}V{cy}H{n(xin)}", lab(xl - s * 5, (ym + cy) / 2 - 2, side)
                                 + (tx(xl - s * 5, (ym + cy) / 2 + 16, komm, 7, side, f) if komm else ""))
            elif i == 0:
                xt, side, dx = vor[0] + (-58 if lr else 58 + vor[3]), "end" if lr else "start", -5 if lr else 5
                kab += kabel_svg(e, f"M{n(vor[0] + (-1 if lr else 1) * h2)} {vor[1]}H{xt}V{cy}H{n(xin)}", lab(xt + dx, (vor[1] + cy) / 2 - 2, side)
                                 + (tx(xt + dx, (vor[1] + cy) / 2 + 16, komm, 7, side, f) if komm else ""))
            else:
                Z = zwei_zeilen(e.get("text"), 20)
                kab += kabel_svg(e, f"M{n(vor[0] + s * h2)} {cy}H{n(xin)}", lab((vor[0] + cx) / 2, cy + 11)
                                 + "".join(tx((vor[0] + cx) / 2, cy - 5 - (len(Z) - 1 - zi) * 8, zl, 7, "middle", f) for zi, zl in enumerate(Z)))
            vor = (cx, cy, s, 20 if _ports(k, True) else 0)
            gi += 1
        if ri == 0:
            ger += (f'<g class="ringname" data-ring="{esc(r["id"])}"><title>{_wort(r)} {esc(r["nr"])}: Zentrale und Nummer ändern</title>'
                    + tx(ZR + 8, cy + 17, f"{_wort(r)} {r['nr']}", 11.5, w=True) + "</g>")
    lz, rk = t["reihen"][-1], rueck.get(r["id"])
    x, y, s, weit = vor
    if t["letzter"] and rk:
        yb, xo = lz["y"] + lz["h"] - 18, x + s * (h2 + 26) + (2.2 * weit if s > 0 else 0)
        kab += kabel_svg(rk, f"M{n(x + s * h2)} {y}H{n(xo)}V{yb}H{ZR}", tx(ZR + 8, yb - 5, kurz(_join(rk.get("kabel") if rk["id"] in zeig else "", rk.get("text")), 60), 7.5, f=farbe(rk)))
    elif not t["letzter"]:
        xo = x + s * (h2 + 40)
        kab += (f'<g class="weiter" color="#111"><path d="M{n(x + s * h2)} {y}H{n(xo)}" stroke="#111" stroke-width="1.6" fill="none"/>{pfeil(xo, y, "r" if s > 0 else "l")}'
                + tx(xo, y + 16, f"Blatt-Nr. {bi + 2 + ab}", 8.5, "end" if s > 0 else "start") + "</g>")
    return kab, ger


# --- Regeln der Zeichnung ---
def strecken(d: str) -> list[tuple]:
    out, x, y = [], 0.0, 0.0
    for c, a, b in re.findall(r"([MHVL])\s*(-?[\d.]+)[\s,]*(-?[\d.]+)?", d):
        a = float(a)
        q = (a, float(b)) if c in "ML" else (a, y) if c == "H" else (x, a)
        if c != "M" and q != (x, y):
            out.append((x, y, *q))
        x, y = q
    return out


def _kreuzt(a, b, e=0.6) -> bool:
    wa, wb = a[1] == a[3], b[1] == b[3]
    if wa == wb:
        return False
    h, v = (a, b) if wa else (b, a)
    return min(h[0], h[2]) + e < v[0] < max(h[0], h[2]) - e and min(v[1], v[3]) + e < h[1] < max(v[1], v[3]) - e


def konflikte(inhalt: str) -> tuple[list, list]:
    """Kreuzungen von Leitungen und Schriften, die einander oder eine Leitung überdecken."""
    L = [(m[1], q) for m in re.finditer(r'<g class="kante[^"]*" data-id="([^"]*)".*?<path class="sicht" d="([^"]*)"', inhalt, re.S) for q in strecken(m[2])]
    T = []
    for m in re.finditer(r'<text x="(-?[\d.]+)" y="(-?[\d.]+)" font-size="([\d.]+)"([^>]*)>([^<]*)</text>', inhalt):
        if 'fill="currentColor"' in m[4] or not m[5].strip():
            continue
        t = re.sub(r"&(amp|lt|gt|quot|#39);", "·", m[5])
        x, y, g = float(m[1]), float(m[2]), float(m[3])
        w = len(t) * g * (0.56 if "font-weight" in m[4] else 0.5)
        x -= w / 2 if 'anchor="middle"' in m[4] else w if 'anchor="end"' in m[4] else 0
        T.append((t, (x, y - g * 0.78, x + w, y + g * 0.2)))
    kreuz = sorted({tuple(sorted((a, b))) for i, (a, p) in enumerate(L) for b, q in L[i + 1:] if a != b and _kreuzt(p, q)})
    schrift = []
    for i, (t, a) in enumerate(T):
        schrift += [(t, u) for u, b in T[i + 1:] if a[0] < b[2] - 1 and a[2] > b[0] + 1 and a[1] < b[3] - 1 and a[3] > b[1] + 1]
        on = next((id_ for id_, q in L if min(q[0], q[2]) < a[2] - 1 and max(q[0], q[2]) > a[0] + 1 and min(q[1], q[3]) < a[3] - 1 and max(q[1], q[3]) > a[1] + 1), None)
        if on:
            schrift.append((t, f"Leitung {on}"))
    return kreuz, schrift


def blaetter(bild: dict, kopf: dict | None = None) -> list[dict]:
    """Alle Blätter: Art, Titel und SVG. `kopf`: kunde, objekt, objektAdresse, auftragsNr, datum, name, firma."""
    A = [] if bild.get("teil") == "ringe" else _allgemein(bild)  # nur Ringe: das Blatt „Allgemein“ wäre leer
    alle = A + _ringe(bild, len(A))
    w = {**_schrift_standard(bild, kopf or {}), **bild.get("schrift", {})}
    head = f'<svg xmlns="http://www.w3.org/2000/svg" class="bsb blatt" viewBox="0 0 {B} {H}" font-family="Arial,Helvetica,sans-serif">'
    return [{"art": b["art"], "titel": b["titel"], "inhalt": b["inhalt"],
             "svg": f"{head}{_rahmen()}{b['inhalt']}{_schriftfeld(w, b['titel'], i, len(alle))}</svg>"} for i, b in enumerate(alle, 1)]
