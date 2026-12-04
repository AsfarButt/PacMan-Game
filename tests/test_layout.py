"""
tests/test_layout.py – Tests for auto-fit tile sizing calculations.

Ensures that:
- fit_tile_size works without pygame.
- Correctly caps tile size on small screens.
- Keeps requested tile size on large screens.
- Never drops below min_tile.
"""

from __future__ import annotations
from gui.layout import (
    compute_layout, fit_tile_size, window_size,
)


def test_compute_layout_tile_is_integer():
    """compute_layout returns an integer tile size and derived values."""
    res = compute_layout(1920, 1080, 45, 45, "auto")
    assert isinstance(res.tile, int)
    assert res.tile > 0
    assert isinstance(res.pacman_radius, int)
    assert isinstance(res.ghost_radius, int)


def test_compute_layout_side_mode_tile():
    """In side mode, tile = window_h // maze_rows."""
    res = compute_layout(1920, 1080, 45, 45, "side")
    assert res.tile == 1080 // 45
    assert res.panel_mode == "side"
    assert res.maze_rect.w == 45 * res.tile
    assert res.maze_rect.h <= 1080


def test_compute_layout_maze_fits_both_modes():
    """Maze fits inside window bounds in both side and bottom modes."""
    for mode in ["side", "bottom"]:
        res = compute_layout(1920, 1080, 45, 45, mode)
        assert res.maze_rect.x >= 0
        assert res.maze_rect.y >= 0
        assert res.maze_rect.right <= 1920
        assert res.maze_rect.bottom <= 1080


def test_compute_layout_panel_never_overlaps_maze():
    """Panel rectangle and maze rectangle must never overlap."""
    for w, h in [(1920, 1080), (1366, 768), (1000, 1200), (800, 600)]:
        for mode in ["auto", "side", "bottom"]:
            res = compute_layout(w, h, 45, 45, mode)
            mr = res.maze_rect
            pr = res.panel_rect

            # Check overlap
            overlap_x = max(0, min(mr.right, pr.right) - max(mr.left, pr.left))
            overlap_y = max(0, min(mr.bottom, pr.bottom) - max(mr.top, pr.top))
            assert overlap_x * overlap_y == 0, f"Overlap detected for {w}x{h} in {mode} mode: maze={mr}, panel={pr}"


def test_compute_layout_deterministic():
    """Same inputs give identical output."""
    r1 = compute_layout(1920, 1080, 45, 45, "auto")
    r2 = compute_layout(1920, 1080, 45, 45, "auto")
    assert r1 == r2


def test_compute_layout_common_resolutions():
    """Common screen resolutions and portrait windows all compute valid layouts."""
    resolutions = [
        (1920, 1080),  # Full HD
        (2560, 1440),  # 2K QHD
        (1366, 768),   # Laptop 768p
        (1280, 720),   # 720p HD
        (1080, 1920),  # Portrait display
        (800, 1200),   # Portrait tablet
    ]
    for w, h in resolutions:
        res = compute_layout(w, h, 45, 45, "auto")
        assert res.tile >= 1
        assert res.maze_rect.right <= w
        assert res.maze_rect.bottom <= h
        assert res.panel_rect.right <= w
        assert res.panel_rect.bottom <= h


def test_fit_tile_size_large_screen():
    """On a large 1440p screen (e.g. 1440 height), 20px requested fits easily."""
    # 45 rows * 20 + round(7.5 * 20) = 900 + 150 = 1050 px <= 1440 - 90 = 1350 px
    tile = fit_tile_size(
        requested=20,
        rows=45,
        hud_ratio=7.5,
        screen_height=1440,
        margin=90,
        min_tile=10,
    )
    assert tile == 20


def test_fit_tile_size_small_screen():
    """On a small 768p screen (e.g. 768 height), 20px exceeds (768-90=678px).
    Should scale down tile size until total height <= 678.
    For tile=12: 45*12 + round(7.5*12) = 540 + 90 = 630 <= 678.
    For tile=13: 45*13 + round(7.5*13) = 585 + 98 = 683 > 678.
    So tile should be 12.
    """
    tile = fit_tile_size(
        requested=20,
        rows=45,
        hud_ratio=7.5,
        screen_height=768,
        margin=90,
        min_tile=10,
    )
    assert tile == 12
    # Verify it actually fits within the available height
    w, h = window_size(tile=tile, rows=45, cols=45, hud_ratio=7.5)
    assert h <= 768 - 90


def test_fit_tile_size_below_minimum():
    """On an extremely tiny screen (e.g. 300 height), never drop below min_tile=10."""
    tile = fit_tile_size(
        requested=20,
        rows=45,
        hud_ratio=7.5,
        screen_height=300,
        margin=90,
        min_tile=10,
    )
    assert tile == 10
