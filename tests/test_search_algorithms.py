"""tests/test_search_algorithms.py – Pure algorithm and adapter tests.

Tests:
1. BFS fewest steps on unweighted graph; DFS path valid (may be longer).
2. UCS cheapest path on weighted graph where fewest-steps is not cheapest.
3. A* total cost equals UCS total cost on that graph and 20 seeded random weighted graphs.
4. Edge cases: start == goal (path=[start], cost=0, expanded=1), unreachable goal, cycle termination.
5. Neighbor order decides DFS (UP first beats RIGHT).
6. expanded for A* <= UCS on same grid graph with admissible heuristic.
7. Static check: ast asserts zero disallowed imports in search/ algorithm files.
8. Real maze through adapter: every ghost brain path starts at ghost, ends at Pac-Man, never enters forbidden tile.
"""

from __future__ import annotations
import ast
import random
from pathlib import Path
import pytest

from ai.search.bfs import bfs
from ai.search.dfs import dfs
from ai.search.ucs import ucs
from ai.search.astar import astar
from engine.maze import load_maze
from engine.config import GameConfig
from ai.registry import build_brains


# ---------------------------------------------------------------------------
# Test 1: BFS fewest steps; DFS path valid
# ---------------------------------------------------------------------------
def test_1_bfs_fewest_steps_and_dfs_valid():
    """BFS finds fewest steps; DFS finds valid path."""
    # Graph:
    # S -> A -> B -> G (3 steps)
    # S -> C -> D -> E -> F -> G (5 steps)
    adj = {
        "S": [("C", 1), ("A", 1)],
        "A": [("B", 1)],
        "B": [("G", 1)],
        "C": [("D", 1)],
        "D": [("E", 1)],
        "E": [("F", 1)],
        "F": [("G", 1)],
        "G": [],
    }

    def neighbors(node):
        return adj.get(node, [])

    res_bfs = bfs("S", "G", neighbors)
    assert res_bfs.found is True
    assert res_bfs.path == ["S", "A", "B", "G"]
    assert len(res_bfs.path) - 1 == 3
    assert res_bfs.cost == 3

    res_dfs = dfs("S", "G", neighbors)
    assert res_dfs.found is True
    assert res_dfs.path[0] == "S"
    assert res_dfs.path[-1] == "G"
    # Verify every step is a valid edge
    for u, v in zip(res_dfs.path[:-1], res_dfs.path[1:]):
        edge_targets = [nxt for nxt, _ in neighbors(u)]
        assert v in edge_targets


# ---------------------------------------------------------------------------
# Test 2: UCS cheapest path where fewest-steps is not cheapest
# ---------------------------------------------------------------------------
def test_2_ucs_cheapest_path_not_fewest_steps():
    """UCS chooses detour of 3 steps (cost 3) over 1 direct step (cost 10)."""
    adj = {
        "A": [("B", 10), ("C", 1)],
        "C": [("D", 1)],
        "D": [("B", 1)],
        "B": [],
    }

    def neighbors(node):
        return adj.get(node, [])

    res_bfs = bfs("A", "B", neighbors)
    assert res_bfs.path == ["A", "B"]
    assert res_bfs.cost == 10

    res_ucs = ucs("A", "B", neighbors)
    assert res_ucs.found is True
    assert res_ucs.path == ["A", "C", "D", "B"]
    assert res_ucs.cost == 3
    assert res_ucs.cost < res_bfs.cost


# ---------------------------------------------------------------------------
# Test 3: A* total cost == UCS total cost
# ---------------------------------------------------------------------------
def test_3_astar_cost_equals_ucs_cost():
    """A* cost == UCS cost on weighted graph and 20 seeded random weighted graphs."""
    adj = {
        "A": [("B", 10), ("C", 1)],
        "C": [("D", 1)],
        "D": [("B", 1)],
        "B": [],
    }
    _ = {"A": (0, 0), "B": (0, 3), "C": (1, 1), "D": (1, 2)}

    def neighbors(n):
        return adj.get(n, [])

    def h_zero(n, g):
        return 0

    res_ucs = ucs("A", "B", neighbors)
    res_astar = astar("A", "B", neighbors, h_zero)
    assert res_astar.cost == res_ucs.cost == 3

    # 20 seeded random weighted graphs
    for seed in range(20):
        rng = random.Random(seed + 100)
        num_nodes = 15
        graph: dict[int, list[tuple[int, int]]] = {i: [] for i in range(num_nodes)}
        # Random positions for Euclidean/Manhattan coordinates
        pos = {i: (rng.randint(0, 50), rng.randint(0, 50)) for i in range(num_nodes)}

        for u in range(num_nodes):
            for v in range(num_nodes):
                if u != v and rng.random() < 0.35:
                    dist = abs(pos[u][0] - pos[v][0]) + abs(pos[u][1] - pos[v][1])
                    cost = max(1, dist + rng.randint(0, 5))
                    graph[u].append((v, cost))

        start = 0
        goal = num_nodes - 1

        def rand_nb(node):
            return graph.get(node, [])

        def rand_h(node, g):
            # Admissible Manhattan distance
            return abs(pos[node][0] - pos[g][0]) + abs(pos[node][1] - pos[g][1])

        u_res = ucs(start, goal, rand_nb)
        a_res = astar(start, goal, rand_nb, rand_h)
        assert u_res.found == a_res.found
        if u_res.found:
            assert u_res.cost == a_res.cost, f"Seed {seed} cost mismatch: UCS {u_res.cost} vs A* {a_res.cost}"


# ---------------------------------------------------------------------------
# Test 4: Edge cases
# ---------------------------------------------------------------------------
def test_4_edge_cases():
    """Start == goal, unreachable goal, and cycles terminate properly."""
    adj = {
        "A": [("B", 1)],
        "B": [("A", 1), ("C", 2)],
        "C": [("B", 1)],
        "D": [],  # disconnected
    }

    def neighbors(node):
        return adj.get(node, [])

    def h(n, g):
        return 0

    # 1. start == goal
    for algo, call in [
        ("bfs", lambda: bfs("A", "A", neighbors)),
        ("dfs", lambda: dfs("A", "A", neighbors)),
        ("ucs", lambda: ucs("A", "A", neighbors)),
        ("astar", lambda: astar("A", "A", neighbors, h)),
    ]:
        res = call()
        assert res.found is True, f"{algo} start==goal not found"
        assert res.path == ["A"], f"{algo} path != [A]"
        assert res.cost == 0, f"{algo} cost != 0"
        assert res.expanded == 1, f"{algo} expanded != 1"

    # 2. unreachable goal
    for algo, call in [
        ("bfs", lambda: bfs("A", "D", neighbors)),
        ("dfs", lambda: dfs("A", "D", neighbors)),
        ("ucs", lambda: ucs("A", "D", neighbors)),
        ("astar", lambda: astar("A", "D", neighbors, h)),
    ]:
        res = call()
        assert res.found is False
        assert res.path == []
        assert res.cost is None

    # 3. cycle terminates
    res_cycle = bfs("A", "C", neighbors)
    assert res_cycle.found is True
    assert res_cycle.path == ["A", "B", "C"]


# ---------------------------------------------------------------------------
# Test 5: Neighbor order decides DFS (UP first beats RIGHT)
# ---------------------------------------------------------------------------
def test_5_neighbor_order_decides_dfs():
    """DFS explores neighbors in given order: UP pushed in reverse so it is popped first."""
    # From S, UP leads to (UP -> G), RIGHT leads to (RIGHT -> G)
    adj = {
        "S": [("UP", 1), ("RIGHT", 1)],
        "UP": [("G", 1)],
        "RIGHT": [("G", 1)],
        "G": [],
    }

    def neighbors(node):
        return adj.get(node, [])

    res = dfs("S", "G", neighbors)
    assert res.found is True
    assert res.path == ["S", "UP", "G"]


# ---------------------------------------------------------------------------
# Test 6: A* expanded <= UCS expanded
# ---------------------------------------------------------------------------
def test_6_astar_expanded_le_ucs_expanded():
    """On a 2D grid, A* with Manhattan heuristic expands <= UCS."""
    # 20x20 open grid
    def grid_nb(pos):
        r, c = pos
        nbs = []
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = r + dr, c + dc
            if 0 <= nr < 20 and 0 <= nc < 20:
                nbs.append(((nr, nc), 1))
        return nbs

    def manhattan_h(a, b):
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    start = (5, 5)
    goal = (15, 15)

    res_ucs = ucs(start, goal, grid_nb)
    res_astar = astar(start, goal, grid_nb, manhattan_h)

    assert res_astar.cost == res_ucs.cost
    assert res_astar.expanded <= res_ucs.expanded
    assert res_astar.expanded < res_ucs.expanded


# ---------------------------------------------------------------------------
# Test 7: Static check (zero disallowed imports in search folder)
# ---------------------------------------------------------------------------
def test_7_static_check_zero_disallowed_imports():
    """Search algorithm files must have zero external imports (only .common or .min_queue)."""
    search_dir = Path(__file__).parent.parent / "ai" / "search"
    files_to_check = [
        "bfs.py",
        "dfs.py",
        "ucs.py",
        "astar.py",
        "min_queue.py",
        "common.py",
    ]

    for fname in files_to_check:
        fpath = search_dir / fname
        assert fpath.exists(), f"File missing: {fpath}"
        code = fpath.read_text(encoding="utf-8")
        tree = ast.parse(code, filename=str(fpath))

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                pytest.fail(f"{fname} contains disallowed 'import': {[a.name for a in node.names]}")
            if isinstance(node, ast.ImportFrom):
                # Allowed: relative imports within the same package: level > 0 and module in {'common', 'min_queue'}
                if node.level > 0 and (node.module in ("common", "min_queue", None)):
                    continue
                pytest.fail(f"{fname} contains disallowed 'from ... import': module={node.module}, level={node.level}")


# ---------------------------------------------------------------------------
# Test 8: Real maze through adapter: all ghost brains valid
# ---------------------------------------------------------------------------
def test_8_real_maze_through_adapter_all_ghost_brains():
    """Every ghost brain path starts at ghost, ends at Pac-Man, never enters forbidden tile."""
    maze_path = Path(__file__).parent.parent / "maze" / "maze.txt"
    maze = load_maze(maze_path)
    config = GameConfig(
        ghost_brains={"blinky": "bfs", "pinky": "dfs", "inky": "ucs", "clyde": "astar"},
        release_ticks=[0, 0, 0, 0],
    )
    brains = build_brains(config)

    # Pick 4 valid walkable positions outside house and doors for released ghosts
    candidates = [
        p for p in maze.walkable_positions()
        if not maze.is_house(p) and not maze.is_door(p) and p != maze.pacman_start
    ]
    ghost_starts_outside = (candidates[0], candidates[5], candidates[10], candidates[15])

    class MockView:
        def __init__(self, m, g_positions):
            self.maze = m
            self.ghost_positions = g_positions
            self.pacman_pos = m.pacman_start
            self.tick = 0

        def neighbors(self, pos):
            return self.maze.neighbors(pos, released=True)

        def cost(self, pos):
            return self.maze.cost(pos)

    view = MockView(maze, ghost_starts_outside)
    pacman = maze.pacman_start

    for ghost_id in range(4):
        brain = brains[ghost_id]
        ghost_pos = view.ghost_positions[ghost_id]
        next_step = brain.next_tile(view, ghost_id)

        assert next_step in maze.neighbors(ghost_pos, released=True)
        assert brain.cached_path[0] == ghost_pos or brain.cached_path[0] == next_step
        debug = brain.debug_info()
        assert debug.stats is not None
        assert debug.stats.nodes_expanded > 0
        # Check path end
        if brain.cached_path:
            assert brain.cached_path[-1] == pacman
            # Ensure none of the tiles on path are forbidden
            for tile in brain.cached_path:
                assert not maze.is_wall(tile)
                assert not maze.is_door(tile)
                assert not maze.is_house(tile)
