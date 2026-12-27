import os

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont
from buildwatch import detect, scale

FONT = "buildwatch/data/Barlow-Medium.ttf"
DEJAVU = os.environ.get("DEJAVU", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


@pytest.mark.parametrize("text,h,expected", [
    ("https://www.google.com/maps/@52.5162746,13.3777041,20z", 0, 0.0908),
    ("https://www.google.de/maps/place/X/@52.5162746,13.3777041,19.5z/data=!3m1", 0, 0.1284),
    ("https://www.google.com/maps/@52.5162746,13.3777041,200m/data=!3m1!1e3", 1000, 0.2),
    ("https://www.google.com/maps/@-33.9,18.4,17z", 0, 0.991),
    ("kein Link", 0, None),
    ("https://www.google.com/maps/@52.5,13.3,3a,75y,90t/data=", 900, None),
])
def test_maps_url(text, h, expected):
    v = scale.parse_maps_url(text, h)
    assert v is None if expected is None else v == pytest.approx(expected, rel=0.005)


@pytest.mark.parametrize("text,ratio", [("M 1:100", 100), ("Maßstab 1 : 50", 50), ("M=1:200 A3", 200),
                                        ("12:30 Uhr", None), ("1:7", None), ("1:100\n1:50", None)])
def test_ratio(text, ratio):
    assert scale.parse_ratio(text) == ratio


@pytest.mark.parametrize("text,m", [("20 m", 20), ("50m", 50), ("1 km", 1000), ("0,5 km", 500), ("20 ft", 6.096),
                                    ("20 m²", None), ("2025", None), ("5 mm", None)])
def test_length(text, m):
    v = scale.parse_length(text)
    assert v is None if m is None else v == pytest.approx(m)


def noise_photo(w, h, seed=1):
    r = np.random.default_rng(seed)
    small = Image.fromarray(r.integers(60, 150, (h // 40, w // 40, 3), np.uint8)).resize((w, h), Image.BICUBIC)
    d = ImageDraw.Draw(small)
    for _ in range(25):
        x, y = r.integers(0, w), r.integers(0, h - 150)
        d.rectangle([x, y, x + r.integers(20, 120), y + r.integers(20, 90)], fill=tuple(int(v) for v in r.integers(70, 200, 3)))
    return small


def bar(img, x, y, length, label, color, font, side="left", th=2, tick=6, size=12):
    d = ImageDraw.Draw(img)
    d.line([x, y, x + length, y], fill=color, width=th)
    d.line([x, y - tick, x, y], fill=color, width=th)
    d.line([x + length, y - tick, x + length, y], fill=color, width=th)
    f = ImageFont.truetype(font, size)
    w = d.textlength(label, font=f)
    if side == "left":
        d.text((x - w - 6, y - size), label, fill=color, font=f)
    else:
        d.text((x + length / 2 - w / 2, y - tick - size - 5), label, fill=color, font=f)


CASES = [
    # Karte hell, Text links neben dem Balken, wie in der Fußzeile von Google Maps
    dict(bg="light", px=83, label="20 m", side="left", size=12),
    dict(bg="light", px=61, label="5 m", side="left", size=12),
    dict(bg="photo", px=97, label="50 m", side="left", size=12),
    dict(bg="photo", px=140, label="10 m", side="above", size=16),
    dict(bg="light", px=166, label="100 m", side="above", size=24, th=3, tick=10),
]


@pytest.mark.parametrize("case", CASES)
def test_map_bar(case):
    w, h = 1600, 900
    if case["bg"] == "light":
        img = Image.new("RGB", (w, h), "#f3f3ef")
        d = ImageDraw.Draw(img)
        for i in range(12):
            d.rectangle([60 + i * 120, 100 + (i % 4) * 170, 130 + i * 120, 170 + (i % 4) * 170], fill="#dddad3", outline="#c8c4bb")
        d.line([0, 500, w, 430], fill="#ffffff", width=30)
        color = "#444444"
    else:
        img = noise_photo(w, h)
        d = ImageDraw.Draw(img)
        d.rectangle([w - 560, h - 24, w, h], fill="#202124")
        color = "#ffffff"
    f = ImageFont.truetype(DEJAVU, 10)
    d.text((w - 540, h - 17), "Kartendaten ©2026 GeoBasis-DE/BKG", fill=color, font=f)
    bar(img, w - 200, h - 10, case["px"], case["label"], color, DEJAVU, case["side"], case.get("th", 2), case.get("tick", 6), case["size"])
    c = detect.detect(np.asarray(img))
    assert c, "kein Vorschlag"
    want = scale.parse_length(case["label"]) / case["px"]
    assert c[0].m_per_px == pytest.approx(want, rel=0.02), c


def floorplan(unit, mpp=0.01, size=22):
    """Grundriss mit Maßketten oben und links; mpp Meter je Pixel."""
    img = Image.new("RGB", (1500, 1150), "white")
    d = ImageDraw.Draw(img)
    x0, y0 = 220, 220
    xs, ys = [0, 3.74, 6.24, 11.5], [0, 4.10, 8.35]
    for x in xs:
        d.rectangle([x0 + x / mpp - 12, y0 - 12, x0 + x / mpp + 12, y0 + ys[-1] / mpp + 12], fill="black")
    for y in ys:
        d.rectangle([x0 - 12, y0 + y / mpp - 12, x0 + xs[-1] / mpp + 12, y0 + y / mpp + 12], fill="black")
    f = ImageFont.truetype(DEJAVU, size)

    def fmt(v):
        return f"{v:.2f}".replace(".", ",") if unit == "m" else f"{v * 100:.0f}" if unit == "cm" else f"{v * 1000:.0f}"

    def chain(target, pts, off, base):
        t = ImageDraw.Draw(target)
        t.line([base + pts[0] / mpp - 15, off, base + pts[-1] / mpp + 15, off], fill="black", width=2)
        for p in pts:
            x = base + p / mpp
            t.line([x - 8, off + 8, x + 8, off - 8], fill="black", width=2)
            t.line([x, off - 14, x, off + 14], fill="black", width=1)
        for a, b in zip(pts, pts[1:]):
            s = fmt(b - a)
            t.text((base + (a + b) / 2 / mpp - t.textlength(s, font=f) / 2, off - size - 6), s, fill="black", font=f)

    chain(img, xs, 130, x0)
    chain(img, [xs[0], xs[-1]], 70, x0)
    rot = img.rotate(-90, expand=True)  # senkrechte Kette: Text von unten nach oben
    W = rot.width
    chain(rot, ys, 130, W - y0 - ys[-1] / mpp)
    img = rot.rotate(90, expand=True)
    ImageDraw.Draw(img).text((400, 500), "Wohnen 23,45 m²", fill="black", font=f)
    return img


@pytest.mark.parametrize("unit,mpp", [("m", 0.01), ("cm", 0.01), ("mm", 0.01), ("m", 0.0125)])
def test_dimension_chains(unit, mpp):
    c = detect.detect(np.asarray(floorplan(unit, mpp)))
    assert c, "kein Vorschlag"
    assert c[0].m_per_px == pytest.approx(mpp, rel=0.02), c


def test_nothing_found_is_empty():
    assert detect.detect(np.asarray(noise_photo(1200, 800, 4))) == []
    assert detect.detect(np.full((400, 400, 3), 255, np.uint8)) == []
    assert detect.detect(np.zeros((3, 3, 3), np.uint8)) == []


def test_walls_from_plan():
    walls = detect.detect_walls(np.asarray(floorplan("m")), 0.01)
    assert len(walls) == 1
    outer, holes = walls[0]
    assert len(holes) == 6
    xs = [p[0] for p in outer]
    assert max(xs) - min(xs) == pytest.approx(1150 + 24, abs=8)
