"""Gerätekatalog. Ein neues Gewerk entsteht durch neue Einträge hier."""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from .model import Device, Project

GROUPS = {
    "video": "Video",
    "net": "Netzwerk und Technik",
    "intrusion": "Einbruch",
    "fire": "Brand",
    "access": "Zutritt",
}


@dataclass(frozen=True)
class DeviceType:
    key: str
    label: str
    group: str
    prefix: str  # Kennzeichen, z. B. K01
    icon: str
    coverage: str = "none"  # camera | sector | none
    defaults: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Level:
    name: str
    px_m: float
    color: str
    hint: str


# Farben von fern (kühl) nach nah (warm)
NORMS: dict[str, tuple[str, list[Level]]] = {
    "en": ("EN 62676-4 (DORI)", [
        Level("Detektieren", 25, "#2F7FD1", "Person ist vorhanden"),
        Level("Beobachten", 62.5, "#16A394", "Kleidung und Verhalten erkennbar"),
        Level("Erkennen", 125, "#EFB118", "Bekannte Person wird wiedererkannt"),
        Level("Identifizieren", 250, "#D9402B", "Unbekannte Person ist identifizierbar"),
    ]),
    "iec": ("IEC 62676-4:2025", [
        Level("Übersicht (Overview)", 20, "#6C7FD8", "Bewegung sichtbar"),
        Level("Umriss (Outline)", 40, "#2F7FD1", "Grobe Form sichtbar"),
        Level("Unterscheiden (Discern)", 80, "#16A394", "Art des Objekts erkennbar"),
        Level("Wahrnehmen (Perceive)", 125, "#7DB83A", "Haltung und Verhalten erkennbar"),
        Level("Charakterisieren (Characterise)", 250, "#EFB118", "Merkmale einer Person erkennbar"),
        Level("Bestätigen (Validate)", 500, "#E8772E", "Gesichtsvergleich möglich"),
        Level("Untersuchen (Scrutinise)", 1500, "#C22B4B", "Feinste Merkmale erkennbar"),
    ]),
}


def levels(norm: str) -> list[Level]:
    return NORMS.get(norm, NORMS["en"])[1]


def change_norm(project: Project, old: str, new: str) -> None:
    """Zonen behalten ihre Anforderung in px/m: gleiche oder nächststrengere Stufe der neuen Norm."""
    was, lv = levels(old), levels(new)
    for z in (z for s in project.sheets for z in s.zones):
        z.need = z.need or was[min(z.level, len(was) - 1)].px_m
        z.level = next((i for i, v in enumerate(lv) if v.px_m >= z.need), len(lv) - 1)


_CAM = dict(poe_w=8.0)
_T = [
    DeviceType("cam_bullet", "Bullet-Kamera", "video", "K", "bullet", "camera", {**_CAM}),
    DeviceType("cam_dome", "Dome-Kamera", "video", "K", "dome", "camera", {**_CAM, "height": 2.8}),
    DeviceType("cam_tele", "Kamera mit Teleobjektiv", "video", "K", "bullet", "camera",
               {**_CAM, "focal": 12.0, "hfov": 26.3, "ir_m": 60.0, "sensor": '1/2.8"', "poe_w": 12.0}),
    DeviceType("cam_ptz", "PTZ-Kamera", "video", "K", "ptz", "camera",
               {"focal": 5.0, "hfov": 58.5, "pan_range": 360.0, "ir_m": 100.0, "height": 4.0, "poe_w": 25.0}),
    DeviceType("cam_fisheye", "360°-Kamera (Fisheye)", "video", "K", "fisheye", "camera",
               {**_CAM, "res_w": 2992, "res_h": 2992, "hfov": 360.0, "lens": "ftheta", "focal": 1.4,
                "fov_locked": True, "tilt": 90.0, "tilt_auto": False, "ir_m": 10.0, "height": 3.0,
                "sensor": '1/1.8"', "poe_w": 11.0}),
    DeviceType("cam_pano", "180°-Panoramakamera", "video", "K", "pano", "camera",
               {"res_w": 4096, "res_h": 1800, "hfov": 180.0, "lens": "ftheta", "focal": 2.8,
                "fov_locked": True, "ir_m": 20.0, "poe_w": 13.0}),
    DeviceType("cam_multi", "Mehrfachsensor-Kamera", "video", "K", "multi", "camera",
               {"res_w": 2592, "res_h": 1944, "hfov": 98.0, "focal": 3.2, "sensor": '1/2.7"', "ir_m": 15.0,
                "height": 4.0, "poe_w": 25.5, "heads": [0.0, 90.0, 180.0, 270.0]}),
    DeviceType("cam_door", "Türstation mit Kamera", "video", "TS", "door", "camera",
               {"res_w": 1920, "res_h": 1080, "height": 1.4, "tilt": 0.0, "tilt_auto": False,
                "hfov": 104.0, "focal": 2.2, "ir_m": 5.0, "poe_w": 7.0}),
    DeviceType("nvr", "Rekorder (NVR)", "net", "NVR", "nvr", defaults={"height": 1.0}),
    DeviceType("switch", "PoE-Switch", "net", "SW", "switch", defaults={"height": 1.0, "poe_budget": 120.0}),
    DeviceType("monitor", "Monitor", "net", "MO", "monitor", defaults={"height": 1.5}),
    DeviceType("ap", "WLAN-Zugangspunkt", "net", "AP", "ap", defaults={"height": 2.8, "poe_w": 13.0}),
    DeviceType("panel", "Alarmzentrale", "intrusion", "AZ", "panel", defaults={"height": 1.5}),
    DeviceType("pir", "Bewegungsmelder", "intrusion", "BM", "pir", "sector",
               {"hfov": 90.0, "range_m": 12.0, "height": 2.3}),
    DeviceType("curtain", "Vorhangmelder", "intrusion", "BM", "pir", "sector",
               {"hfov": 10.0, "range_m": 8.0, "height": 2.3}),
    DeviceType("contact", "Öffnungskontakt", "intrusion", "MK", "contact", defaults={"height": 2.0}),
    DeviceType("glassbreak", "Glasbruchmelder", "intrusion", "GB", "glassbreak", "sector",
               {"hfov": 360.0, "range_m": 6.0, "height": 2.3}),
    DeviceType("siren", "Sirene mit Blitz", "intrusion", "SI", "siren", defaults={"height": 3.5}),
    DeviceType("keypad", "Bedienteil", "intrusion", "BT", "keypad", defaults={"height": 1.4}),
    DeviceType("smoke", "Rauchmelder", "fire", "RM", "smoke", defaults={"height": 2.5}),
    DeviceType("callpoint", "Handfeuermelder", "fire", "HM", "callpoint", defaults={"height": 1.4}),
    DeviceType("reader", "Kartenleser", "access", "ZK", "reader", defaults={"height": 1.1}),
    DeviceType("lock", "Türöffner / Motorschloss", "access", "TO", "lock", defaults={"height": 1.1}),
]
TYPES = {t.key: t for t in _T}
UNKNOWN = DeviceType("unknown", "Unbekanntes Gerät", "net", "X", "unknown")

OBSTACLES = {"wall": "Wand", "glass": "Glas", "hedge": "Hecke / Zaun", "building": "Gebäude"}
OBSTACLE_HEIGHT = {"wall": 2.5, "glass": 2.5, "hedge": 1.8, "building": 6.0}
CABLES = {  # Bezeichnung, höchste Länge in m (0 = keine Prüfung)
    "cat7": ("Netzwerkkabel Cat 7", 90.0),
    "cat6a": ("Netzwerkkabel Cat 6A", 90.0),
    "fiber": ("Glasfaser", 0.0),
    "alarm": ("Meldeleitung J-Y(St)Y", 0.0),
    "power": ("Stromleitung NYM-J 3x1,5", 0.0),
}


def get(key: str) -> DeviceType:
    return TYPES.get(key, UNKNOWN)


def create(key: str, x: float, y: float) -> Device:
    return Device(type=key, x=x, y=y, **copy.deepcopy(get(key).defaults))


def next_name(project: Project, key: str) -> str:
    prefix = get(key).prefix
    used = [int(m[1]) for s in project.sheets for d in s.devices
            if (m := re.fullmatch(re.escape(prefix) + r"(\d+)", d.name))]
    return f"{prefix}{max(used, default=0) + 1:02d}"
