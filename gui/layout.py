"""
gui/layout.py – Screen-size helpers and dynamic layout calculation.

Zero pygame imports (pure Python functions and dataclasses).
All sizing decisions and derived geometry live here.
"""

from __future__ import annotations
from dataclasses import dataclass


# Maze dimensions (rows, cols)
MAZE_ROWS = 45
MAZE_COLS = 45

# ---------------------------------------------------------------------------
# Derived size fractions (defined once as named constants)
# Fractions of tile:
# ---------------------------------------------------------------------------
ENTITY_RADIUS_FRAC: float = 0.42
PACMAN_SCALE_FRAC: float = 0.80
GHOST_SCALE_FRAC: float = 0.85
PELLET_RADIUS_FRAC: float = 0.125
POWER_PELLET_RADIUS_FRAC: float = 0.28
WALL_LINE_WIDTH_FRAC: float = 0.125
DOOR_LINE_WIDTH_FRAC: float = 0.125
FONT_SIZE_FRAC: float = 0.60
FONT_SMALL_FRAC: float = 0.45
FONT_DEBUG_FRAC: float = 0.45
POPUP_FONT_FRAC: float = 0.65
ARROW_LEN_FRAC: float = 0.50

# Fractions of window_h / window_w:
BOTTOM_PANEL_HEIGHT_FRAC: float = 0.20
MIN_SIDE_PANEL_WIDTH: int = 280


@dataclass(frozen=True)
class Rect:
    """Pure-Python rectangle geometry without pygame dependency."""
    x: int
    y: int
    w: int
    h: int

    @property
    def width(self) -> int:
        return self.w

    @property
    def height(self) -> int:
        return self.h

    @property
    def left(self) -> int:
        return self.x

    @property
    def right(self) -> int:
        return self.x + self.w

    @property
    def top(self) -> int:
        return self.y

    @property
    def bottom(self) -> int:
        return self.y + self.h


@dataclass(frozen=True)
class LayoutResult:
    """Complete layout geometry and derived scalings for a given window size."""
    tile: int
    maze_rect: Rect
    panel_rect: Rect
    panel_mode: str  # "side" or "bottom"
    margin_x: int
    margin_y: int

    # Derived sizes (fractions of tile or window_h)
    entity_radius: int
    pacman_radius: int
    ghost_radius: int
    pellet_radius: int
    power_pellet_radius: int
    wall_line_width: int
    door_line_width: int
    font_size: int
    font_small_size: int
    font_debug_size: int
    popup_font_size: int
    arrow_len: int
    big_font_size: int


def compute_layout(
    window_w: int,
    window_h: int,
    maze_rows: int = MAZE_ROWS,
    maze_cols: int = MAZE_COLS,
    panel_mode: str = "auto",
) -> LayoutResult:
    """Compute optimal tile size and layout rectangles.

    Parameters
    ----------
    window_w : int
        Current window width in pixels.
    window_h : int
        Current window height in pixels.
    maze_rows : int
        Number of rows in the maze (default: 45).
    maze_cols : int
        Number of columns in the maze (default: 45).
    panel_mode : str
        "auto", "side", or "bottom".

    Returns
    -------
    LayoutResult
        All geometry, rectangles, and derived sizes.
    """
    mode = panel_mode.lower()
    if mode not in ("auto", "side", "bottom"):
        mode = "auto"

    # Decide effective mode
    if mode == "auto":
        # Check if side mode fits with full height maze
        side_tile = window_h // maze_rows
        leftover_w = window_w - (maze_cols * side_tile)
        if leftover_w >= MIN_SIDE_PANEL_WIDTH:
            mode = "side"
        else:
            mode = "bottom"

    if mode == "side":
        # Maze takes full window height
        tile = max(1, window_h // maze_rows)
        # Ensure maze does not exceed window width
        if tile * maze_cols > window_w - 60:
            tile = max(1, (window_w - 60) // maze_cols)

        maze_w = maze_cols * tile
        maze_h = maze_rows * tile
        margin_y = (window_h - maze_h) // 2
        margin_x = 0

        maze_rect = Rect(x=0, y=margin_y, w=maze_w, h=maze_h)
        panel_w = max(0, window_w - maze_w)
        panel_rect = Rect(x=maze_w, y=0, w=panel_w, h=window_h)
    else:
        # Bottom mode: panel is at the bottom
        panel_h = max(60, int(window_h * BOTTOM_PANEL_HEIGHT_FRAC))
        avail_h = max(1, window_h - panel_h)
        tile = max(1, min(avail_h // maze_rows, window_w // maze_cols))

        maze_w = maze_cols * tile
        maze_h = maze_rows * tile
        margin_x = (window_w - maze_w) // 2
        margin_y = (avail_h - maze_h) // 2

        maze_rect = Rect(x=margin_x, y=margin_y, w=maze_w, h=maze_h)
        panel_rect = Rect(x=0, y=avail_h, w=window_w, h=panel_h)

    # Derived sizes
    entity_radius = max(2, round(tile * ENTITY_RADIUS_FRAC))
    pacman_radius = max(2, round(tile * PACMAN_SCALE_FRAC * 0.5))
    ghost_radius = max(2, round(tile * GHOST_SCALE_FRAC * 0.5))
    pellet_radius = max(1, round(tile * PELLET_RADIUS_FRAC))
    power_pellet_radius = max(2, round(tile * POWER_PELLET_RADIUS_FRAC))
    wall_line_width = max(1, round(tile * WALL_LINE_WIDTH_FRAC))
    door_line_width = max(1, round(tile * DOOR_LINE_WIDTH_FRAC))
    font_size = max(8, round(tile * FONT_SIZE_FRAC))
    font_small_size = max(7, round(tile * FONT_SMALL_FRAC))
    font_debug_size = max(6, round(tile * FONT_DEBUG_FRAC))
    popup_font_size = max(8, round(tile * POPUP_FONT_FRAC))
    arrow_len = max(3, round(tile * ARROW_LEN_FRAC))
    big_font_size = max(16, round(window_h * 0.04))

    return LayoutResult(
        tile=tile,
        maze_rect=maze_rect,
        panel_rect=panel_rect,
        panel_mode=mode,
        margin_x=margin_x,
        margin_y=margin_y,
        entity_radius=entity_radius,
        pacman_radius=pacman_radius,
        ghost_radius=ghost_radius,
        pellet_radius=pellet_radius,
        power_pellet_radius=power_pellet_radius,
        wall_line_width=wall_line_width,
        door_line_width=door_line_width,
        font_size=font_size,
        font_small_size=font_small_size,
        font_debug_size=font_debug_size,
        popup_font_size=popup_font_size,
        arrow_len=arrow_len,
        big_font_size=big_font_size,
    )


# Backward compatibility helpers for earlier prompt tests
def fit_tile_size(
    requested: int,
    rows: int,
    hud_ratio: float,
    screen_height: int,
    margin: int = 90,
    min_tile: int = 10,
) -> int:
    """Legacy helper: computes tile size."""
    layout = compute_layout(
        window_w=round(rows * requested * 1.5),
        window_h=screen_height - margin,
        maze_rows=rows,
        maze_cols=rows,
        panel_mode="bottom",
    )
    return max(min_tile, min(requested, layout.tile))


def window_size(tile: int, rows: int, cols: int, hud_ratio: float) -> tuple[int, int]:
    """Legacy helper: returns window dimensions."""
    hud_h = round(hud_ratio * tile)
    return cols * tile, rows * tile + hud_h
