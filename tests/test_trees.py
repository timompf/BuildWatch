"""Bäume und Gegenstände: setzen, Krone ändern, Sicht verdecken."""
import math

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from buildwatch import catalog, coverage, layers, trees
from buildwatch.model import Obstacle, Settings, Sheet
from buildwatch.ui import render
from test_ui import click, drag, win, with_plan  # noqa: F401


def crown(win):
    return next(f for f in win.inspector.forms if isinstance(f.targets[0], trees.Crown)).targets[0]


def test_place_tree_and_change_its_crown(win, qtbot):
    s = with_plan(win)
    win.tool_actions["tree"].trigger()
    click(qtbot, win, 300, 300)
    o = s.obstacles[-1]
    assert (o.kind, o.solid, o.closed, o.height) == ("tree", True, True, 8.0) and win.canvas.tool == "select"
    assert win.doc.selection == {o.id} and trees.is_ring(o) and crown(win).diameter == 5.0
    assert layers.of(o) == "walls"
    crown(win).diameter = 8
    win.doc.commit()
    assert trees.radius(o) * s.m_per_px == pytest.approx(4) and trees.trunk(o) == pytest.approx((300, 300), abs=2)
    # ein Griff statt sechzehn Ecken
    (kind, at, _), = win.canvas._handles()
    assert kind == "crown"
    x, y = win.canvas.to_img(at)
    drag(qtbot, win, (x, y), (x + 50, y))
    assert trees.is_ring(o) and trees.radius(o) == pytest.approx(250, abs=4)
    win.doc.undo()
    assert trees.radius(win.doc.sheet.obstacles[-1]) == pytest.approx(200, abs=1)


def test_drag_while_placing_sets_the_crown(win, qtbot):
    s = with_plan(win)
    win.tool_actions["tree"].trigger()
    drag(qtbot, win, (300, 300), (400, 300))
    assert len(s.obstacles) == 1 and trees.radius(s.obstacles[0]) == pytest.approx(100, abs=4)


def test_tree_without_scale(win, qtbot):
    s = with_plan(win, mpp=None)
    win.canvas.place_tree(300, 300)
    assert trees.is_ring(s.obstacles[0]) and not any(isinstance(f.targets[0], trees.Crown) for f in win.inspector.forms)


def test_draw_object_with_name(win, qtbot):
    s = with_plan(win)
    win.tool_actions["object"].trigger()
    for x, y in ((300, 300), (400, 300), (400, 380)):
        click(qtbot, win, x, y)
    qtbot.keyClick(win.canvas, Qt.Key.Key_Return)
    o = s.obstacles[-1]
    assert (o.kind, o.solid, o.closed, o.height) == ("object", True, True, 2.0)
    before = win.canvas.grab().toImage()
    o.name = "Container"
    win.doc.touch()
    QApplication.processEvents()
    assert win.canvas.grab().toImage() != before


@pytest.mark.parametrize("kind", ["tree", "object"])
def test_blocks_the_view_up_to_its_height(kind):
    s = Sheet(width=1000, height=1000, m_per_px=0.1)
    d = catalog.create("cam_bullet", 500, 900)
    d.bearing, d.height = 0.0, 4.0
    s.devices.append(d)
    free = coverage.compute(s, d, Settings()).visible.area
    o = Obstacle(kind=kind, points=trees.ring(500, 850, 10), closed=True, solid=True, height=catalog.OBSTACLE_HEIGHT[kind])
    s.obstacles.append(o)
    seen = coverage.compute(s, d, Settings()).visible.area
    assert seen < free
    o.height = 1.0  # niedriger als das Ziel
    assert coverage.compute(s, d, Settings()).visible.area == pytest.approx(free, rel=0.01)


def test_free_shape_is_no_ring():
    o = Obstacle(kind="tree", points=trees.ring(0, 0, 10), closed=True, solid=True)
    assert trees.is_ring(o)
    o.points[3] = (99, 99)
    assert not trees.is_ring(o) and not trees.is_ring(Obstacle(kind="wall", points=trees.ring(0, 0, 10)))
    assert math.isclose(trees.radius(Obstacle(points=trees.ring(5, 5, 3))), 3)
    assert set(catalog.OBSTACLES) == set(catalog.OBSTACLE_HEIGHT) and render.OBSTACLE_COLORS.keys() == catalog.OBSTACLES.keys()
