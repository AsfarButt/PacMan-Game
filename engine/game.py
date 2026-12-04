"""
engine/game.py – The Game class: the heart of the engine.

TICK ORDER (documented here and enforced by step()):
  1. Record prev_pos for Pac-Man and all ghosts.
  2. Move Pac-Man (if it's his move tick); eat pellet if applicable.
  3. Check collision (same-tile + swap) – handle non-frightened kills first,
     then eat any colliding frightened ghosts.
  4. Handle ghost releases; move ghosts (if it's their move tick).
  5. Check collision again.
  6. Tick down power_ticks_left; emit FrightenedEnded if timer expires.
  7. Check win condition (no pellets left).
  8. Increment tick counter.

Nothing in this file imports pygame.  The GUI calls step() and reads state.
"""

from __future__ import annotations
import random
from collections import deque

from engine.config import GameConfig
from engine.checkpoints import CheckpointIndex
from engine.house import HouseExitPaths
from engine.maze import Maze
from engine.metrics import chebyshev
from engine.state import GameState, GhostState, PacmanState
from engine.types import (
    Direction, Event, FrightenedEnded, FrightenedStarted, GameOver, GameWon,
    GhostEaten, GhostReleased, LifeLost, PelletEaten, PowerPelletEaten,
    DifficultyChanged, Status, ZoneEntered,
    TakeoverEnd, TakeoverSkipped, TakeoverStart, GhostSpeedCapped,
)
from engine.markov import MarkovModel, PredictionInfo, direction_between, project_prediction

# Type alias to avoid importing Protocol from ai/ (which we cannot import here).
# The actual GhostBrain protocol lives in ai/base.py.
GhostBrainLike = object  # duck-typed; brain.next_tile(view, ghost_id) -> (r, c)


class GameView:
    """Read-only snapshot of the game that brains may inspect.

    Brains must not mutate the game.  This view exposes only what they need.
    Attribute assignment is blocked by __setattr__.
    """

    def __init__(self, game: "Game") -> None:
        # Store a reference to the game but do NOT expose it.
        # All data is exposed via properties only.
        object.__setattr__(self, "_game", game)
        # Cache for distance_to_pacman (lazy BFS, cached per tick)
        object.__setattr__(self, "_dist_cache_tick", -1)
        object.__setattr__(self, "_dist_cache", {})

    def __setattr__(self, name: str, value: object) -> None:
        # Prevent brains from accidentally mutating the view.
        raise AttributeError("GameView is read-only; brains must not mutate it.")

    @property
    def maze(self) -> Maze:
        """The immutable maze object."""
        return object.__getattribute__(self, "_game").maze

    @property
    def pacman_pos(self) -> tuple[int, int]:
        return object.__getattribute__(self, "_game").state.pacman.pos

    @property
    def pacman_direction(self) -> Direction:
        return object.__getattribute__(self, "_game").state.pacman.direction

    @property
    def ghost_positions(self) -> tuple[tuple[int, int], ...]:
        """Ghost positions indexed by ghost id (immutable tuple)."""
        ghosts = object.__getattribute__(self, "_game").state.ghosts
        return tuple(g.pos for g in ghosts)

    @property
    def ghost_previous_positions(self) -> tuple[tuple[int, int], ...]:
        ghosts = object.__getattribute__(self, "_game").state.ghosts
        return tuple(g.prev_pos for g in ghosts)

    def target_for_ghost(self, ghost_id: int) -> tuple[int, int]:
        return object.__getattribute__(self, "_game").target_for_ghost(ghost_id)

    @property
    def tick(self) -> int:
        return object.__getattribute__(self, "_game").state.tick

    @property
    def rows(self) -> int:
        return self.maze.rows

    @property
    def cols(self) -> int:
        return self.maze.cols

    def cost(self, pos: tuple[int, int]) -> int:
        return self.maze.cost(pos)

    def neighbors(self, pos: tuple[int, int]) -> list[tuple[int, int]]:
        return self.maze.neighbors(pos, released=True)

    def is_wall(self, pos: tuple[int, int]) -> bool:
        return self.maze.is_wall(pos)

    def is_ghost_walkable(self, pos: tuple[int, int], released: bool = True) -> bool:
        return self.maze.is_ghost_walkable(pos, released)

    def distance_to_pacman(self, tile: tuple[int, int]) -> int | None:
        """BFS maze distance from tile to Pac-Man's current position."""
        game = object.__getattribute__(self, "_game")
        return game.distance_to_pacman(tile)

    def should_replan(
        self, ghost_id: int, cached_path: list[tuple[int, int]]
    ) -> tuple[bool, bool]:
        """Check if ghost needs to replan. Returns (should_replan, is_forced)."""
        game = object.__getattribute__(self, "_game")
        return game.should_replan(ghost_id, cached_path)

    def on_ghost_replanned(self, ghost_id: int, forced: bool) -> None:
        """Notify game that ghost replanned so countdown is reset."""
        game = object.__getattribute__(self, "_game")
        game.on_ghost_replanned(ghost_id, forced)

    def tiles_until_replan(self, ghost_id: int) -> int:
        """Remaining Pac-Man tile arrivals until next scheduled replan."""
        game = object.__getattribute__(self, "_game")
        return game.state.ghosts[ghost_id].tiles_until_replan

    def is_forced_replan(self, ghost_id: int) -> bool:
        """True if ghost is queued for an immediate forced replan."""
        game = object.__getattribute__(self, "_game")
        return game.state.ghosts[ghost_id].forced_replan

    def takeover_donor(self, ghost_id: int) -> str | None:
        """Name of the ghost whose algorithm ghost_id is currently cloning, or None."""
        game = object.__getattribute__(self, "_game")
        return game.state.ghosts[ghost_id].takeover_donor

    def takeover_ticks_left(self, ghost_id: int) -> int:
        """Ticks left in current takeover for ghost_id (0 if not in takeover)."""
        game = object.__getattribute__(self, "_game")
        return game.state.ghosts[ghost_id].takeover_ticks_left



class Game:
    """The game engine.  Accepts player input, advances the simulation.

    Usage:
        game = Game(maze, config, brains, seed)
        events = game.step(Direction.RIGHT)
        snapshot = game.state
    """

    def __init__(
        self,
        maze: Maze,
        config: GameConfig,
        brains: dict[int, object],   # {ghost_id: GhostBrain}  – mutable on purpose
        seed: int | None = None,
        frightened_brains: dict[int, object] | None = None,
        checkpoints: CheckpointIndex | None = None,
        markov_model: MarkovModel | None = None,
    ) -> None:
        self.maze = maze
        self.config = config
        # Keep a reference (do not copy) so callers can swap brains at runtime.
        self.brains = brains
        self._base_brains = dict(brains)
        self.frightened_brains: dict[int, object] = (
            frightened_brains if frightened_brains is not None else {}
        )
        self.seed: int = seed if seed is not None else config.seed
        self.replan_rng: random.Random = random.Random(self.seed + 1000)
        self.checkpoints = checkpoints or CheckpointIndex({"version": 1, "maze_hash": "", "checkpoints": []})
        self.markov_model = markov_model or MarkovModel(self.seed + 2000)
        self._ghost_component = self._build_ghost_components()
        self.interceptor_paths: dict[int, list[tuple[int, int]]] = {4: [], 5: []}
        self.interceptor_targets: dict[int, tuple[int, int] | None] = {4: None, 5: None}
        self.interceptor_prediction_info: dict[int, PredictionInfo] = {}
        self.last_prediction_checkpoint: int | None = None
        self._active_checkpoint: int | None = None
        self._active_arrival = "right"
        self._previous_checkpoint: int | None = None
        self.retarget_serial = 0

        # Counter for illegal brain moves – used by simulate.py.
        self.illegal_brain_moves: int = 0

        # Lazy BFS distance map cache from Pac-Man position
        self._dist_cache: dict[tuple[int, int], int] = {}
        self._dist_cache_pos: tuple[int, int] | None = None

        # Takeover state tracking
        self._original_brains: dict[int, object] = {}
        self._takeover_donor_id: int | None = None
        self._takeover_start_tick: int | None = None
        self.takeovers_started: int = 0
        self.takeovers_skipped: int = 0
        self.takeover_ticks_total: int = 0

        # Precompute ghost exit paths once.
        self._exit_paths = HouseExitPaths(maze)

        # Initialise the state.
        self.state: GameState = self._make_initial_state()
        self._reset_prediction_tracking()
        self._make_interceptor_predictions(self.state)

    @property
    def window_ticks(self) -> int:
        return self.state.window_ticks

    @window_ticks.setter
    def window_ticks(self, val: int) -> None:
        self.state.window_ticks = val

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Reset the game to tick 0, full lives, all pellets, all ghosts home."""
        self.replan_rng = random.Random(self.seed + 1000)
        self._dist_cache = {}
        self._dist_cache_pos = None
        self.brains.clear()
        self.brains.update(self._base_brains)
        self._original_brains.clear()
        self._takeover_donor_id = None
        self._takeover_start_tick = None
        self.window_ticks = 0
        self.state = self._make_initial_state()
        self.illegal_brain_moves = 0
        self._reset_prediction_tracking()
        self._make_interceptor_predictions(self.state)

    def on_level_change(self) -> None:
        """Clear the interval window and optionally restart its difficulty level."""
        self.state.difficulty_window_ticks = 0
        self.state.difficulty_interval_entries = 0
        if self.config.DIFFICULTY_RESET_ON_LEVEL_CHANGE:
            self.state.difficulty_level = 0

    def distance_to_pacman(self, tile: tuple[int, int]) -> int | None:
        """BFS maze distance from tile to Pac-Man's current position.

        Computed lazily when Pac-Man moves or on first call per tick, then cached.
        Returns None if tile is unreachable.
        """
        pac_pos = self.state.pacman.pos
        if self._dist_cache_pos != pac_pos:
            maze = self.maze
            dist: dict[tuple[int, int], int] = {pac_pos: 0}
            queue: deque[tuple[int, int]] = deque([pac_pos])
            while queue:
                pos = queue.popleft()
                for nb in maze.neighbors(pos, released=True):
                    if nb not in dist:
                        dist[nb] = dist[pos] + 1
                        queue.append(nb)
            self._dist_cache = dist
            self._dist_cache_pos = pac_pos
        return self._dist_cache.get(tile)

    def _update_zone_metrics(self, state: GameState, events: list[Event]) -> None:
        """Count active ghost ticks in each nested square zone around Pac-Man."""
        ranges = self.config.ATTACK_RANGE_TILES
        weights = self.config.ZONE_WEIGHTS
        pacman_pos = state.pacman.pos
        for ghost in state.ghosts:
            in_attack_range = bool(ranges) and chebyshev(ghost.pos, pacman_pos) <= ranges[0]
            if not ghost.released or ghost.respawning:
                ghost.in_attack_range = False
                continue
            distance = chebyshev(ghost.pos, pacman_pos)
            if ghost.frightened:
                # Keep physical range state through power mode; don't count it.
                ghost.in_attack_range = in_attack_range
                continue
            if in_attack_range and not ghost.in_attack_range:
                ghost.attack_entry_events += 1
                state.difficulty_interval_entries += 1
            ghost.in_attack_range = in_attack_range
            for zone_index, radius in enumerate(ranges):
                if distance <= radius:
                    ghost.zone_counts[zone_index] += 1
                    if zone_index == 0 and not ghost.zone1_alerted:
                        ghost.zone1_alerted = True
                        events.append(ZoneEntered(ghost_id=ghost.id))
            ghost.efficiency_score = sum(
                count * weight
                for count, weight in zip(ghost.zone_counts, weights)
            )

    def step(self, player_direction: Direction) -> list[Event]:
        """Advance the simulation by exactly one tick.

        Returns the list of events that occurred during this tick (empty list
        if the game is already over).

        player_direction: the direction the player pressed this tick, or
            Direction.NONE if no key was held.
        """
        # Do nothing if the game is already finished.
        if self.state.status != Status.RUNNING:
            return []

        events: list[Event] = []
        state = self.state

        # ---- Step 1: record previous positions ----------------------------
        state.pacman.prev_pos = state.pacman.pos
        for ghost in state.ghosts:
            ghost.prev_pos = ghost.pos

        # Update turn buffer if player pressed a direction (even on non-move ticks)
        if player_direction != Direction.NONE:
            state.pacman.buffered_direction = player_direction
            state.pacman.buffer_expires_tick = state.tick + self.config.turn_buffer_ticks

        # ---- Step 2: move Pac-Man -----------------------------------------
        pac_moved = False
        if state.tick >= state.pacman.next_move_tick:
            pac_moved = self._move_pacman(state, player_direction, events)
            if pac_moved:
                state.pacman.next_move_tick = state.tick + self.config.pacman_move_every
                state.pacman.last_move_period = self.config.pacman_move_every
                # Every Pac-Man tile arrival decrements every ghost's countdown by 1
                for ghost in state.ghosts:
                    if ghost.tiles_until_replan > 0:
                        ghost.tiles_until_replan -= 1
        self._track_pacman_checkpoint(state, pac_moved)
            # If blocked, do NOT update next_move_tick (move ASAP when path opens)

        # ---- Step 3: collision check (after Pac-Man moves) ----------------
        result = self._check_collision_full(state, events)
        if result == "life_lost":
            events += self._handle_life_lost(state)
            if state.status != Status.RUNNING:
                return events
            return events   # rest of tick skipped; positions just reset

        # ---- Step 4: release ghosts + move ghosts -------------------------
        self._handle_releases(state, events)
        self._move_ghosts(state, events)

        # ---- Step 5: collision check (after ghosts move) ------------------
        result = self._check_collision_full(state, events)
        if result == "life_lost":
            events += self._handle_life_lost(state)
            if state.status != Status.RUNNING:
                return events
            return events

        # ---- Step 6: power pellet tick-down --------------------------------
        if state.power_ticks_left > 0:
            state.power_ticks_left -= 1
            if state.power_ticks_left == 0:
                for ghost in state.ghosts:
                    ghost.frightened = False
                    ghost.forced_replan = True
                events.append(FrightenedEnded())

        # ---- Step 7: win condition ----------------------------------------
        if not state.pellets:
            state.status = Status.WON
            events.append(GameWon())

        self._update_zone_metrics(state, events)
        if state.status == Status.RUNNING:
            self._update_auto_difficulty(state, events)
        else:
            state.difficulty_window_ticks = 0
            state.difficulty_interval_entries = 0
            state.difficulty_level = 0

        # ---- Step 8: advance tick ----------------------------------------
        state.tick += 1

        # ---- Step 9: takeover window & timer -----------------------------
        if self.config.evolution_enabled and state.status == Status.RUNNING:
            if state.takeover_victim_id is not None:
                v_ghost = state.ghosts[state.takeover_victim_id]
                v_ghost.takeover_ticks_left -= 1
                if v_ghost.takeover_ticks_left <= 0:
                    self._end_takeover("expired", events)
            else:
                self.window_ticks += 1
                interval_ticks = self.config.seconds_to_ticks(self.config.EVOLUTION_INTERVAL)
                if self.window_ticks >= interval_ticks:
                    self._evaluate_takeover(state, events)

        return events

    def view(self) -> GameView:
        """Return a read-only view of the game for brains to inspect."""
        return GameView(self)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _make_initial_state(self) -> GameState:
        """Build a fresh GameState for a new game (or after a full reset)."""
        config = self.config
        ghost_names = ["blinky", "pinky", "inky", "clyde", "Hicky", "Dicky"]
        # Power pellets from maze
        power_pellets = getattr(self.maze, 'power_pellets', frozenset())
        all_pellets = set(self.maze.initial_pellets)

        # A deliberately shorter release schedule keeps older four-ghost
        # simulations/tests compatible; the default six entries enable both interceptors.
        num_ghosts = min(len(self.maze.ghost_starts), len(config.release_ticks), 6)
        ghosts = [
            GhostState(
                id=i,
                name=ghost_names[i] if i < len(ghost_names) else f"ghost_{i}",
                pos=self.maze.ghost_starts[i],
                prev_pos=self.maze.ghost_starts[i],
                released=False,
                release_tick=config.release_ticks[i] if i < len(config.release_ticks) else 0,
                exit_step=0,
                next_move_tick=config.release_ticks[i] if i < len(config.release_ticks) else 0,
                frightened=False,
                tiles_until_replan=self.replan_rng.randint(1, max(1, config.replan_every_tiles)),
                forced_replan=True,
                is_interceptor=i >= 4,
            )
            for i in range(num_ghosts)
        ]
        return GameState(
            tick=0,
            status=Status.RUNNING,
            score=0,
            lives=config.lives,
            pellets=all_pellets,
            pacman=PacmanState(
                pos=self.maze.pacman_start,
                prev_pos=self.maze.pacman_start,
                next_move_tick=0,
            ),
            ghosts=ghosts,
            power_ticks_left=0,
            ghosts_eaten_chain=0,
            power_pellets=frozenset(power_pellets),
        )

    def _reset_positions_with_tick_offset(
        self, state: GameState, current_tick: int
    ) -> None:
        """Reset positions, restart release timers, clear frightened state."""
        config = self.config
        pm_start = self.maze.pacman_start
        state.pacman.pos = pm_start
        state.pacman.prev_pos = pm_start
        state.pacman.move_from = pm_start       # no slide after reset
        state.pacman.last_move_tick = -1
        state.pacman.direction = Direction.NONE
        state.pacman.buffered_direction = Direction.NONE
        state.pacman.buffer_expires_tick = -1
        state.pacman.next_move_tick = current_tick  # can move immediately

        # Clear power state
        state.power_ticks_left = 0
        state.ghosts_eaten_chain = 0

        for ghost in state.ghosts:
            g_start = self.maze.ghost_starts[ghost.id]
            ghost.pos = g_start
            ghost.prev_pos = g_start
            ghost.move_from = g_start           # no slide after reset
            ghost.last_move_tick = -1
            ghost.released = False
            ghost.frightened = False
            ghost.respawning = False
            # Release at current_tick + config.release_ticks[i]
            ghost.release_tick = current_tick + config.release_ticks[ghost.id]
            ghost.next_move_tick = ghost.release_tick
            ghost.speed_credit = 0
            ghost.exit_step = 0
            ghost.forced_replan = True
            ghost.tiles_until_replan = self.replan_rng.randint(1, max(1, config.replan_every_tiles))
            ghost.zone_counts = [0] * len(config.ATTACK_RANGE_TILES)
            ghost.zone1_alerted = False
            ghost.efficiency_score = 0
            ghost.in_attack_range = False
        self._reset_prediction_tracking()
        self._make_interceptor_predictions(state)

    def _reset_prediction_tracking(self) -> None:
        """Clear run-local context without touching learned transition counts."""
        self._active_checkpoint = None
        self._active_arrival = "right"
        self._previous_checkpoint = None
        self.interceptor_paths = {4: [], 5: []}
        self.interceptor_targets = {4: None, 5: None}
        self.interceptor_prediction_info = {}
        self.last_prediction_checkpoint = None

    def _track_pacman_checkpoint(self, state: GameState, moved: bool) -> None:
        if not moved:
            return
        pacman = state.pacman
        old_cp = self.checkpoints.at(pacman.prev_pos)
        new_cp = self.checkpoints.at(pacman.pos)
        if self._active_checkpoint is not None and new_cp != self._active_checkpoint:
            chosen = direction_between(pacman.prev_pos, pacman.pos)
            if chosen is not None:
                self.markov_model.observe(
                    self._active_checkpoint, self._active_arrival, chosen,
                    self._previous_checkpoint,
                )
                store = getattr(self, "history_store", None)
                if store is not None:
                    store.mark_changed()
            self._previous_checkpoint = self._active_checkpoint
            self._active_checkpoint = None
        if new_cp is not None and new_cp != self._active_checkpoint and (
            new_cp != old_cp or self._active_checkpoint is None
        ):
            arrival = direction_between(pacman.prev_pos, pacman.pos)
            self._active_checkpoint = new_cp
            self._active_arrival = arrival or pacman.direction.name.lower()
            self._make_interceptor_predictions(state)

    def _make_interceptor_predictions(self, state: GameState) -> None:
        heading = state.pacman.direction.name.lower()
        self.last_prediction_checkpoint = self._active_checkpoint
        for ghost_id, order in ((4, 1), (5, 2)):
            path, prediction_info = project_prediction(
                state.pacman.pos, heading, self.maze, self.checkpoints,
                self.markov_model, order, self.config.PREDICTION_HORIZON_TILES,
                previous_checkpoint=self._previous_checkpoint,
                current_checkpoint=None,
                pellet_positions=state.pellets,
            )
            self.interceptor_paths[ghost_id] = path
            self.interceptor_targets[ghost_id] = path[-1] if path else state.pacman.pos
            self.interceptor_prediction_info[ghost_id] = prediction_info
            brain = self.brains.get(ghost_id)
            if hasattr(brain, "search"):
                brain.search.cached_path.clear()
            if ghost_id < len(state.ghosts):
                state.ghosts[ghost_id].forced_replan = True
        # GUI consumes this generation counter to start the corresponding visuals.
        self.retarget_serial += 1

    def target_for_ghost(self, ghost_id: int) -> tuple[int, int]:
        """Resolve interceptor target, close-range fallback, and connectivity."""
        pacman_pos = self.state.pacman.pos
        if ghost_id not in self.interceptor_targets:
            return pacman_pos
        ghost_pos = self.state.ghosts[ghost_id].pos
        distance = self.distance_to_pacman(ghost_pos)
        if distance is not None and distance < self.config.INTERCEPTOR_FALLBACK_MIN_DISTANCE:
            target = pacman_pos
        else:
            target = self.interceptor_targets[ghost_id] or pacman_pos
        if not self.maze.in_bounds(target) or not self.maze.is_ghost_walkable(target, released=True):
            target = pacman_pos
        if self._ghost_component.get(ghost_pos) == self._ghost_component.get(target):
            return target
        # Disconnected targets are exceptional; search only on that fallback path.
        queue = deque([ghost_pos])
        seen = {ghost_pos}
        distances = {ghost_pos: 0}
        nearest = ghost_pos
        nearest_key = (abs(ghost_pos[0] - target[0]) + abs(ghost_pos[1] - target[1]), 0)
        while queue:
            tile = queue.popleft()
            if tile == target:
                return target
            for neighbor in self.maze.neighbors(tile, released=True):
                if neighbor in seen:
                    continue
                seen.add(neighbor)
                distances[neighbor] = distances[tile] + 1
                queue.append(neighbor)
                key = (
                    abs(neighbor[0] - target[0]) + abs(neighbor[1] - target[1]),
                    distances[neighbor],
                )
                if key < nearest_key:
                    nearest, nearest_key = neighbor, key
        return nearest

    def _build_ghost_components(self) -> dict[tuple[int, int], int]:
        """Precompute released-ghost connectivity so target checks are O(1)."""
        components: dict[tuple[int, int], int] = {}
        component_id = 0
        for start in self.maze.all_positions():
            if start in components or not self.maze.is_ghost_walkable(start, released=True):
                continue
            components[start] = component_id
            queue = deque([start])
            while queue:
                tile = queue.popleft()
                for neighbor in self.maze.neighbors(tile, released=True):
                    if neighbor not in components:
                        components[neighbor] = component_id
                        queue.append(neighbor)
            component_id += 1
        return components

    def _move_pacman(
        self, state: GameState, player_dir: Direction, events: list[Event]
    ) -> bool:
        """Apply buffered direction and move Pac-Man one tile (or stay).

        Returns True if Pac-Man actually moved, False if blocked.

        Buffer semantics:
          1. If a valid buffered direction exists and tick <= buffer_expires_tick:
             - If it equals current direction, clear buffer immediately.
             - Else if candidate tile is walkable, turn, clear buffer, and move.
          2. If tick > buffer_expires_tick, clear buffer.
          3. If no turn happened, continue in current direction if open.
          4. Otherwise stay still.
        """
        pm = state.pacman
        maze = self.maze

        # Update the buffer if the player gave a new direction
        if player_dir != Direction.NONE:
            pm.buffered_direction = player_dir
            pm.buffer_expires_tick = state.tick + self.config.turn_buffer_ticks

        # 1. Try the buffered direction if active and unexpired
        if pm.buffered_direction != Direction.NONE:
            if state.tick <= pm.buffer_expires_tick:
                if pm.buffered_direction == pm.direction:
                    # Same as current direction: clear stale buffer immediately
                    pm.buffered_direction = Direction.NONE
                    pm.buffer_expires_tick = -1
                else:
                    br, bc = pm.pos
                    bd = pm.buffered_direction
                    candidate = (br + bd.dr, bc + bd.dc)
                    if maze.in_bounds(candidate) and maze.is_pacman_walkable(candidate):
                        pm.direction = pm.buffered_direction
                        pm.buffered_direction = Direction.NONE  # consumed
                        pm.buffer_expires_tick = -1
                        pm.move_from = pm.pos               # animation: remember old tile
                        pm.pos = candidate
                        pm.last_move_tick = state.tick      # animation: when did we move
                        self._eat_pellet(state, candidate, events)
                        return True
            else:
                # Buffer has expired
                pm.buffered_direction = Direction.NONE
                pm.buffer_expires_tick = -1

        # 2. Buffered direction was blocked / expired; keep going in current direction
        if pm.direction != Direction.NONE:
            r, c = pm.pos
            d = pm.direction
            candidate = (r + d.dr, c + d.dc)
            if maze.in_bounds(candidate) and maze.is_pacman_walkable(candidate):
                pm.move_from = pm.pos               # animation
                pm.pos = candidate
                pm.last_move_tick = state.tick      # animation
                self._eat_pellet(state, candidate, events)
                return True

        # Both blocked: Pac-Man stands still.
        return False

    def _eat_pellet(
        self, state: GameState, pos: tuple[int, int], events: list[Event]
    ) -> None:
        """Remove a pellet at pos (if any), update score, handle power pellets."""
        if pos not in state.pellets:
            return
        state.pellets.discard(pos)

        # Check if it's a power pellet
        if pos in state.power_pellets:
            state.power_pellets = frozenset(state.power_pellets - {pos})
            state.score += self.config.power_pellet_score
            was_active = state.power_ticks_left > 0
            state.power_ticks_left = self.config.power_duration_ticks
            state.ghosts_eaten_chain = 0
            # Frighten every ghost that is not currently respawning
            for ghost in state.ghosts:
                if not ghost.respawning:
                    ghost.frightened = True
            events.append(PowerPelletEaten(pos))
            if not was_active:
                events.append(FrightenedStarted())
        else:
            state.score += self.config.pellet_score
            events.append(PelletEaten(pos))

    def _handle_releases(self, state: GameState, events: list[Event] | None = None) -> None:
        """Check release timers; advance ghosts along their exit paths.

        Ghosts are released sequentially using their configured release ticks.
        Extra interceptor ghosts continue the same staggered release schedule.
        """
        for ghost in state.ghosts:
            if ghost.released:
                continue
            # Has the release timer fired?
            if state.tick < ghost.release_tick:
                continue
            # Ghost should be exiting.  Advance one step along exit path.
            path = self._exit_paths.exit_path(ghost.id)
            if ghost.exit_step < len(path):
                ghost.prev_pos = ghost.pos
                ghost.move_from = ghost.pos         # animation
                ghost.last_move_tick = state.tick   # animation
                ghost.pos = path[ghost.exit_step]
                ghost.exit_step += 1
            # Has the ghost reached the end of its exit path?
            if ghost.exit_step >= len(path):
                ghost.released = True
                ghost.respawning = False
                ghost.forced_replan = True
                ghost.speed_credit = 100 * self.config.pacman_move_every
                ghost.next_move_tick = state.tick   # start moving immediately
                events.append(GhostReleased(ghost.id))

    def _move_ghosts(self, state: GameState, events: list[Event]) -> None:
        """Ask each released ghost's brain for its next tile and move it via speed accumulator."""
        view = self.view()
        config = self.config
        move_cost = 100 * config.pacman_move_every

        for ghost in state.ghosts:
            if not ghost.released:
                continue

            # If ghost was scheduled to move at or before this tick (e.g. test setup or release),
            # ensure it has enough credit to take its move immediately.
            if ghost.next_move_tick <= state.tick and ghost.speed_credit < move_cost:
                ghost.speed_credit = move_cost

            rate = self._ghost_speed_rate(state, ghost)
            if (
                not ghost.frightened
                and not ghost.respawning
                and not ghost.speed_cap_alerted
                and rate >= self._ghost_speed_cap_rate(state)
            ):
                ghost.speed_cap_alerted = True
                events.append(GhostSpeedCapped(ghost.id, ghost.name))

            # Check if ghost is eligible to move this tick
            if ghost.speed_credit >= move_cost and rate > 0:
                ghost.speed_credit -= move_cost
                rem = move_cost - ghost.speed_credit
                wait_ticks = max(1, (rem + rate - 1) // rate)
                ghost.last_move_period = wait_ticks
                ghost.next_move_tick = state.tick + wait_ticks

                # Choose brain: use frightened brain if frightened
                if ghost.frightened:
                    brain = self.frightened_brains.get(ghost.id)
                else:
                    brain = self.brains.get(ghost.id)

                if brain is None:
                    # No brain: ghost stays
                    ghost.prev_pos = ghost.pos
                else:
                    # Ask the brain for the next tile.
                    proposed = brain.next_tile(view, ghost.id)
                    # Validate the proposal.
                    if self._is_valid_ghost_move(ghost, proposed):
                        ghost.prev_pos = ghost.pos
                        if proposed != ghost.pos:           # update animation only on real move
                            ghost.move_from = ghost.pos
                            ghost.last_move_tick = state.tick
                        ghost.pos = proposed
                    else:
                        # Illegal move: ghost stays; count it.
                        self.illegal_brain_moves += 1
                        if config.strict_brains:
                            raise RuntimeError(
                                f"Brain for ghost {ghost.id} ({ghost.name}) returned "
                                f"illegal tile {proposed} from {ghost.pos}."
                            )
                        ghost.prev_pos = ghost.pos

            # Accumulate credit earned during this tick
            ghost.speed_credit += rate

    def _pacman_speed_rate(self, state: GameState) -> int:
        """Return Pac-Man's current movement rate in the ghost speed units."""
        period = (
            self.config.pacman_move_every
            if state.pacman.last_move_tick < 0
            else state.pacman.last_move_period
        )
        period = max(1, period)
        return max(1, round(100 * self.config.pacman_move_every / period))

    def _ghost_speed_rate(self, state: GameState, ghost: GhostState) -> int:
        """Return a ghost rate capped at Pac-Man's current movement rate."""
        pacman_rate = self._pacman_speed_rate(state)
        if ghost.frightened:
            return min(pacman_rate, 50)
        return self._rate_at_difficulty(state, ghost, state.difficulty_level)

    def _rate_at_difficulty(self, state: GameState, ghost: GhostState, level: int) -> int:
        pacman_rate = self._pacman_speed_rate(state)
        difficulty_increase = (
            level * self.config.GHOST_SPEED_INCREMENT
            if not ghost.is_interceptor or self.config.DIFFICULTY_AFFECTS_INTERCEPTORS
            else 0
        )
        rate = round(self.config.ghost_speed_percent * ghost.speed_multiplier + difficulty_increase)
        return max(0, min(self._ghost_speed_cap_rate(state), rate))

    def _ghost_speed_cap_rate(self, state: GameState) -> int:
        """Return the clamped cap from Pac-Man's current movement speed."""
        ratio = max(0.0, min(1.0, self.config.DIFFICULTY_MAX_SPEED_RATIO))
        return round(self._pacman_speed_rate(state) * ratio)

    def _update_auto_difficulty(self, state: GameState, events: list[Event]) -> None:
        """Evaluate attack-range entry events once per active-game interval."""
        state.difficulty_window_ticks += 1
        interval_ticks = max(1, self.config.seconds_to_ticks(self.config.DIFFICULTY_CHECK_INTERVAL))
        if state.difficulty_window_ticks < interval_ticks:
            return

        event_total = state.difficulty_interval_entries
        state.difficulty_window_ticks = 0
        state.difficulty_interval_entries = 0
        if event_total <= self.config.ATTACK_EVENT_THRESHOLD:
            return

        state.difficulty_level += 1
        print(
            f"[difficulty] increased to level {state.difficulty_level} "
            f"({event_total} five-tile entries)"
        )
        events.append(DifficultyChanged(
            attack_events=event_total,
            direction="increased",
            speed_increment=self.config.GHOST_SPEED_INCREMENT,
        ))
        for ghost in state.ghosts:
            ghost.attack_entry_events = 0

    def _is_valid_ghost_move(
        self, ghost: GhostState, proposed: tuple[int, int]
    ) -> bool:
        """Return True if the proposed tile is a legal move for a ghost.

        Legal means: either the ghost's current tile (stay) or a 4-neighbour
        ghost-walkable tile (released ghost cannot re-enter house).
        """
        if proposed == ghost.pos:
            return True  # staying is always legal
        r, c = ghost.pos
        pr, pc = proposed
        # Must be adjacent (Manhattan distance 1).
        if abs(pr - r) + abs(pc - c) != 1:
            return False
        # Must be ghost-walkable (released=True: house/door are walls).
        return self.maze.is_ghost_walkable(proposed, released=True)

    def _collides_with_pacman(self, ghost: GhostState, pm: PacmanState) -> bool:
        """Return True if ghost collides with Pac-Man (same tile or swap).

        Order matters:
        1. Same-tile: ghost and Pac-Man occupy the exact same tile at the end of the move.
        2. Swap-tile: ghost and Pac-Man passed through each other in opposite directions
           during the same tick (ghost is where Pac-Man was, and Pac-Man is where ghost was).
        """
        # Same tile
        if ghost.pos == pm.pos:
            return True
        # Swap: they crossed through each other this tick
        if ghost.pos == pm.prev_pos and ghost.prev_pos == pm.pos:
            return True
        return False

    def _check_collision_full(
        self, state: GameState, events: list[Event]
    ) -> str | None:
        """Check all ghost-pacman collisions.

        Collision priority order:
        1. Non-frightened ghosts are checked first for life loss.
        2. Frightened ghosts are checked second for eating.
        This order ensures a deadly ghost collision takes precedence over eating
        another frightened ghost in the same tick.

        Returns "life_lost" if Pac-Man was caught, None otherwise.
        """
        pm = state.pacman
        config = self.config

        # 1. Check non-frightened ghosts for life loss
        for ghost in state.ghosts:
            if ghost.frightened:
                continue
            if self._collides_with_pacman(ghost, pm):
                return "life_lost"

        # 2. Eat any colliding frightened ghosts
        if config.ghosts_edible:
            for ghost in state.ghosts:
                if not ghost.frightened:
                    continue
                if self._collides_with_pacman(ghost, pm):
                    self._eat_ghost(state, ghost, events)

        return None

    def _eat_ghost(
        self, state: GameState, ghost: GhostState, events: list[Event]
    ) -> None:
        """Eat a frightened ghost: score, respawn, emit event."""
        config = self.config
        state.ghosts_eaten_chain += 1
        chain = state.ghosts_eaten_chain
        score_added = config.ghost_eat_scores[min(chain - 1, len(config.ghost_eat_scores) - 1)]
        state.score += score_added

        tile = ghost.pos
        events.append(GhostEaten(ghost_id=ghost.id, score=score_added, tile=tile))

        # Reset ghost to house
        g_start = self.maze.ghost_starts[ghost.id]
        ghost.pos = g_start
        ghost.prev_pos = g_start
        ghost.move_from = g_start               # no slide
        ghost.released = False
        ghost.frightened = False
        ghost.respawning = True
        ghost.forced_replan = True
        ghost.exit_step = 0
        ghost.release_tick = state.tick + config.ghost_respawn_ticks
        ghost.next_move_tick = ghost.release_tick
        if state.takeover_victim_id == ghost.id:
            self._end_takeover("eaten", events)

    def _find_colliding_ghost(self, state: GameState) -> int:
        """Return the id of the first non-frightened ghost colliding with Pac-Man, or -1."""
        pm = state.pacman
        for ghost in state.ghosts:
            if ghost.frightened:
                continue
            if ghost.pos == pm.pos:
                return ghost.id
            if ghost.pos == pm.prev_pos and ghost.prev_pos == pm.pos:
                return ghost.id
        return -1

    def _handle_life_lost(self, state: GameState) -> list[Event]:
        """Deduct a life and reset positions (or end the game)."""
        events: list[Event] = []
        # Capture collision snapshot for the death-freeze animation.
        hitting_ghost_id = self._find_colliding_ghost(state)
        snapshot_pacman = state.pacman.pos
        snapshot_ghosts = tuple(g.pos for g in state.ghosts)

        # Clear frightened state on life loss
        state.power_ticks_left = 0
        state.ghosts_eaten_chain = 0
        for ghost in state.ghosts:
            ghost.frightened = False

        # Cancel any active takeover and reset window timer + stats on life loss
        if state.takeover_victim_id is not None:
            self._end_takeover("reset", events)
        self.window_ticks = 0
        self._reset_window_stats(state)

        state.lives -= 1
        if state.lives > 0:
            events.append(LifeLost(
                lives_left=state.lives,
                pacman_pos=snapshot_pacman,
                ghost_positions=snapshot_ghosts,
                ghost_id=hitting_ghost_id,
            ))
            self._reset_positions_with_tick_offset(state, state.tick)
        else:
            events.append(LifeLost(
                lives_left=0,
                pacman_pos=snapshot_pacman,
                ghost_positions=snapshot_ghosts,
                ghost_id=hitting_ghost_id,
            ))
            events.append(GameOver())
            state.status = Status.LOST
            state.difficulty_window_ticks = 0
            state.difficulty_interval_entries = 0
            state.difficulty_level = 0
        return events

    def should_replan(
        self, ghost_id: int, cached_path: list[tuple[int, int]]
    ) -> tuple[bool, bool]:
        """Check if ghost needs to replan. Returns (should_replan, is_forced)."""
        ghost = self.state.ghosts[ghost_id]
        path_broken = (
            not cached_path
            or len(cached_path) <= 1
            or cached_path[0] != ghost.pos
            or (len(cached_path) > 1 and cached_path[1] not in self.maze.neighbors(ghost.pos, released=True))
        )
        if path_broken or ghost.forced_replan:
            return True, True
        if ghost.tiles_until_replan <= 0:
            return True, False
        return False, False

    def on_ghost_replanned(self, ghost_id: int, forced: bool) -> None:
        """Reset countdown after a replan using the dedicated RNG."""
        ghost = self.state.ghosts[ghost_id]
        ghost.forced_replan = False
        n = self.config.replan_every_tiles
        j = self.config.replan_jitter_tiles
        if forced:
            ghost.tiles_until_replan = self.replan_rng.randint(1, max(1, n))
        else:
            low = max(1, n - j)
            high = max(low, n + j)
            ghost.tiles_until_replan = self.replan_rng.randint(low, high)

    def _reset_window_stats(self, state: GameState) -> None:
        """Reset per-zone counts and weighted scores for a fresh cycle."""
        for ghost in state.ghosts:
            ghost.zone_counts = [0] * len(self.config.ATTACK_RANGE_TILES)
            ghost.zone1_alerted = False
            ghost.efficiency_score = 0

    def _evaluate_takeover(self, state: GameState, events: list[Event]) -> None:
        """Evaluate ghost metrics and trigger a worst-ghost takeover if eligible."""
        # Eligible ghosts have been released and are not frightened/eaten/in pen.
        eligible = [
            g for g in state.ghosts
            if g.released and (not g.frightened) and (not g.respawning)
            and not g.is_interceptor
        ]

        # 2. If fewer than 2 eligible ghosts: skip
        if len(eligible) < 2:
            self.takeovers_skipped += 1
            reason = "fewer than 2 eligible ghosts"
            state.last_evolution_result = f"No takeover: {reason}"
            events.append(TakeoverSkipped(tick=state.tick, reason=reason))
            self._reset_window_stats(state)
            self.window_ticks = 0
            return

        # Skip only if the eligible ghosts have identical histories in all zones.
        histories = {g.id: tuple(g.zone_counts) for g in eligible}
        if len(set(histories.values())) == 1:
            self.takeovers_skipped += 1
            reason = "eligible zone counts tied"
            state.last_evolution_result = f"No takeover: {reason}"
            events.append(TakeoverSkipped(tick=state.tick, reason=reason))
            self._reset_window_stats(state)
            self.window_ticks = 0
            return

        keys = {
            g.id: (g.efficiency_score, *g.zone_counts)
            for g in eligible
        }
        min_val = min(keys.values())
        max_val = max(keys.values())

        victim_candidates = [g for g in eligible if keys[g.id] == min_val]
        victim_candidates.sort(key=lambda g: g.id)
        victim = self.replan_rng.choice(victim_candidates)

        donor_candidates = [g for g in eligible if keys[g.id] == max_val and g.id != victim.id]
        donor_candidates.sort(key=lambda g: g.id)
        if not donor_candidates:
            self.takeovers_skipped += 1
            reason = "no distinct donor"
            state.last_evolution_result = f"No takeover: {reason}"
            events.append(TakeoverSkipped(tick=state.tick, reason=reason))
            self._reset_window_stats(state)
            self.window_ticks = 0
            return
        donor = self.replan_rng.choice(donor_candidates)

        if self._algo_name(victim) == self._algo_name(donor):
            self.takeovers_skipped += 1
            reason = "worst ghost already uses the best algorithm"
            state.last_evolution_result = f"No takeover: {reason}"
            events.append(TakeoverSkipped(tick=state.tick, reason=reason))
            self._reset_window_stats(state)
            self.window_ticks = 0
            return

        print(
            "[evolution] scores "
            + ", ".join(
                f"{g.name}=Z{g.zone_counts}/S{g.efficiency_score}"
                for g in state.ghosts
            )
            + f"; {victim.name} upgraded {self._algo_name(victim)} -> {self._algo_name(donor)}"
        )
        # 4. Transfer strategy
        self._start_takeover(victim, donor, state, events)

    def _algo_name(self, ghost: GhostState) -> str:
        brain = self.brains.get(ghost.id)
        return getattr(brain, "name", self.config.ghost_brains.get(ghost.name, "unknown"))

    def _start_takeover(
        self, victim: GhostState, donor: GhostState, state: GameState, events: list[Event]
    ) -> None:
        """Transfer donor strategy permanently; the victim flickers during the transition."""
        self.takeovers_started += 1
        v_brain = self.brains.get(victim.id)
        d_brain = self.brains.get(donor.id)

        victim_algo = getattr(v_brain, "name", self.config.ghost_brains.get(victim.name, "unknown"))
        donor_algo = getattr(d_brain, "name", self.config.ghost_brains.get(donor.name, "unknown"))

        stats_table = {
            g.name: {
                "z1": g.zone_counts[0],
                "z2": g.zone_counts[1],
                "z3": g.zone_counts[2],
                "efficiency_score": g.efficiency_score,
            }
            for g in state.ghosts
        }

        # Create a NEW independent brain instance of the donor's algorithm.
        cls = d_brain.__class__
        if hasattr(d_brain, "name"):
            try:
                new_brain = cls(algorithm=d_brain.name)
            except TypeError:
                try:
                    new_brain = cls(d_brain.name)
                except TypeError:
                    new_brain = cls()
        else:
            try:
                new_brain = cls(self.seed + victim.id)
            except TypeError:
                new_brain = cls()

        self.brains[victim.id] = new_brain
        victim.speed_multiplier *= self.config.TRANSFERRED_SPEED_MULTIPLIER
        victim.evolution_source = donor.name
        victim.evolution_from_algorithm = victim_algo
        state.last_evolved_ghost_id = victim.id
        state.last_evolution_result = (
            f"TAKEOVER: {victim.name} {victim_algo.upper()} -> "
            f"{donor_algo.upper()} from {donor.name}"
        )
        victim.takeover_started_tick = state.tick
        state.takeover_victim_id = victim.id
        self._takeover_donor_id = donor.id
        self._takeover_start_tick = state.tick

        duration_ticks = self.config.seconds_to_ticks(self.config.FLICKER_DURATION)
        victim.takeover_donor = donor.name
        victim.takeover_ticks_left = duration_ticks
        victim.forced_replan = True

        events.append(TakeoverStart(
            victim_id=victim.id,
            victim_name=victim.name,
            victim_algo=victim_algo,
            donor_id=donor.id,
            donor_name=donor.name,
            donor_algo=donor_algo,
            start_tick=state.tick,
            stats_table=stats_table,
        ))

        # Reset window stats and window_ticks
        self._reset_window_stats(state)
        self.window_ticks = 0

    def _end_takeover(self, reason: str, events: list[Event]) -> None:
        """End the visual transition while keeping the transferred strategy."""
        if self.state.takeover_victim_id is None:
            return
        vid = self.state.takeover_victim_id
        victim = self.state.ghosts[vid]
        d_name = victim.takeover_donor
        did = self._takeover_donor_id

        start_t = self._takeover_start_tick if self._takeover_start_tick is not None else self.state.tick
        duration_ticks = self.state.tick - start_t
        self.takeover_ticks_total += duration_ticks

        victim.takeover_donor = None
        victim.takeover_ticks_left = 0
        victim.takeover_started_tick = -1
        algo = self._algo_name(victim).upper()
        self.state.last_evolution_result = (
            f"TRANSFERRED: {victim.name} keeps {algo} learned from {d_name}"
        )
        victim.forced_replan = True
        self.state.takeover_victim_id = None
        self._takeover_donor_id = None
        self._takeover_start_tick = None

        events.append(TakeoverEnd(
            victim_id=vid,
            victim_name=victim.name,
            donor_id=did if did is not None else -1,
            donor_name=d_name if d_name is not None else "unknown",
            end_tick=self.state.tick,
            duration_ticks=duration_ticks,
            reason=reason,
        ))

        # Start a new window
        self._reset_window_stats(self.state)
        self.window_ticks = 0

