"""ai/search/brain.py – SearchBrain class wrapping BFS, DFS, UCS, A*.

Implements the GhostBrain protocol. Each ghost gets its own SearchBrain
instance so each keeps its own cached path and statistics.
"""

from __future__ import annotations
import time
from dataclasses import dataclass

from ai.grid_graph import make_ghost_neighbors, make_manhattan_heuristic
from ai.search.astar import astar
from ai.search.bfs import bfs
from ai.search.dfs import dfs
from ai.search.ucs import ucs


@dataclass
class SearchStats:
    """Performance metrics from the most recent search plan."""
    algorithm: str
    nodes_expanded: int
    path_steps: int
    path_cost: int
    plan_ms: float
    planned_at_tick: int


@dataclass
class BrainDebug:
    """Debug snapshot exposed to GUI (path overlay and HUD)."""
    path: list[tuple[int, int]]      # remaining path from current tile to goal
    stats: SearchStats | None


class SearchBrain:
    """GhostBrain implementation backed by a graph search algorithm.

    Chases Pac-Man's current tile as goal.
    Replans according to tile-arrival schedule (N tiles) or on forced triggers.
    """

    def __init__(self, algorithm: str, replan_every: int | None = None) -> None:
        valid_algos = {"bfs", "dfs", "ucs", "astar"}
        if algorithm not in valid_algos:
            raise ValueError(
                f"Unknown search algorithm {algorithm!r}. "
                f"Available: {sorted(valid_algos)}"
            )
        self.name: str = algorithm
        self.replan_every: int | None = replan_every

        self.cached_path: list[tuple[int, int]] = []
        self.planned_at_tick: int = -9999
        self.stats: SearchStats | None = None

    def next_tile(self, view: object, ghost_id: int) -> tuple[int, int]:
        """Return the next tile to move to towards Pac-Man."""
        current = view.ghost_positions[ghost_id]
        goal = view.pacman_pos
        tick = view.tick

        should_replan = False
        is_forced = False

        if hasattr(view, "should_replan"):
            should_replan, is_forced = view.should_replan(ghost_id, self.cached_path)
        else:
            path_broken = (
                not self.cached_path
                or len(self.cached_path) <= 1
                or self.cached_path[0] != current
                or (
                    len(self.cached_path) > 1
                    and self.cached_path[1] not in view.neighbors(current)
                )
            )
            should_replan = path_broken or (
                self.replan_every is not None and (tick - self.planned_at_tick >= self.replan_every)
            )
            is_forced = path_broken

        if should_replan:
            t0 = time.perf_counter()
            neighbors = make_ghost_neighbors(view, released=True)

            if self.name == "bfs":
                result = bfs(current, goal, neighbors)
            elif self.name == "dfs":
                result = dfs(current, goal, neighbors)
            elif self.name == "ucs":
                result = ucs(current, goal, neighbors)
            elif self.name == "astar":
                heuristic = make_manhattan_heuristic(view)
                result = astar(current, goal, neighbors, heuristic)
            else:
                raise ValueError(f"Unknown algorithm {self.name}")

            plan_ms = (time.perf_counter() - t0) * 1000.0

            self.cached_path = list(result.path)
            self.planned_at_tick = tick
            steps = max(0, len(result.path) - 1)
            self.stats = SearchStats(
                algorithm=self.name,
                nodes_expanded=result.expanded,
                path_steps=steps,
                path_cost=result.cost if result.cost is not None else 0,
                plan_ms=plan_ms,
                planned_at_tick=tick,
            )

            if hasattr(view, "on_ghost_replanned"):
                view.on_ghost_replanned(ghost_id, is_forced)

        if not self.cached_path or len(self.cached_path) <= 1:
            # Already at goal or no path found
            return current

        # Next tile along cached path
        next_step = self.cached_path[1]
        # Advance path: remove the current tile
        self.cached_path.pop(0)
        return next_step

    def debug_info(self) -> BrainDebug:
        """Return debug data for HUD and path overlay."""
        return BrainDebug(
            path=list(self.cached_path),
            stats=self.stats,
        )
