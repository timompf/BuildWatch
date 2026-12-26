import math
import pytest
from buildwatch import geo


def test_projection_roundtrip():
    x, y = geo.project(52.5162746, 13.3777041)
    lat, lon = geo.unproject(x, y)
    assert (lat, lon) == pytest.approx((52.5162746, 13.3777041))
    assert geo.project(0, 0) == pytest.approx((0, 0), abs=1e-6)


def test_ground_resolution():
    # 1 Bildpixel bei Zoom 19 in Berlin
    assert geo.ground_m_per_px(52.5162746, 19) == pytest.approx(0.1817, rel=1e-3)


def test_tile_covers_point():
    x, y = geo.project(52.5162746, 13.3777041)
    tx, ty = geo.tile_at(x, y, 17)
    x0, y0, x1, y1 = geo.tile_bbox(tx, ty, 17)
    assert x0 <= x <= x1 and y0 <= y <= y1
    assert (tx, ty) == (70406, 42987)


def test_every_state_has_aerial_images():
    codes = {c for s in geo.SOURCES for c in s.states}
    assert codes == {"DE-" + c for c in "BW BY BE BB HB HH HE MV NI NW RP SL SN ST SH TH".split()}
    assert geo.aerial_for("DE-BE").key == geo.aerial_for("DE-BB").key
    assert geo.aerial_for("FR-75") is None


def test_urls():
    osm = geo.source("osm")
    assert osm.tile_url(3, 4, 5) == "https://tile.openstreetmap.org/5/3/4.png"
    u = geo.source("dop-by").tile_url(70406, 42987, 17)
    assert "BBOX=" in u and "CRS=EPSG:3857" in u and "LAYERS=by_dop20c" in u and "WIDTH=512" in u
    x0, y0, x1, y1 = map(float, u.split("BBOX=")[1].split("&")[0].split(","))
    assert x1 - x0 == pytest.approx(y1 - y0) and x1 > x0
    assert all(s.attribution for s in geo.SOURCES)
    assert all(s.url.startswith("https://") for s in geo.SOURCES)


def test_custom_source():
    s = geo.custom_source("https://example.org/{z}/{x}/{y}.png")
    assert s.tile_url(1, 2, 3) == "https://example.org/3/1/2.png"
    assert geo.custom_source("ftp://x") is None
    assert geo.custom_source("https://example.org/karte") is None
    w = geo.custom_source("https://example.org/wms?LAYERS=a&BBOX={bbox}&WIDTH={w}&HEIGHT={h}&CRS=EPSG:3857")
    assert "BBOX=" in w.tile_url(1, 1, 1)


def test_search_result_parsing():
    r = geo.parse_places('[{"lat":"48.1","lon":"11.5","display_name":"Haus, München","address":{"ISO3166-2-lvl4":"DE-BY"}},{"x":1}]')
    assert len(r) == 1 and r[0].state == "DE-BY" and r[0].lat == 48.1
    with pytest.raises(ValueError):
        geo.parse_places("<html>")


def test_buildings_to_image_pixels():
    ref = geo.GeoRef(*geo.project(52.0, 10.0), 0.25)  # Ecke oben links, Mercator-Meter je Pixel
    lat, lon = geo.unproject(ref.x + 100, ref.y - 50)
    text = '{"elements":[{"type":"way","tags":{"building":"yes","building:levels":"2"},"geometry":[' + ",".join(
        f'{{"lat":{la},"lon":{lo}}}' for la, lo in [(lat, lon), (lat, lon + 1e-4), (lat - 1e-4, lon + 1e-4), (lat, lon)]) + ']},{"type":"way"}]}'
    b = geo.parse_buildings(text, ref)
    assert len(b) == 1
    pts, height, holes = b[0]
    assert pts[0] == pytest.approx((400, 200), abs=0.01)
    assert len(pts) == 3 and height == pytest.approx(7.5)


def test_building_height_tags():
    assert geo.building_height({"height": "9,5 m"}) == 9.5
    assert geo.building_height({"building": "garage"}) == 3.0
    assert geo.building_height({"building:levels": "x"}) == 6.0
