"""
engine/metrics.py – Read-only helpers for HUD and tests.

Provides manhattan distance and BFS-based maze-distance computation.
These are pure utilities; they never mutate any state.
"""

from __future__ import annotations
from collections import deque
from engine.maze import Maze


def manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    """Return the Manhattan (taxicab) distance between two grid tiles."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def chebyshev(a: tuple[int, int], b: tuple[int, int]) -> int:
    """Plain tile distance for square attack zones; walls are not considered."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def bfs_distances(maze: Maze, source: tuple[int, int]) -> dict[tuple[int, int], int]:
    """BFS from source over ghost-walkable tiles (released=True).

    Returns a dict mapping reachable tile -> minimum number of steps.
    Tiles that are walls or the house (from a released ghost's perspective)
    are not included.

    Used by the HUD to show each ghost's maze distance to Pac-Man.
    Computed once per tick change and cached by the caller.
    """
    dist: dict[tuple[int, int], int] = {source: 0}
    queue: deque[tuple[int, int]] = deque([source])
    while queue:
        pos = queue.popleft()
        for nb in maze.neighbors(pos, released=True):
            if nb not in dist:
                dist[nb] = dist[pos] + 1
                queue.append(nb)
    return dist
