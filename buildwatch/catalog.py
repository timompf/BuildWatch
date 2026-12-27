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
    symbol: str = ""  # Kürzel des Zeichens im Prüfbuch (BHE), sonst nach den BHE-Zeichensymbolen


@dataclass(frozen=True)
class Level:
    name: str
    px_m: float
    color: str
    hint: str
    more: str = ""  # Erklärung für die Hilfe


# Farben von fern (kühl) nach nah (warm)
NORMS: dict[str, tuple[str, list[Level]]] = {
    "iec": ("DIN EN IEC 62676-4:2026", [
        Level("Überblicken", 20, "#6C7FD8", "Anwesenheit oder Bewegung feststellen",
              "Man sieht, ob sich etwas bewegt. Gut für den Überblick über Parkplätze, Höfe und Plätze."),
        Level("Umreißen", 40, "#2F7FD1", "Form und Bewegungsrichtung erkennen",
              "Der Umriss ist sichtbar und die Richtung, in die sich jemand bewegt. Gut für Grundstücksgrenzen."),
        Level("Verfolgen", 80, "#16A394", "Personen, Fahrzeuge und Tiere unterscheiden",
              "Man unterscheidet Person, Fahrzeug und Tier und kann den Weg verfolgen. Gut für Zufahrten und Außenflächen."),
        Level("Wahrnehmen", 125, "#7DB83A", "Handlungen und Bewegungen nachvollziehen",
              "Man sieht, was jemand tut, aber noch keine Merkmale der Person. Gut für Flure, Lager und Verkaufsflächen."),
        Level("Feststellen", 250, "#EFB118", "Personentyp oder Fahrzeugart bestimmen",
              "Personen lassen sich nach Aussehen, Gang und Verhalten beschreiben, Fahrzeuge nach Typ. Gut für Eingangsbereiche."),
        Level("Ermessen", 500, "#E8772E", "Bekannte Personen oder Kennzeichen bestätigen",
              "Eine bekannte Person ist sicher wiederzuerkennen, ein Kennzeichen erfassbar. Gut für Türen, Kassen und Schranken."),
        Level("Begutachten", 1500, "#C22B4B", "Identität mit höchster Detailtiefe beurteilen",
              "Detail wie auf einem Passfoto, um auch unbekannte Personen festzustellen. Nur auf kurze Entfernung erreichbar."),
    ]),
    "en": ("DIN EN 62676-4:2016 (zurückgezogen)", [
        Level("Detektieren", 25, "#2F7FD1", "Person ist vorhanden", "Man sieht, dass jemand da ist, aber nicht wer."),
        Level("Beobachten", 62.5, "#16A394", "Kleidung und Verhalten erkennbar", "Auffällige Kleidung und das Verhalten sind zu sehen."),
        Level("Erkennen", 125, "#EFB118", "Bekannte Person wird wiedererkannt", "Wer die Person kennt, erkennt sie mit hoher Sicherheit wieder."),
        Level("Identifizieren", 250, "#D9402B", "Unbekannte Person ist identifizierbar", "Auch eine unbekannte Person lässt sich zweifelsfrei feststellen."),
    ]),
}


def levels(norm: str) -> list[Level]:
    return NORMS.get(norm, NORMS["iec"])[1]


def hidden(st) -> list[Level]:
    """Ausgeblendete Stufen der eingestellten Norm. Das betrifft nur die Zeichnung, nie die Berechnung."""
    return [v for v in levels(st.norm) if v.px_m in st.hidden_levels]


def hide(st, gone) -> None:
    """Blendet genau die Stufen `gone` (px/m) der eingestellten Norm aus."""
    st.hidden_levels = [v.px_m for v in levels(st.norm) if v.px_m in gone]


def farther(norm: str, px_m: float) -> list[float]:
    """Diese Stufe und alle, die weiter weg liegen."""
    return [v.px_m for v in levels(norm) if v.px_m <= px_m]


def closer(norm: str, px_m: float) -> list[float]:
    """Diese Stufe und alle, die näher liegen."""
    return [v.px_m for v in levels(norm) if v.px_m >= px_m]


def level_for(norm: str, px_m: float) -> Level | None:
    """Höchste Stufe, die mit dieser Pixeldichte erreicht ist."""
    return next((v for v in reversed(levels(norm)) if px_m >= v.px_m * 0.999), None)


def goal_level(norm: str, px_m: float) -> Level:
    """Stufe zu einer Anforderung, bei einer anderen Norm die nächststrengere."""
    lv = levels(norm)
    return next((v for v in lv if v.px_m >= px_m * 0.999), lv[-1])


def change_norm(project: Project, old: str, new: str) -> None:
    """Zonen behalten ihre Anforderung in px/m: gleiche oder nächststrengere Stufe der neuen Norm."""
    project.settings.hidden_levels = []  # die neue Norm hat andere Stufen
    was, lv = levels(old), levels(new)
    for z in (z for s in project.sheets for z in s.zones):
        z.need = z.need or was[min(z.level, len(was) - 1)].px_m
        z.level = next((i for i, v in enumerate(lv) if v.px_m >= z.need), len(lv) - 1)


def _alarm(key: str, label: str, group: str, prefix: str, height: float, symbol: str = "", icon: str = "", area: tuple = ()) -> DeviceType:
    """Brand- und Einbruchmeldetechnik. `icon` ist ein gezeichnetes Zeichen oder das Kürzel im Plan, `area` Winkel und Reichweite."""
    more = dict(hfov=area[0], range_m=area[1]) if area else {}
    return DeviceType(key, label, group, prefix, icon or prefix, "sector" if area else "none", {**more, "height": height}, symbol)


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
    DeviceType("sign", "Hinweisschild", "video", "HS", "sign", defaults={"height": 1.6}),
    DeviceType("nvr", "Rekorder (NVR)", "net", "NVR", "nvr", defaults={"height": 1.0, "channels": 16, "disks": 1, "disk_tb": 8.0, "mains_w": 40.0}),
    DeviceType("switch", "PoE-Switch", "net", "SW", "switch",
               defaults={"height": 1.0, "poe_budget": 120.0, "ports": 8, "mains_w": 15.0}),
    DeviceType("ups", "USV", "net", "USV", "ups", defaults={"height": 0.5, "ups_wh": 400.0}),
    DeviceType("rack", "Netzwerkschrank", "net", "NS", "rack", defaults={"height": 1.0}),
    DeviceType("patch", "Patchfeld", "net", "PF", "patch", defaults={"height": 1.2, "ports": 24}),
    DeviceType("lamp", "Leuchte", "net", "L", "lamp", "sector", {"hfov": 360.0, "range_m": 8.0, "height": 3.5}),
    DeviceType("monitor", "Monitor", "net", "MO", "monitor", defaults={"height": 1.5}),
    DeviceType("ap", "WLAN-Zugangspunkt", "net", "AP", "ap", defaults={"height": 2.8, "poe_w": 13.0}),
    _alarm("panel", "Einbruchmelderzentrale", "intrusion", "AZ", 1.5, "EMZ", "panel"),
    _alarm("pir", "Bewegungsmelder", "intrusion", "BM", 2.3, "IM", "pir", (90.0, 12.0)),
    _alarm("curtain", "Vorhangmelder", "intrusion", "BM", 2.3, "IM", "pir", (10.0, 8.0)),
    _alarm("pir_long", "Streckenmelder", "intrusion", "BM", 2.3, "IM", "pir", (4.0, 50.0)),
    _alarm("dual", "Dual-Bewegungsmelder", "intrusion", "BM", 2.3, "DU", "pir", (90.0, 10.0)),
    _alarm("ceiling", "Decken-Bewegungsmelder 360°", "intrusion", "BM", 3.0, "IMR", "BM", (360.0, 10.0)),
    _alarm("barrier", "Lichtschranke, Lichtvorhang", "intrusion", "LS", 1.0, "LS"),
    _alarm("contact", "Magnetkontakt, Öffnung", "intrusion", "MK", 2.0, "MK", "contact"),
    _alarm("bolt", "Riegelkontakt", "intrusion", "RK", 1.0, "SK"),
    _alarm("shutter", "Rolltorkontakt", "intrusion", "RT", 0.1, "FZK"),
    _alarm("glassbreak", "Glasbruchmelder, akustisch", "intrusion", "GB", 2.3, "GMak", "glassbreak", (360.0, 6.0)),
    _alarm("glass_sensor", "Glasbruchsensor, Scheibe", "intrusion", "GB", 1.5, "GMp", "glassbreak"),
    _alarm("seismic", "Körperschallmelder", "intrusion", "KS", 1.5, "KM"),
    _alarm("holdup", "Überfallmelder", "intrusion", "UM", 0.9, "ÜM"),
    _alarm("mat", "Trittmatte", "intrusion", "TM", 0.0, "DM"),
    _alarm("water", "Wassermelder", "intrusion", "WA", 0.0, "WAM"),
    _alarm("gas", "Gasmelder", "intrusion", "GM", 2.3, "GAS"),
    _alarm("co", "Kohlenmonoxidmelder", "intrusion", "CO", 1.5, "COM"),
    _alarm("siren", "Sirene mit Blitz", "intrusion", "SI", 3.5, "SA", "siren"),
    _alarm("siren_out", "Sirene ohne Blitz", "intrusion", "SI", 3.5, "Sr", "siren"),
    _alarm("siren_in", "Innensirene", "intrusion", "SI", 2.3, "Sr", "siren"),
    _alarm("keypad", "Bedienteil", "intrusion", "BT", 1.4, "ABF", "keypad"),
    _alarm("arming", "Schalteinrichtung, Blockschloss", "intrusion", "SE", 1.1, "SL"),
    _alarm("arm_reader", "Leser zum Scharfschalten", "intrusion", "LE", 1.1, "AW"),
    _alarm("lock_element", "Sperrelement", "intrusion", "SP", 1.1, "SPE"),
    _alarm("intrusion_module", "Meldergruppen- und Busmodul", "intrusion", "MO", 2.3, "ADR"),
    _alarm("intrusion_psu", "Netzteil Einbruchmeldetechnik", "intrusion", "NT", 1.5, "NG"),
    _alarm("dialer", "Übertragungseinrichtung Einbruch", "intrusion", "UE", 1.5, "ÜG", "ÜE"),
    _alarm("fire_panel", "Brandmelderzentrale", "fire", "BMZ", 1.5, "BMZ"),
    _alarm("smoke", "Rauchmelder, optisch", "fire", "RM", 2.5, "RMO", "RM"),
    _alarm("heat_max", "Wärmemelder, Maximal", "fire", "WM", 2.5, "WMM", "WM"),
    _alarm("heat_diff", "Wärmemelder, Differential", "fire", "WM", 2.5, "WMD", "WD"),
    _alarm("multi", "Mehrfachsensormelder", "fire", "MM", 2.5, "OT", "OT"),
    _alarm("multi_co", "Mehrfachsensor mit CO", "fire", "MM", 2.5, "OKW", "CO"),
    _alarm("duct", "Lüftungskanalmelder", "fire", "LK", 2.5, "LKM"),
    _alarm("aspirating", "Ansaugrauchmelder", "fire", "RAS", 1.8, "ASR"),
    _alarm("beam", "Linienförmiger Rauchmelder", "fire", "LR", 4.0, "RL"),
    _alarm("line_heat", "Linienförmiger Wärmemelder", "fire", "LW", 3.0, "WLM"),
    _alarm("flame", "Flammenmelder", "fire", "FM", 3.0, "FMM"),
    _alarm("callpoint", "Handfeuermelder", "fire", "HM", 1.4, "NAM", "HM"),
    _alarm("fire_sounder", "Signalgeber, akustisch", "fire", "SG", 2.3, "SA"),
    _alarm("fire_strobe", "Signalgeber, optisch", "fire", "BL", 2.3, "SO"),
    _alarm("fire_combi", "Signalgeber, Ton und Blitz", "fire", "SG", 2.3, "SA", "S+"),
    _alarm("remote_led", "Melder-Parallelanzeige", "fire", "PA", 2.3, "MA"),
    _alarm("fire_module", "Ein-/Ausgabemodul (Koppler)", "fire", "KO", 2.3, "STR"),
    _alarm("fire_psu", "Netzteil Brandmeldetechnik", "fire", "NT", 1.5, "NG"),
    _alarm("fire_operator", "Abgesetztes Bedienfeld", "fire", "BF", 1.5, "ABF"),
    _alarm("fibs", "FIBS, Informations- und Bediensystem", "fire", "FIBS", 1.5, "FIBS"),
    _alarm("fat", "FAT, Feuerwehr-Anzeigetableau", "fire", "FAT", 1.5, "FAT"),
    _alarm("fbf", "FBF, Feuerwehr-Bedienfeld", "fire", "FBF", 1.5, "FBF"),
    _alarm("fsd", "FSD, Feuerwehr-Schlüsseldepot", "fire", "FSD", 1.2, "FSD"),
    _alarm("sda", "SDA, Schlüsseldepot-Adapter", "fire", "SDA", 1.5, "SDA"),
    _alarm("fse", "FSE, Freischaltelement", "fire", "FSE", 1.5, "FSE"),
    _alarm("fbl", "Feuerwehr-Blitzleuchte", "fire", "FBL", 3.5, "FBL"),
    _alarm("plan_box", "Laufkartendepot", "fire", "LKD", 1.5, "LKD"),
    _alarm("fire_ue", "Übertragungseinrichtung Brand", "fire", "UEB", 1.5, "ÜG", "ÜE"),
    DeviceType("reader", "Kartenleser", "access", "ZK", "reader", defaults={"height": 1.1}),
    DeviceType("lock", "Türöffner / Motorschloss", "access", "TO", "lock", defaults={"height": 1.1}),
]
TYPES = {t.key: t for t in _T}
UNKNOWN = DeviceType("unknown", "Unbekanntes Gerät", "net", "X", "unknown")

OBSTACLES = {"wall": "Wand", "glass": "Glas", "hedge": "Hecke / Zaun", "building": "Gebäude", "area": "Freie Fläche",
             "tree": "Baum", "object": "Gegenstand"}
SOLID = ("building", "tree", "object")  # verdecken auch sich selbst, nicht nur am Umriss
OBSTACLE_HEIGHT = {"wall": 2.5, "glass": 2.5, "hedge": 1.8, "building": 6.0, "area": 0.0, "tree": 8.0, "object": 2.0}
CABLES = {  # Bezeichnung, höchste Länge in m (0 = keine Prüfung)
    "cat7": ("Netzwerkkabel Cat 7", 90.0),
    "cat6a": ("Netzwerkkabel Cat 6A", 90.0),
    "fiber": ("Glasfaser", 0.0),
    "alarm": ("Meldeleitung J-Y(St)Y", 0.0),
    "alarm4": ("Meldeleitung 4x2 J-Y(St)Y", 0.0),
    "alarm_e30": ("Meldeleitung E30 JE-H(St)H", 0.0),
    "alarm4_e30": ("Meldeleitung E30 4x2 JE-H(St)H", 0.0),
    "power": ("Stromleitung NYM-J 3x1,5", 0.0),
    "power_e30": ("Stromleitung E30 NHXH-J 3x1,5", 0.0),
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


RAID = ("ohne", "RAID 1", "RAID 5", "RAID 6", "RAID 10")
REC_MODES = {"dauer": "Dauerhaft", "ereignis": "Bei Ereignis", "live": "Nur Livebild"}
PHOTO_KINDS = {"tag": "Referenzbild Tag", "nacht": "Referenzbild Nacht", "ort": "Montageort"}


def is_camera(d: Device) -> bool:
    return get(d.type).coverage == "camera"
