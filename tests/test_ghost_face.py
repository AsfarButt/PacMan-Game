"""
tests/test_ghost_face.py – Pure unit tests for eye and pupil geometry.

No pygame imports allowed.
"""

from __future__ import annotations
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.types import Direction
from gui.ghost_face import DEFAULT_EYE_CFG, eye_geometry


def test_pupils_move_toward_direction():
    """Pupils shift in the direction of movement."""
    size = 100.0
    # Right: pupil_x should be greater than eye center_x
    geo_right = eye_geometry(size, DEFAULT_EYE_CFG, Direction.RIGHT)
    assert geo_right.left.pupil_x > geo_right.left.center_x
    assert math.isclose(geo_right.left.pupil_y, geo_right.left.center_y)

    # Left: pupil_x should be less than eye center_x
    geo_left = eye_geometry(size, DEFAULT_EYE_CFG, Direction.LEFT)
    assert geo_left.left.pupil_x < geo_left.left.center_x
    assert math.isclose(geo_left.left.pupil_y, geo_left.left.center_y)

    # Down: pupil_y should be greater than eye center_y
    geo_down = eye_geometry(size, DEFAULT_EYE_CFG, Direction.DOWN)
    assert geo_down.left.pupil_y > geo_down.left.center_y
    assert math.isclose(geo_down.left.pupil_x, geo_down.left.center_x)

    # Up: pupil_y should be less than eye center_y
    geo_up = eye_geometry(size, DEFAULT_EYE_CFG, Direction.UP)
    assert geo_up.left.pupil_y < geo_up.left.center_y
    assert math.isclose(geo_up.left.pupil_x, geo_up.left.center_x)


def test_direction_none_defaults_up():
    """Direction.NONE defaults to looking up (toward house door)."""
    size = 50.0
    geo = eye_geometry(size, DEFAULT_EYE_CFG, Direction.NONE)
    assert geo.left.pupil_y < geo.left.center_y
    assert math.isclose(geo.left.pupil_x, geo.left.center_x)


def test_geometry_scales_linearly_with_sprite_size():
    """All positions, radii, and travel scale linearly with sprite_size."""
    s1 = 40.0
    s2 = 80.0
    ratio = s2 / s1

    g1 = eye_geometry(s1, DEFAULT_EYE_CFG, Direction.RIGHT)
    g2 = eye_geometry(s2, DEFAULT_EYE_CFG, Direction.RIGHT)

    assert math.isclose(g2.left.center_x, g1.left.center_x * ratio)
    assert math.isclose(g2.left.center_y, g1.left.center_y * ratio)
    assert math.isclose(g2.left.radius_x, g1.left.radius_x * ratio)
    assert math.isclose(g2.left.pupil_radius, g1.left.pupil_radius * ratio)
    assert math.isclose(
        g2.left.pupil_x - g2.left.center_x,
        (g1.left.pupil_x - g1.left.center_x) * ratio,
    )
