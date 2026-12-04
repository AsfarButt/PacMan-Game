"""Existing A* pathfinding adapted to prediction targets for interceptor ghosts."""

from __future__ import annotations

import random

from ai.search.brain import SearchBrain


class _TargetView:
    """Read-only forwarding view that gives SearchBrain an arbitrary goal."""

    def __init__(self, view: object, ghost_id: int) -> None:
        self._view = view
        self.ghost_id = ghost_id

    def __getattr__(self, name: str) -> object:
        return getattr(self._view, name)

    @property
    def pacman_pos(self) -> tuple[int, int]:
        return self._view.target_for_ghost(self.ghost_id)


class InterceptorBrain:
    """A* interceptor with random, non-reversing wandering at its target."""

    def __init__(self, order: int, seed: int = 0) -> None:
        self.order = order
        self.name = f"predict-{order}"
        self.search = SearchBrain("astar")
        self.rng = random.Random(seed)
        self.target: tuple[int, int] | None = None
        self.wandering = False

    @property
    def cached_path(self) -> list[tuple[int, int]]:
        return self.search.cached_path

    @property
    def stats(self) -> object:
        return self.search.stats

    def next_tile(self, view: object, ghost_id: int) -> tuple[int, int]:
        current = view.ghost_positions[ghost_id]
        target = view.target_for_ghost(ghost_id)
        if target != self.target:
            self.target = target
            self.wandering = False
            self.search.cached_path.clear()
        if current == target:
            self.wandering = True
        if self.wandering:
            neighbors = view.maze.neighbors(current, released=True)
            previous = view.ghost_previous_positions[ghost_id]
            options = [tile for tile in neighbors if tile != previous]
            if len(neighbors) > 2 and options:
                return self.rng.choice(options)
            forward = next((tile for tile in options if tile != current), None)
            if forward is not None:
                return forward
            if options:
                return self.rng.choice(options)
        return self.search.next_tile(_TargetView(view, ghost_id), ghost_id)

    def debug_info(self) -> object:
        return self.search.debug_info()
