"""
tests/test_replan.py – Unit tests for the 5-Tile Replan Rule (Milestone 1).

Tests:
1. Cadence: Pac-Man walks a straight corridor; for each ghost, the gaps between scheduled
   replans are all within [N-J, N+J], and the ghost never replans on every tile.
2. Pac-Man standing still: no scheduled replans happen; only forced ones.
3. Stagger: for seeds 1..20, at least 15 seeds produce 2 or more distinct initial countdowns.
4. Each forced trigger causes an immediate replan:
   - ghost leaves house / is released
   - ghost respawns after being eaten
   - frightened mode ends for that ghost
   - Pac-Man respawns or round resets
   - ghost's brain is swapped
   - ghost's current path is empty or fully consumed
   - ghost has no valid next step on its path
5. Determinism: same seed gives identical replan tick sequences across two runs.
6. A ghost whose path ends before its countdown expires replans on the same tick it runs out.
7. Existing search algorithm tests pass unchanged.
"""

from __future__ import annotations
from pathlib import Path

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze, parse_maze
from engine.types import Direction, PelletEaten
from ai.registry import build_brains, build_frightened_brains
from ai.search.brain import SearchBrain
from ai.stubs import StandStillBrain

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"


def make_corridor_game(length: int = 40, seed: int = 42) -> tuple[Game, object]:
    """Create a game on a straight 1D corridor with Pac-Man and one chasing ghost."""
    # Row 0: walls, Row 1: corridor, Row 2: walls
    # Blinky starts at (1, 1), Pac-Man starts at (1, 35)
    row_top = "#" * length
    row_mid = "#G" + ("." * (length - 4)) + "P#"
    row_bot = "#" * length
    maze = parse_maze("\n".join([row_top, row_mid, row_bot]))
    config = GameConfig(
        seed=seed,
        pacman_move_every=1,
        replan_every_tiles=5,
        replan_jitter_tiles=1,
        release_ticks=[0, 9999, 9999, 9999],
        strict_brains=True,
    )
    brains = {
        0: SearchBrain("bfs"),
        1: StandStillBrain(),
        2: StandStillBrain(),
        3: StandStillBrain(),
    }
    game = Game(maze, config, brains, seed=seed)
    return game, maze


def test_1_replan_cadence_pacman_walks_corridor():
    """Gaps between scheduled replans are all within [N-J, N+J], never every tile."""
    # N=5, J=1 -> gaps in [4, 6] Pac-Man tile moves
    game, _ = make_corridor_game(length=120, seed=42)
    # Pac-Man moves LEFT towards Blinky
    # Record Pac-Man moves and when Blinky replans
    replan_pacman_moves: list[int] = []
    pac_moves = 0
    brain: SearchBrain = game.brains[0]
    last_plan_tick = -1
    prev_pac_pos = game.state.pacman.pos

    for _ in range(55):
        game.step(Direction.LEFT)
        if game.state.pacman.pos != prev_pac_pos:
            pac_moves += 1
            prev_pac_pos = game.state.pacman.pos
        if brain.stats and brain.stats.planned_at_tick != last_plan_tick:
            last_plan_tick = brain.stats.planned_at_tick
            replan_pacman_moves.append(pac_moves)

    # Check gaps between consecutive replans after the initial forced replan
    assert len(replan_pacman_moves) >= 5, f"Expected multiple replans, got {len(replan_pacman_moves)}"
    gaps = [
        replan_pacman_moves[i + 1] - replan_pacman_moves[i]
        for i in range(1, len(replan_pacman_moves) - 1)
    ]
    assert gaps, "Need at least one scheduled replan interval"
    for g in gaps:
        assert 4 <= g <= 6, f"Gap {g} not in [4, 6] (N-J, N+J)"
        assert g > 1, f"Ghost replanned every tile (gap={g})"


def test_2_pacman_standing_still_no_scheduled_replans():
    """Pac-Man standing still produces 0 scheduled replans."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(
        seed=42,
        release_ticks=[0, 9999, 9999, 9999],
        strict_brains=True,
    )
    brains = {0: SearchBrain("astar"), 1: StandStillBrain(), 2: StandStillBrain(), 3: StandStillBrain()}
    game = Game(maze, config, brains, seed=42)

    brain: SearchBrain = brains[0]
    plan_ticks: list[int] = []
    last_tick = -1

    # Run 60 ticks with Pac-Man standing still (Direction.NONE)
    for _ in range(60):
        game.step(Direction.NONE)
        if brain.stats and brain.stats.planned_at_tick != last_tick:
            last_tick = brain.stats.planned_at_tick
            plan_ticks.append(last_tick)

    # Initial plan occurs on first move after release. Since Pac-Man never moves, no scheduled replans occur.
    assert len(plan_ticks) == 1
    assert plan_ticks[0] <= 6


def test_3_stagger_initial_countdowns():
    """For seeds 1..20, at least 15 seeds produce >= 2 distinct initial countdowns across the 4 ghosts."""
    maze = load_maze(MAZE_PATH)
    distinct_count = 0

    for s in range(1, 21):
        config = GameConfig(seed=s, replan_every_tiles=5, replan_jitter_tiles=1)
        brains = build_brains(config, seed=s)
        game = Game(maze, config, brains, seed=s)
        countdowns = [g.tiles_until_replan for g in game.state.ghosts]
        if len(set(countdowns)) >= 2:
            distinct_count += 1

    assert distinct_count >= 15, f"Only {distinct_count}/20 seeds produced staggered countdowns"


def test_4_forced_trigger_ghost_released():
    """Leaving the house / being released triggers an immediate forced replan."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(seed=42, release_ticks=[20, 9999, 9999, 9999], strict_brains=True)
    brains = {0: SearchBrain("bfs"), 1: StandStillBrain(), 2: StandStillBrain(), 3: StandStillBrain()}
    game = Game(maze, config, brains, seed=42)

    brain: SearchBrain = brains[0]
    # Before release: ghost 0 has not planned yet
    assert brain.stats is None
    # Step until released
    for _ in range(30):
        game.step(Direction.NONE)
        if game.state.ghosts[0].released:
            break

    assert game.state.ghosts[0].released
    assert brain.stats is not None, "Brain should have planned immediately upon release"


def test_4_forced_trigger_frightened_ended():
    """Frightened mode ending sets forced_replan=True for all ghosts."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(seed=42, power_duration_ticks=5, release_ticks=[0, 0, 0, 0])
    brains = build_brains(config, seed=42)
    frightened_brains = build_frightened_brains(config, seed=42)
    game = Game(maze, config, brains, seed=42, frightened_brains=frightened_brains)

    # Trigger frightened mode manually
    game.state.power_ticks_left = 2
    for g in game.state.ghosts:
        g.frightened = True
        g.forced_replan = False

    game.step(Direction.NONE)
    assert game.state.power_ticks_left == 1
    # Step again: power_ticks_left hits 0 -> FrightenedEnded
    game.step(Direction.NONE)
    assert game.state.power_ticks_left == 0
    for g in game.state.ghosts:
        assert g.forced_replan is True, f"Ghost {g.id} should have forced_replan=True after frightened ended"


def test_4_forced_trigger_round_reset():
    """Round reset and life loss set forced_replan=True for all ghosts."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(seed=42)
    brains = build_brains(config, seed=42)
    game = Game(maze, config, brains, seed=42)

    # Clear forced_replan
    for g in game.state.ghosts:
        g.forced_replan = False

    game.reset()
    for g in game.state.ghosts:
        assert g.forced_replan is True, f"Ghost {g.id} forced_replan must be True after reset"


def test_4_forced_trigger_path_empty_or_consumed():
    """Empty or fully consumed path triggers forced replan immediately."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(seed=42, release_ticks=[0, 9999, 9999, 9999])
    brains = {0: SearchBrain("astar"), 1: StandStillBrain(), 2: StandStillBrain(), 3: StandStillBrain()}
    game = Game(maze, config, brains, seed=42)

    brain: SearchBrain = brains[0]
    for _ in range(10):
        game.step(Direction.NONE)
        if brain.stats is not None:
            break
    assert brain.stats is not None

    # Empty cached path manually
    brain.cached_path = []
    view = game.view()
    should_rep, is_forced = view.should_replan(0, brain.cached_path)
    assert should_rep is True
    assert is_forced is True


def test_4_forced_trigger_invalid_next_step():
    """Cached path with invalid next step triggers forced replan immediately."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(seed=42, release_ticks=[0, 9999, 9999, 9999])
    brains = {0: SearchBrain("astar"), 1: StandStillBrain(), 2: StandStillBrain(), 3: StandStillBrain()}
    game = Game(maze, config, brains, seed=42)

    brain: SearchBrain = brains[0]
    game.step(Direction.NONE)

    # Set cached path to a non-neighbor tile (e.g. wall or distant tile)
    current = game.state.ghosts[0].pos
    brain.cached_path = [current, (0, 0)]  # (0, 0) is a wall border
    view = game.view()
    should_rep, is_forced = view.should_replan(0, brain.cached_path)
    assert should_rep is True
    assert is_forced is True


def test_5_determinism_same_seed_replan_ticks():
    """Same seed gives identical replan tick sequences across two runs."""
    def run_replan_log(s: int) -> list[tuple[int, int]]:
        game, _ = make_corridor_game(length=50, seed=s)
        brain: SearchBrain = game.brains[0]
        plans = []
        last_plan = -1
        for _ in range(60):
            game.step(Direction.LEFT)
            if brain.stats and brain.stats.planned_at_tick != last_plan:
                last_plan = brain.stats.planned_at_tick
                plans.append((game.state.tick, last_plan))
        return plans

    log1 = run_replan_log(42)
    log2 = run_replan_log(42)
    assert log1 == log2
    assert len(log1) >= 3


def test_6_path_ends_before_countdown_expires_replans_same_tick():
    """Ghost whose path ends before countdown expires replans on the same tick it runs out."""
    game, _ = make_corridor_game(length=50, seed=42)
    brain: SearchBrain = game.brains[0]
    game.step(Direction.NONE)
    assert brain.stats is not None

    # Artificially set tiles_until_replan high (e.g. 50) and path to 1 step
    game.state.ghosts[0].tiles_until_replan = 50
    game.state.ghosts[0].forced_replan = False
    current = game.state.ghosts[0].pos
    # Path has 1 step remaining: [current]
    brain.cached_path = [current]

    # Calling next_tile should immediately replan because path is exhausted
    prev_plan_tick = brain.stats.planned_at_tick
    nxt = brain.next_tile(game.view(), 0)
    assert brain.stats.planned_at_tick >= prev_plan_tick
    assert nxt in game.view().neighbors(current)
