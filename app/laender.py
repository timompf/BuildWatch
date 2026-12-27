"""Schreibt web/laender.js: vereinfachte Landesgrenzen, damit die App das passende Luftbild ohne Anfrage im Netz findet.

Nur bei neuen Verwaltungsgrenzen nötig. Aufruf aus dem Quellordner: python app/laender.py
"""
import json
import urllib.request
from pathlib import Path

import shapely
from shapely.geometry import shape

QUELLE = ("https://sgx.geodatenzentrum.de/wfs_vg250?service=WFS&version=2.0.0&request=GetFeature"
          "&typeNames=vg250:vg250_lan&srsName=EPSG:4326&outputFormat=application/json")
KENNUNG = dict(zip(["%02d" % n for n in range(1, 17)], "SH HH NI HB NW HE RP BW BY SL BE BB MV SN ST TH".split()))


def ring(coords) -> list[int]:
    """Tausendstel Grad: erst der Anfangspunkt, dann die Schritte. Gut 70 m genau, die Vereinfachung liegt darüber."""
    out, vor = [], (0, 0)
    for x, y in coords[:-1]:
        p = (round(x * 1000), round(y * 1000))
        if p != vor:
            out += [p[0] - vor[0], p[1] - vor[1]]
        vor = p
    return out


def main():
    with urllib.request.urlopen(QUELLE, timeout=120) as r:
        daten = json.load(r)
    teile = {}
    for f in daten["features"]:
        teile.setdefault("DE-" + KENNUNG[f["properties"]["ags"][:2]], []).append(shapely.make_valid(shape(f["geometry"])))
    glatt = shapely.coverage_simplify([shapely.union_all(t) for t in teile.values()], 0.003)
    out = {land: [ring(r.coords) for p in shapely.get_parts(g) if p.area > 2e-5 for r in (p.exterior, *p.interiors)]
           for land, g in zip(teile, glatt)}
    (Path(__file__).parent / "web/laender.js").write_text(
        "// Erzeugt von app/laender.py. Verwaltungsgebiete 1:250 000, © BKG, dl-de/by-2-0, vereinfacht\nexport default "
        + json.dumps(out, separators=(",", ":")).replace('],"', '],\n"') + ";\n", encoding="utf-8")


if __name__ == "__main__":
    main()
