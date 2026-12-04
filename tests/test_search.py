"""
tests/test_search.py – Comprehensive tests for BFS, DFS, UCS, A* and SearchBrain.
"""

from __future__ import annotations
import random
from pathlib import Path

from engine.config import GameConfig
from engine.game import Game
from engine.maze import Maze, load_maze
from engine.types import Direction, Status
from ai.grid_graph import make_ghost_neighbors, make_manhattan_heuristic
from ai.search import (
    astar as _astar,
    bfs as _bfs,
    dfs as _dfs,
    ucs as _ucs,
)
from ai.search.brain import SearchBrain
from ai.registry import build_brains
from ai.player import RandomPlayer

def bfs(view, start, goal):
    return _bfs(start, goal, make_ghost_neighbors(view))

def dfs(view, start, goal):
    return _dfs(start, goal, make_ghost_neighbors(view))

def ucs(view, start, goal):
    return _ucs(start, goal, make_ghost_neighbors(view))

def astar(view, start, goal):
    return _astar(start, goal, make_ghost_neighbors(view), make_manhattan_heuristic(view))

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"
REAL_MAZE = load_maze(MAZE_PATH)


def _make_tiny_mud_maze() -> Maze:
    """Build a tiny 4x7 maze with a short muddy path vs longer clean path:
    #######
    #P~~~.#
    #.....#
    #######
    direct (row 1): (1,1) -> (1,2) -> (1,3) -> (1,4) -> (1,5). Steps = 4. Cost = 3+3+3+1 = 10.
    detour (row 2): (1,1) -> (2,1) -> (2,2) -> (2,3) -> (2,4) -> (2,5) -> (1,5). Steps = 6. Cost = 6.
    """
    from engine.maze import parse_maze
    raw = "\n".join([
        "#######",
        "#P~~~.#",
        "#.....#",
        "#######",
    ])
    return parse_maze(raw)


class DummyView:
    """Minimal view wrapper around a Maze for algorithm testing."""
    def __init__(self, maze: Maze, pacman_pos: tuple[int, int] = (0, 0)) -> None:
        self.maze = maze
        self.pacman_pos = pacman_pos
        self.ghost_positions = ((),)
        self.tick = 0

    def neighbors(self, pos: tuple[int, int]) -> list[tuple[int, int]]:
        return self.maze.neighbors(pos, released=True)

    def cost(self, pos: tuple[int, int]) -> int:
        return self.maze.cost(pos)


def test_handbuilt_maze_bfs_vs_ucs_and_astar():
    """On a maze with mud:
    BFS returns the fewest-step path (even if expensive).
    UCS and A* return the cheapest total cost path (avoiding mud).
    A* cost == UCS cost.
    """
    maze = _make_tiny_mud_maze()
    view = DummyView(maze)
    start = (1, 1)
    goal = (1, 5)

    res_bfs = bfs(view, start, goal)
    res_ucs = ucs(view, start, goal)
    res_astar = astar(view, start, goal)

    # BFS chooses direct 4-step path through mud
    assert len(res_bfs.path) - 1 == 4
    assert res_bfs.cost == 10

    # UCS and A* choose detour avoiding mud (cost 6)
    assert res_ucs.cost == 6
    assert res_astar.cost == 6
    assert res_ucs.cost < res_bfs.cost
    assert res_astar.cost == res_ucs.cost
    assert len(res_ucs.path) - 1 == 6


def test_300_random_pairs_on_real_maze():
    """300 random start/goal pairs on the real maze:
    - All returned paths are valid.
    - BFS, UCS, and A* have equal path length and cost (no mud on real maze).
    - DFS path is valid and deterministic.
    - Average nodes_expanded: A* <= UCS.
    """
    rng = random.Random(1)
    view = DummyView(REAL_MAZE)

    # Valid candidates: walkable tiles outside house/door
    candidates = [
        p for p in REAL_MAZE.walkable_positions()
        if not REAL_MAZE.is_house(p) and not REAL_MAZE.is_door(p)
    ]

    total_ucs_nodes = 0
    total_astar_nodes = 0

    for _ in range(300):
        start = rng.choice(candidates)
        goal = rng.choice(candidates)

        res_bfs = bfs(view, start, goal)
        res_dfs1 = dfs(view, start, goal)
        res_dfs2 = dfs(view, start, goal)
        res_ucs = ucs(view, start, goal)
        res_astar = astar(view, start, goal)

        # Check path validity helper
        for res, name in [
            (res_bfs, "BFS"), (res_dfs1, "DFS"), (res_ucs, "UCS"), (res_astar, "A*")
        ]:
            assert res.path[0] == start, f"{name} path did not start at start"
            assert res.path[-1] == goal, f"{name} path did not end at goal"
            for i in range(len(res.path) - 1):
                t1, t2 = res.path[i], res.path[i + 1]
                assert t2 in REAL_MAZE.neighbors(t1, released=True), (
                    f"{name} invalid step {t1} -> {t2}"
                )
                assert not REAL_MAZE.is_house(t2)
                assert not REAL_MAZE.is_door(t2)

        # On standard maze with all unit costs:
        # BFS, UCS, A* must produce identical length and cost
        assert len(res_bfs.path) == len(res_ucs.path) == len(res_astar.path)
        assert res_bfs.cost == res_ucs.cost == res_astar.cost

        # DFS must be fully deterministic
        assert res_dfs1.path == res_dfs2.path
        assert res_dfs1.expanded == res_dfs2.expanded

        total_ucs_nodes += res_ucs.expanded
        total_astar_nodes += res_astar.expanded

    # A* heuristic directs search toward the goal; on average it expands fewer or equal nodes
    avg_ucs = total_ucs_nodes / 300
    avg_astar = total_astar_nodes / 300
    assert avg_astar <= avg_ucs, f"A* avg {avg_astar} > UCS avg {avg_ucs}"


def test_300_random_pairs_with_mud_maze():
    """On an in-memory maze with 5% mud tiles:
    - UCS cost == A* cost
    - Both <= BFS cost
    - Strictly less for at least some pairs
    """
    rng = random.Random(42)
    pellets = list(REAL_MAZE.initial_pellets)
    mud_sample = set(rng.sample(pellets, k=len(pellets) // 20))  # 5% mud
    mud_maze = REAL_MAZE.clone_with_mud(mud_sample)
    view = DummyView(mud_maze)

    candidates = [
        p for p in mud_maze.walkable_positions()
        if not mud_maze.is_house(p) and not mud_maze.is_door(p)
    ]

    strictly_cheaper_count = 0
    rng_pairs = random.Random(1)

    for _ in range(300):
        start = rng_pairs.choice(candidates)
        goal = rng_pairs.choice(candidates)

        res_bfs = bfs(view, start, goal)
        res_ucs = ucs(view, start, goal)
        res_astar = astar(view, start, goal)

        assert res_ucs.cost == res_astar.cost
        assert res_ucs.cost <= res_bfs.cost
        if res_ucs.cost < res_bfs.cost:
            strictly_cheaper_count += 1

    assert strictly_cheaper_count > 0, "Expected mud to make UCS/A* cheaper than BFS on some pairs"


def test_stationary_pacman_all_brains_reach_him():
    """With stationary Pac-Man in small open area, all four brains reach him.
    BFS, UCS, A* take the exact shortest number of ticks.
    """
    from engine.maze import parse_maze
    from engine.types import LifeLost

    raw = "\n".join([
        "###########",
        "#P........#",
        "#...---...#",
        "#..GG GG..#",
        "#.........#",
        "###########",
    ])
    small_maze = parse_maze(raw)
    ticks_needed: dict[str, int] = {}

    for algo_name in ["bfs", "dfs", "ucs", "astar"]:
        config = GameConfig(
            ghost_brains={"blinky": algo_name, "pinky": "stand_still", "inky": "stand_still", "clyde": "stand_still"},
            release_ticks=[0, 9999, 9999, 9999],
            strict_brains=True,
        )
        brains = build_brains(config)
        game = Game(small_maze, config, brains)

        reached = False
        for tick in range(50):
            events = game.step(Direction.NONE)
            if any(isinstance(e, LifeLost) for e in events):
                reached = True
                ticks_needed[algo_name] = tick
                break
        assert reached, f"{algo_name} brain failed to reach stationary Pac-Man"

    # BFS, UCS, and A* take the exact shortest number of ticks
    assert ticks_needed["bfs"] == ticks_needed["ucs"] == ticks_needed["astar"]


def test_replan_every_schedule():
    """With stationary Pac-Man, Blinky plans initially on release and does not scheduled-replan."""
    config = GameConfig(
        ghost_brains={"blinky": "astar", "pinky": "stand_still", "inky": "stand_still", "clyde": "stand_still"},
        replan_every_tiles=5,
        release_ticks=[0, 9999, 9999, 9999],
        strict_brains=True,
    )
    brains = build_brains(config)
    game = Game(REAL_MAZE, config, brains)

    # Step game and check planned_at_tick
    planned_ticks = set()
    for _ in range(20):
        game.step(Direction.NONE)
        blinky_brain: SearchBrain = brains[0]
        if blinky_brain.stats:
            planned_ticks.add(blinky_brain.stats.planned_at_tick)

    # Only 1 initial plan occurred because Pac-Man never moved
    assert len(planned_ticks) == 1
    assert list(planned_ticks)[0] <= 6


def test_swapping_clyde_in_config():
    """Swapping Clyde's brain in config affects only Clyde."""
    config = GameConfig(
        ghost_brains={"blinky": "bfs", "pinky": "dfs", "inky": "ucs", "clyde": "random_walk"}
    )
    brains = build_brains(config)
    assert brains[0].name == "bfs"
    assert brains[1].name == "dfs"
    assert brains[2].name == "ucs"
    assert brains[3].name == "random_walk"


def test_ghosts_never_step_on_illegal_tile_strict_mode():
    """Over 2000 ticks with RandomPlayer and strict_brains=True, no illegal moves occur."""
    config = GameConfig(strict_brains=True, release_ticks=[0, 10, 20, 30])
    brains = build_brains(config, seed=42)
    game = Game(REAL_MAZE, config, brains, seed=42)
    player = RandomPlayer(seed=42)

    for _ in range(2000):
        if game.state.status != Status.RUNNING:
            game.reset()
        d = player.act(game.view())
        game.step(d)

    assert game.illegal_brain_moves == 0
