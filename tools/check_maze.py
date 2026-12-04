"""tools/check_maze.py – Standalone maze validator.

Run:  python tools/check_maze.py [path/to/maze.txt]

Prints statistics and exits non-zero if any invariant from the spec fails.
Supports both maze.txt (v1 baseline) and maze_v2.txt (with mud patches).
"""

from __future__ import annotations
import sys
from collections import deque
from pathlib import Path

# Allow running as a standalone script from anywhere.
sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.maze import load_maze, maze_sha256

EXPECTED_HASH_V1 = "a613aac38e13d16c4418b0e45c1ed3d92839c7c75df6c001a07f36158125efa0"
EXPECTED_ROWS = 45
EXPECTED_COLS = 45
EXPECTED_BASE_PELLETS = 985
EXPECTED_WALKABLE = 1010
EXPECTED_HOUSE_SIZE = 21


def bfs_reachable(maze, start: tuple[int, int]) -> set[tuple[int, int]]:
    """Return all tiles reachable from start via ghost-walkable moves (pre-release)."""
    visited = {start}
    queue = deque([start])
    while queue:
        pos = queue.popleft()
        for nb in maze.neighbors(pos, released=False):
            if nb not in visited:
                visited.add(nb)
                queue.append(nb)
    return visited


def run_checks(path: Path) -> bool:
    """Run all checks; return True if everything passes."""
    ok = True

    def fail(msg: str) -> None:
        nonlocal ok
        print(f"  FAIL: {msg}")
        ok = False

    print(f"Checking: {path}")
    print()

    # Load maze
    try:
        maze = load_maze(path)
    except Exception as e:
        print(f"  FAIL: Could not load maze: {e}")
        return False

    # Size
    print(f"Size: {maze.rows} x {maze.cols}")
    if maze.rows != EXPECTED_ROWS or maze.cols != EXPECTED_COLS:
        fail(f"Expected {EXPECTED_ROWS}x{EXPECTED_COLS}, got {maze.rows}x{maze.cols}")

    # Outer border
    border_ok = True
    for c in range(maze.cols):
        if not maze.is_wall((0, c)) or not maze.is_wall((maze.rows - 1, c)):
            border_ok = False
    for r in range(maze.rows):
        if not maze.is_wall((r, 0)) or not maze.is_wall((r, maze.cols - 1)):
            border_ok = False
    if not border_ok:
        fail("Outer border is not all walls.")
    else:
        print("Border: all walls ✓")

    # Character counts
    p_count = sum(1 for r in range(maze.rows) for c in range(maze.cols) if maze.tile((r, c)).char == 'P')
    g_count = sum(1 for r in range(maze.rows) for c in range(maze.cols) if maze.tile((r, c)).char == 'G')
    d_count = len(maze.door_tiles)
    pellet_count = len(maze.initial_pellets)
    walkable = maze.walkable_positions()
    house_size = len(maze.house_tiles)
    mud_tiles = [p for p in walkable if maze.is_mud(p)]

    print(f"P count: {p_count}")
    print(f"G count: {g_count}")
    print(f"Door tiles: {d_count}")
    print(f"Pellets: {pellet_count} (reported)")
    print(f"Walkable tiles: {len(walkable)}")
    print(f"House interior: {house_size}")
    print(f"Mud tiles: {len(mud_tiles)}")

    if p_count != 1:  fail(f"Expected 1 P, got {p_count}")
    if g_count != 4:  fail(f"Expected 4 G, got {g_count}")
    if d_count != 3:  fail(f"Expected 3 door tiles, got {d_count}")
    if len(walkable) != EXPECTED_WALKABLE:
        fail(f"Expected {EXPECTED_WALKABLE} walkable tiles, got {len(walkable)}")
    if house_size != EXPECTED_HOUSE_SIZE:
        fail(f"Expected {EXPECTED_HOUSE_SIZE} house tiles, got {house_size}")

    expected_pellets = EXPECTED_BASE_PELLETS - len(mud_tiles)
    if pellet_count != expected_pellets:
        fail(f"Expected {expected_pellets} pellets ({EXPECTED_BASE_PELLETS} - {len(mud_tiles)} mud), got {pellet_count}")

    # Mud constraints (Section 5.1)
    if mud_tiles:
        mud_share = len(mud_tiles) / len(walkable)
        print(f"Mud share: {mud_share * 100:.2f}% (limit: <= 4.0%)")
        if mud_share > 0.0401:
            fail(f"Mud share {mud_share * 100:.2f}% exceeds 4% limit.")

        door_exit_tiles = set()
        for d in maze.door_tiles:
            for nb in maze.neighbors(d, released=False):
                if not maze.is_house(nb) and not maze.is_door(nb):
                    door_exit_tiles.add(nb)

        forbidden_for_mud = (
            set(maze.ghost_starts)
            | set(maze.door_tiles)
            | set(maze.house_tiles)
            | door_exit_tiles
            | set(maze.power_pellets)
            | {maze.pacman_start}
        )

        for pos in mud_tiles:
            if pos in forbidden_for_mud:
                fail(f"Mud placed on forbidden tile {pos}.")
            # Junction check (junction is a walkable tile with >= 3 walkable neighbors)
            if len(maze.pacman_neighbors(pos)) >= 3:
                fail(f"Mud placed on junction tile {pos} (neighbors: {maze.pacman_neighbors(pos)}).")

        # Mud symmetry check
        for r, c in mud_tiles:
            sym_pos = (r, maze.cols - 1 - c)
            if not maze.is_mud(sym_pos):
                fail(f"Mud tile at {r, c} has no symmetric mud counterpart at {sym_pos}.")

    # Pac-Man start
    print(f"Pac-Man start: {maze.pacman_start}")
    if maze.pacman_start != (38, 22):
        fail(f"Expected Pac-Man at (38, 22), got {maze.pacman_start}")

    # Ghost starts
    print(f"Ghost starts: {maze.ghost_starts}")
    expected_gs = [(21, 20), (21, 21), (21, 23), (21, 24)]
    if maze.ghost_starts != expected_gs:
        fail(f"Expected ghost starts {expected_gs}, got {maze.ghost_starts}")

    # Door tiles
    print(f"Door tiles: {maze.door_tiles}")

    # Reachability from P
    all_walkable_set = set(walkable)
    reachable = bfs_reachable(maze, maze.pacman_start)
    unreachable = all_walkable_set - reachable
    print(f"Reachable from P: {len(reachable)}")
    print(f"Unreachable: {len(unreachable)}")
    if unreachable:
        fail(f"Unreachable tiles: {sorted(unreachable)[:10]} ...")

    # Dead ends (outside house): every walkable tile should have >= 2 neighbours
    dead_ends = []
    for pos in walkable:
        if maze.is_house(pos) or maze.is_door(pos):
            continue
        nb_count = len(maze.pacman_neighbors(pos)) if not maze.is_door(pos) else 0
        if nb_count < 2:
            dead_ends.append(pos)
    print(f"Dead ends (outside house): {len(dead_ends)}")
    if dead_ends:
        fail(f"Dead ends found: {dead_ends[:10]}")

    # Minimum neighbour count
    min_nb = min(
        (len(maze.neighbors(pos, released=False))
         for pos in walkable
         if not maze.is_wall(pos)),
        default=0
    )
    print(f"Min walkable neighbours (ghost-view): {min_nb}")

    # Symmetry (left-right walls)
    sym_violations = []
    for r in range(maze.rows):
        for c in range(maze.cols // 2):
            left = maze.tile((r, c)).wall
            right = maze.tile((r, maze.cols - 1 - c)).wall
            if left != right:
                sym_violations.append((r, c))
    print(f"Symmetry violations: {len(sym_violations)}")
    if sym_violations:
        fail(f"Symmetry violations at: {sym_violations[:5]}")

    # SHA-256
    sha = maze_sha256(path)
    print(f"SHA-256: {sha}")
    if path.name == "maze.txt":
        if sha != EXPECTED_HASH_V1:
            fail(f"SHA-256 mismatch for maze.txt! Expected:\n  {EXPECTED_HASH_V1}\n  Got:\n  {sha}")
        else:
            print("SHA-256 ✓")
    else:
        print("SHA-256 computed ✓")

    print()
    if ok:
        print("All checks passed.")
    else:
        print("Some checks FAILED.")
    return ok


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        Path(__file__).parent.parent / "maze" / "maze_v2.txt"
    )
    success = run_checks(target)
    sys.exit(0 if success else 1)
