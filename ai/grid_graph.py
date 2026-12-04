"""ai/grid_graph.py – Adapter turning Maze into graph search callbacks.

Provides:
- make_ghost_neighbors(maze_or_view, released=True) -> callable(node) -> list[tuple[node, cost]]
- make_manhattan_heuristic(maze_or_view) -> callable(node, goal) -> int
"""

from __future__ import annotations


def make_ghost_neighbors(maze_or_view: object, released: bool = True):
    """Return a function mapping node (row, col) to a list of (next_node, step_cost).

    Expansion order:
    Neighbors are returned in the fixed canonical order: UP, DOWN, LEFT, RIGHT.
    This order is load-bearing: it guarantees deterministic traversal and tie-breaking
    across all search algorithms (e.g. DFS explores UP before RIGHT; MinQueue breaks
    equal-cost ties deterministically).

    Step cost is obtained from maze.cost(next_node).
    """
    if hasattr(maze_or_view, "maze"):
        maze = maze_or_view.maze
    else:
        maze = maze_or_view

    def neighbors(pos: tuple[int, int]) -> list[tuple[tuple[int, int], int]]:
        return [(nb, maze.cost(nb)) for nb in maze.neighbors(pos, released=released)]

    return neighbors


def make_manhattan_heuristic(maze_or_view: object):
    """Return an admissible heuristic function h(node, goal) = manhattan_dist * min_cost."""
    if hasattr(maze_or_view, "maze"):
        maze = maze_or_view.maze
    else:
        maze = maze_or_view

    min_cost = getattr(maze, "min_cost", 1)

    def heuristic(a: tuple[int, int], b: tuple[int, int]) -> int:
        return (abs(a[0] - b[0]) + abs(a[1] - b[1])) * min_cost

    return heuristic
