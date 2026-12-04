"""
engine/house.py – Ghost-house exit logic.

This module computes the exit path for each ghost (once, at startup) and
provides the step-by-step movement logic used by game.py during the release
phase.

The exit path is found with plain BFS over house-interior + door tiles.
This BFS is an ENGINE UTILITY, not an AI algorithm – it is computed once
and cached, and it is explicitly unrelated to the BFS/DFS/UCS/A* ghosts
that will be added in a later step.
"""

from __future__ import annotations
from collections import deque
from engine.maze import Maze


def _bfs_exit_path(maze: Maze, start: tuple[int, int]) -> list[tuple[int, int]]:
    """Compute the shortest path from a ghost's starting tile to the tile
    directly above the door's middle tile.

    The ghost travels through house-interior and door tiles only until it
    reaches the first non-house, non-door tile directly above the door centre.

    Returns the path as a list of tiles to step onto, NOT including the start.
    """
    # Find the door centre tile (the middle '-' tile).
    door_tiles = maze.door_tiles
    if not door_tiles:
        return []

    # Door tiles are sorted; the middle one is at index len//2.
    door_centre = door_tiles[len(door_tiles) // 2]

    # Exit target: the tile directly above the door centre.
    # This is the first open (non-house, non-door) corridor tile.
    exit_target = (door_centre[0] - 1, door_centre[1])

    # BFS: may step on house tiles, door tiles, or the exit_target.
    # Cannot step on walls or plain open floor (we exit, not wander).
    def passable(pos: tuple[int, int]) -> bool:
        if not maze.in_bounds(pos):
            return False
        t = maze.tile(pos)
        # Allow house interior, door tiles, and the single exit target.
        if pos == exit_target:
            return True
        return t.house or t.door

    queue: deque[tuple[int, int]] = deque([start])
    came_from: dict[tuple[int, int], tuple[int, int] | None] = {start: None}

    while queue:
        current = queue.popleft()
        if current == exit_target:
            break
        r, c = current
        for nr, nc in [(r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)]:
            neighbour = (nr, nc)
            if neighbour not in came_from and passable(neighbour):
                came_from[neighbour] = current
                queue.append(neighbour)

    if exit_target not in came_from:
        raise RuntimeError(
            f"Could not find exit path from {start} to {exit_target}. "
            "Check maze structure."
        )

    # Reconstruct path (excluding start, including exit_target).
    path: list[tuple[int, int]] = []
    pos: tuple[int, int] | None = exit_target
    while pos is not None and pos != start:
        path.append(pos)
        pos = came_from[pos]
    path.reverse()
    return path


class HouseExitPaths:
    """Precomputed exit paths for all ghosts.

    Computed once when the Game is created.  Stored as a plain list of tiles
    per ghost id.  game.py uses exit_step (stored in GhostState) as an index
    into these lists.
    """

    def __init__(self, maze: Maze) -> None:
        # paths[ghost_id] is the ordered list of tiles to step onto, from
        # just after the ghost's start tile to the exit_target tile.
        self.paths: list[list[tuple[int, int]]] = []
        for start in maze.ghost_starts:
            path = _bfs_exit_path(maze, start)
            self.paths.append(path)

    def exit_path(self, ghost_id: int) -> list[tuple[int, int]]:
        """Return the precomputed exit path for the given ghost."""
        return self.paths[ghost_id]

    def exit_target(self, ghost_id: int) -> tuple[int, int]:
        """The last tile on the exit path – where the brain takes over."""
        return self.paths[ghost_id][-1]
