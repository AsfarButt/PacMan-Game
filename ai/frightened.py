"""
ai/frightened.py – FrightenedBrain: flee or random walk for scared ghosts.

No pygame import; pure Python only.
"""
from __future__ import annotations
import random


class FrightenedBrain:
    """Brain for a frightened ghost.

    Within flee_radius tiles of Pac-Man: pick the neighbour with the greatest
    maze distance from Pac-Man (flee).
    Beyond flee_radius: random walk avoiding reversal unless forced.
    """

    name = "frightened"

    def __init__(self, seed: int = 42, flee_radius: int = 10) -> None:
        self._rngs: dict[int, random.Random] = {}
        self.flee_radius = flee_radius
        self._last_pos: dict[int, tuple[int, int]] = {}  # track where ghost was
        self._base_seed = seed

    def _get_rng(self, ghost_id: int) -> random.Random:
        if ghost_id not in self._rngs:
            self._rngs[ghost_id] = random.Random(self._base_seed + ghost_id)
        return self._rngs[ghost_id]

    def next_tile(self, view: object, ghost_id: int) -> tuple[int, int]:
        current = view.ghost_positions[ghost_id]
        neighbors = view.neighbors(current)
        if not neighbors:
            return current

        d = view.distance_to_pacman(current)
        rng = self._get_rng(ghost_id)

        if d is not None and d <= self.flee_radius:
            # Flee: pick the neighbour with the greatest distance from Pac-Man
            best_dist = -1
            best: list[tuple[int, int]] = []
            for nb in neighbors:
                nb_d = view.distance_to_pacman(nb)
                dist = nb_d if nb_d is not None else 9999
                if dist > best_dist:
                    best_dist = dist
                    best = [nb]
                elif dist == best_dist:
                    best.append(nb)
            chosen = rng.choice(best)
        else:
            # Random walk, avoid reversal unless forced
            prev = self._last_pos.get(ghost_id)
            non_reverse = [nb for nb in neighbors if nb != prev] if prev else []
            choices = non_reverse if non_reverse else neighbors
            chosen = rng.choice(choices)

        self._last_pos[ghost_id] = current
        return chosen
