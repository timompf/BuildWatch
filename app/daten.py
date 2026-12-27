"""Schreibt die Angaben, die App und Programm teilen: Kartenquellen, Stufen, Geräte, Geschosse.

Aufruf aus dem Quellordner: python app/daten.py
"""
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).parent.parent))
from buildwatch import catalog, floors, geo, store, trees  # noqa: E402

WEB = Path(__file__).parent / "web"


def files() -> dict[str, str]:
    d = {
        "format": store.FORMAT,
        "karten": [dict(key=s.key, name=s.name, url=s.url, quelle=s.attribution, zoom=s.max_zoom, wms=s.is_wms, laender=s.states)
                   for s in geo.SOURCES if s.key == "osm" or s.key.startswith("dop-")],
        "suche": geo.NOMINATIM,
        "umrisse": geo.OVERPASS,
        "stufen": {k: [dict(name=v.name, px_m=v.px_m, farbe=v.color, hinweis=v.hint) for v in lv] for k, (_, lv) in catalog.NORMS.items()},
        "geraete": {t.key: dict(name=t.label, gruppe=t.group, bereich=t.coverage != "none") for t in catalog.TYPES.values()},
        "hindernisse": {k: dict(name=n, hoehe=catalog.OBSTACLE_HEIGHT[k], fest=k in catalog.SOLID) for k, n in catalog.OBSTACLES.items()},
        "leuchte": dict(kuerzel=catalog.get("lamp").prefix, vorgabe=catalog.get("lamp").defaults),
        "krone": trees.CROWN_M,
        "geschosse": [dict(name=n, base=b, indoor=i) for n, b, i in floors.PRESETS],
    }
    hosts = {urlparse(u).hostname for u in [geo.NOMINATIM, *geo.OVERPASS, *(k["url"] for k in d["karten"])]}
    return {"daten.js": "// Erzeugt von app/daten.py, nicht von Hand ändern\nexport default " + json.dumps(d, ensure_ascii=False, indent=1) + ";\n",
            "netz.txt": "\n".join(sorted(hosts)) + "\n"}


if __name__ == "__main__":
    for name, text in files().items():
        (WEB / name).write_text(text, encoding="utf-8")
