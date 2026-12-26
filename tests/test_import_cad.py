import ezdxf
import pytest
from ezdxf import units
from PySide6.QtGui import QColor

from buildwatch import importer


def house(path, unit, k, stray=False, wide=12):
    d = ezdxf.new("R2010", setup=True)
    d.units = unit
    m = d.modelspace()
    m.add_lwpolyline([(0, 0), (wide * k, 0), (wide * k, 8 * k), (0, 8 * k)], close=True, dxfattribs={"color": 7})
    m.add_line((5 * k, 0), (5 * k, 8 * k), dxfattribs={"color": 1})
    for i in range(30):
        m.add_circle((k * (1 + i % 10), k * (1 + i % 6)), 0.2 * k)
    m.add_text("Büro", height=0.4 * k).set_placement((6 * k, 4 * k))
    if stray:
        m.add_line((9000 * k, 9000 * k), (9001 * k, 9000 * k))
    d.saveas(path)
    return path


@pytest.mark.parametrize("unit,k", [(units.MM, 1000), (units.CM, 100), (units.M, 1)])
@pytest.mark.parametrize("stray", [False, True])
def test_scale_is_exact_in_every_unit(qapp, tmp_path, unit, k, stray):
    imp = importer.load_dxf(house(tmp_path / "Haus.dxf", unit, k, stray))
    s = imp.sheet
    assert s.name == "Haus" and s.width == 5000
    # Außenwände im Bild suchen und mit 12 m vergleichen
    row = imp.image.height() * 3 // 100 + 40
    dark = [x for x in range(imp.image.width()) if QColor(imp.image.pixel(x, imp.image.height() // 2 + 7)).lightness() < 200]
    assert (dark[-1] - dark[0]) * s.m_per_px == pytest.approx(12, abs=0.03)
    assert "Einheit" in s.scale_source and type(s.m_per_px) is float  # sonst scheitert das Zeichnen


def test_without_unit_the_scale_stays_open(qapp, tmp_path):
    assert importer.load_dxf(house(tmp_path / "a.dxf", 0, 1)).sheet.m_per_px is None


def test_broken_and_empty_files(qapp, tmp_path):
    f = tmp_path / "x.dxf"
    f.write_text("Unsinn")
    with pytest.raises(importer.ImportFailed):
        importer.load_dxf(f)
    ezdxf.new().saveas(f)
    with pytest.raises(importer.ImportFailed):
        importer.load_dxf(f)
    g = tmp_path / "x.dwg"
    g.write_bytes(b"AC1027 kaputt")
    with pytest.raises(importer.ImportFailed):
        importer.load_dwg(g)
