"""Ab wo eine Höhe gilt: gleicher Bezug in Eigenschaften, Listen, Dokumenten und Berechnung."""
import math

import pytest

from buildwatch import calc, floors, optics
from buildwatch.model import Floor, Obstacle, Zone
from buildwatch.ui import report
from buildwatch.ui.widgets import Slot
from test_floors import cam, house
from test_ui import win  # noqa: F401


@pytest.fixture
def plan(win):  # noqa: F811
    s = house()
    s.floors.append(Floor("Keller", -2.6, True, "ke"))
    s.id = win.doc.sheet.id if win.doc.sheet else s.id
    win.doc.project.sheets = [s]
    win.doc.replaced.emit()
    return win, s


def hints(win, *ids):
    win.doc.select(list(ids))
    win.inspector.rebuild()
    return "\n".join(w.text() for w in win.inspector.widget().findChildren(Slot))


def test_hint_names_the_level_and_the_height_above_ground(plan):
    win, s = plan
    out, up, low = cam(s, 300, 400), cam(s, 300, 310, "ba", height=2.8), cam(s, 300, 250, "ke", height=2.0)
    assert "Gilt ab Gelände, Ebene „Außen“." in hints(win, out.id)
    assert "Gilt ab Fußboden „Balkon“.\n5,80 m über Gelände" in hints(win, up.id)
    assert "0,60 m unter Gelände" in hints(win, low.id)
    reader = cam(s, 300, 310, "ba", type="reader", height=1.1)
    assert "4,10 m über Gelände" in hints(win, reader.id)
    text = hints(win, up.id, cam(s, 310, 310, "ba", height=1.0).id)
    assert "Gilt ab Fußboden „Balkon“." in text and "über Gelände" not in text


def test_hint_of_walls_zones_buildings_and_floors(plan):
    win, s = plan
    w = Obstacle(points=[(250, 320), (350, 320)], height=1.0, floor="", also=["ba"])
    z = Zone(points=[(250, 300), (350, 300), (350, 320)], floor="ba")
    s.obstacles.append(w)
    s.zones.append(z)
    assert "Oberkante 1,00 m über Gelände und 4,00 m über Gelände" in hints(win, w.id)
    assert "Zielhöhe 1,60 m ab Fußboden „Balkon“.\n4,60 m über Gelände" in hints(win, z.id)
    s.obstacles[0].also = ["ba"]  # ein Gebäude steht nur einmal
    assert "Gilt ab Gelände" in hints(win, s.obstacles[0].id)
    win.doc.set_floor("ba")
    assert "3,00 m über Gelände. Alle Höhen" in hints(win)
    win.doc.set_floor("")
    assert "Gelände ist 0,00 m" in hints(win)
    assert any("Gilt ab dem Boden des Geschosses" in w.text() for w in win.project.widget().findChildren(Slot))


def test_plan_with_one_level_does_not_claim_ground(plan):
    win, s = plan
    s.floors = []
    d = cam(s, 300, 400)
    assert "Gilt ab dem Boden des Plans." in hints(win, d.id)
    assert floors.height_text(s, d) == "2,50 m über Boden"


def test_lists_and_documents_use_the_same_reference(plan):
    win, s = plan
    d = cam(s, 300, 310, "ba", height=2.8)
    d.name = "K1"
    head, rows = report.device_rows(win.doc)
    row = dict(zip(head, next(r for r in rows if r[0] == "K1")))
    assert (row["Höhe ab Boden (m)"], row["Über Gelände (m)"]) == ("2,80", "5,80")
    assert floors.height_text(s, d) == "2,80 m über Fußboden, 5,80 m über Gelände"
    d.floor = ""
    assert floors.height_text(s, d) == "2,80 m über Gelände"


def test_target_beyond_the_balcony_stands_on_the_ground(plan):
    _, s = plan
    d = cam(s, 300, 310, "ba", bearing=180, height=2.5, lpr=True, lpr_dist=10.0)
    near, far = (calc.density_at(s, d, x, 1.6) for x in (0.5, 10))
    assert far == pytest.approx(optics.density(d.res_w, d.hfov, math.hypot(10, 0.9), d.lens))  # ohne Fläche endet der Boden nirgends
    s.obstacles.append(Obstacle(kind="area", points=[(250, 300), (350, 300), (350, 320), (250, 320)], closed=True, floor="ba"))
    assert calc.density_at(s, d, 0.5, 1.6) == near
    assert calc.density_at(s, d, 10, 1.6) == pytest.approx(optics.density(d.res_w, d.hfov, math.hypot(10, 3.9), d.lens))
    assert calc.plate(s, d).angle_v == pytest.approx(math.degrees(math.atan2(5.0, 10)))
