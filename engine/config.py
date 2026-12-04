"""
engine/config.py – GameConfig dataclass with all tunable parameters.

Keeping configuration in one place means changing a rule is a one-liner.
No magic numbers should appear anywhere else in the engine.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class GameConfig:
    """All parameters that control a game session.

    Defaults reproduce the standard Pac-Man feel.
    Change ghost_brains to swap AI strategies without touching any other file.
    """

    # Number of lives the player starts with.
    lives: int = 3

    # Points awarded per pellet eaten.
    pellet_score: int = 10

    # Pac-Man moves every N ticks (1 = every tick, 2 = every other tick, …).
    pacman_move_every: int = 4

    # Normal ghost speed as a percentage of Pac-Man's speed (70 = 0.7 x Pac-Man).
    ghost_speed_percent: int = 70

    # Ghosts move every N ticks (normal speed fallback / legacy ratio).
    ghost_move_every: int = 5

    # Frightened ghosts move every N ticks (slower).
    frightened_ghost_move_every: int = 8

    # Tick (absolute, within a life) at which each ghost is released from the house.
    # The two interceptor ghosts follow the original four with longer delays.
    release_ticks: list[int] = field(default_factory=lambda: [0, 80, 160, 240, 320, 400])

    # Power pellet configuration
    power_pellet_score: int = 50
    power_duration_ticks: int = 224
    power_flash_ticks: int = 64
    ghost_respawn_ticks: int = 96
    ghost_eat_scores: list[int] = field(default_factory=lambda: [200, 400, 800, 1600])
    ghosts_edible: bool = True
    flee_radius: int = 10
    frightened_brain: str = "frightened"

    # Brain name for each ghost.  Keys are ghost names (lower-case).
    # Default assigns one search algorithm to each ghost.
    ghost_brains: dict[str, str] = field(
        default_factory=lambda: {
            "blinky": "bfs",
            "pinky":  "dfs",
            "inky":   "ucs",
            "clyde":  "astar",
        }
    )

    # Master seed for reproducibility.  Each random source derives from this.
    seed: int = 42

    # Simulation ticks per second.
    ticks_per_second: int = 32

    # Replan cadence: ghosts recompute their path every N Pac-Man tile arrivals.
    replan_every_tiles: int = 5

    # Random jitter (+/- J) applied to the replan interval to keep ghosts staggered.
    replan_jitter_tiles: int = 1

    # In strict mode, an illegal brain move raises RuntimeError instead of
    # silently making the ghost stay.  Tests run in strict mode.
    strict_brains: bool = False

    # Turn buffer window in ticks (0 = press counts only on the tick it was made).
    # Default 10 ticks (~0.31s at 32 ticks/s) remembers the last press for early turning.
    turn_buffer_ticks: int = 10

    # Ghost evolution ranges are square Chebyshev zones in tile coordinates.
    ATTACK_RANGE_TILES: list[int] = field(default_factory=lambda: [5, 10, 15])
    ZONE_WEIGHTS: list[int] = field(default_factory=lambda: [3, 2, 1])
    EVOLUTION_INTERVAL: float = 30.0
    DIFFICULTY_CHECK_INTERVAL: float = 20.0
    ATTACK_EVENT_THRESHOLD: int = 8
    # Attack entries below/above this band adjust difficulty at the next check.
    ATTACK_EVENT_LOW_THRESHOLD: int = 4
    ATTACK_EVENT_HIGH_THRESHOLD: int = 12
    GHOST_SPEED_INCREMENT: float = 3.0
    DIFFICULTY_MAX_SPEED_RATIO: float = 1.0
    DIFFICULTY_AFFECTS_INTERCEPTORS: bool = True
    DIFFICULTY_RESET_ON_LEVEL_CHANGE: bool = False
    MIN_GHOST_SPEED_PERCENT: float = 35.0
    MUSIC_ENABLED: bool = True
    MUSIC_VOLUME: float = 0.45
    MUSIC_DIFFICULTY_SLOW_MULTIPLIER: float = 0.992
    MUSIC_DIFFICULTY_SPEED_MULTIPLIER: float = 1.012
    MUSIC_MIN_PLAYBACK_RATE: float = 0.75
    MUSIC_MAX_PLAYBACK_RATE: float = 1.25
    MUSIC_CHUNK_SECONDS: float = 0.25
    FLICKER_DURATION: float = 12.0
    FLICKER_INTERVAL: float = 0.2
    TRANSFERRED_SPEED_MULTIPLIER: float = 0.9
    evolution_enabled: bool = True

    # In-grid event toast timings (seconds).
    ALERT_DURATION: float = 2.5
    ALERT_STACK_WINDOW: float = 2.0
    ALERT_MAX_VISIBLE: int = 4
    ALERT_IN_DURATION: float = 0.3
    ALERT_OUT_DURATION: float = 0.25
    SHOW_ATTACK_ZONES: bool = False

    # Markov prediction and persistence.
    PREDICTION_HORIZON_TILES: int = 7
    CHECKPOINT_MIN_SPACING: int = 5
    CHECKPOINT_MIRROR: bool = True
    INTERCEPTOR_FALLBACK_MIN_DISTANCE: int = 3
    HISTORY_SAVE_INTERVAL: float = 10.0
    HISTORY_DECAY: float = 0.98
    INTERCEPTOR_COLOR: tuple[int, int, int] = (255, 255, 255)

    # Animated prediction rendering (seconds unless explicitly pixels/tiles).
    PREDICTION_VISUALS_ENABLED: bool = True
    PRED_LINE_COLOR_G5: tuple[int, int, int] = (255, 214, 64)
    PRED_LINE_COLOR_G6: tuple[int, int, int] = (255, 214, 64)
    PRED_LINE_THICKNESS: int = 2
    PRED_DRAW_ON_DURATION: float = 0.35
    PRED_HOLD_DURATION: float = 1.2
    PRED_FADE_DURATION: float = 0.6
    CHECKPOINT_PULSE_DURATION: float = 0.5
    PRED_TRAIL_ENABLED: bool = True
    PRED_LABEL_ENABLED: bool = False
    PRED_REFERENCE_TILE_SIZE: int = 16
    PRED_GLOW_MULTIPLIER: float = 2.8
    PRED_OVERLAP_OFFSET: float = 2.5
    PRED_ARROW_SPACING_TILES: int = 2
    PRED_GUESS_ALPHA: int = 210
    PRED_LEARNED_MIN_ALPHA: int = 140
    PRED_REPLACEMENT_FADE_DURATION: float = 0.2
    PRED_MARKER_PULSE_DURATION: float = 0.8
    PRED_RETARGET_FLASH_DURATION: float = 0.25
    PRED_TRAIL_ALPHA: int = 65
    PRED_LABEL_FONT_SCALE: float = 0.68
    PRED_PULSE_MAX_RADIUS_TILES: float = 1.25
    PRED_DASH_LENGTH_TILES: float = 0.42
    PRED_DASH_GAP_TILES: float = 0.28
    PRED_PULSE_ALPHA: int = 190
    PRED_PULSE_INNER_ALPHA_SCALE: float = 0.35
    PRED_GLOW_ALPHA_SCALE: float = 0.35
    PRED_DRAW_ON_ALPHA: float = 0.92
    PRED_HEAD_ALPHA_BOOST: int = 55
    PRED_HOLD_ALPHA_BASE: float = 0.85
    PRED_HOLD_ALPHA_SWING: float = 0.15
    PRED_PULSE_ALPHA_BASE: float = 0.5
    PRED_PULSE_ALPHA_SWING: float = 0.5
    PRED_MARKER_RADIUS_TILES: float = 0.24
    PRED_MARKER_RADIUS_SWING_TILES: float = 0.08
    PRED_TARGET_ALPHA_BASE: int = 160
    PRED_TARGET_ALPHA_SWING: int = 95
    PRED_RETARGET_FLASH_ALPHA: int = 220
    PRED_WANDER_DOT_COUNT: int = 8
    PRED_WANDER_RADIUS_TILES: float = 0.48
    PRED_CHEVRON_SIZE_TILES: float = 0.12
    PRED_LABEL_BACKGROUND_COLOR: tuple[int, int, int] = (9, 12, 24)
    PRED_LABEL_BACKGROUND_ALPHA: int = 180
    PRED_LABEL_MIN_FONT_SIZE: int = 10
    PRED_LABEL_GHOST_OFFSET_TILES: float = 0.75

    DATA_DIR: str = "data"
    CHECKPOINTS_FILE: str = "checkpoints.json"
    HISTORY_FILE: str = "markov_history.json"
    HISTORY_BACKUP: str = "markov_history.bak"

    @property
    def data_dir_path(self) -> Path:
        """Resolve persistent data relative to the project/main.py directory."""
        return Path(__file__).resolve().parents[1] / self.DATA_DIR

    def seconds_to_ticks(self, s: float) -> int:
        """Convert game time in seconds to simulation ticks."""
        return round(s * self.ticks_per_second)


def seconds_to_ticks(s: float, tps: int = 32) -> int:
    """Helper converting seconds to ticks with the specified tick rate."""
    return round(s * tps)

