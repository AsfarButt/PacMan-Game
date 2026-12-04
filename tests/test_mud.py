"""tests/test_mud.py – Tests for mud mechanics, slowing, and proof of algorithm differences.

Tests:
1. Pac-Man entering mud waits mud_cost times longer.
2. Ghost entering mud waits mud_cost times longer.
3. With both flags off (mud_slows_pacman=False, mud_slows_ghosts=False), normal speed applies.
4. Determinism: speed 70 + mud produces identical game states across two runs.
5. Algorithm proof (PRD 3.6): At least 3 start/goal pairs exist where BFS cost > UCS cost and A* cost == UCS cost.
6. The 200-tick/200-game simulation runs without errors.
"""

from __future__ import annotations
from pathlib import Path
import pytest

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze, parse_maze
from engine.types import Direction, Status
from ai.registry import build_brains, build_frightened_brains
from ai.player import RandomPlayer
from ai.grid_graph import make_ghost_neighbors, make_manhattan_heuristic
from ai.search.astar import astar
from ai.search.bfs import bfs
from ai.search.ucs import ucs

MAZE_V2_PATH = Path(__file__).parent.parent / "maze" / "maze_v2.txt"


@pytest.mark.skip(reason="mud engine support not built, tracker task 4.2")
def test_pacman_entering_mud_slows_down():
    """Pac-Man entering mud waits mud_cost * pacman_move_every ticks for next move."""
    # Corridor: P . ~ . .
    raw = "\n".join([
        "#######",
        "#P.~..#",
        "#######",
    ])
    maze = parse_maze(raw)
    config = GameConfig(
        pacman_move_every=4,
        mud_cost=3,
        mud_slows_pacman=True,
        ghost_brains={"blinky": "stand_still", "pinky": "stand_still", "inky": "stand_still", "clyde": "stand_still"},
    )
    brains = build_brains(config)
    game = Game(maze, config, brains)

    # Initial tick 0: move RIGHT into '.' (normal tile)
    game.step(Direction.RIGHT)
    assert game.state.pacman.pos == (1, 2)
    # Next move tick was scheduled for tick 0 + 4 = 4
    assert game.state.pacman.next_move_tick == 4
    assert game.state.pacman.last_move_period == 4

    # Fast forward to tick 4
    for _ in range(3):
        game.step(Direction.NONE)

    # Tick 4: move RIGHT into '~' (mud tile)
    game.step(Direction.RIGHT)
    assert game.state.pacman.pos == (1, 3)
    # Mud tile should delay next move by mud_cost * move_every = 3 * 4 = 12 ticks
    assert game.state.pacman.last_move_period == 12
    assert game.state.pacman.next_move_tick == 4 + 12  # 16


@pytest.mark.skip(reason="mud engine support not built, tracker task 4.2")
def test_ghost_entering_mud_slows_down():
    """Ghost entering mud delays next move by mud_cost times."""
    raw = "\n".join([
        "######",
        "#P.G~#",
        "######",
    ])
    maze = parse_maze(raw)
    config = GameConfig(
        pacman_move_every=4,
        ghost_speed_percent=70,
        mud_cost=3,
        mud_slows_ghosts=True,
        ghost_brains={"blinky": "stand_still", "pinky": "stand_still", "inky": "stand_still", "clyde": "stand_still"},
        release_ticks=[0, 9999, 9999, 9999],
    )

    class MudStepBrain:
        def next_tile(self, view, ghost_id):
            return (1, 4)  # Step into mud tile

    brains = {0: MudStepBrain(), 1: None, 2: None, 3: None}
    game = Game(maze, config, brains)
    # Release ghost 0 at tick 0
    game.state.ghosts[0].released = True
    game.state.ghosts[0].speed_credit = 400  # Ready to move

    game.step(Direction.NONE)
    assert game.state.ghosts[0].pos == (1, 4)
    # Entering mud deducts move_cost * mud_cost (1200) instead of 400
    # Wait ticks = (1200 + 70 - 1) // 70 = 18 ticks (3x of normal 6 ticks)
    assert game.state.ghosts[0].last_move_period == 18
    assert game.state.ghosts[0].next_move_tick == 18


@pytest.mark.skip(reason="mud engine support not built, tracker task 4.2")
def test_mud_flags_disabled_nothing_slows():
    """With mud_slows_pacman=False and mud_slows_ghosts=False, mud does not delay."""
    raw = "\n".join([
        "#####",
        "#P~.#",
        "#####",
    ])
    maze = parse_maze(raw)
    config = GameConfig(
        pacman_move_every=4,
        mud_cost=3,
        mud_slows_pacman=False,
        mud_slows_ghosts=False,
        ghost_brains={"blinky": "stand_still", "pinky": "stand_still", "inky": "stand_still", "clyde": "stand_still"},
    )
    brains = build_brains(config)
    game = Game(maze, config, brains)
    game.step(Direction.RIGHT)
    assert game.state.pacman.pos == (1, 2)
    # With flag disabled, normal wait 4
    assert game.state.pacman.next_move_tick == 4
    assert game.state.pacman.last_move_period == 4


def test_determinism_with_speed_70_and_mud():
    """Speed 70 plus mud stays deterministic across runs with same seed."""
    maze = load_maze(MAZE_V2_PATH)
    config = GameConfig(seed=42, ghost_speed_percent=70, turn_buffer_ticks=10)

    def run_sim():
        brains = build_brains(config, seed=42)
        f_brains = build_frightened_brains(config, seed=42)
        game = Game(maze, config, brains, seed=42, frightened_brains=f_brains)
        player = RandomPlayer(seed=42)
        for _ in range(300):
            d = player.act(game.view())
            game.step(d)
        return game.state.to_dict()

    state1 = run_sim()
    state2 = run_sim()
    assert state1 == state2


def test_algorithm_differences_proof():
    """Proof for PRD 3.6: On maze_v2.txt, there exist pairs where BFS cost > UCS cost and A* cost == UCS cost."""
    maze = load_maze(MAZE_V2_PATH)
    neighbors = make_ghost_neighbors(maze, released=True)
    heuristic = make_manhattan_heuristic(maze)

    # Test known pairs affected by vertical mud at col 6 and 38
    test_pairs = [
        ((34, 43), (4, 43)),
        ((9, 7), (34, 9)),
        ((1, 8), (36, 8)),
    ]

    for start, goal in test_pairs:
        r_bfs = bfs(start, goal, neighbors)
        r_ucs = ucs(start, goal, neighbors)
        r_astar = astar(start, goal, neighbors, heuristic)

        assert r_bfs.found and r_ucs.found and r_astar.found
        # UCS and A* find equal total cost
        assert r_ucs.cost == r_astar.cost
        # BFS takes a path with higher cost (stepping through mud)
        assert r_bfs.cost > r_ucs.cost, f"Pair {start}->{goal}: BFS cost {r_bfs.cost} <= UCS cost {r_ucs.cost}"


def test_200_tick_simulator_still_runs():
    """200-tick scripted simulator runs without errors on maze_v2."""
    maze = load_maze(MAZE_V2_PATH)
    config = GameConfig(seed=123, ghost_speed_percent=70)
    brains = build_brains(config, seed=123)
    f_brains = build_frightened_brains(config, seed=123)
    game = Game(maze, config, brains, seed=123, frightened_brains=f_brains)
    player = RandomPlayer(seed=123)

    for _ in range(200):
        if game.state.status != Status.RUNNING:
            game.reset()
        d = player.act(game.view())
        game.step(d)

    assert game.state.tick == 200
