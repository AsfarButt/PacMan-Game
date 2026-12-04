"""
tests/test_animation.py – Tests for animation math and engine animation state.

Ensures that:
- move_progress calculates correct fractions without pygame.
- lerp_tile interpolates neighbours and snaps for non-neighbours.
- Engine updates move_from and last_move_tick on real moves, preserves them on stays.
- reset() and life loss set move_from == pos.
- LifeLost event carries collision-time positions.
"""

from __future__ import annotations
import math
from pathlib import Path

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.types import Direction, LifeLost
from ai.stubs import StandStillBrain
from gui.animation import lerp_tile, move_progress

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"


def test_move_progress_never_moved():
    """When last_move_tick == -1, progress is immediately 1.0."""
    assert move_progress(last_move_tick=-1, state_tick=0, alpha=0.0, move_every=1) == 1.0
    assert move_progress(last_move_tick=-1, state_tick=10, alpha=0.5, move_every=2) == 1.0


def test_move_progress_move_every_1():
    """For move_every=1:
    Move happens at tick T=5.
    After step finishes, state_tick is T+1 = 6.
    Immediately after step: alpha=0.0 -> progress = 0.0.
    Halfway to next tick: alpha=0.5 -> progress = 0.5.
    At alpha=1.0 -> progress = 1.0.
    Clamps to 1.0 if further ticks elapsed without moves.
    """
    last_move = 5
    state_tick = 6  # tick was incremented from 5 to 6

    p0 = move_progress(last_move_tick=last_move, state_tick=state_tick, alpha=0.0, move_every=1)
    p_half = move_progress(last_move_tick=last_move, state_tick=state_tick, alpha=0.5, move_every=1)
    p1 = move_progress(last_move_tick=last_move, state_tick=state_tick, alpha=1.0, move_every=1)

    assert math.isclose(p0, 0.0, abs_tol=1e-5)
    assert math.isclose(p_half, 0.5, abs_tol=1e-5)
    assert math.isclose(p1, 1.0, abs_tol=1e-5)

    # Clamping: even if state_tick is higher, progress never exceeds 1.0
    p_late = move_progress(last_move_tick=last_move, state_tick=10, alpha=0.5, move_every=1)
    assert p_late == 1.0


def test_move_progress_move_every_2():
    """For move_every=2:
    Move happens at tick 4.
    At tick 5 (state_tick=5), alpha=0.0 -> progress = 0.0.
    At tick 5, alpha=1.0 -> elapsed=1 -> progress = 0.5.
    At tick 6 (state_tick=6), alpha=1.0 -> elapsed=2 -> progress = 1.0.
    """
    last_move = 4
    # During tick 5 (state_tick=5):
    p_start = move_progress(last_move_tick=last_move, state_tick=5, alpha=0.0, move_every=2)
    p_mid = move_progress(last_move_tick=last_move, state_tick=5, alpha=1.0, move_every=2)
    assert math.isclose(p_start, 0.0, abs_tol=1e-5)
    assert math.isclose(p_mid, 0.5, abs_tol=1e-5)

    # During tick 6 (state_tick=6):
    p_end = move_progress(last_move_tick=last_move, state_tick=6, alpha=1.0, move_every=2)
    assert math.isclose(p_end, 1.0, abs_tol=1e-5)


def test_lerp_tile():
    """lerp_tile interpolates neighbours and snaps for non-neighbours."""
    a = (10, 10)
    b = (10, 11)  # 4-neighbour (right)

    mid = lerp_tile(a, b, 0.5)
    assert math.isclose(mid[0], 10.0)
    assert math.isclose(mid[1], 10.5)

    start = lerp_tile(a, b, 0.0)
    assert start == (10.0, 10.0)

    end = lerp_tile(a, b, 1.0)
    assert end == (10.0, 11.0)

    # Non-neighbours: snaps to b regardless of p
    non_nb = (10, 12)
    snap = lerp_tile(a, non_nb, 0.3)
    assert snap == (10.0, 12.0)


def test_engine_animation_fields_on_move():
    """Engine updates move_from and last_move_tick on actual move."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(strict_brains=True)
    brains = {i: StandStillBrain() for i in range(4)}
    game = Game(maze, config, brains)

    init_pos = game.state.pacman.pos
    assert game.state.pacman.move_from == init_pos
    assert game.state.pacman.last_move_tick == -1

    # Move Pac-Man RIGHT (tile is open)
    game.step(Direction.RIGHT)
    assert game.state.pacman.pos != init_pos
    assert game.state.pacman.move_from == init_pos
    assert game.state.pacman.last_move_tick == 0  # moved at tick 0

    # Stay still (e.g. wall or blocked): move_from and last_move_tick should NOT change
    old_from = game.state.pacman.move_from
    old_last_tick = game.state.pacman.last_move_tick
    old_pos = game.state.pacman.pos

    # Try moving UP into a wall (from (38, 23))
    # If blocked, pos stays old_pos, and move_from and last_move_tick stay unchanged
    game.step(Direction.UP)
    if game.state.pacman.pos == old_pos:
        assert game.state.pacman.move_from == old_from
        assert game.state.pacman.last_move_tick == old_last_tick


def test_reset_and_life_loss_sync_move_from():
    """After reset() or life loss, move_from == pos for all entities (no cross-map slide)."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(strict_brains=True, release_ticks=[0, 0, 0, 0])
    brains = {i: StandStillBrain() for i in range(4)}
    game = Game(maze, config, brains)

    # Step a few times
    game.step(Direction.RIGHT)
    game.reset()
    assert game.state.pacman.move_from == game.state.pacman.pos
    for g in game.state.ghosts:
        assert g.move_from == g.pos

    # Trigger a life loss
    target = game.state.pacman.pos
    game.state.ghosts[0].pos = target
    events = game.step(Direction.NONE)
    assert any(isinstance(e, LifeLost) for e in events)

    # After life loss reset
    assert game.state.pacman.move_from == game.state.pacman.pos
    for g in game.state.ghosts:
        assert g.move_from == g.pos


def test_life_lost_carries_collision_positions():
    """LifeLost event must carry collision-time positions before reset."""
    maze = load_maze(MAZE_PATH)
    config = GameConfig(strict_brains=True, release_ticks=[0, 0, 0, 0])
    brains = {i: StandStillBrain() for i in range(4)}
    game = Game(maze, config, brains)

    col_pos = (1, 1)
    game.state.pacman.pos = col_pos
    game.state.pacman.prev_pos = col_pos
    game.state.ghosts[2].pos = col_pos
    game.state.ghosts[2].prev_pos = col_pos

    events = game.step(Direction.NONE)
    life_lost = [e for e in events if isinstance(e, LifeLost)]
    assert len(life_lost) == 1
    ev = life_lost[0]
    assert ev.pacman_pos == col_pos
    assert ev.ghost_id == 2
    assert ev.ghost_positions is not None
    assert ev.ghost_positions[2] == col_pos
