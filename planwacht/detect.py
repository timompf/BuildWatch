"""Automatische Erkennung von Maßstab und Wänden im Planbild.

Jeder Treffer ist ein Vorschlag mit Fundstelle, die Oberfläche lässt ihn bestätigen.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from . import scale

DATA = Path(__file__).parent / "data"
MAX_SIDE = 5000


@dataclass
class Candidate:
    m_per_px: float
    confidence: float  # 0..1
    method: str
    detail: str
    line: tuple[float, float, float, float] | None = None  # Fundstelle im Bild
    length_m: float | None = None


@dataclass
class Word:
    text: str
    x: float
    y: float
    w: float
    h: float


def _ocr(gray: np.ndarray, factor: float, psm: int, whitelist: str = "") -> list[list[Word]]:
    """Zeilen aus Wörtern, Koordinaten im ungezoomten Bild."""
    import tesserocr
    from PIL import Image

    img = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC) if factor != 1 else gray
    lines: list[list[Word]] = []
    with tesserocr.PyTessBaseAPI(path=str(DATA), lang="eng", psm=psm) as api:
        api.SetVariable("debug_file", "/dev/null")
        if whitelist:
            api.SetVariable("tessedit_char_whitelist", whitelist)
        api.SetImage(Image.fromarray(img))
        api.SetSourceResolution(200)
        if not api.Recognize():
            return []
        it = api.GetIterator()
        if it is None:
            return []
        word = tesserocr.RIL.WORD
        for w in tesserocr.iterate_level(it, word):
            if w.IsAtBeginningOf(tesserocr.RIL.TEXTLINE) or not lines:
                lines.append([])
            box = w.BoundingBox(word)
            try:
                text = w.GetUTF8Text(word).strip()
            except RuntimeError:
                continue
            if box and text:
                x0, y0, x1, y1 = (v / factor for v in box)
                lines[-1].append(Word(text, x0, y0, x1 - x0, y1 - y0))
    return [ln for ln in lines if ln]


# --- Kartenmaßstab ---------------------------------------------------------------------

def _bars(gray: np.ndarray, x0: int, y0: int, x1: int, y1: int, th_max: int):
    """Dünne waagerechte Striche im Ausschnitt: (x, y, Länge, Zahl der Endstriche)."""
    roi = gray[y0:y1, x0:x1]
    if roi.shape[0] < 5 or roi.shape[1] < 25:
        return
    for src in (roi, 255 - roi):  # heller, dann dunkler Balken
        thin = cv2.morphologyEx(src, cv2.MORPH_TOPHAT, np.ones((2 * th_max + 1, 1), np.uint8))
        mask = (thin > 50).astype(np.uint8)
        runs = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((1, 21), np.uint8))
        n, _, stats, _ = cv2.connectedComponentsWithStats(runs, connectivity=8)
        val = src.astype(np.int16)
        for x, y, w, h, _a in stats[1:n]:
            if w < 24 or h > th_max:
                continue
            ink = np.median(val[y + h // 2, x:x + w])
            ground = ink - np.median(thin[y + h // 2, x:x + w])
            limit = (ink + ground) / 2
            ticks = 0
            for ex in (x, x + w - 1):  # Endstrich nach oben oder unten
                best = False
                for cx in range(max(ex - 2, 0), min(ex + 3, src.shape[1])):
                    up = val[max(y - 3, 0):y, cx]
                    dn = val[y + h:y + h + 3, cx]
                    best |= (len(up) == 3 and (up > limit).all()) or (len(dn) == 3 and (dn > limit).all())
                ticks += bool(best)
            yield x0 + x, y0 + y + h / 2, w, h, ticks


def _map_bar(gray: np.ndarray) -> list[Candidate]:
    """Erst den Balken suchen, dann nur daneben lesen. Das ist schneller und sicherer als umgekehrt."""
    h, w = gray.shape
    strip = min(max(int(h * 0.12), 90), h)
    for y0, y1 in ((h - strip, h), (0, strip)):
        found = []
        bars = {}
        for x, y, bw, bh, ticks in _bars(gray, 0, y0, w, y1, 6):
            if ticks == 2 and 25 <= bw <= 450:
                bars[(round(x / 4), round(y / 4))] = (x, y, bw, bh)
        for x, y, bw, bh in sorted(bars.values(), key=lambda b: -b[0])[:12]:
            val = _bar_label(gray, x, y, bw, bh)
            if val:
                n = bw - min(bh, 3)  # von Mitte zu Mitte der Endstriche
                usual = f"{val:.0e}"[0] in "125"  # Karten nutzen 1, 2, 5, 10, 20, 50 …
                found.append(Candidate(val / n, 0.9 if usual else 0.6, "Kartenmaßstab",
                                       f"Balken „{_fmt(val)}“ mit {n:.0f} Pixeln", (x, y, x + bw, y), val))
        if found:
            return sorted(found, key=lambda c: -c.confidence)[:1]
    return []


def _bar_label(gray, x, y, bw, bh) -> float | None:
    """Beschriftung links, rechts, über oder unter dem Balken lesen."""
    h, w = gray.shape
    ink = int(gray[int(y), int(x + bw / 4):int(x + bw * 3 / 4) + 1].mean())  # Schrift hat die Farbe des Balkens
    s = 34 if bh > 2 else 24
    boxes = [(x - 4.5 * s, y - s, x - 2, y + s * 0.6), (x + bw + 2, y - s, x + bw + 4.5 * s, y + s * 0.6),
             (x - 10, y - 1.9 * s, x + bw + 10, y - 3), (x - 10, y + bh + 1, x + bw + 10, y + 1.8 * s)]
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        x0, y0, x1, y1 = int(max(x0, 0)), int(max(y0, 0)), int(min(x1, w)), int(min(y1, h))
        if x1 - x0 < 12 or y1 - y0 < 8:
            continue
        crop = cv2.resize(gray[y0:y1, x0:x1], None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC).astype(np.int32)
        diff = np.abs(crop - ink)
        soft = np.clip(diff * 255 // 110, 0, 255).astype(np.uint8)
        if i == 2:  # Endstriche des Balkens entfernen
            soft[:, :int((x - x0 + bh + 1) * 4)] = 255
            soft[:, int((x + bw - bh - 1 - x0) * 4):] = 255
        soft = cv2.copyMakeBorder(soft, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)
        for psm in (7, 11):
            for ln in _ocr(soft, 1, psm, "0123456789,.kmcfti "):
                words = [t.text.strip(".,") for t in ln]
                for j in range(len(words)):
                    for t in (" ".join(words[j:j + 2]), words[j]):
                        val = scale.parse_length(t)
                        if val:
                            return val
    return None


def _fmt(m: float) -> str:
    return (f"{m / 1000:g} km" if m >= 1000 else f"{m:g} m").replace(".", ",")


# --- Maßketten -------------------------------------------------------------------------

NUM = re.compile(r"\d{1,3}[.,]\d{2,3}|\d{2,5}")


def _dimension_votes(gray: np.ndarray) -> list[tuple[float, bool, float, tuple]]:
    """(Zahl, hat Komma, Länge in Pixeln, Strecke) für waagerechte Maßzahlen."""
    h, w = gray.shape
    factor = 2.0 if max(h, w) < 2200 else 1.0
    dark = (gray < 140)
    horiz = cv2.morphologyEx(dark.astype(np.uint8), cv2.MORPH_OPEN, np.ones((1, 25), np.uint8))
    clean = gray.copy()
    # Lange Linien stören die Texterkennung
    clean[cv2.dilate(horiz, np.ones((3, 1), np.uint8)) > 0] = 255
    vert = cv2.morphologyEx(dark.astype(np.uint8), cv2.MORPH_OPEN, np.ones((41, 1), np.uint8))
    clean[cv2.dilate(vert, np.ones((1, 3), np.uint8)) > 0] = 255
    votes, seen = [], set()
    for ln in _ocr(clean, factor, 11):
        for p in ln:
            txt = p.text.strip("|/\\_-—.,'`°")
            if not NUM.fullmatch(txt) or not 6 <= p.h <= 80 or p.w < p.h * 0.8:
                continue
            cx = int(p.x + p.w / 2)
            key = (cx // 10, int(p.y) // 10)
            if key in seen:
                continue
            seen.add(key)
            seg = _dimension_line(dark, horiz, cx, p)
            if seg:
                votes.append((float(txt.replace(",", ".")), "," in txt or "." in txt, seg[2] - seg[0], seg))
    return votes


def _dimension_line(dark, horiz, cx, p: Word):
    """Maßlinie unter (oder über) der Zahl und die Begrenzungen links und rechts davon."""
    h, w = dark.shape
    below = range(int(p.y + p.h * 0.9), min(int(p.y + p.h * 2.6), h))
    above = range(int(p.y), max(int(p.y - p.h * 1.6), 0), -1)
    for rows in (below, above):
        for y in rows:
            if not 0 <= cx < w or not horiz[y, cx]:
                continue
            y2 = y
            while y2 + 1 < h and horiz[y2 + 1, cx]:
                y2 += 1
            if y2 - y > max(4, p.h * 0.35):  # Wand statt Maßlinie
                break
            reach = max(4, int(p.h * 0.28))
            up = dark[max(y - reach, 0):y].sum(0)
            dn = dark[y2 + 1:y2 + 1 + reach].sum(0)
            band = dark[max(y - 1, 0):y2 + 2].any(0)
            tick = (up >= 0.7 * reach) & (dn >= 0.7 * reach)
            # Schrägstriche: oberhalb und unterhalb versetzt
            slant = np.zeros_like(tick)
            for sh in range(1, reach + 1):
                a = np.zeros(w, int)
                for k in range(1, reach + 1):
                    off = round(sh * k / reach)
                    if y - k >= 0 and y2 + k < h:
                        a += np.roll(dark[y - k], -off).astype(int) + np.roll(dark[y2 + k], off).astype(int)
                slant |= a >= 1.7 * reach
            marks = (tick | slant) & band
            res = []
            for step in (-1, 1):
                x, miss = cx + step * int(p.w * 0.5), 0
                x = min(max(x, 0), w - 1)
                end = None
                while 0 <= x < w:
                    if marks[x]:
                        x_end = x
                        while 0 <= x_end + step < w and marks[x_end + step]:
                            x_end += step
                        end = (x + x_end) / 2
                        break
                    miss = 0 if band[x] else miss + 1
                    if miss > 3:
                        break
                    x += step
                res.append(end)
            if None in res or res[1] - res[0] < 12:
                break
            yy = (y + y2) / 2
            return (res[0], yy, res[1], yy)
    return None


def _dimensions(gray: np.ndarray) -> list[Candidate]:
    votes = _dimension_votes(gray)
    h, w = gray.shape
    rot = cv2.rotate(gray, cv2.ROTATE_90_CLOCKWISE)  # senkrechte Maße, Text von unten nach oben
    for v, comma, n, (x0, y0, x1, _) in _dimension_votes(rot):
        votes.append((v, comma, n, (y0, h - 1 - x0, y0, h - 1 - x1)))
    best = None
    whole = [v for v, comma, _, _ in votes if not comma]
    # Ganze Zahlen: im Mittel über 1000 sind Millimeter gemeint, sonst wäre jede Wand über 10 m lang
    small = (0.001, "mm") if whole and np.median(whole) >= 1000 else (0.01, "cm")
    for unit, name in ((1.0, "m"), small):
        # Zahlen mit Komma sind Meter, sonst Zentimeter oder Millimeter
        cand = [(v * unit / n, v * unit, seg) for v, comma, n, seg in votes if comma == (unit == 1.0)]
        cand = [c for c in cand if 0.3 <= c[1] <= 200 and 0.0005 <= c[0] <= 0.5]
        for r, _, _ in cand:
            group = [c for c in cand if abs(math.log(c[0] / r)) < 0.02]
            distinct = {round(c[1], 2) for c in group}
            score = len(group) + 0.5 * len(distinct)
            if len(group) >= 2 and len(distinct) >= 2 and (best is None or score > best[0]):
                best = (score, group, len(cand), name)
    if not best:
        return []
    _, group, total, name = best
    group.sort(key=lambda c: c[1])
    longest = group[-1]
    # Lange Strecken messen genauer als kurze
    value = float(np.average([g[0] for g in group], weights=[g[1] for g in group]))
    conf = min(0.95, 0.5 + 0.1 * len(group)) * (0.6 + 0.4 * len(group) / total)
    return [Candidate(value, conf, "Maßketten", f"{len(group)} Maße in {name} stimmen überein",
                      longest[2], round(longest[1], 3))]


# --- Öffentliche Funktionen ------------------------------------------------------------

def _gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return image
    return cv2.cvtColor(image[:, :, :3].copy(), cv2.COLOR_RGB2GRAY)


def detect(image: np.ndarray, pdf_m_per_px_at_1: float | None = None, pdf_text: str = "") -> list[Candidate]:
    """Vorschläge, der beste zuerst. `pdf_m_per_px_at_1`: Papiermeter je Pixel einer PDF-Seite."""
    if min(image.shape[:2]) < 60:
        return []
    gray = _gray(image)
    f = 1.0
    if max(gray.shape) > MAX_SIDE:
        f = MAX_SIDE / max(gray.shape)
        gray = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    out: list[Candidate] = []
    if pdf_m_per_px_at_1:
        ratio = scale.parse_ratio(pdf_text)
        if ratio is None and not pdf_text.strip():
            ratio = scale.parse_ratio("\n".join(" ".join(w.text for w in ln) for ln in _ocr(gray, 1, 11)))
        if ratio:
            out.append(Candidate(ratio * pdf_m_per_px_at_1 * f, 0.85, "Plankopf der PDF",
                                 f"Maßstab 1:{ratio}, gültig, wenn die PDF in Originalgröße vorliegt"))
    out += _map_bar(gray)
    if (gray > 200).mean() > 0.4:  # Strichzeichnung auf hellem Grund
        out += _dimensions(gray)
    # Zwei unabhängige Wege mit gleichem Ergebnis stützen sich
    for a in out:
        if any(b is not a and abs(math.log(a.m_per_px / b.m_per_px)) < 0.03 for b in out):
            a.confidence = min(0.99, a.confidence + 0.1)
    for c in out:
        c.m_per_px *= f
        if c.line:
            c.line = tuple(v / f for v in c.line)
    return sorted(out, key=lambda c: -c.confidence)


def detect_walls(image: np.ndarray, m_per_px: float | None, min_wall_m: float = 0.09):
    """Dunkle, dicke Flächen als Mauern: Liste aus (Außenring, [Innenringe]) in Pixeln."""
    gray = _gray(image)
    dark = (gray < 110).astype(np.uint8)
    k = max(3, round(min_wall_m / m_per_px)) if m_per_px else 7
    k = min(k, 41)
    thick = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    contours, tree = cv2.findContours(thick, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if tree is None:
        return []
    eps = max(1.0, k * 0.15)

    def ring(c):
        a = cv2.approxPolyDP(c, eps, True)[:, 0, :]
        return [(float(x) + 0.5, float(y) + 0.5) for x, y in a]

    out = []
    for i, (_, _, child, parent) in enumerate(tree[0]):
        if parent >= 0:
            continue
        _, _, w, h = cv2.boundingRect(contours[i])
        if max(w, h) < 3 * k:  # Buchstaben, Stützen im Raster, Symbole
            continue
        outer = ring(contours[i])
        if len(outer) < 3:
            continue
        holes = []
        while child >= 0:
            if cv2.contourArea(contours[child]) > (2 * k) ** 2:
                r = ring(contours[child])
                if len(r) >= 3:
                    holes.append(r)
            child = tree[0][child][0]
        out.append((outer, holes))
    return out
