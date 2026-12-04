"""
ai/stubs.py – Throwaway stub ghost brains for Step 1.

These brains have no intelligence; they exist so we can run and test the
engine before any real AI is implemented.  They will be replaced by BFS,
DFS, UCS, and A* brains in later steps.

Design note: each brain is a plain class with no inheritance – just the
GhostBrain protocol implemented via duck typing.
"""

from __future__ import annotations
import random
from engine.game import GameView


class StandStillBrain:
    """The simplest possible brain: the ghost never moves."""

    name: str = "stand_still"

    def next_tile(self, view: GameView, ghost_id: int) -> tuple[int, int]:
        """Return the ghost's current position (stand still)."""
        return view.ghost_positions[ghost_id]


class RandomWalkBrain:
    """A brain that picks a random valid neighbour each tick.

    Rules:
      - Prefers not to reverse direction (go back the way it came)
        unless reversal is the only available move.
      - Uses a seeded Random instance so the game is fully deterministic.

    seed parameter is combined with ghost_id so each ghost gets a unique
    but reproducible random sequence.
    """

    name: str = "random_walk"

    def __init__(self, seed: int) -> None:
        # We store the base seed; the actual Random is created lazily per ghost
        # so that the seed+ghost_id combination is unique.
        self._base_seed = seed
        # One Random per ghost id (created on first use).
        self._rngs: dict[int, random.Random] = {}

    def _rng(self, ghost_id: int) -> random.Random:
        """Get (or create) the seeded Random for this ghost."""
        if ghost_id not in self._rngs:
            self._rngs[ghost_id] = random.Random(self._base_seed + ghost_id)
        return self._rngs[ghost_id]

    def next_tile(self, view: GameView, ghost_id: int) -> tuple[int, int]:
        """Return a random walkable neighbour, avoiding reversal if possible."""
        current = view.ghost_positions[ghost_id]
        neighbours = view.maze.neighbors(current, released=True)

        if not neighbours:
            # Completely surrounded – stay put (should never happen in this maze).
            return current

        # Find the ghost's previous position to avoid immediate reversal.
        # We approximate "previous" as the tile in the opposite direction.
        # Because GameView does not expose prev_pos directly, we do not need it:
        # the random walk simply prefers not to return to the tile it came from.
        # We achieve this by filtering out the tile that would be a reversal.
        # Since we have no prev_pos in the view, we filter tiles that equal
        # the tile "behind" the ghost.  We track last positions ourselves.
        if not hasattr(self, "_last_pos"):
            self._last_pos: dict[int, tuple[int, int]] = {}

        last = self._last_pos.get(ghost_id)
        # Non-reversal options: neighbours that are not the last position.
        preferred = [n for n in neighbours if n != last] if last else neighbours

        chosen = self._rng(ghost_id).choice(preferred if preferred else neighbours)
        self._last_pos[ghost_id] = current
        return chosen
