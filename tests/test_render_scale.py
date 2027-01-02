"""Maßstabsleiste: Rundungsfehler knapp unter einer Zehnerpotenz dürfen das Zeichnen nicht abbrechen."""
import math

import pytest

from buildwatch.ui import render


@pytest.mark.parametrize("length", [0.01, 0.1, 1.0, 10.0, 100.0, 1000.0])
def test_scale_bar_just_below_a_power_of_ten(length):
    w, text = render.scale_bar(1.0, math.nextafter(length, 0))
    assert w == pytest.approx(1.0) and text[0] == "1"


def test_scale_bar_always_fits():
    for i in range(1, 4000):
        m = i * 0.0137
        assert 0.39 < render.scale_bar(130, m / 130)[0] / 130 <= 1 + 1e-9
