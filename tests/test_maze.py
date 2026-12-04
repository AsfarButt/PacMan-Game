"""
tests/test_maze.py – Tests for maze loading and structural invariants.
"""

import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.maze import load_maze, maze_sha256

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"
EXPECTED_HASH = "23e55f43f49da48891d57e968d3b0e5e73e90d12b6a57d82fad703cbbb671bbc"


@pytest.fixture(scope="module")
def maze():
    return load_maze(MAZE_PATH)


def test_loads_without_error(maze):
    assert maze is not None


def test_size(maze):
    assert maze.rows == 45
    assert maze.cols == 45


def test_exactly_one_p(maze):
    p_tiles = [(r, c) for r in range(maze.rows) for c in range(maze.cols)
               if maze.tile((r, c)).char == "P"]
    assert len(p_tiles) == 1


def test_exactly_six_g(maze):
    assert len(maze.ghost_starts) == 6


def test_exactly_three_doors(maze):
    assert len(maze.door_tiles) == 3


def test_border_all_walls(maze):
    for c in range(maze.cols):
        assert maze.is_wall((0, c)), f"Top border not wall at col {c}"
        assert maze.is_wall((maze.rows - 1, c)), f"Bottom border not wall at col {c}"
    for r in range(maze.rows):
        assert maze.is_wall((r, 0)), f"Left border not wall at row {r}"
        assert maze.is_wall((r, maze.cols - 1)), f"Right border not wall at row {r}"


def test_pellet_count(maze):
    assert len(maze.initial_pellets) == 985


def test_walkable_tile_count(maze):
    assert len(maze.walkable_positions()) == 1010


def test_power_pellet_count(maze):
    assert len(maze.power_pellets) == 4


def test_power_pellets_at_corners(maze):
    corners = {(1, 1), (1, 43), (43, 1), (43, 43)}
    assert maze.power_pellets == corners


def test_house_interior_size(maze):
    assert len(maze.house_tiles) == 21


def test_pacman_start_position(maze):
    assert maze.pacman_start == (38, 22)


def test_ghost_start_positions(maze):
    expected = [(21, 20), (21, 21), (21, 23), (21, 24), (22, 20), (22, 24)]
    assert maze.ghost_starts == expected


def test_reachability_from_p(maze):
    """Every walkable tile must be reachable from P via ghost-walkable moves."""
    from collections import deque
    start = maze.pacman_start
    visited = {start}
    queue = deque([start])
    while queue:
        pos = queue.popleft()
        for nb in maze.neighbors(pos, released=False):
            if nb not in visited:
                visited.add(nb)
                queue.append(nb)
    all_walkable = set(maze.walkable_positions())
    unreachable = all_walkable - visited
    assert not unreachable, f"Unreachable tiles: {sorted(unreachable)[:10]}"


def test_no_dead_ends_outside_house(maze):
    """Every walkable tile outside the house must have >= 2 walkable neighbours."""
    dead_ends = []
    for pos in maze.walkable_positions():
        if maze.is_house(pos) or maze.is_door(pos):
            continue
        neighbours = maze.pacman_neighbors(pos)
        if len(neighbours) < 2:
            dead_ends.append(pos)
    assert not dead_ends, f"Dead ends: {dead_ends}"


def test_left_right_symmetric(maze):
    violations = []
    for r in range(maze.rows):
        for c in range(maze.cols // 2):
            left_wall  = maze.tile((r, c)).wall
            right_wall = maze.tile((r, maze.cols - 1 - c)).wall
            if left_wall != right_wall:
                violations.append((r, c))
    assert not violations, f"Symmetry violations: {violations[:5]}"


def test_unknown_character_raises():
    """An unrecognised character should raise ValueError with row/col info."""
    from engine.maze import _char_to_tile
    with pytest.raises(ValueError, match="row 3, col 7"):
        _char_to_tile("@", 3, 7)


def test_mud_tile_parses_correctly():
    """'~' tiles must parse to cost=3 and no pellet."""
    from engine.maze import _char_to_tile
    tile = _char_to_tile("~", 0, 0)
    assert tile.cost == 3
    assert tile.pellet is False
    assert tile.wall is False


@pytest.mark.golden
def test_sha256():
    """Golden test: the maze file must hash to the expected SHA-256.
    Update this hash deliberately if the maze is ever intentionally edited.
    """
    actual = maze_sha256(MAZE_PATH)
    assert actual == EXPECTED_HASH, (
        f"Maze SHA-256 changed!\n  Expected: {EXPECTED_HASH}\n  Got:      {actual}\n"
        "If you intentionally edited the maze, update EXPECTED_HASH in this test."
    )


def test_maze_v2_invariants():
    """Verify maze_v2.txt structural invariants and mud requirements."""
    v2_path = Path(__file__).parent.parent / "maze" / "maze_v2.txt"
    assert v2_path.exists()
    m2 = load_maze(v2_path)

    assert m2.rows == 45
    assert m2.cols == 45
    assert len(m2.walkable_positions()) == 1010

    mud_tiles = [p for p in m2.walkable_positions() if m2.is_mud(p)]
    assert len(mud_tiles) == 18
    # Under 4% of walkable tiles (18 / 1010 ~= 1.78%)
    assert len(mud_tiles) / 1010 <= 0.04

    # Exactly 967 pellets (985 - 18 mud)
    assert len(m2.initial_pellets) == 967

    # Symmetry
    for r, c in mud_tiles:
        assert m2.is_mud((r, m2.cols - 1 - c))

    # No mud on forbidden tiles or junctions
    for p in mud_tiles:
        assert not m2.is_house(p)
        assert not m2.is_door(p)
        assert p not in m2.ghost_starts
        assert p != m2.pacman_start
        assert p not in m2.power_pellets
        assert len(m2.pacman_neighbors(p)) == 2, f"Mud tile {p} is on a junction"
