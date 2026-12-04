"""
gui/hud.py – Detailed 3-column bottom dashboard panel.

Columns:
  1. GAME: score, lives icons, status, time (mm:ss + tick), pellet progress bar, power state, speed info.
  2. GHOSTS: table showing ghost, algorithm, state (chase/scared/respawn/in house), distances, search stats.
  3. EVENTS & CONTROLS: last events (including power/eaten), toggle states, keyboard control map.
"""

from __future__ import annotations
from typing import TYPE_CHECKING
import pygame

from engine.config import GameConfig
from engine.markov import PredictionInfo
from engine.maze import Maze
from engine.metrics import manhattan
from engine.state import GameState
from engine.types import Direction, Status
from gui.render import GHOST_COLORS

if TYPE_CHECKING:
    from gui.layout import LayoutResult

# Palette for HUD
HUD_BG = (16, 18, 24)
HUD_BORDER = (40, 45, 60)
TEXT_WHITE = (235, 238, 245)
TEXT_GRAY = (140, 146, 165)
TEXT_DIM = (95, 100, 118)
TEXT_YELLOW = (255, 215, 0)
TEXT_CYAN = (80, 220, 255)
BAR_BG = (35, 38, 50)
BAR_FILL = (255, 200, 80)
POWER_BAR_FILL = (60, 120, 255)
DIVIDER_COLOR = (45, 50, 68)


def _evolution_status_line(
    state: GameState,
    brains: dict[int, object],
    tick_rate: int,
    config: GameConfig,
) -> tuple[str, tuple[int, int, int]]:
    if state.takeover_victim_id is not None:
        ghost = state.ghosts[state.takeover_victim_id]
        rem_sec = ghost.takeover_ticks_left / max(1, tick_rate)
        algo = getattr(brains.get(ghost.id), "name", "?").upper()
        return (
            f"TAKEOVER {rem_sec:.1f}s: {ghost.name} {algo}<-{ghost.takeover_donor}",
            TEXT_CYAN,
        )

    interval_ticks = config.seconds_to_ticks(config.EVOLUTION_INTERVAL)
    next_eval_sec = max(0, interval_ticks - state.window_ticks) / max(1, tick_rate)
    result = state.last_evolution_result
    if result.startswith("No takeover: eligible zone counts tied"):
        label, color = "NO TRANSFER: zones tied", TEXT_DIM
    elif result.startswith("No takeover: fewer than 2"):
        label, color = "NO TRANSFER: <2 active ghosts", TEXT_DIM
    elif result.startswith("No takeover:"):
        label, color = "NO TRANSFER: same algorithm", TEXT_DIM
    elif result.startswith("TRANSFERRED:"):
        ghost = (
            state.ghosts[state.last_evolved_ghost_id]
            if state.last_evolved_ghost_id is not None
            and state.last_evolved_ghost_id < len(state.ghosts)
            else None
        )
        if ghost is not None:
            algo = getattr(brains.get(ghost.id), "name", "?").upper()
            label = f"TRANSFERRED: {ghost.name} {algo}<-{ghost.evolution_source}"
        else:
            label = "TRANSFERRED"
        color = TEXT_CYAN
    else:
        label, color = "WAITING FOR FIRST CHECK", TEXT_DIM
    return f"{label} | check {next_eval_sec:.0f}s", color


def _difficulty_status_line(
    state: GameState,
    tick_rate: int,
    config: GameConfig,
    ghost_speed_rate: int,
    pacman_speed_rate: int,
) -> str:
    interval_ticks = max(1, config.seconds_to_ticks(config.DIFFICULTY_CHECK_INTERVAL))
    remaining = max(0, interval_ticks - state.difficulty_window_ticks) / max(1, tick_rate)
    return (
        f"DIFF {state.difficulty_level:+d} | "
        f"E {state.difficulty_interval_entries}/{config.ATTACK_EVENT_THRESHOLD} | "
        f"{remaining:.0f}s | Gmax {ghost_speed_rate}/P {pacman_speed_rate}"
    )


def _zone_roles(state: GameState) -> tuple[set[int], set[int]]:
    eligible = [
        ghost for ghost in state.ghosts
        if ghost.released and not ghost.frightened and not ghost.respawning
        and not ghost.is_interceptor
    ]
    if len(eligible) < 2 or len({tuple(g.zone_counts) for g in eligible}) == 1:
        return set(), set()
    keys = {g.id: (g.efficiency_score, *g.zone_counts) for g in eligible}
    best_key, worst_key = max(keys.values()), min(keys.values())
    return (
        {gid for gid, key in keys.items() if key == best_key},
        {gid for gid, key in keys.items() if key == worst_key},
    )


class HUD:
    """Renders the detailed monospace HUD strip beneath the maze."""

    def __init__(self, tile_size: int) -> None:
        self.tile_size = tile_size
        self._setup_fonts(tile_size)

    def _setup_fonts(self, tile_size: int) -> None:
        font_names = "consolas,menlo,dejavusansmono,couriernew,monospace"
        pt = max(9, min(15, round(tile_size * 0.62)))
        self.font = pygame.font.SysFont(font_names, pt)
        self.font_bold = pygame.font.SysFont(font_names, pt, bold=True)
        self.font_small = pygame.font.SysFont(font_names, max(8, pt - 2))

    def update_tile_size(self, tile_size: int) -> None:
        if tile_size != self.tile_size:
            self.tile_size = tile_size
            self._setup_fonts(tile_size)

    def update_layout(self, layout: LayoutResult) -> None:
        """Update HUD geometry and font sizing from layout."""
        self.update_tile_size(layout.tile)

    def draw(
        self,
        surface: pygame.Surface,
        state: GameState,
        maze: Maze,
        brains: dict[int, object],
        hud_height: int = 150,
        paused: bool = False,
        paths_on: bool = False,
        debug_on: bool = False,
        anim_on: bool = True,
        align_on: bool = False,
        sprites_on: bool = True,
        bg_mode_label: str = "auto",
        recent_events: list[str] | None = None,
        tick_rate: int = 32,
        config: GameConfig | None = None,
        dist_map: dict[tuple[int, int], int] | None = None,
        layout: LayoutResult | None = None,
        zones_on: bool = False,
        prediction_info: dict[int, PredictionInfo] | None = None,
        prediction_visuals_on: bool = False,
        music_rate: float = 1.0,
        music_enabled: bool = False,
        ghost_speed_rate: int = 70,
        pacman_speed_rate: int = 100,
    ) -> None:
        """Render the HUD panel (bottom or side)."""
        if recent_events is None:
            recent_events = []
        if config is None:
            config = GameConfig()
        if dist_map is None:
            dist_map = {}
        if prediction_info is None:
            prediction_info = {}

        if layout is not None:
            panel_x = layout.panel_rect.x
            panel_y = layout.panel_rect.y
            panel_w = layout.panel_rect.w
            panel_h = layout.panel_rect.h
            mode = layout.panel_mode
        else:
            panel_x = 0
            panel_y = maze.rows * self.tile_size
            panel_w = maze.cols * self.tile_size
            panel_h = hud_height
            mode = "bottom"

        if panel_w <= 0 or panel_h <= 0:
            return

        panel_rect = pygame.Rect(panel_x, panel_y, panel_w, panel_h)
        sub = surface.subsurface(panel_rect)
        sub.fill(HUD_BG)

        if mode == "side":
            self._draw_side(
                sub, state, maze, brains, panel_w, panel_h,
                paused, paths_on, debug_on, anim_on, align_on,
                zones_on, sprites_on, bg_mode_label, recent_events, tick_rate,
                config, dist_map,
                prediction_info,
                prediction_visuals_on,
                music_rate,
                music_enabled,
                ghost_speed_rate,
                pacman_speed_rate,
            )
        else:
            self._draw_bottom(
                sub, state, maze, brains, panel_w, panel_h,
                paused, paths_on, debug_on, anim_on, align_on,
                zones_on, sprites_on, bg_mode_label, recent_events, tick_rate,
                config, dist_map,
                prediction_info,
                prediction_visuals_on,
                music_rate,
                music_enabled,
                ghost_speed_rate,
                pacman_speed_rate,
            )

    def _draw_bottom(
        self,
        surface: pygame.Surface,
        state: GameState,
        maze: Maze,
        brains: dict[int, object],
        total_w: int,
        hud_height: int,
        paused: bool,
        paths_on: bool,
        debug_on: bool,
        anim_on: bool,
        align_on: bool,
        zones_on: bool,
        sprites_on: bool,
        bg_mode_label: str,
        recent_events: list[str],
        tick_rate: int,
        config: GameConfig,
        dist_map: dict[tuple[int, int], int],
        prediction_info: dict[int, PredictionInfo],
        prediction_visuals_on: bool,
        music_rate: float,
        music_enabled: bool,
        ghost_speed_rate: int,
        pacman_speed_rate: int,
    ) -> None:
        """Render the horizontal 3-column bottom strip."""
        pygame.draw.line(surface, HUD_BORDER, (0, 0), (total_w, 0), 1)

        # Proportions: Col 1 = 28%, Col 2 = 44%, Col 3 = 28%
        col1_w = int(total_w * 0.28)
        col2_w = int(total_w * 0.44)

        col1_x = 10
        col2_x = col1_w + 10
        col3_x = col1_w + col2_w + 10

        # Dividers
        pygame.draw.line(surface, DIVIDER_COLOR, (col1_w, 4), (col1_w, hud_height - 4), 1)
        pygame.draw.line(surface, DIVIDER_COLOR, (col1_w + col2_w, 4), (col1_w + col2_w, hud_height - 4), 1)

        line_h = max(11, int(hud_height / 7.2))
        base_y = 4

        # COLUMN 1: GAME
        surface.blit(self.font_bold.render("GAME", True, TEXT_YELLOW), (col1_x, base_y))
        y = base_y + line_h
        surface.blit(self.font.render(f"Score: {state.score}", True, TEXT_WHITE), (col1_x, y))

        lives_x = col1_x + int(col1_w * 0.55)
        for i in range(state.lives):
            lx = lives_x + i * (self.tile_size // 2 + 6)
            ly = y + line_h // 2
            pygame.draw.circle(surface, (255, 220, 0), (lx, ly), max(3, self.tile_size // 4))

        y += line_h
        time_sec = int(state.tick / max(1, tick_rate))
        mins, secs = divmod(time_sec, 60)
        status_txt = "PAUSED" if paused else state.status.name
        status_color = (100, 255, 100) if state.status == Status.WON else ((255, 100, 100) if state.status == Status.LOST else TEXT_WHITE)
        surface.blit(self.font.render(f"Status: {status_txt}", True, status_color), (col1_x, y))
        surface.blit(self.font.render(f"{mins:02d}:{secs:02d} (t={state.tick})", True, TEXT_GRAY), (col1_x + int(col1_w * 0.52), y))

        y += line_h
        if state.power_ticks_left > 0:
            power_sec = state.power_ticks_left / max(1, tick_rate)
            surface.blit(self.font.render(f"POWER {power_sec:.1f}s", True, TEXT_CYAN), (col1_x, y))
            bar_w = int((col1_w - 24) * 0.45)
            bar_h = max(4, line_h // 3)
            bx = col1_x + int(col1_w * 0.52)
            by = y + line_h // 4
            pygame.draw.rect(surface, BAR_BG, (bx, by, bar_w, bar_h), border_radius=2)
            frac = state.power_ticks_left / max(1, config.power_duration_ticks)
            fill_pw = int(bar_w * frac)
            if fill_pw > 0:
                pygame.draw.rect(surface, POWER_BAR_FILL, (bx, by, fill_pw, bar_h), border_radius=2)
        else:
            surface.blit(self.font.render("Power: -", True, TEXT_GRAY), (col1_x, y))

        y += line_h
        total_pellets = len(maze.initial_pellets)
        eaten_pellets = total_pellets - len(state.pellets)
        pct = (eaten_pellets / total_pellets * 100) if total_pellets else 0
        surface.blit(self.font.render(f"Pellets: {eaten_pellets}/{total_pellets} ({pct:.0f}%)", True, TEXT_WHITE), (col1_x, y))

        y += line_h
        to_str, to_col = _evolution_status_line(state, brains, tick_rate, config)
        surface.blit(self.font_small.render(to_str, True, to_col), (col1_x, y))

        y += line_h
        ghost_pct = getattr(config, "ghost_speed_percent", 70)
        ghost_ratio = ghost_pct / 100.0
        scared_ratio = config.pacman_move_every / max(1, config.frightened_ghost_move_every)
        speed_str = (
            f"{tick_rate} t/s | Pac:{config.pacman_move_every} | "
            f"ghost:{ghost_pct}%({ghost_ratio:.2f}x) | "
            f"scared:{config.frightened_ghost_move_every}({scared_ratio:.2f}x)"
        )
        surface.blit(self.font_small.render(speed_str, True, TEXT_DIM), (col1_x, y))

        # COLUMN 2: GHOSTS
        y = base_y
        weights_label = "/".join(str(w) for w in config.ZONE_WEIGHTS)
        hdr = f"GHOST     ALGORITHM   Z1      Z2      Z3      SCORE({weights_label}) ROLE"
        surface.blit(self.font_bold.render(hdr, True, TEXT_YELLOW), (col2_x + 14, y))

        best_ids, worst_ids = _zone_roles(state)
        for ghost in state.ghosts:
            y += line_h
            dot_y = y + line_h // 2 - 4
            pygame.draw.rect(surface, GHOST_COLORS[ghost.id], (col2_x, dot_y, 8, 8), border_radius=1)
            brain = brains.get(ghost.id)
            algo = getattr(brain, "display_name", getattr(brain, "name", "?")).upper()
            role = "BEST" if ghost.id in best_ids else "WORST" if ghost.id in worst_ids else ""
            role_color = TEXT_CYAN if role == "BEST" else (255, 135, 135) if role == "WORST" else TEXT_WHITE
            z1, z2, z3 = ghost.zone_counts
            row_txt = (
                f"{ghost.name.capitalize():<8} {algo:<10} {z1:>5}   {z2:>5}   "
                f"{z3:>5}   {ghost.efficiency_score:>5}   {role}"
            )
            surface.blit(self.font.render(row_txt, True, role_color), (col2_x + 14, y))

        # COLUMN 3: EVENTS & CONTROLS
        y = base_y
        surface.blit(self.font_bold.render("EVENTS & CONTROLS", True, TEXT_YELLOW), (col3_x, y))
        y += line_h - 2
        diff_line = _difficulty_status_line(
            state, tick_rate, config, ghost_speed_rate, pacman_speed_rate
        )
        surface.blit(self.font_small.render(diff_line, True, TEXT_CYAN), (col3_x, y))

        display_events = recent_events[-3:] if recent_events else ["(no events yet)"]
        for ev_str in display_events:
            y += line_h - 2
            surface.blit(self.font_small.render(ev_str[:42], True, TEXT_GRAY), (col3_x, y))

        # Turn buffer indicator
        y = hud_height - 3 * line_h
        if (
            state.pacman.buffered_direction != Direction.NONE
            and state.tick <= state.pacman.buffer_expires_tick
        ):
            rem_ticks = max(0, state.pacman.buffer_expires_tick - state.tick)
            rem_sec = rem_ticks / max(1, tick_rate)
            buf_str = f"Turn buffer: {state.pacman.buffered_direction.name} {rem_sec:.2f} s"
            buf_color = TEXT_CYAN
        else:
            buf_str = "Turn buffer: -"
            buf_color = TEXT_DIM
        surface.blit(self.font.render(buf_str, True, buf_color), (col3_x, y))

        y += line_h
        toggles = (
            f"Bg:{bg_mode_label} | "
            f"Align:{'ON' if align_on else 'OFF'} | "
            f"Zones:{'ON' if zones_on else 'OFF'} | "
            f"Pred:{'ON' if prediction_visuals_on else 'OFF'} | "
            f"Sprites:{'ON' if sprites_on else 'OFF'} | "
            f"Paths:{'ON' if paths_on else 'OFF'}"
        )
        surface.blit(self.font.render(toggles, True, TEXT_WHITE), (col3_x, y))

        y += line_h
        controls = "Z zones C chkpts V predict M model | P pause N step B align T paths G debug R restart"
        controls += f" | U music {music_rate:.0%} {'ON' if music_enabled else 'OFF'}"
        surface.blit(self.font_small.render(controls, True, TEXT_DIM), (col3_x, y))

    def _draw_side(
        self,
        surface: pygame.Surface,
        state: GameState,
        maze: Maze,
        brains: dict[int, object],
        panel_w: int,
        panel_h: int,
        paused: bool,
        paths_on: bool,
        debug_on: bool,
        anim_on: bool,
        align_on: bool,
        zones_on: bool,
        sprites_on: bool,
        bg_mode_label: str,
        recent_events: list[str],
        tick_rate: int,
        config: GameConfig,
        dist_map: dict[tuple[int, int], int],
        prediction_info: dict[int, PredictionInfo],
        prediction_visuals_on: bool,
        music_rate: float,
        music_enabled: bool,
        ghost_speed_rate: int,
        pacman_speed_rate: int,
    ) -> None:
        """Render vertically stacked sections for side panel mode."""
        pygame.draw.line(surface, HUD_BORDER, (0, 0), (0, panel_h), 1)

        line_h = max(13, int(panel_h / 38))
        pad_x = 12
        y = 10

        # SECTION 1: GAME
        surface.blit(self.font_bold.render("GAME", True, TEXT_YELLOW), (pad_x, y))
        y += line_h
        surface.blit(self.font.render(f"Score: {state.score}", True, TEXT_WHITE), (pad_x, y))

        # Lives
        lives_x = pad_x + 140
        for i in range(state.lives):
            lx = lives_x + i * 16
            ly = y + line_h // 2
            pygame.draw.circle(surface, (255, 220, 0), (lx, ly), 5)

        y += line_h
        time_sec = int(state.tick / max(1, tick_rate))
        mins, secs = divmod(time_sec, 60)
        status_txt = "PAUSED" if paused else state.status.name
        status_color = (100, 255, 100) if state.status == Status.WON else ((255, 100, 100) if state.status == Status.LOST else TEXT_WHITE)
        surface.blit(self.font.render(f"Status: {status_txt}", True, status_color), (pad_x, y))
        surface.blit(self.font.render(f"{mins:02d}:{secs:02d} (t={state.tick})", True, TEXT_GRAY), (pad_x + 140, y))

        y += line_h
        if state.power_ticks_left > 0:
            power_sec = state.power_ticks_left / max(1, tick_rate)
            surface.blit(self.font.render(f"POWER {power_sec:.1f}s", True, TEXT_CYAN), (pad_x, y))
        else:
            surface.blit(self.font.render("Power: -", True, TEXT_GRAY), (pad_x, y))

        y += line_h
        total_pellets = len(maze.initial_pellets)
        eaten_pellets = total_pellets - len(state.pellets)
        pct = (eaten_pellets / total_pellets * 100) if total_pellets else 0
        surface.blit(self.font.render(f"Pellets: {eaten_pellets}/{total_pellets} ({pct:.0f}%)", True, TEXT_WHITE), (pad_x, y))

        y += line_h
        to_str, to_col = _evolution_status_line(state, brains, tick_rate, config)
        surface.blit(self.font_small.render(to_str, True, to_col), (pad_x, y))

        y += line_h
        ghost_pct = getattr(config, "ghost_speed_percent", 70)
        ghost_ratio = ghost_pct / 100.0
        scared_ratio = config.pacman_move_every / max(1, config.frightened_ghost_move_every)
        speed_str = (
            f"{tick_rate} t/s | Pac:{config.pacman_move_every} | "
            f"ghost:{ghost_pct}%({ghost_ratio:.2f}x) | "
            f"scared:{config.frightened_ghost_move_every}({scared_ratio:.2f}x)"
        )
        surface.blit(self.font_small.render(speed_str, True, TEXT_DIM), (pad_x, y))

        # DIVIDER
        y += line_h
        surface.blit(
            self.font.render(
                _difficulty_status_line(
                    state, tick_rate, config, ghost_speed_rate, pacman_speed_rate
                ),
                True,
                TEXT_CYAN,
            ),
            (pad_x, y),
        )
        y += line_h
        music_text = f"MUSIC {'ON' if music_enabled else 'OFF'} | RATE {music_rate:.0%} | U TOGGLE"
        surface.blit(self.font.render(music_text, True, TEXT_WHITE if music_enabled else TEXT_DIM), (pad_x, y))
        # DIVIDER
        y += line_h + 4
        pygame.draw.line(surface, DIVIDER_COLOR, (4, y), (panel_w - 4, y), 1)
        y += 8

        # SECTION 2: ZONE COUNTERS
        weights_label = "/".join(str(w) for w in config.ZONE_WEIGHTS)
        surface.blit(self.font_bold.render(f"GHOST METRICS | E=5T ENTRIES  ZONES / SCORE {weights_label}", True, TEXT_YELLOW), (pad_x, y))
        best_ids, worst_ids = _zone_roles(state)
        for ghost in state.ghosts:
            y += line_h
            pygame.draw.rect(
                surface,
                GHOST_COLORS[ghost.id],
                (pad_x - 10, y + line_h // 2 - 4, 7, 7),
                border_radius=1,
            )
            role = "BEST" if ghost.id in best_ids else "WORST" if ghost.id in worst_ids else ""
            role_color = TEXT_CYAN if role == "BEST" else (255, 135, 135) if role == "WORST" else TEXT_WHITE
            algo = getattr(brains.get(ghost.id), "display_name", getattr(brains.get(ghost.id), "name", "?")).upper()
            line1 = f"{ghost.name.capitalize():<8} {algo:<9} {role}"
            surface.blit(self.font.render(line1, True, role_color), (pad_x, y))
            y += line_h - 2
            z1, z2, z3 = ghost.zone_counts
            counts = f"E:{ghost.attack_entry_events:>3} Z1:{z1} Z2:{z2} Z3:{z3} S:{ghost.efficiency_score}"
            surface.blit(self.font_small.render(counts, True, TEXT_WHITE), (pad_x, y))

        # DIVIDER
        y += line_h + 6
        pygame.draw.line(surface, DIVIDER_COLOR, (4, y), (panel_w - 4, y), 1)
        y += 8

        # SECTION 3: EVENTS & CONTROLS
        surface.blit(self.font_bold.render("EVENTS & CONTROLS", True, TEXT_YELLOW), (pad_x, y))
        y += line_h
        display_events = recent_events[-5:] if recent_events else ["(no events yet)"]
        for ev_str in display_events:
            surface.blit(self.font_small.render(ev_str[:50], True, TEXT_GRAY), (pad_x, y))
            y += line_h - 2

        # Turn buffer indicator
        y += 4
        if (
            state.pacman.buffered_direction != Direction.NONE
            and state.tick <= state.pacman.buffer_expires_tick
        ):
            rem_ticks = max(0, state.pacman.buffer_expires_tick - state.tick)
            rem_sec = rem_ticks / max(1, tick_rate)
            buf_str = f"Turn buffer: {state.pacman.buffered_direction.name} {rem_sec:.2f} s"
            buf_color = TEXT_CYAN
        else:
            buf_str = "Turn buffer: -"
            buf_color = TEXT_DIM
        surface.blit(self.font.render(buf_str, True, buf_color), (pad_x, y))

        y += line_h
        toggles = (
            f"Bg:{bg_mode_label} | "
            f"Align:{'ON' if align_on else 'OFF'} | "
            f"Zones:{'ON' if zones_on else 'OFF'} | "
            f"Pred:{'ON' if prediction_visuals_on else 'OFF'} | "
            f"Sprites:{'ON' if sprites_on else 'OFF'} | "
            f"Paths:{'ON' if paths_on else 'OFF'}"
        )
        surface.blit(self.font.render(toggles, True, TEXT_WHITE), (pad_x, y))

        y += line_h
        controls = "C chkpts V predict M model | P pause N step B align T paths G debug R restart"
        surface.blit(self.font_small.render(controls, True, TEXT_DIM), (pad_x, y))
