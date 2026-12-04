"""Animated, data-driven visuals for checkpoint predictions and interceptors."""

from __future__ import annotations

from dataclasses import dataclass
import math
import pygame

from engine.config import GameConfig
from engine.markov import PredictionInfo

Tile = tuple[int, int]
Color = tuple[int, int, int]


@dataclass
class _PredictionLine:
    ghost_id: int
    path: tuple[Tile, ...]
    target: Tile
    info: PredictionInfo
    elapsed: float = 0.0
    reached: bool = False
    retarget_flash: float = 0.0


@dataclass
class _RetiringLine:
    line: _PredictionLine
    elapsed: float = 0.0


class PredictionVisuals:
    """Consumes exact predictions and renders their lifecycle using delta time."""

    def __init__(self, config: GameConfig) -> None:
        self.config = config
        self.tile_size = 0
        self.current: dict[int, _PredictionLine] = {}
        self.retiring: dict[int, _RetiringLine] = {}
        self.pulses: list[tuple[Tile, float]] = []
        self._under: pygame.Surface | None = None
        self._over: pygame.Surface | None = None
        self._fonts: dict[int, pygame.font.Font] = {}
        self._labels: dict[tuple[str, Color, int], pygame.Surface] = {}

    def clear(self) -> None:
        self.current.clear()
        self.retiring.clear()
        self.pulses.clear()

    def clear_ghost(self, ghost_id: int) -> None:
        self.current.pop(ghost_id, None)
        self.retiring.pop(ghost_id, None)

    def on_checkpoint(self, center: Tile) -> None:
        self.pulses.append((center, 0.0))

    def on_prediction(
        self,
        ghost_id: int,
        path: list[Tile],
        target: Tile,
        info: PredictionInfo,
    ) -> None:
        """Store the supplied path verbatim; visual code never replans it."""
        path_snapshot = tuple(path)
        if not path_snapshot or path_snapshot[-1] != target:
            return
        old = self.current.get(ghost_id)
        if old is not None and old.elapsed < (
            self.config.PRED_DRAW_ON_DURATION
            + self.config.PRED_HOLD_DURATION
            + self.config.PRED_FADE_DURATION
        ):
            self.retiring[ghost_id] = _RetiringLine(old)
        else:
            self.retiring.pop(ghost_id, None)
        self.current[ghost_id] = _PredictionLine(
            ghost_id, path_snapshot, target, info,
            retarget_flash=self.config.PRED_RETARGET_FLASH_DURATION,
        )

    def update(self, dt: float, ghosts: list[object]) -> None:
        """Advance animation from frame delta; dt=0 freezes on pause."""
        dt = max(0.0, dt)
        pulse_duration = max(0.001, self.config.CHECKPOINT_PULSE_DURATION)
        self.pulses = [(center, age + dt) for center, age in self.pulses if age + dt < pulse_duration]
        for line in self.current.values():
            line.elapsed += dt
            line.retarget_flash = max(0.0, line.retarget_flash - dt)
            if line.ghost_id < len(ghosts) and ghosts[line.ghost_id].pos == line.target:
                line.reached = True
        replacement_duration = max(0.001, self.config.PRED_REPLACEMENT_FADE_DURATION)
        for ghost_id, retiring in list(self.retiring.items()):
            retiring.elapsed += dt
            if retiring.elapsed >= replacement_duration:
                del self.retiring[ghost_id]

    def draw_under(
        self,
        surface: pygame.Surface,
        tile_size: int,
        pacman_pos: Tile,
        ghosts: list[object],
        brains: dict[int, object],
        targets: dict[int, Tile] | None = None,
    ) -> None:
        """Draw pulses, predicted paths, and current route guides below sprites."""
        self.tile_size = tile_size
        layer = self._layer(surface, over=False)
        layer.fill((0, 0, 0, 0))
        self._draw_pulses(layer)
        # The two white interceptors share one centered guide. Prefer G5's
        # prediction when available, falling back to G6 if only it is active.
        line = self.current.get(4) or self.current.get(5)
        if line is not None:
            self._draw_prediction_line(layer, line)
        surface.blit(layer, (0, 0))

    def draw_over(
        self,
        surface: pygame.Surface,
        tile_size: int,
        pacman_pos: Tile,
        ghosts: list[object],
    ) -> None:
        """Draw persistent target markers, labels, and reached-target indication."""
        self.tile_size = tile_size
        layer = self._layer(surface, over=True)
        layer.fill((0, 0, 0, 0))
        for line in self.current.values():
            color = self._color(line.ghost_id)
            self._draw_target(layer, line)
            line_alpha = self._line_phase(line)[1]
            if self.config.PRED_LABEL_ENABLED and line_alpha > 0.0:
                self._draw_label(layer, line, pacman_pos, line_alpha)
            if line.reached and line.ghost_id < len(ghosts):
                self._draw_wandering(layer, ghosts[line.ghost_id].pos, color)
        surface.blit(layer, (0, 0))

    def _layer(self, surface: pygame.Surface, over: bool) -> pygame.Surface:
        attr = "_over" if over else "_under"
        cached = getattr(self, attr)
        if cached is None or cached.get_size() != surface.get_size():
            cached = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            setattr(self, attr, cached)
        return cached

    def _color(self, ghost_id: int) -> Color:
        return self.config.PRED_LINE_COLOR_G5 if ghost_id == 4 else self.config.PRED_LINE_COLOR_G6

    def _font(self, size: int) -> pygame.font.Font:
        if size not in self._fonts:
            self._fonts[size] = pygame.font.SysFont("Arial", size, bold=True)
        return self._fonts[size]

    def _draw_pulses(self, layer: pygame.Surface) -> None:
        duration = max(0.001, self.config.CHECKPOINT_PULSE_DURATION)
        for center_tile, age in self.pulses:
            progress = min(1.0, age / duration)
            radius = max(1, round(self.tile_size * self.config.PRED_PULSE_MAX_RADIUS_TILES * progress))
            alpha = round(self.config.PRED_PULSE_ALPHA * (1.0 - progress))
            center = self._pixel(center_tile)
            pygame.draw.circle(layer, (*self.config.PRED_LINE_COLOR_G5, alpha), center, radius, self._scaled_thickness())
            pygame.draw.circle(layer, (*self.config.PRED_LINE_COLOR_G6, round(alpha * self.config.PRED_PULSE_INNER_ALPHA_SCALE)), center, max(1, radius // 2), 1)

    def _line_phase(self, line: _PredictionLine) -> tuple[float, float]:
        draw_on = max(0.001, self.config.PRED_DRAW_ON_DURATION)
        hold_end = draw_on + max(0.0, self.config.PRED_HOLD_DURATION)
        fade = max(0.001, self.config.PRED_FADE_DURATION)
        if line.elapsed < draw_on:
            return min(1.0, line.elapsed / draw_on), self.config.PRED_DRAW_ON_ALPHA
        if line.elapsed < hold_end:
            pulse = self.config.PRED_HOLD_ALPHA_BASE + self.config.PRED_HOLD_ALPHA_SWING * math.sin(line.elapsed * math.tau / max(0.001, self.config.PRED_MARKER_PULSE_DURATION))
            return 1.0, pulse
        fade_alpha = max(0.0, 1.0 - (line.elapsed - hold_end) / fade)
        return 1.0, fade_alpha

    def _draw_prediction_line(self, layer: pygame.Surface, line: _PredictionLine, replacement_alpha: float = 1.0) -> None:
        if len(line.path) < 2:
            return
        progress, phase_alpha = self._line_phase(line)
        elapsed_path = progress * (len(line.path) - 1)
        full_edges = min(len(line.path) - 1, int(elapsed_path))
        partial = elapsed_path - full_edges
        points = [self._pixel(tile) for tile in line.path[:full_edges + 1]]
        if full_edges < len(line.path) - 1 and partial > 0.0:
            a = self._pixel(line.path[full_edges])
            b = self._pixel(line.path[full_edges + 1])
            points.append((round(a[0] + (b[0] - a[0]) * partial), round(a[1] + (b[1] - a[1]) * partial)))
        if len(points) < 2:
            return
        color = self._color(line.ghost_id)
        confidence_alpha = (
            self.config.PRED_GUESS_ALPHA if line.info.fallback
            else max(self.config.PRED_LEARNED_MIN_ALPHA, round(255 * line.info.probability))
        )
        alpha = round(confidence_alpha * phase_alpha * replacement_alpha)
        width = self._scaled_thickness()
        self._draw_styled_path(layer, points, color, alpha, width, line.info.fallback)
        head = points[-1]
        head_alpha = min(255, alpha + self.config.PRED_HEAD_ALPHA_BOOST)
        pygame.draw.circle(layer, (*color, head_alpha), head, max(2, width), 0)

    def _draw_styled_path(self, layer: pygame.Surface, points: list[tuple[int, int]], color: Color, alpha: int, width: int, dashed: bool, glow: bool = False) -> None:
        if dashed:
            for start, end in zip(points, points[1:]):
                self._draw_dashes(layer, start, end, color, alpha, width)
        else:
            pygame.draw.lines(layer, (*color, alpha), False, points, width)
            radius = max(1, width // 2)
            for point in points[1:-1]:
                pygame.draw.circle(layer, (*color, alpha), point, radius)
        if not glow and not dashed:
            spacing = max(1, self.config.PRED_ARROW_SPACING_TILES)
            for edge_index, (start, end) in enumerate(zip(points, points[1:])):
                if edge_index % spacing == spacing - 1:
                    self._draw_chevron(layer, start, end, color, alpha, width)

    def _draw_dashes(self, layer: pygame.Surface, start: tuple[int, int], end: tuple[int, int], color: Color, alpha: int, width: int) -> None:
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = math.hypot(dx, dy)
        if length <= 0:
            return
        dash = max(1.0, self.tile_size * self.config.PRED_DASH_LENGTH_TILES)
        gap = max(1.0, self.tile_size * self.config.PRED_DASH_GAP_TILES)
        ux, uy = dx / length, dy / length
        position = 0.0
        while position < length:
            stop = min(length, position + dash)
            a = (round(start[0] + ux * position), round(start[1] + uy * position))
            b = (round(start[0] + ux * stop), round(start[1] + uy * stop))
            pygame.draw.line(layer, (*color, alpha), a, b, width)
            position += dash + gap

    def _draw_chevron(self, layer: pygame.Surface, start: tuple[int, int], end: tuple[int, int], color: Color, alpha: int, width: int) -> None:
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = math.hypot(dx, dy)
        if length <= 0:
            return
        ux, uy = dx / length, dy / length
        mid = ((start[0] + end[0]) // 2, (start[1] + end[1]) // 2)
        size = max(width * 1.6, self.tile_size * self.config.PRED_CHEVRON_SIZE_TILES)
        tip = (round(mid[0] + ux * size * 0.5), round(mid[1] + uy * size * 0.5))
        base = (round(mid[0] - ux * size * 0.35), round(mid[1] - uy * size * 0.35))
        perpendicular = (-uy * size * 0.4, ux * size * 0.4)
        pygame.draw.line(layer, (*color, alpha), tip, (round(base[0] + perpendicular[0]), round(base[1] + perpendicular[1])), max(1, width // 2))
        pygame.draw.line(layer, (*color, alpha), tip, (round(base[0] - perpendicular[0]), round(base[1] - perpendicular[1])), max(1, width // 2))

    def _draw_journey_trails(self, layer: pygame.Surface, ghosts: list[object], brains: dict[int, object], targets: dict[int, Tile]) -> None:
        for ghost_id in (4, 5):
            if ghost_id >= len(ghosts):
                continue
            if not getattr(ghosts[ghost_id], "released", True):
                continue
            line = self.current.get(ghost_id)
            if line is None or line.reached:
                continue
            brain = brains.get(ghost_id)
            route = list(getattr(brain, "cached_path", []))
            start = ghosts[ghost_id].pos
            actual_target = targets.get(ghost_id, line.target)
            if not route or route[-1] != actual_target:
                route = [start, actual_target]
            elif route[0] != start:
                route.insert(0, start)
            points = [self._pixel(tile) for tile in route]
            for a, b in zip(points, points[1:]):
                self._draw_dashes(layer, a, b, self._color(ghost_id), self.config.PRED_TRAIL_ALPHA, max(1, self._scaled_thickness() // 2))

    def _draw_target(self, layer: pygame.Surface, line: _PredictionLine) -> None:
        if line.reached:
            return
        color = self._color(line.ghost_id)
        center = self._pixel(line.target)
        pulse = self.config.PRED_PULSE_ALPHA_BASE + self.config.PRED_PULSE_ALPHA_SWING * math.sin(line.elapsed * math.tau / max(0.001, self.config.PRED_MARKER_PULSE_DURATION))
        radius = max(3, round(self.tile_size * (self.config.PRED_MARKER_RADIUS_TILES + self.config.PRED_MARKER_RADIUS_SWING_TILES * pulse)))
        alpha = 255 if line.retarget_flash > 0.0 else round(self.config.PRED_TARGET_ALPHA_BASE + self.config.PRED_TARGET_ALPHA_SWING * pulse)
        width = max(1, self._scaled_thickness() // 2)
        pygame.draw.circle(layer, (*color, alpha), center, radius, width)
        pygame.draw.polygon(layer, (*color, alpha), [
            (center[0], center[1] - radius), (center[0] + radius, center[1]),
            (center[0], center[1] + radius), (center[0] - radius, center[1]),
        ], width)
        if line.retarget_flash > 0.0:
            flash_ratio = line.retarget_flash / max(0.001, self.config.PRED_RETARGET_FLASH_DURATION)
            pygame.draw.circle(layer, (*color, round(self.config.PRED_RETARGET_FLASH_ALPHA * flash_ratio)), center, radius + self._scaled_thickness(), 1)

    def _draw_wandering(self, layer: pygame.Surface, tile: Tile, color: Color) -> None:
        center = self._pixel(tile)
        radius = max(3, round(self.tile_size * self.config.PRED_WANDER_RADIUS_TILES))
        alpha = self.config.PRED_TRAIL_ALPHA
        for index in range(self.config.PRED_WANDER_DOT_COUNT):
            angle = index * math.tau / self.config.PRED_WANDER_DOT_COUNT
            point = (round(center[0] + math.cos(angle) * radius), round(center[1] + math.sin(angle) * radius))
            pygame.draw.circle(layer, (*color, alpha), point, max(1, self._scaled_thickness() // 3))

    def _draw_label(self, layer: pygame.Surface, line: _PredictionLine, pacman_pos: Tile, alpha: float) -> None:
        direction = line.info.direction
        label = (
            f"G{line.ghost_id + 1} -> {direction} (guess)"
            if line.info.fallback
            else f"G{line.ghost_id + 1} -> {direction} {line.info.probability:.0%}"
        )
        size = max(self.config.PRED_LABEL_MIN_FONT_SIZE, round(self.tile_size * self.config.PRED_LABEL_FONT_SCALE))
        color = self._color(line.ghost_id)
        key = (label, color, size)
        image = self._labels.get(key)
        if image is None:
            image = self._font(size).render(label, True, color)
            self._labels[key] = image
        row, col = line.target
        pad_x = max(3, self._scaled_thickness())
        pad_y = max(2, self._scaled_thickness() // 2)
        box_w = image.get_width() + pad_x * 2
        box_h = image.get_height() + pad_y * 2
        x = (col + 1) * self.tile_size + pad_x
        ghost_offset = round(self.tile_size * self.config.PRED_LABEL_GHOST_OFFSET_TILES)
        y = row * self.tile_size - box_h // 2 + (-ghost_offset if line.ghost_id == 4 else ghost_offset)
        if x + box_w > layer.get_width():
            x = col * self.tile_size - box_w - pad_x
        x = max(0, min(layer.get_width() - box_w, x))
        y = max(0, min(layer.get_height() - box_h, y))
        pac_r, pac_c = pacman_pos
        pac_rect = pygame.Rect(pac_c * self.tile_size, pac_r * self.tile_size, self.tile_size, self.tile_size)
        label_rect = pygame.Rect(x, y, box_w, box_h)
        if label_rect.colliderect(pac_rect):
            y = max(0, pac_r * self.tile_size - box_h - pad_y)
        rect = pygame.Rect(x, y, box_w, box_h)
        pygame.draw.rect(layer, (*self.config.PRED_LABEL_BACKGROUND_COLOR, round(self.config.PRED_LABEL_BACKGROUND_ALPHA * alpha)), rect, border_radius=max(2, pad_y))
        image.set_alpha(round(255 * alpha))
        layer.blit(image, (x + pad_x, y + pad_y))
        image.set_alpha(None)

    def _offset_points(self, points: list[tuple[int, int]], offset: float) -> list[tuple[int, int]]:
        if len(points) < 2 or offset == 0:
            return points
        shifted = []
        for index, point in enumerate(points):
            before = points[max(0, index - 1)]
            after = points[min(len(points) - 1, index + 1)]
            dx, dy = after[0] - before[0], after[1] - before[1]
            length = math.hypot(dx, dy) or 1.0
            shifted.append((round(point[0] - dy / length * offset), round(point[1] + dx / length * offset)))
        return shifted

    def _scaled_thickness(self) -> int:
        return max(1, round(self.config.PRED_LINE_THICKNESS * self.tile_size / max(1, self.config.PRED_REFERENCE_TILE_SIZE)))

    def _pixel(self, tile: Tile) -> tuple[int, int]:
        row, col = tile
        return round((col + 0.5) * self.tile_size), round((row + 0.5) * self.tile_size)
