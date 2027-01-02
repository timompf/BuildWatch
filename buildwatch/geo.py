"""Karten: Projektion, Quellen, Adresssuche, Gebäudeumrisse. Ohne Netzwerkcode.

Google Maps und Apple Karten fehlen absichtlich: Deren Bedingungen verbieten es, Kartenbilder
aus dem Dienst heraus zu speichern und weiterzuverarbeiten.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass

from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize, unary_union

R = 6378137.0
WORLD = 2 * math.pi * R
TILE = 256
NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter")  # zweiter Dienst als Ersatz


def project(lat: float, lon: float) -> tuple[float, float]:
    """Web-Mercator (EPSG:3857), y nach Norden."""
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def unproject(x: float, y: float) -> tuple[float, float]:
    return math.degrees(2 * math.atan(math.exp(y / R)) - math.pi / 2), math.degrees(x / R)


def merc_per_px(zoom: float) -> float:
    return WORLD / TILE / 2**zoom


def ground_m_per_px(lat: float, zoom: float) -> float:
    return merc_per_px(zoom) * math.cos(math.radians(lat))


def tile_at(x: float, y: float, z: int) -> tuple[int, int]:
    size = WORLD / 2**z
    return int((x + WORLD / 2) // size), int((WORLD / 2 - y) // size)


def tile_bbox(tx: int, ty: int, z: int) -> tuple[float, float, float, float]:
    size = WORLD / 2**z
    x0, y1 = tx * size - WORLD / 2, WORLD / 2 - ty * size
    return x0, y1 - size, x0 + size, y1


@dataclass(frozen=True)
class GeoRef:
    """Lage eines Planbilds: Ecke oben links in Mercator-Metern und Mercator-Meter je Pixel."""

    x: float
    y: float
    per_px: float

    def to_px(self, lat: float, lon: float) -> tuple[float, float]:
        mx, my = project(lat, lon)
        return (mx - self.x) / self.per_px, (self.y - my) / self.per_px

    def bbox_latlon(self, w: int, h: int) -> tuple[float, float, float, float]:
        s, west = unproject(self.x, self.y - h * self.per_px)
        n, east = unproject(self.x + w * self.per_px, self.y)
        return s, west, n, east


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    url: str  # Kacheln mit {x}{y}{z} oder WMS mit {bbox}{w}{h}
    attribution: str
    max_zoom: int = 19
    states: tuple[str, ...] = ()

    @property
    def is_wms(self) -> bool:
        return "{bbox}" in self.url

    def image_url(self, bbox, w: int, h: int) -> str:
        b = ",".join(f"{v:.3f}" for v in bbox)
        return self.url.replace("{bbox}", b).replace("{w}", str(w)).replace("{h}", str(h))

    def tile_url(self, x: int, y: int, z: int) -> str:
        if self.is_wms:
            return self.image_url(tile_bbox(x, y, z), 512, 512)
        return self.url.replace("{x}", str(x)).replace("{y}", str(y)).replace("{z}", str(z))


def _wms(base: str, layer: str, fmt: str = "image/jpeg", style: str = "") -> str:
    return (f"{base}{'&' if '?' in base else '?'}SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS={layer}"
            f"&STYLES={style}&FORMAT={fmt}&CRS=EPSG:3857&BBOX={{bbox}}&WIDTH={{w}}&HEIGHT={{h}}")


def _dop(code: str, name: str, base: str, layer: str, attribution: str, states=None, **kw) -> Source:
    states = states or (code,)
    return Source("dop-" + code.lower(), f"Luftbild {name}", _wms(base, layer, **kw), attribution, 21,
                  tuple("DE-" + s for s in states))


SOURCES: list[Source] = [
    Source("osm", "OpenStreetMap", "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
           "© OpenStreetMap-Mitwirkende"),
    Source("basemap", "basemap.de (amtliche Karte)",
           "https://sgx.geodatenzentrum.de/wmts_basemapde/tile/1.0.0/de_basemapde_web_raster_farbe/"
           "default/GLOBAL_WEBMERCATOR/{z}/{y}/{x}.png",
           "© GeoBasis-DE / BKG, CC BY 4.0"),
    Source("basemap-grau", "basemap.de (grau)",
           "https://sgx.geodatenzentrum.de/wmts_basemapde/tile/1.0.0/de_basemapde_web_raster_grau/"
           "default/GLOBAL_WEBMERCATOR/{z}/{y}/{x}.png",
           "© GeoBasis-DE / BKG, CC BY 4.0"),
    _dop("BW", "Baden-Württemberg", "https://owsproxy.lgl-bw.de/owsproxy/ows/WMS_LGL-BW_ATKIS_DOP_20_C",
         "IMAGES_DOP_20_RGB", "© LGL, www.lgl-bw.de, dl-de/by-2-0"),
    _dop("BY", "Bayern", "https://geoservices.bayern.de/od/wms/dop/v1/dop20", "by_dop20c",
         "Bayerische Vermessungsverwaltung – www.geodaten.bayern.de, CC BY 4.0"),
    _dop("BB", "Berlin und Brandenburg", "https://isk.geobasis-bb.de/mapproxy/dop20c/service/wms", "bebb_dop20c",
         "© GeoBasis-DE/LGB, Geoportal Berlin, dl-de/by-2-0", ("BB", "BE")),
    _dop("HB", "Bremen", "https://geodienste.bremen.de/wms_dop10_2023", "DOP10_2023_HB,DOP10_2023_BHV",
         "Landesamt GeoInformation Bremen, CC BY 4.0", style=","),
    _dop("HH", "Hamburg", "https://geodienste.hamburg.de/wms_dop_zeitreihe_unbelaubt", "dop_zeitreihe_unbelaubt",
         "Freie und Hansestadt Hamburg, LGV, dl-de/by-2-0"),
    _dop("HE", "Hessen", "https://www.gds-srv.hessen.de/cgi-bin/lika-services/ogc-free-images.ows", "he_dop20_rgb",
         "© Hessische Verwaltung für Bodenmanagement und Geoinformation"),
    _dop("MV", "Mecklenburg-Vorpommern", "https://www.geodaten-mv.de/dienste/adv_dop", "mv_dop",
         "© GeoBasis-DE/M-V, CC BY 4.0"),
    _dop("NI", "Niedersachsen", "https://opendata.lgln.niedersachsen.de/doorman/noauth/dop_wms", "ni_dop20",
         "© GeoBasis-DE/LGLN, CC BY 4.0"),
    _dop("NW", "Nordrhein-Westfalen", "https://www.wms.nrw.de/geobasis/wms_nw_dop", "nw_dop_rgb",
         "Geobasis NRW, dl-de/zero-2-0"),
    _dop("RP", "Rheinland-Pfalz", "https://geo4.service24.rlp.de/wms/rp_dop20.fcgi", "rp_dop20",
         "© GeoBasis-DE / LVermGeoRP, dl-de/by-2-0, www.lvermgeo.rlp.de"),
    _dop("SL", "Saarland", "https://geoportal.saarland.de/freewms/truedop", "sl_dop20_rgb",
         "© GeoBasis DE/LVGL-SL, dl-de/by-2-0"),
    _dop("SN", "Sachsen", "https://geodienste.sachsen.de/wms_geosn_dop-rgb/guest", "sn_dop_020",
         "© GeoSN, dl-de/by-2-0"),
    _dop("ST", "Sachsen-Anhalt",
         "https://www.geodatenportal.sachsen-anhalt.de/wss/service/ST_LVermGeo_DOP_WMS_OpenData/guest",
         "lsa_lvermgeo_dop20_2", "© GeoBasis-DE/LVermGeo ST, dl-de/by-2-0"),
    _dop("SH", "Schleswig-Holstein", "https://dienste.gdi-sh.de/WMS_SH_DOP20col_OpenGBD", "sh_dop20_rgb",
         "© GeoBasis-DE/LVermGeo SH, CC BY 4.0"),
    _dop("TH", "Thüringen", "https://www.geoproxy.geoportal-th.de/geoproxy/services/DOP", "th_dop",
         "© GDI-Th, dl-de/by-2-0"),
]


def source(key: str) -> Source:
    return next((s for s in SOURCES if s.key == key), SOURCES[0])


def aerial_for(state: str) -> Source | None:
    return next((s for s in SOURCES if state in s.states), None)


def is_aerial(attribution: str) -> bool:
    """Stammt ein Planbild aus einem Luftbild? Eigene Quellen gelten als Karte."""
    return any(s.states and attribution.startswith(s.attribution) for s in SOURCES)


def fit_tiles(ref: GeoRef, w: int, h: int, s: Source) -> tuple[float, int]:
    """Für einen Planausschnitt: Vergrößerung des Bildes gegenüber dem Plan und Zoomstufe der Kacheln."""
    side = max(w, h, 1)
    f = min(2, 5000 / side) if s.is_wms else min(1, 2400 / side)
    z = math.ceil(math.log2(WORLD / (512 if s.is_wms else TILE) / (ref.per_px / f)) - 0.35)
    return f, max(3, min(z, s.max_zoom))


def custom_source(url: str) -> Source | None:
    """Eigene Quelle, z. B. mit eigenem Zugangsschlüssel."""
    url = url.strip()
    ok = url.startswith(("https://", "http://")) and (
        all(k in url for k in ("{x}", "{y}", "{z}")) or all(k in url for k in ("{bbox}", "{w}", "{h}")))
    return Source("eigene", "Eigene Karte", url, "Eigene Kartenquelle", 22) if ok else None


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float
    state: str = ""
    short: str = ""


def short_name(name: str, address: dict) -> str:
    """Anschrift in üblicher Schreibweise: Straße Hausnummer, PLZ Ort."""
    road, no = address.get("road"), address.get("house_number")
    parts = [x.strip() for x in name.split(",")]
    if road and no:
        first = f"{road} {no}"
    elif len(parts) > 1 and re.fullmatch(r"\d+\s?[a-zA-Z]?(\s?[-/]\s?\d*\w?)?", parts[0]):
        first = f"{parts[1]} {parts[0]}"
    else:
        first = parts[0]
    town = next((address[k] for k in ("city", "town", "village", "municipality") if address.get(k)), "")
    place = " ".join(x for x in (address.get("postcode", ""), town) if x)
    return f"{first}, {place}" if place and town != first else first


def parse_places(text: str) -> list[Place]:
    out = []
    for e in json.loads(text):
        try:
            out.append(Place(e["display_name"], float(e["lat"]), float(e["lon"]),
                             e.get("address", {}).get("ISO3166-2-lvl4", ""),
                             short_name(e["display_name"], e.get("address", {}))))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return out


def _number(text: str) -> float | None:
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)", text or "")
    return float(m[1].replace(",", ".")) if m else None


def building_height(tags: dict) -> float:
    if h := _number(tags.get("height", "")):
        return h
    if n := _number(tags.get("building:levels", "")):
        return n * 3.0 + 1.5
    return 3.0 if tags.get("building") in ("garage", "garages", "shed", "carport") else 6.0


def buildings_query(bbox: tuple[float, float, float, float]) -> str:
    b = ",".join(f"{v:.6f}" for v in bbox)
    return f'[out:json][timeout:25];(way["building"]({b});relation["building"]["type"="multipolygon"]({b}););out tags geom;'


def _rings(lines: list[list]) -> list:
    """Setzt Teilstücke eines Umrisses zusammen."""
    return list(polygonize(unary_union([LineString(p) for p in lines if len(p) > 1]))) if lines else []


def parse_buildings(text: str, ref: GeoRef) -> list[tuple[list[tuple[float, float]], float, list]]:
    """Je Gebäude Umriss, Höhe und Innenhöfe. Wirft ValueError, wenn der Dienst nichts Brauchbares liefert."""
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("elements"), list):
        raise ValueError("unerwartete Antwort")
    if "error" in str(data.get("remark", "")):
        raise ValueError("der Kartendienst ist überlastet")

    def px(e):
        return [ref.to_px(p["lat"], p["lon"]) for p in e.get("geometry") or [] if p]
    out = []
    try:
        for e in data["elements"]:
            h = building_height(e.get("tags", {}))
            if e.get("type") == "relation":
                parts = e.get("members", [])
                inner = _rings([px(m) for m in parts if m.get("role") == "inner"])
                for o in _rings([px(m) for m in parts if m.get("role") != "inner"]):
                    o = Polygon(o.exterior)
                    holes = [list(i.exterior.coords)[:-1] for i in inner if o.contains(i.representative_point())]
                    out.append((list(o.exterior.coords)[:-1], h, holes))
                continue
            pts = px(e)
            if len(pts) > 1 and pts[0] == pts[-1]:
                pts.pop()
            if len(pts) >= 3:
                out.append((pts, h, []))
    except (AttributeError, KeyError, TypeError) as err:
        raise ValueError("unerwartete Antwort") from err
    return out
