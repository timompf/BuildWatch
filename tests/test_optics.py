import math
import pytest
from buildwatch import optics as o


def test_density_reference_value():
    assert o.density(2688, 90, 10, "rect") == pytest.approx(134.4)


@pytest.mark.parametrize("lens,hfov", [("rect", 30), ("rect", 104), ("ftheta", 180)])
def test_distance_is_inverse_of_density(lens, hfov):
    d = o.distance_for(125, 2688, hfov, lens)
    assert o.density(2688, hfov, d, lens) == pytest.approx(125)


def test_focal_and_angle_are_inverse():
    assert o.hfov_from_focal(2.8, 5.6) == pytest.approx(90)
    assert o.focal_from_hfov(o.hfov_from_focal(6, 5.6), 5.6) == pytest.approx(6)


def test_very_wide_angles_never_use_the_flat_lens_formula():
    assert o.effective_lens("rect", 170) == "ftheta"
    assert o.density(2688, 180, 10, "rect") > 0


def test_near_limit_below_camera():
    # untere Bildkante 45° nach unten, 2 m Höhenunterschied
    near, far = o.vertical_limits(3.6, 1.6, 20, 50)
    assert near == pytest.approx(2.0)
    assert math.isinf(far)


def test_steep_camera_has_far_limit():
    near, far = o.vertical_limits(4.6, 1.6, 60, 30)
    assert near == pytest.approx(3 / math.tan(math.radians(75)))
    assert far == pytest.approx(3.0)


def test_camera_below_target_height():
    near, far = o.vertical_limits(1.0, 1.6, 0, 40)
    assert near == pytest.approx(0.6 / math.tan(math.radians(20)))
    assert math.isinf(far)
    assert o.vertical_limits(1.0, 1.6, 45, 40) is None


def test_camera_at_target_height():
    assert o.vertical_limits(1.6, 1.6, 0, 40) == (0.0, math.inf)


def test_straight_down_covers_the_spot_below():
    near, far = o.vertical_limits(4.6, 1.6, 90, 60)
    assert near == 0
    assert far == pytest.approx(3 * math.tan(math.radians(30)))


def test_auto_tilt_reaches_the_target_distance():
    tilt = o.auto_tilt(3.5, 1.6, 50, 20)
    near, far = o.vertical_limits(3.5, 1.6, tilt, 50)
    assert far == pytest.approx(20, rel=1e-3)
    assert near < 3
