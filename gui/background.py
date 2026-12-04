"""
gui/background.py – Procedural thin glowing walls and optional custom background.

Generates or loads one single cached background surface at startup.
The collision and search grid is 100% untouched.
"""

from __future__ import annotations
from pathlib import Path
import pygame

from engine.maze import Maze
from gui import theme as th

BG_IMAGE_PATH = Path(__file__).parent.parent / "assets" / "background.png"


def build_background(maze: Maze, tile_size: int) -> pygame.Surface:
    """Build procedural thin-wall neon maze surface.

    Walls are rendered as thin glowing outlines inset into wall cells,
    ensuring that floor corridors remain completely clear.
    """
    width = maze.cols * tile_size
    height = maze.rows * tile_size

    # Base surface filled with floor color
    surf = pygame.Surface((width, height))
    surf.fill(th.FLOOR_COLOR)

    # First, fill all wall tiles with interior dark wall_fill
    for r in range(maze.rows):
        for c in range(maze.cols):
            if maze.is_wall((r, c)):
                rect = pygame.Rect(c * tile_size, r * tile_size, tile_size, tile_size)
                pygame.draw.rect(surf, th.WALL_FILL, rect)

    w = max(2, round(tile_size * 0.14))
    half_w = w // 2
    glow_w = max(3, round(w * 2.2))

    # Glow layer (SRCALPHA)
    glow_surf = pygame.Surface((width, height), pygame.SRCALPHA)

    # Inset lines along wall sides facing non-wall tiles
    # Each wall side: ((x1, y1), (x2, y2))
    segments: list[tuple[tuple[int, int], tuple[int, int]]] = []

    for r in range(maze.rows):
        for c in range(maze.cols):
            pos = (r, c)
            if not maze.is_wall(pos):
                continue

            x = c * tile_size
            y = r * tile_size

            # Check 4 adjacent directions: (dr, dc, side_name)
            # Top
            if r > 0 and not maze.is_wall((r - 1, c)):
                segments.append(((x, y + half_w), (x + tile_size, y + half_w)))
            # Bottom
            if r < maze.rows - 1 and not maze.is_wall((r + 1, c)):
                segments.append(((x, y + tile_size - half_w), (x + tile_size, y + tile_size - half_w)))
            # Left
            if c > 0 and not maze.is_wall((r, c - 1)):
                segments.append(((x + half_w, y), (x + half_w, y + tile_size)))
            # Right
            if c < maze.cols - 1 and not maze.is_wall((r, c + 1)):
                segments.append(((x + tile_size - half_w, y), (x + tile_size - half_w, y + tile_size)))

    # Pass 1: Soft glowing background pass
    for p1, p2 in segments:
        pygame.draw.line(glow_surf, th.WALL_GLOW, p1, p2, glow_w)
        pygame.draw.circle(glow_surf, th.WALL_GLOW, p1, glow_w // 2)
        pygame.draw.circle(glow_surf, th.WALL_GLOW, p2, glow_w // 2)

    surf.blit(glow_surf, (0, 0))

    # Pass 2: Main crisp neon line
    for p1, p2 in segments:
        pygame.draw.line(surf, th.WALL_COLOR, p1, p2, w)
        pygame.draw.circle(surf, th.WALL_COLOR, p1, half_w)
        pygame.draw.circle(surf, th.WALL_COLOR, p2, half_w)

    # Door lines: thin pink line across the centre of each door tile
    for r, c in maze.door_tiles:
        x = c * tile_size
        y = r * tile_size
        mid_y = y + tile_size // 2
        pygame.draw.line(surf, th.DOOR_COLOR, (x, mid_y), (x + tile_size, mid_y), max(2, tile_size // 8))

    return surf


def load_background(
    maze: Maze,
    tile_size: int,
    bg_mode: str = "auto",
    custom_path: Path | None = None,
) -> pygame.Surface:
    """Load custom background image or generate procedural thin-wall maze.

    bg_mode: 'procedural', 'image', or 'auto' (image if present, else procedural).
    """
    path = custom_path if custom_path is not None else BG_IMAGE_PATH

    if bg_mode in ("auto", "image") and path.exists():
        try:
            raw = pygame.image.load(str(path))
            w, h = raw.get_size()
            aspect = w / h
            # Expect square within 1%
            if abs(aspect - 1.0) > 0.01:
                print(
                    f"Background warning: {path.name} is not square ({w}x{h}, aspect={aspect:.2f}). "
                    "Falling back to procedural background."
                )
                return build_background(maze, tile_size)

            target_size = (maze.cols * tile_size, maze.rows * tile_size)
            return pygame.transform.smoothscale(raw, target_size)
        except Exception as e:
            print(f"Background warning: Failed to load {path}: {e}. Falling back to procedural.")
            return build_background(maze, tile_size)

    return build_background(maze, tile_size)


def draw_alignment_overlay(surface: pygame.Surface, maze: Maze, tile_size: int) -> None:
    """Draw red wall overlay, green floor outlines, and 5-tile grid lines for calibration."""
    width = maze.cols * tile_size
    height = maze.rows * tile_size

    overlay = pygame.Surface((width, height), pygame.SRCALPHA)

    # 1. Red fill on wall tiles
    for r in range(maze.rows):
        for c in range(maze.cols):
            rect = pygame.Rect(c * tile_size, r * tile_size, tile_size, tile_size)
            if maze.is_wall((r, c)):
                overlay.fill(th.ALIGN_WALL_COLOR, rect)
            else:
                pygame.draw.rect(overlay, th.ALIGN_FLOOR_COLOR, rect, width=1)

    # 2. Grid lines every 5 tiles
    grid_surf = pygame.Surface((width, height), pygame.SRCALPHA)
    for c in range(0, maze.cols + 1, 5):
        x = c * tile_size
        pygame.draw.line(grid_surf, th.ALIGN_GRID_COLOR, (x, 0), (x, height), 2)
    for r in range(0, maze.rows + 1, 5):
        y = r * tile_size
        pygame.draw.line(grid_surf, th.ALIGN_GRID_COLOR, (0, y), (width, y), 2)

    surface.blit(overlay, (0, 0))
    surface.blit(grid_surf, (0, 0))
