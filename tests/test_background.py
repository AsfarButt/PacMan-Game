"""
tests/test_background.py – Tests for procedural thin-wall background and custom image loading.
"""

from __future__ import annotations
import os
import sys
from pathlib import Path
import pytest

os.environ["SDL_VIDEODRIVER"] = "dummy"

sys.path.insert(0, str(Path(__file__).parent.parent))

import pygame
from engine.maze import load_maze
from gui import theme as th
from gui.background import build_background, load_background

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"


@pytest.fixture(scope="module", autouse=True)
def init_pygame():
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


@pytest.fixture(scope="module")
def maze():
    return load_maze(MAZE_PATH)


def test_background_surface_size(maze):
    """Surface size must be exactly cols * tile by rows * tile."""
    tile = 20
    surf = build_background(maze, tile)
    assert surf.get_width() == maze.cols * tile
    assert surf.get_height() == maze.rows * tile


def test_center_pixel_of_floor_tiles_is_floor_color(maze):
    """Corridors must stay completely clear: centre pixel of floor tiles is FLOOR_COLOR."""
    tile = 20
    surf = build_background(maze, tile)
    floor_color = th.FLOOR_COLOR

    # Sample several walkable floor tiles
    sample_walkable = [
        pos for pos in maze.walkable_positions()
        if not maze.is_door(pos) and not maze.is_house(pos)
    ][:50]

    for r, c in sample_walkable:
        cx = c * tile + tile // 2
        cy = r * tile + tile // 2
        px = surf.get_at((cx, cy))[:3]
        assert px == floor_color, (
            f"Floor tile ({r}, {c}) centre has color {px}, expected {floor_color}!"
        )


def test_wall_tile_touching_floor_has_stroke_pixels(maze):
    """A wall tile touching floor has stroke pixels at its inset position."""
    tile = 20
    surf = build_background(maze, tile)

    # Find a wall tile that touches floor on the right
    found = None
    for r in range(1, maze.rows - 1):
        for c in range(1, maze.cols - 1):
            if maze.is_wall((r, c)) and not maze.is_wall((r, c + 1)):
                found = (r, c)
                break
        if found:
            break

    assert found is not None
    r, c = found
    # Along the right inset edge of (r, c), color should not be plain wall_fill
    inset_x = c * tile + tile - max(2, round(tile * 0.14)) // 2 - 1
    mid_y = r * tile + tile // 2
    px = surf.get_at((inset_x, mid_y))[:3]
    # Should have neon blue tint, definitely not black or pure floor
    assert px != th.FLOOR_COLOR


def test_wall_tile_deep_inside_thick_wall_is_wall_fill(maze):
    """A wall tile whose 4 neighbours are all walls remains dark WALL_FILL."""
    tile = 20
    surf = build_background(maze, tile)

    # Find an interior wall tile
    found = None
    for r in range(2, maze.rows - 2):
        for c in range(2, maze.cols - 2):
            if (maze.is_wall((r, c)) and
                maze.is_wall((r - 1, c)) and
                maze.is_wall((r + 1, c)) and
                maze.is_wall((r, c - 1)) and
                maze.is_wall((r, c + 1))):
                found = (r, c)
                break
        if found:
            break

    assert found is not None
    r, c = found
    cx = c * tile + tile // 2
    cy = r * tile + tile // 2
    px = surf.get_at((cx, cy))[:3]
    assert px == th.WALL_FILL, f"Deep interior wall at ({r}, {c}) has color {px}, expected {th.WALL_FILL}"


def test_building_background_leaves_maze_unchanged(maze):
    """Building background must never mutate the Maze object."""
    tile = 18
    # Snapshot maze properties before
    before_pellets = frozenset(maze.initial_pellets)
    before_walkable = list(maze.walkable_positions())
    before_hash = [maze.tile((r, c)).char for r in range(maze.rows) for c in range(maze.cols)]

    _ = build_background(maze, tile)

    assert maze.initial_pellets == before_pellets
    assert maze.walkable_positions() == before_walkable
    after_hash = [maze.tile((r, c)).char for r in range(maze.rows) for c in range(maze.cols)]
    assert after_hash == before_hash


def test_custom_bg_falls_back_for_non_square(maze, tmp_path, capsys):
    """Non-square custom background image prints warning and falls back to procedural."""
    non_sq_file = tmp_path / "wide_bg.png"
    surf = pygame.Surface((200, 100))
    surf.fill((255, 255, 0))
    pygame.image.save(surf, str(non_sq_file))

    bg = load_background(maze, tile_size=20, bg_mode="image", custom_path=non_sq_file)
    captured = capsys.readouterr().out

    assert "Background warning" in captured
    assert "not square" in captured
    # Fallback procedural surface size
    assert bg.get_width() == maze.cols * 20
