"""
gui/ghost_face.py – Pure mathematical calculations for ghost eye placement.

Zero pygame imports. Completely unit-testable without a display.

Calculates:
- Eye geometry (white ellipse centre & radii, pupil centre & radius)
- Direction unit vector from (dc, dr)
- Ease interpolation for smooth eye gaze movement
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Any

from engine.types import Direction


DEFAULT_EYE_CFG: dict[str, Any] = {
    "eye_left": [0.34, 0.42],
    "eye_right": [0.66, 0.42],
    "eye_radius": 0.13,
    "pupil_radius": 0.065,
    "pupil_travel": 0.05,
}


@dataclass(frozen=True)
class SingleEye:
    """Position and dimension of one eye and its pupil."""
    center_x: float
    center_y: float
    radius_x: float
    radius_y: float
    pupil_x: float
    pupil_y: float
    pupil_radius: float


@dataclass(frozen=True)
class EyeGeometry:
    """Geometric configuration for both left and right eyes."""
    left: SingleEye
    right: SingleEye


def direction_to_unit_vector(direction: Direction) -> tuple[float, float]:
    """Convert a Direction enum into screen unit vector (dc, dr).

    Screen conventions:
      - RIGHT: (+1.0,  0.0)
      - LEFT:  (-1.0,  0.0)
      - DOWN:  ( 0.0, +1.0)
      - UP:    ( 0.0, -1.0)
      - NONE:  ( 0.0, -1.0) default looking up toward door
    """
    if direction == Direction.RIGHT:
        return (1.0, 0.0)
    elif direction == Direction.LEFT:
        return (-1.0, 0.0)
    elif direction == Direction.DOWN:
        return (0.0, 1.0)
    elif direction == Direction.UP:
        return (0.0, -1.0)
    return (0.0, -1.0)  # default upward gaze


def eye_geometry(
    sprite_size: float,
    cfg: dict[str, Any] | None = None,
    direction: Direction = Direction.NONE,
    unit_vec: tuple[float, float] | None = None,
) -> EyeGeometry:
    """Return EyeGeometry for both eyes scaled to sprite_size.

    All geometry values scale linearly with sprite_size.
    Pupils are shifted in the direction vector by pupil_travel * sprite_size.
    """
    if cfg is None:
        cfg = DEFAULT_EYE_CFG

    eye_left = cfg.get("eye_left", DEFAULT_EYE_CFG["eye_left"])
    eye_right = cfg.get("eye_right", DEFAULT_EYE_CFG["eye_right"])
    eye_r = cfg.get("eye_radius", DEFAULT_EYE_CFG["eye_radius"]) * sprite_size
    pup_r = cfg.get("pupil_radius", DEFAULT_EYE_CFG["pupil_radius"]) * sprite_size
    travel = cfg.get("pupil_travel", DEFAULT_EYE_CFG["pupil_travel"]) * sprite_size

    if unit_vec is not None:
        ux, uy = unit_vec
    else:
        ux, uy = direction_to_unit_vector(direction)

    # Left eye
    lx = eye_left[0] * sprite_size
    ly = eye_left[1] * sprite_size
    left = SingleEye(
        center_x=lx,
        center_y=ly,
        radius_x=eye_r,
        radius_y=eye_r * 1.15,  # slightly tall oval like classic Pac-Man
        pupil_x=lx + ux * travel,
        pupil_y=ly + uy * travel,
        pupil_radius=pup_r,
    )

    # Right eye
    rx = eye_right[0] * sprite_size
    ry = eye_right[1] * sprite_size
    right = SingleEye(
        center_x=rx,
        center_y=ry,
        radius_x=eye_r,
        radius_y=eye_r * 1.15,
        pupil_x=rx + ux * travel,
        pupil_y=ry + uy * travel,
        pupil_radius=pup_r,
    )

    return EyeGeometry(left=left, right=right)
