"""Maßstabsangaben aus Text lesen."""
from __future__ import annotations

import math
import re

UNITS = {"m": 1.0, "km": 1000.0, "cm": 0.01, "ft": 0.3048, "mi": 1609.344}
RATIOS = {5, 10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 1000, 1500, 2000, 2500, 5000, 10000}


def parse_maps_url(text: str, image_height: int = 0) -> float | None:
    """Meter je Bildpixel aus einem Google-Maps-Link.

    `…,20z` ist die Zoomstufe der Kartenansicht. `…,150m` ist in der Satellitenansicht die
    Höhe des sichtbaren Ausschnitts in Metern und braucht deshalb die Bildhöhe.
    """
    m = re.search(r"@(-?\d+\.?\d*),(-?\d+\.?\d*),(\d+\.?\d*)([zm])(?![a-z])", text)
    if not m:
        return None
    lat, value, unit = float(m[1]), float(m[3]), m[4]
    if abs(lat) > 85 or value <= 0:
        return None
    if unit == "z":
        return 156543.03392 * math.cos(math.radians(lat)) / 2**value if value <= 23 else None
    return value / image_height if image_height else None


def parse_ratio(text: str) -> int | None:
    """Maßstab wie `1:100`. Mehrere verschiedene Angaben gelten als mehrdeutig."""
    # Manche Schriften (Inter, Barlow) legen den Doppelpunkt zwischen Ziffern als Sonderzeichen ab
    text = re.sub(r"(?<=\d)[\ue000-\uf8ff](?=\d)", ":", text)
    found = {int(n) for n in re.findall(r"(?<![\d:])1\s?:\s?(\d{1,5})(?![\d:])", text)} & RATIOS
    return found.pop() if len(found) == 1 else None


def parse_length(text: str) -> float | None:
    m = re.fullmatch(r"\s*(\d{1,4}(?:[.,]\d{1,2})?)\s*(km|cm|m|ft|mi)\s*", text)
    return float(m[1].replace(",", ".")) * UNITS[m[2]] if m and float(m[1].replace(",", ".")) > 0 else None
