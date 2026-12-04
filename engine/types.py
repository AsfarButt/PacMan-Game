"""
engine/types.py – Core enumerations and event dataclasses.

Why enums?  They give us safe, named constants with no magic strings.
Why frozen dataclasses for events?  Events are immutable facts; freezing
prevents accidental mutation after they are emitted.
"""

from __future__ import annotations
from dataclasses import dataclass
from enum import Enum


class Direction(Enum):
    """The four cardinal directions plus a no-movement sentinel.

    Each member's value is (row_delta, col_delta) so movement math is just
    arithmetic: new_row = old_row + direction.dr
    """
    UP    = (-1,  0)
    DOWN  = ( 1,  0)
    LEFT  = ( 0, -1)
    RIGHT = ( 0,  1)
    NONE  = ( 0,  0)

    @property
    def dr(self) -> int:
        """Row delta (negative = upward on screen)."""
        return self.value[0]

    @property
    def dc(self) -> int:
        """Column delta (negative = leftward)."""
        return self.value[1]

    def opposite(self) -> "Direction":
        """Return the direction exactly opposite to this one."""
        opposites = {
            Direction.UP:    Direction.DOWN,
            Direction.DOWN:  Direction.UP,
            Direction.LEFT:  Direction.RIGHT,
            Direction.RIGHT: Direction.LEFT,
            Direction.NONE:  Direction.NONE,
        }
        return opposites[self]


class Status(Enum):
    """Overall game status.  The game engine sets this; the GUI reads it."""
    RUNNING = "running"
    WON     = "won"
    LOST    = "lost"


# ---------------------------------------------------------------------------
# Events emitted by Game.step().  A later logger will consume these.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PelletEaten:
    """Pac-Man just stepped on a regular pellet at this tile."""
    tile: tuple[int, int]   # (row, col)


@dataclass(frozen=True)
class PowerPelletEaten:
    """Pac-Man just stepped on a power pellet at this tile."""
    tile: tuple[int, int]


@dataclass(frozen=True)
class GhostReleased:
    """A ghost finished its exit path and is now brain-controlled."""
    ghost_id: int


@dataclass(frozen=True)
class ZoneEntered:
    """An active ghost entered the close attack zone for the first time this cycle."""
    ghost_id: int


@dataclass(frozen=True)
class LifeLost:
    """Pac-Man was caught; this many lives remain.

    The optional fields carry the collision-time positions for the death-freeze
    animation in the GUI. They default to None so old code that creates
    LifeLost(lives_left=N) without positions still works.
    """
    lives_left: int
    pacman_pos: tuple[int, int] | None = None
    ghost_positions: tuple[tuple[int, int], ...] | None = None
    ghost_id: int | None = None   # which ghost hit Pac-Man (-1 if unknown)


@dataclass(frozen=True)
class GameWon:
    """All pellets eaten – player wins."""
    pass


@dataclass(frozen=True)
class GameOver:
    """Lives exhausted – game over."""
    pass


@dataclass(frozen=True)
class GhostEaten:
    """A frightened ghost was eaten by Pac-Man."""
    ghost_id: int
    score: int
    tile: tuple[int, int]


@dataclass(frozen=True)
class FrightenedStarted:
    """Power pellet eaten; ghosts are now frightened."""
    pass


@dataclass(frozen=True)
class FrightenedEnded:
    """Frightened timer expired; ghosts return to normal."""
    pass


@dataclass(frozen=True)
class TakeoverStart:
    """Worst ghost permanently adopts the best ghost's algorithm."""
    victim_id: int
    victim_name: str
    victim_algo: str
    donor_id: int
    donor_name: str
    donor_algo: str
    start_tick: int
    stats_table: dict[str, dict[str, int]]


@dataclass(frozen=True)
class TakeoverEnd:
    """Flicker transition ended; the recipient keeps the transferred strategy."""
    victim_id: int
    victim_name: str
    donor_id: int
    donor_name: str
    end_tick: int
    duration_ticks: int
    reason: str  # "expired", "eaten", "reset"


@dataclass(frozen=True)
class TakeoverSkipped:
    """Takeover evaluation was skipped."""
    tick: int
    reason: str


@dataclass(frozen=True)
class DifficultyChanged:
    """Attack pressure caused a small automatic difficulty adjustment."""
    attack_events: int
    direction: str  # "increased"
    speed_increment: float


@dataclass(frozen=True)
class GhostSpeedCapped:
    """A ghost reached Pac-Man's configured maximum relative speed."""
    ghost_id: int
    ghost_name: str


# Type alias used in game.py's return annotation.
Event = (PelletEaten | PowerPelletEaten | GhostReleased | ZoneEntered | LifeLost |
         GameWon | GameOver | GhostEaten | FrightenedStarted | FrightenedEnded |
         TakeoverStart | TakeoverEnd | TakeoverSkipped | DifficultyChanged |
         GhostSpeedCapped)
