"""
gui/render.py – High-performance pygame rendering functions for Pac-Man.

Coordinate system:
  Engine operates strictly on (row, col) grid coordinates with (0, 0) at the top-left.
  GUI converts to pixel space (x, y) where:
      x = col * tile_size (horizontal axis)
      y = row * tile_size (vertical axis)

Draws:
- Pre-cached wall/background layer (thin procedural neon or custom image)
- Ghost paths (overlay toggle 'T', 50% opacity in ghost color)
- Pellets (normal dots and larger pulsing power pellets)
- Pac-Man (sprite animation with rotation or code-drawn chomp wedge; death freeze pie)
- Ghosts (image sprites with directional code-drawn eyes; scared/flash sprites; fallback shapes)
- Debug & alignment overlays
- Win / Loss message banners
"""

from __future__ import annotations
import math
from typing import TYPE_CHECKING
import pygame

from engine.maze import Maze
from engine.state import GameState, GhostState
from engine.types import Direction
from gui.ghost_face import eye_geometry
from gui import theme as th
from engine.config import GameConfig

if TYPE_CHECKING:
    from gui.assets import AssetStore

GHOST_COLORS = th.GHOST_COLORS + [GameConfig.INTERCEPTOR_COLOR] * 2
WALL_COLOR = th.WALL_COLOR
PELLET_COLOR = th.PELLET_COLOR
PACMAN_COLOR = th.PACMAN_COLOR
DOOR_COLOR = th.DOOR_COLOR
BG_COLOR = th.BG_COLOR


def build_wall_surface(maze: Maze, tile_size: int) -> pygame.Surface:
    """Pre-render classic plain filled blue square walls (--plain-walls fallback)."""
    width = maze.cols * tile_size
    height = maze.rows * tile_size
    surf = pygame.Surface((width, height))
    surf.fill(BG_COLOR)

    for r in range(maze.rows):
        for c in range(maze.cols):
            if maze.is_wall((r, c)):
                rect = pygame.Rect(c * tile_size, r * tile_size, tile_size, tile_size)
                pygame.draw.rect(surf, WALL_COLOR, rect)

    return surf


def draw_door(surface: pygame.Surface, maze: Maze, tile_size: int) -> None:
    """Draw the ghost house door line."""
    for r, c in maze.door_tiles:
        x = c * tile_size
        y = r * tile_size
        mid_y = y + tile_size // 2
        pygame.draw.line(surface, DOOR_COLOR, (x, mid_y), (x + tile_size, mid_y), max(2, tile_size // 8))


def draw_pellets(
    surface: pygame.Surface,
    state: GameState,
    recently_eaten: set[tuple[int, int]],
    pacman_progress: float,
    tile_size: int,
) -> None:
    """Draw normal and pulsing power pellets."""
    normal_r = max(2, tile_size // 8)

    # 2 Hz pulsing for power pellets
    t = pygame.time.get_ticks() / 1000.0
    pulse = 0.82 + 0.18 * math.sin(t * 2.0 * math.pi * 2.0)
    power_r = max(4, round(tile_size * 0.28 * pulse))

    # Pellets currently present in state
    for r, c in state.pellets:
        cx = c * tile_size + tile_size // 2
        cy = r * tile_size + tile_size // 2
        if (r, c) in state.power_pellets:
            pygame.draw.circle(surface, th.POWER_PELLET_COLOR, (cx, cy), power_r)
        else:
            pygame.draw.circle(surface, PELLET_COLOR, (cx, cy), normal_r)

    # Pellets eaten this tick stay visible until progress reaches 0.5
    if pacman_progress < 0.5:
        for r, c in recently_eaten:
            cx = c * tile_size + tile_size // 2
            cy = r * tile_size + tile_size // 2
            if (r, c) in state.power_pellets:
                pygame.draw.circle(surface, th.POWER_PELLET_COLOR, (cx, cy), power_r)
            else:
                pygame.draw.circle(surface, PELLET_COLOR, (cx, cy), normal_r)


def draw_paths(
    surface: pygame.Surface,
    brains: dict[int, object],
    state: GameState,
    tile_size: int,
) -> None:
    """Draw planned ghost paths as dots in ghost colour at ~50% opacity."""
    overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    dot_radius = max(2, tile_size // 6)

    for ghost in state.ghosts:
        if not ghost.released or ghost.frightened:
            continue
        brain = brains.get(ghost.id)
        if not brain or not hasattr(brain, "debug_info"):
            continue
        info = brain.debug_info()
        if not info or not info.path:
            continue

        color = GHOST_COLORS[ghost.id]
        alpha_color = (color[0], color[1], color[2], 128)

        for r, c in info.path:
            cx = c * tile_size + tile_size // 2
            cy = r * tile_size + tile_size // 2
            pygame.draw.circle(overlay, alpha_color, (cx, cy), dot_radius)

    surface.blit(overlay, (0, 0))


def draw_pacman(
    surface: pygame.Surface,
    interp_pos: tuple[float, float],
    facing: Direction,
    progress: float,
    is_moving: bool,
    tile_size: int,
    assets: AssetStore | None = None,
    death_fraction: float | None = None,
) -> None:
    """Draw Pac-Man using pre-rotated sprite frames or procedural vector fan."""
    r, c = interp_pos
    cx = c * tile_size + tile_size / 2.0
    cy = r * tile_size + tile_size / 2.0
    radius = tile_size * th.PACMAN_SCALE * 0.5

    # 1. Death freeze animation: always code-drawn shrinking pie
    if death_fraction is not None:
        if death_fraction >= 0.98:
            return  # fully vanished
        half_mouth = death_fraction * math.pi
        base_angle = -math.pi / 2.0
        _draw_pacman_polygon(surface, cx, cy, radius, base_angle, half_mouth)
        return

    # 2. Mouth openness [0.0, 1.0]
    openness = abs(math.sin(math.pi * progress)) if is_moving else 0.25

    # Determine direction string
    dir_str = "right"
    if facing == Direction.LEFT:
        dir_str = "left"
    elif facing == Direction.UP:
        dir_str = "up"
    elif facing == Direction.DOWN:
        dir_str = "down"

    # 3. Try sprite image mode if assets has frames
    if assets is not None:
        pm_surf = assets.get_pacman(dir_str, openness)
        if pm_surf is not None:
            top_left = (round(cx - pm_surf.get_width() / 2.0), round(cy - pm_surf.get_height() / 2.0))
            surface.blit(pm_surf, top_left)
            return

    # 4. Fallback code-drawn Pac-Man
    half_mouth = openness * (math.pi / 4.0)
    if facing in (Direction.RIGHT, Direction.NONE):
        base_angle = 0.0
    elif facing == Direction.DOWN:
        base_angle = math.pi / 2.0
    elif facing == Direction.LEFT:
        base_angle = math.pi
    elif facing == Direction.UP:
        base_angle = -math.pi / 2.0
    else:
        base_angle = 0.0

    _draw_pacman_polygon(surface, cx, cy, radius, base_angle, half_mouth)


def _draw_pacman_polygon(
    surface: pygame.Surface,
    cx: float,
    cy: float,
    radius: float,
    base_angle: float,
    half_mouth: float,
) -> None:
    """Draw circular pie with a mouth wedge cut out."""
    if half_mouth < 0.04:
        pygame.draw.circle(surface, PACMAN_COLOR, (round(cx), round(cy)), round(radius))
        return

    points = [(cx, cy)]
    start_angle = base_angle + half_mouth
    end_angle = base_angle + 2 * math.pi - half_mouth
    num_steps = 24

    for i in range(num_steps + 1):
        theta = start_angle + (end_angle - start_angle) * (i / num_steps)
        points.append((cx + radius * math.cos(theta), cy + radius * math.sin(theta)))

    if len(points) >= 3:
        pygame.draw.polygon(surface, PACMAN_COLOR, points)


_GHOST_NAME_TO_ID = {"blinky": 0, "pinky": 1, "inky": 2, "clyde": 3}


def draw_ghost(
    surface: pygame.Surface,
    ghost: GhostState,
    interp_pos: tuple[float, float],
    tile_size: int,
    assets: AssetStore | None = None,
    eye_unit_vec: tuple[float, float] = (0.0, -1.0),
    is_flash: bool = False,
    engine_tick: int = 0,
    flash_ticks: int = 8,
) -> None:
    """Draw ghost using sprite image with code-drawn eyes, or procedural fallback."""
    r, c = interp_pos
    cx = c * tile_size + tile_size / 2.0
    cy = r * tile_size + tile_size / 2.0
    sprite_size = round(tile_size * th.GHOST_SCALE)
    gx = round(cx - sprite_size / 2.0)
    gy = round(cy - sprite_size / 2.0)

    # -------------------------------------------------------------------------
    # Case A: Frightened / Scared Ghost
    # -------------------------------------------------------------------------
    if ghost.frightened:
        scared_img = assets.get_scared(flash=is_flash) if assets else None
        if scared_img is not None:
            # Sprite has its own face; no code-drawn eyes on top
            surface.blit(scared_img, (gx, gy))
            return

        # Fallback procedural scared ghost (blue body + dots + zigzag mouth)
        color = th.FRIGHTENED_FLASH_COLOR if is_flash else th.FRIGHTENED_COLOR
        _draw_procedural_ghost_body(surface, cx, cy, tile_size, color)
        # 2 little orange/white dots for eyes
        eye_color = (255, 180, 80) if not is_flash else (200, 30, 30)
        rad = tile_size * 0.42
        dome_cy = cy - rad * 0.15
        pygame.draw.circle(surface, eye_color, (round(cx - rad * 0.35), round(dome_cy)), max(2, round(rad * 0.18)))
        pygame.draw.circle(surface, eye_color, (round(cx + rad * 0.35), round(dome_cy)), max(2, round(rad * 0.18)))
        # Zigzag mouth
        my = dome_cy + rad * 0.45
        mouth_pts = [
            (cx - rad * 0.45, my),
            (cx - rad * 0.22, my - 2),
            (cx, my + 2),
            (cx + rad * 0.22, my - 2),
            (cx + rad * 0.45, my),
        ]
        pygame.draw.lines(surface, eye_color, False, mouth_pts, 2)
        return

    # -------------------------------------------------------------------------
    # Case B: Normal or Takeover Ghost
    # -------------------------------------------------------------------------
    ghost_name = ghost.name
    ghost_color = GHOST_COLORS[ghost.id]
    if ghost.takeover_donor is not None:
        elapsed_ticks = max(0, engine_tick - ghost.takeover_started_tick)
        phase = (elapsed_ticks // max(1, flash_ticks)) % 2
        if phase == 1:
            ghost_name = ghost.takeover_donor
            donor_id = _GHOST_NAME_TO_ID.get(ghost.takeover_donor, ghost.id)
            ghost_color = GHOST_COLORS[donor_id]

    ghost_img = assets.get_ghost(ghost_name) if assets else None
    if ghost_img is not None:
        surface.blit(ghost_img, (gx, gy))
    else:
        # Fallback procedural body
        _draw_procedural_ghost_body(surface, cx, cy, tile_size, ghost_color)

    # Draw code-drawn directional eyes on top
    cfg = assets.eye_cfg if assets else None
    geo = eye_geometry(sprite_size, cfg, unit_vec=eye_unit_vec)
    for eye in (geo.left, geo.right):
        ex = gx + eye.center_x
        ey = gy + eye.center_y
        rx = eye.radius_x
        ry = eye.radius_y
        pygame.draw.ellipse(surface, th.EYE_WHITE_COLOR, pygame.Rect(round(ex - rx), round(ey - ry), round(rx * 2), round(ry * 2)))
        px = gx + eye.pupil_x
        py = gy + eye.pupil_y
        pr = max(1.5, eye.pupil_radius)
        pygame.draw.circle(surface, th.PUPIL_COLOR, (round(px), round(py)), round(pr))


def _draw_procedural_ghost_body(
    surface: pygame.Surface,
    cx: float,
    cy: float,
    tile_size: int,
    color: tuple[int, int, int],
) -> None:
    """Draw classic dome + 3 scallops body."""
    rad = tile_size * 0.42
    dome_cy = cy - rad * 0.15
    bottom_y = cy + rad * 0.85
    left_x = cx - rad
    right_x = cx + rad

    points: list[tuple[float, float]] = []
    for i in range(13):
        theta = math.pi - (i / 12) * math.pi
        points.append((cx + rad * math.cos(theta), dome_cy - rad * math.sin(theta)))

    points.append((right_x, bottom_y))

    # 3 Scallops along the bottom edge
    sw = (2 * rad) / 3.0
    for s in range(3):
        s_right = right_x - s * sw
        s_left = s_right - sw
        s_mid = (s_right + s_left) / 2.0
        points.append((s_mid, bottom_y - rad * 0.35))
        points.append((s_left, bottom_y))

    points.append((left_x, dome_cy))
    pygame.draw.polygon(surface, color, points)


def draw_attack_zones(
    surface: pygame.Surface,
    pacman_pos: tuple[int, int],
    ranges: list[int],
    tile_size: int,
) -> None:
    """Draw optional, faint square outlines for the three tile-distance zones."""
    overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    row, col = pacman_pos
    colors = ((80, 210, 255, 75), (255, 220, 100, 65), (255, 130, 160, 55))
    for index, radius in enumerate(ranges):
        rect = pygame.Rect(
            (col - radius) * tile_size,
            (row - radius) * tile_size,
            (radius * 2 + 1) * tile_size,
            (radius * 2 + 1) * tile_size,
        )
        pygame.draw.rect(overlay, colors[min(index, len(colors) - 1)], rect, width=1)
    surface.blit(overlay, (0, 0))


def _draw_arrow(
    surface: pygame.Surface,
    start: tuple[float, float],
    tip: tuple[float, float],
    color: tuple[int, int, int] = (255, 230, 0),
) -> None:
    """Draw a small directional arrow with arrowhead."""
    pygame.draw.line(surface, color, start, tip, 2)
    dx = tip[0] - start[0]
    dy = tip[1] - start[1]
    length = math.hypot(dx, dy)
    if length > 0:
        ux, uy = dx / length, dy / length
        barb_len = max(3.0, length * 0.45)
        b1_x = tip[0] + barb_len * (-ux * 0.707 - uy * 0.707)
        b1_y = tip[1] + barb_len * (ux * 0.707 - uy * 0.707)
        b2_x = tip[0] + barb_len * (-ux * 0.707 + uy * 0.707)
        b2_y = tip[1] + barb_len * (-ux * 0.707 - uy * 0.707)
        pygame.draw.line(surface, color, tip, (round(b1_x), round(b1_y)), 2)
        pygame.draw.line(surface, color, tip, (round(b2_x), round(b2_y)), 2)


def draw_debug_overlay(
    surface: pygame.Surface,
    state: GameState,
    maze: Maze,
    tile_size: int,
    font: pygame.font.Font,
    brains: dict[int, object],
    fps: float,
) -> None:
    """Draw grid coordinates every 5 tiles, brain names above ghosts, buffered turn arrow, and FPS."""
    gray = (120, 120, 120)

    for r in range(0, maze.rows, 5):
        for c in range(0, maze.cols, 5):
            label = font.render(f"{r},{c}", True, gray)
            surface.blit(label, (c * tile_size + 2, r * tile_size + 2))

    for ghost in state.ghosts:
        brain = brains.get(ghost.id)
        brain_name = getattr(brain, "name", "?") if brain else "?"
        label = font.render(brain_name.upper(), True, (255, 255, 255))
        r, c = ghost.pos
        surface.blit(label, (c * tile_size, r * tile_size - max(8, tile_size // 2)))

    # Buffered turn direction arrow next to Pac-Man (Prompt 4 Section 3.3)
    bdir = state.pacman.buffered_direction
    if bdir != Direction.NONE and state.tick <= state.pacman.buffer_expires_tick:
        pr, pc = state.pacman.pos
        cx = pc * tile_size + tile_size / 2.0
        cy = pr * tile_size + tile_size / 2.0
        dr, dc = 0, 0
        if bdir == Direction.UP:
            dr, dc = -1, 0
        elif bdir == Direction.DOWN:
            dr, dc = 1, 0
        elif bdir == Direction.LEFT:
            dr, dc = 0, -1
        elif bdir == Direction.RIGHT:
            dr, dc = 0, 1

        arr_len = tile_size * 0.5
        ax = cx + dc * (tile_size * 0.75)
        ay = cy + dr * (tile_size * 0.75)
        p_start = (ax - dc * arr_len * 0.5, ay - dr * arr_len * 0.5)
        p_tip = (ax + dc * arr_len * 0.5, ay + dr * arr_len * 0.5)
        _draw_arrow(surface, p_start, p_tip, color=(255, 235, 50))

    fps_label = font.render(f"FPS: {fps:.1f}", True, (100, 255, 100))
    surface.blit(fps_label, (maze.cols * tile_size - fps_label.get_width() - 8, 8))


def draw_message(
    surface: pygame.Surface,
    message: str,
    sub_message: str,
    total_width: int,
    total_height: int,
    font_big: pygame.font.Font,
    font_small: pygame.font.Font,
) -> None:
    """Draw a centred overlay message banner (for WON / LOST)."""
    overlay = pygame.Surface((total_width, total_height), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 175))
    surface.blit(overlay, (0, 0))

    big_label = font_big.render(message, True, (255, 220, 50))
    small_label = font_small.render(sub_message, True, (210, 215, 225))

    cx = total_width // 2
    cy = total_height // 2 - 40
    surface.blit(big_label, big_label.get_rect(center=(cx, cy - 20)))
    surface.blit(small_label, small_label.get_rect(center=(cx, cy + 25)))


def draw_checkpoint_overlay(surface: pygame.Surface, checkpoints: object, tile_size: int, font: pygame.font.Font) -> None:
    """Draw subtle numbered markers at generated checkpoint representatives."""
    for checkpoint in checkpoints.checkpoints:
        row, col = checkpoint["center"]
        center = (round((col + 0.5) * tile_size), round((row + 0.5) * tile_size))
        pygame.draw.circle(surface, (155, 195, 255), center, max(3, tile_size // 5), 1)
        label = font.render(str(checkpoint["id"]), True, (185, 215, 255))
        surface.blit(label, (center[0] + 3, center[1] - label.get_height() // 2))


def draw_model_overlay(surface: pygame.Surface, model: object, checkpoint: int | None, arrival: str, previous: int | None, font: pygame.font.Font) -> None:
    """Show current first/second-order counts and percentages in a compact box."""
    lines = [f"MARKOV CP {checkpoint if checkpoint is not None else '-'} / from {arrival}"]
    for label, counts in (
        ("G5", model.first_order.get((checkpoint, arrival), {}) if checkpoint is not None else {}),
        ("G6", model.second_order.get((previous, checkpoint, arrival), {}) if checkpoint is not None else {}),
    ):
        total = sum(counts.values())
        detail = " ".join(
            f"{direction[:1].upper()} {value / total:.0%}" for direction, value in sorted(counts.items())
        ) if total else "no observations"
        lines.append(f"{label}: {detail}")
    rendered = [font.render(line, True, (255, 255, 255)) for line in lines]
    x, y = 8, 8
    for line in rendered:
        surface.blit(line, (x, y))
        y += line.get_height() + 2
