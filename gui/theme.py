"""
gui/theme.py – Central colour palette, dimensions, and visual scaling constants.

Single source of truth for GUI presentation. Changing visual design here
does not affect game logic or grid rules.
"""

from __future__ import annotations

# Ghost normal body colours indexed by ghost_id:
# 0: Blinky (red), 1: Pinky (pink), 2: Inky (cyan), 3: Clyde (orange)
GHOST_COLORS: list[tuple[int, int, int]] = [
    (230,  50,  50),   # 0 Blinky – red
    (255, 184, 255),   # 1 Pinky  – pink
    ( 50, 220, 220),   # 2 Inky   – cyan
    (255, 184,  82),   # 3 Clyde  – orange
]

# Ghost frightened / scared appearance
FRIGHTENED_COLOR: tuple[int, int, int] = ( 36,  48, 220)       # classic dark blue
FRIGHTENED_FLASH_COLOR: tuple[int, int, int] = (240, 240, 255) # bright white-blue
PUPIL_COLOR: tuple[int, int, int] = ( 20,  30, 160)            # deep dark blue for pupils
EYE_WHITE_COLOR: tuple[int, int, int] = (255, 255, 255)        # sclera

# Pellets
PELLET_COLOR: tuple[int, int, int] = (255, 220, 180)           # cream dot
POWER_PELLET_COLOR: tuple[int, int, int] = (255, 240, 140)     # bright pulsing yellow

# Pac-Man
PACMAN_COLOR: tuple[int, int, int] = (255, 220,   0)           # classic yellow

# Walls & Environment
WALL_COLOR: tuple[int, int, int] = ( 33,  33, 220)             # neon blue border
WALL_GLOW: tuple[int, int, int, int] = ( 33,  33, 220, 60)     # translucent glow
WALL_FILL: tuple[int, int, int] = (  6,   6,  14)              # near-black interior of walls
FLOOR_COLOR: tuple[int, int, int] = (  0,   0,   0)            # black floor
DOOR_COLOR: tuple[int, int, int] = (255, 100, 200)             # pink door
BG_COLOR: tuple[int, int, int] = (  0,   0,   0)

# Alignment overlay colours
ALIGN_WALL_COLOR: tuple[int, int, int, int] = (220,  40,  40,  80)   # translucent red
ALIGN_FLOOR_COLOR: tuple[int, int, int] = ( 40, 200,  60)            # thin green outline
ALIGN_GRID_COLOR: tuple[int, int, int, int] = (100, 255, 100, 100)   # 5-tile grid line

# Scale constants
GHOST_SCALE: float = 1.0     # ghost sprite matches full tile size
PACMAN_SCALE: float = 0.9    # Pac-Man slightly smaller for comfortable clearance
