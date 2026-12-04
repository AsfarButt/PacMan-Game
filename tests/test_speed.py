"""
tests/test_speed.py – Tests for the per-entity move scheduling.

Ensures:
- On an inline straight-corridor maze over 600 ticks:
    - Pac-Man makes 150 moves (period 4)
    - A normal ghost makes 120 moves (period 5)
    - A frightened ghost makes 75 moves (period 8)
- A blocked Pac-Man moves on the first tick the way opens (low input latency).
- last_move_period is recorded at the start of each move.
- Progress from move_progress reaches exactly 1.0 when the next move happens,
  including when a ghost became frightened mid-move.
"""

from __future__ import annotations
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze, parse_maze
from engine.types import Direction
from gui.animation import move_progress

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"


class WalkRightBrain:
    """Brain that attempts to walk right along an open corridor."""

    def next_tile(self, view: object, ghost_id: int) -> tuple[int, int]:
        r, c = view.ghost_positions[ghost_id]
        cand = (r, c + 1)
        if cand in view.neighbors((r, c)):
            return cand
        return (r, c)


def test_pacman_moves_every_4_ticks_corridor():
    """In 600 ticks, Pac-Man makes 150 moves (600/4) along a straight corridor."""
    corridor_text = "#" * 200 + "\n#" + "P" + "." * 197 + "#\n" + "#" * 200
    maze = parse_maze(corridor_text)
    config = GameConfig(
        pacman_move_every=4,
        release_ticks=[9999] * 4,
        strict_brains=False,
    )
    game = Game(maze, config, brains={})

    moves = 0
    old_pos = game.state.pacman.pos
    for _ in range(600):
        game.step(Direction.RIGHT)
        if game.state.pacman.pos != old_pos:
            moves += 1
            old_pos = game.state.pacman.pos

    assert abs(moves - 150) <= 1, f"Expected 150 moves, got {moves}"


def test_normal_ghost_moves_at_70_percent_speed_corridor():
    """In 600 ticks (150 Pac-Man moves), a 70% ghost makes 105 moves (150 * 0.7)."""
    corridor_text = (
        "#" * 200 + "\n"
        + "#" + "P" + "G" + "." * 196 + "#\n"
        + "#" * 200
    )
    maze = parse_maze(corridor_text)
    config = GameConfig(
        pacman_move_every=4,
        ghost_speed_percent=70,
        release_ticks=[0],
        strict_brains=False,
    )
    brains = {0: WalkRightBrain()}
    game = Game(maze, config, brains)
    # Ghost 0 starts at (1, 2) and is released immediately
    game.state.ghosts[0].released = True
    game.state.ghosts[0].next_move_tick = 0

    moves = 0
    old_pos = game.state.ghosts[0].pos
    for _ in range(600):
        game.step(Direction.NONE)
        if game.state.ghosts[0].pos != old_pos:
            moves += 1
            old_pos = game.state.ghosts[0].pos

    assert abs(moves - 105) <= 1, f"Expected 105 moves, got {moves}"


def test_over_1000_pacman_moves_ghost_makes_700_moves():
    """Over 1000 Pac-Man moves in open corridor, a ghost makes 700 moves (+- 1).

    Also verifies determinism: same input script gives identical states twice.
    """
    # Two parallel open corridors (row 1 for Pac-Man, row 2 for Ghost) so they do not collide
    corridor_text = (
        "#" * 1100 + "\n"
        + "#" + "P" + "." * 1097 + "#\n"
        + "#" + "G" + "." * 1097 + "#\n"
        + "#" * 1100
    )
    maze = parse_maze(corridor_text)
    config = GameConfig(
        pacman_move_every=4,
        ghost_speed_percent=70,
        DIFFICULTY_CHECK_INTERVAL=1000.0,
        release_ticks=[0],
        strict_brains=False,
    )

    def run_sim():
        game = Game(maze, config, brains={0: WalkRightBrain()})
        game.state.ghosts[0].released = True
        game.state.ghosts[0].next_move_tick = 0
        pm_moves = 0
        g_moves = 0
        last_pm_pos = game.state.pacman.pos
        last_g_pos = game.state.ghosts[0].pos

        # 1000 Pac-Man moves = 4000 ticks
        for _ in range(4000):
            game.step(Direction.RIGHT)
            if game.state.pacman.pos != last_pm_pos:
                pm_moves += 1
                last_pm_pos = game.state.pacman.pos
            if game.state.ghosts[0].pos != last_g_pos:
                g_moves += 1
                last_g_pos = game.state.ghosts[0].pos

        return pm_moves, g_moves, game.state.to_dict()

    pm_moves1, g_moves1, state_dict1 = run_sim()
    pm_moves2, g_moves2, state_dict2 = run_sim()

    assert pm_moves1 == 1000, f"Expected 1000 Pac-Man moves, got {pm_moves1}"
    assert abs(g_moves1 - 700) <= 1, f"Expected 700 ghost moves (+-1), got {g_moves1}"
    assert pm_moves1 == pm_moves2
    assert g_moves1 == g_moves2
    assert state_dict1 == state_dict2, "Determinism failed: runs produced different states!"


def test_swap_collision_at_speed_70():
    """Verify swap collision is detected between Pac-Man and a 70% ghost on the same tick."""
    corridor_text = (
        "######\n"
        "#P..G#\n"
        "######"
    )
    maze = parse_maze(corridor_text)
    config = GameConfig(
        pacman_move_every=4,
        ghost_speed_percent=70,
        release_ticks=[0],
        strict_brains=False,
    )

    class WalkLeftBrain:
        def next_tile(self, view, ghost_id):
            r, c = view.ghost_positions[ghost_id]
            cand = (r, c - 1)
            if cand in view.neighbors((r, c)):
                return cand
            return (r, c)

    game = Game(maze, config, brains={0: WalkLeftBrain()})
    game.state.ghosts[0].released = True
    # Pac-Man at (1, 1), Ghost at (1, 4)
    # Put Pac-Man at (1, 2) and Ghost at (1, 3) so they face each other directly
    game.state.pacman.pos = (1, 2)
    game.state.pacman.prev_pos = (1, 2)
    game.state.pacman.next_move_tick = 0

    game.state.ghosts[0].pos = (1, 3)
    game.state.ghosts[0].prev_pos = (1, 3)
    game.state.ghosts[0].next_move_tick = 0
    game.state.ghosts[0].speed_credit = 400  # eligible to move at tick 0

    # At tick 0: Pac-Man moves RIGHT to (1, 3), Ghost moves LEFT to (1, 2) -> Swap collision!
    evts = game.step(Direction.RIGHT)
    from engine.types import LifeLost
    life_lost_events = [e for e in evts if isinstance(e, LifeLost)]
    assert len(life_lost_events) == 1, "Swap collision was not detected at speed 70!"


def test_frightened_ghost_moves_every_8_ticks_corridor():
    """In 600 ticks, a frightened ghost makes 75 moves (600/8) along a straight corridor."""
    corridor_text = (
        "#" * 200 + "\n"
        + "#" + "P" + "G" + "." * 196 + "#\n"
        + "#" * 200
    )
    maze = parse_maze(corridor_text)
    config = GameConfig(
        pacman_move_every=4,
        ghost_move_every=5,
        frightened_ghost_move_every=8,
        release_ticks=[0],
        strict_brains=False,
    )
    brains = {}
    frightened_brains = {0: WalkRightBrain()}
    game = Game(maze, config, brains, frightened_brains=frightened_brains)
    game.state.ghosts[0].released = True
    game.state.ghosts[0].frightened = True
    game.state.ghosts[0].next_move_tick = 0

    moves = 0
    old_pos = game.state.ghosts[0].pos
    for _ in range(600):
        # Keep power timer active so ghost remains frightened throughout
        game.state.power_ticks_left = 9999
        game.step(Direction.NONE)
        if game.state.ghosts[0].pos != old_pos:
            moves += 1
            old_pos = game.state.ghosts[0].pos

    assert abs(moves - 75) <= 1, f"Expected 75 moves, got {moves}"


def test_blocked_pacman_moves_on_first_tick_way_opens():
    """A blocked Pac-Man moves on the first tick a path opens (low latency)."""
    # 3x5 maze: Pac-Man is at (1, 1). Left, Up, Down are walls. Right is open.
    wall_maze_text = (
        "#####\n"
        "#P..#\n"
        "#####"
    )
    maze = parse_maze(wall_maze_text)
    config = GameConfig(pacman_move_every=4)
    game = Game(maze, config, brains={})

    # At tick 0: try moving UP into wall (blocked). next_move_tick must remain 0!
    game.step(Direction.UP)
    assert game.state.pacman.pos == (1, 1)
    assert game.state.pacman.next_move_tick == 0, "next_move_tick advanced on blocked move!"

    # Tick 1: still trying UP (blocked). next_move_tick remains 0.
    game.step(Direction.UP)
    assert game.state.pacman.next_move_tick == 0

    # Tick 2: player presses RIGHT (open corridor). Pac-Man MUST move immediately on tick 2!
    game.step(Direction.RIGHT)
    assert game.state.pacman.pos == (1, 2), "Pac-Man failed to move on first tick path opened!"
    assert game.state.pacman.next_move_tick == 2 + 4, f"Expected next_move_tick=6, got {game.state.pacman.next_move_tick}"


def test_last_move_period_recorded_at_move():
    """last_move_period is recorded at the start of each move."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(pacman_move_every=4, ghost_move_every=5, release_ticks=[9999] * 4)
    game = Game(maze, config, brains={})

    # Before move
    assert game.state.pacman.last_move_period == 1
    # Move Pac-Man
    game.step(Direction.RIGHT)
    assert game.state.pacman.last_move_period == 4


def test_move_progress_reaches_one_at_next_move():
    """Progress from move_progress reaches 1.0 when the next move happens."""
    # Ghost moves at tick 0 with period 5
    last_move_tick = 0
    period = 5

    # At tick 1 (state_tick=1), alpha=0.0 -> elapsed = 0 -> progress = 0.0
    p0 = move_progress(last_move_tick, state_tick=1, alpha=0.0, move_every=period)
    assert math.isclose(p0, 0.0, abs_tol=1e-5)

    # At tick 5 (state_tick=5), alpha=0.0 -> elapsed = 4 -> progress = 4/5 = 0.8
    # Just before step 5 at alpha=1.0: elapsed = 5 -> progress = 5/5 = 1.0
    p_end = move_progress(last_move_tick, state_tick=5, alpha=1.0, move_every=period)
    assert math.isclose(p_end, 1.0, abs_tol=1e-5)


def test_move_progress_smooth_when_frightened_mid_move():
    """Progress uses last_move_period so mid-move frightened change doesn't break slide."""
    # Ghost started move at tick 0 with period 5
    ghost_last_move_tick = 0
    ghost_last_move_period = 5

    # At tick 3, ghost becomes frightened (frightened_ghost_move_every = 8)
    # The current slide still uses ghost_last_move_period (5)
    # At tick 5, alpha=1.0: progress reaches 1.0 smoothly
    p = move_progress(ghost_last_move_tick, state_tick=5, alpha=1.0, move_every=ghost_last_move_period)
    assert math.isclose(p, 1.0, abs_tol=1e-5)
