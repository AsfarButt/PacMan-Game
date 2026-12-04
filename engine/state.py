"""
engine/state.py – All mutable game state lives here.

GameState is the single source of truth for everything that changes during
a game: tick counter, score, lives, pellet positions, Pac-Man, and ghosts.
Nothing outside GameState (except the immutable Maze and the brain dict)
should hold changing data.  This makes cloning and serialisation trivial.

Animation note: move_from and last_move_tick are set by the engine when an
entity actually moves. The GUI reads them to interpolate positions smoothly.
The engine never uses them for logic (only the GUI does).
"""

from __future__ import annotations
from dataclasses import dataclass, field
from engine.types import Direction, Status


@dataclass
class PacmanState:
    """Everything about Pac-Man that changes tick to tick."""

    # Current grid position (row, col).
    pos: tuple[int, int]

    # Where Pac-Man was last tick (needed for swap-collision detection).
    prev_pos: tuple[int, int]

    # The direction Pac-Man is currently moving.
    direction: Direction = Direction.NONE

    # The last direction the player pressed; applied when the junction opens.
    buffered_direction: Direction = Direction.NONE

    # Expiry tick for the buffered direction (-1 = none or expired).
    # The press remains valid while state.tick <= buffer_expires_tick.
    buffer_expires_tick: int = -1

    # Animation: the tile Pac-Man was on before his most recent actual move.
    # Set to pos on construction / reset so there is no "teleport slide".
    move_from: tuple[int, int] = field(default_factory=lambda: (0, 0))

    # Animation: the state.tick value during the tick in which Pac-Man last
    # actually moved. -1 means he has never moved.
    last_move_tick: int = -1

    # The move period (pacman_move_every) in effect when Pac-Man last moved.
    # Used by the GUI for smooth animation scaling.
    last_move_period: int = 1

    # Scheduler: tick on which Pac-Man is next allowed to move.
    next_move_tick: int = 0

    def __post_init__(self) -> None:
        # If move_from was left as the sentinel (0,0) but pos is real, sync them.
        if self.move_from == (0, 0):
            self.move_from = self.pos

    def copy(self) -> "PacmanState":
        """Return a deep copy of this state."""
        return PacmanState(
            pos=self.pos,
            prev_pos=self.prev_pos,
            direction=self.direction,
            buffered_direction=self.buffered_direction,
            buffer_expires_tick=self.buffer_expires_tick,
            move_from=self.move_from,
            last_move_tick=self.last_move_tick,
            last_move_period=self.last_move_period,
            next_move_tick=self.next_move_tick,
        )

    def to_dict(self) -> dict:
        """JSON-serialisable snapshot."""
        return {
            "pos": list(self.pos),
            "prev_pos": list(self.prev_pos),
            "direction": self.direction.name,
            "buffered_direction": self.buffered_direction.name,
            "buffer_expires_tick": self.buffer_expires_tick,
            "move_from": list(self.move_from),
            "last_move_tick": self.last_move_tick,
            "last_move_period": self.last_move_period,
            "next_move_tick": self.next_move_tick,
        }


@dataclass
class GhostState:
    """Everything about one ghost that changes tick to tick."""

    # 0-indexed id; first four are classic ghosts, ids 4 and 5 are interceptors.
    id: int

    # Human-readable name (matches config.ghost_brains key).
    name: str

    # Current grid position.
    pos: tuple[int, int]

    # Where the ghost was last tick (needed for swap-collision detection).
    prev_pos: tuple[int, int]

    # True once the ghost has exited the house and its brain controls it.
    released: bool = False

    # The tick (absolute) when this ghost will begin exiting.
    # Counts from the absolute start of the life, so it resets on each life lost.
    release_tick: int = 0

    # How far along the exit path the ghost currently is (index into the
    # precomputed exit path list).  Resets to 0 on each life.
    exit_step: int = 0

    # Animation: the tile the ghost was on before its most recent actual move.
    # Equals pos on construction / reset.
    move_from: tuple[int, int] = field(default_factory=lambda: (0, 0))

    # Animation: the state.tick value when this ghost last actually moved.
    # -1 means never moved.
    last_move_tick: int = -1

    # The move period (ghost_move_every or frightened_ghost_move_every) in
    # effect when this ghost last moved.  Used by the GUI for animation.
    last_move_period: int = 1

    # Scheduler: tick on which this ghost is next allowed to move.
    next_move_tick: int = 0

    # True when this ghost is frightened (power pellet active).
    frightened: bool = False

    # True when this ghost was eaten and is waiting/respawning in the house.
    respawning: bool = False

    # Integer speed accumulator for fractional speed (e.g. 70% of Pac-Man).
    speed_credit: int = 0

    # Countdown in Pac-Man tile arrivals until next scheduled replan.
    tiles_until_replan: int = 0

    # True if an immediate forced replan is required.
    forced_replan: bool = True

    # Tick counts for the nested close/medium/far attack zones.
    zone_counts: list[int] = field(default_factory=lambda: [0, 0, 0])
    zone1_alerted: bool = False
    efficiency_score: int = 0
    in_attack_range: bool = False
    attack_entry_events: int = 0
    speed_multiplier: float = 1.0
    evolution_source: str | None = None
    evolution_from_algorithm: str | None = None
    takeover_started_tick: int = -1

    # Takeover state (Milestone 3)
    takeover_donor: str | None = None
    takeover_ticks_left: int = 0
    speed_cap_alerted: bool = False

    # Interceptors are excluded from the original four-ghost evolution ranking.
    is_interceptor: bool = False

    def __post_init__(self) -> None:
        if self.move_from == (0, 0):
            self.move_from = self.pos

    def copy(self) -> "GhostState":
        """Return a deep copy of this state."""
        return GhostState(
            id=self.id,
            name=self.name,
            pos=self.pos,
            prev_pos=self.prev_pos,
            released=self.released,
            release_tick=self.release_tick,
            exit_step=self.exit_step,
            move_from=self.move_from,
            last_move_tick=self.last_move_tick,
            last_move_period=self.last_move_period,
            next_move_tick=self.next_move_tick,
            frightened=self.frightened,
            respawning=self.respawning,
            speed_credit=self.speed_credit,
            tiles_until_replan=self.tiles_until_replan,
            forced_replan=self.forced_replan,
            zone_counts=list(self.zone_counts),
            zone1_alerted=self.zone1_alerted,
            efficiency_score=self.efficiency_score,
            in_attack_range=self.in_attack_range,
            attack_entry_events=self.attack_entry_events,
            speed_multiplier=self.speed_multiplier,
            evolution_source=self.evolution_source,
            evolution_from_algorithm=self.evolution_from_algorithm,
            takeover_started_tick=self.takeover_started_tick,
            takeover_donor=self.takeover_donor,
            takeover_ticks_left=self.takeover_ticks_left,
            speed_cap_alerted=self.speed_cap_alerted,
            is_interceptor=self.is_interceptor,
        )

    def to_dict(self) -> dict:
        """JSON-serialisable snapshot."""
        return {
            "id": self.id,
            "name": self.name,
            "pos": list(self.pos),
            "prev_pos": list(self.prev_pos),
            "released": self.released,
            "release_tick": self.release_tick,
            "exit_step": self.exit_step,
            "move_from": list(self.move_from),
            "last_move_tick": self.last_move_tick,
            "last_move_period": self.last_move_period,
            "next_move_tick": self.next_move_tick,
            "frightened": self.frightened,
            "respawning": self.respawning,
            "speed_credit": self.speed_credit,
            "tiles_until_replan": self.tiles_until_replan,
            "forced_replan": self.forced_replan,
            "zone_counts": list(self.zone_counts),
            "zone1_alerted": self.zone1_alerted,
            "efficiency_score": self.efficiency_score,
            "in_attack_range": self.in_attack_range,
            "attack_entry_events": self.attack_entry_events,
            "speed_multiplier": self.speed_multiplier,
            "evolution_source": self.evolution_source,
            "evolution_from_algorithm": self.evolution_from_algorithm,
            "takeover_started_tick": self.takeover_started_tick,
            "takeover_donor": self.takeover_donor,
            "takeover_ticks_left": self.takeover_ticks_left,
            "speed_cap_alerted": self.speed_cap_alerted,
            "is_interceptor": self.is_interceptor,
        }


@dataclass
class GameState:
    """The complete mutable state of one game session.

    Design rule: everything that changes must live here.  The Maze and brain
    dict are shared/immutable references held by the Game object instead.
    """

    # Counts upward from 0; each call to Game.step() increments this.
    tick: int

    # RUNNING until all pellets are eaten (WON) or lives hit 0 (LOST).
    status: Status

    # Cumulative score for this session.
    score: int

    # Remaining lives (player dies when this reaches 0).
    lives: int

    # Set of pellet positions remaining on the board.
    pellets: set[tuple[int, int]]

    # Pac-Man's movement state.
    pacman: PacmanState

    # One entry per ghost, in ghost-id order.
    ghosts: list[GhostState]

    # Ticks remaining in the power-pellet frightened phase (0 = not active).
    power_ticks_left: int = 0

    # Number of ghosts eaten in the current power-pellet chain (resets on new pellet or life lost).
    ghosts_eaten_chain: int = 0

    # Remaining power pellet positions (subset of pellets).
    power_pellets: frozenset = field(default_factory=frozenset)

    # Ghost ID currently under takeover (or None if no takeover is active).
    takeover_victim_id: int | None = None

    # Ticks elapsed in current takeover evaluation window.
    window_ticks: int = 0
    # Ticks and attack-entry events in the automatic-difficulty window.
    difficulty_window_ticks: int = 0
    difficulty_interval_entries: int = 0
    # Number of automatic difficulty increases from the base speed.
    difficulty_level: int = 0
    last_evolution_result: str = "Waiting for first evolution check"
    last_evolved_ghost_id: int | None = None

    def copy(self) -> "GameState":
        """Return a fully independent deep copy.

        Mutating the copy must not affect the original, and vice versa.
        This is used by the ML simulator to branch game trees.
        """
        return GameState(
            tick=self.tick,
            status=self.status,
            score=self.score,
            lives=self.lives,
            pellets=set(self.pellets),          # new set, same tuples (immutable)
            pacman=self.pacman.copy(),
            ghosts=[g.copy() for g in self.ghosts],
            power_ticks_left=self.power_ticks_left,
            ghosts_eaten_chain=self.ghosts_eaten_chain,
            power_pellets=frozenset(self.power_pellets),
            takeover_victim_id=self.takeover_victim_id,
            window_ticks=self.window_ticks,
            difficulty_window_ticks=self.difficulty_window_ticks,
            difficulty_interval_entries=self.difficulty_interval_entries,
            difficulty_level=self.difficulty_level,
            last_evolution_result=self.last_evolution_result,
            last_evolved_ghost_id=self.last_evolved_ghost_id,
        )

    def to_dict(self) -> dict:
        """Return a JSON-serialisable snapshot of the entire game state.

        Useful for logging, determinism tests, and ML feature extraction.
        Note: plan_ms from brain stats is intentionally excluded (non-deterministic).
        """
        return {
            "tick": self.tick,
            "status": self.status.name,
            "score": self.score,
            "lives": self.lives,
            "pellets": sorted(self.pellets),    # list for JSON; sorted for determinism
            "pacman": self.pacman.to_dict(),
            "ghosts": [g.to_dict() for g in self.ghosts],
            "power_ticks_left": self.power_ticks_left,
            "ghosts_eaten_chain": self.ghosts_eaten_chain,
            "power_pellets": sorted(self.power_pellets),
            "takeover_victim_id": self.takeover_victim_id,
            "window_ticks": self.window_ticks,
            "difficulty_window_ticks": self.difficulty_window_ticks,
            "difficulty_interval_entries": self.difficulty_interval_entries,
            "difficulty_level": self.difficulty_level,
            "last_evolution_result": self.last_evolution_result,
            "last_evolved_ghost_id": self.last_evolved_ghost_id,
        }
