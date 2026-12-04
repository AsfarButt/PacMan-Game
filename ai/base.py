"""
ai/base.py – GhostBrain protocol and GameView re-export.

This is the interface contract that every ghost brain must satisfy.
Adding a new AI: write a class with next_tile(view, ghost_id) -> (row, col)
and register it in ai/registry.py.  No other file needs to change.

GameView is defined in engine/game.py and re-exported here so brain code
can import it from a single place.
"""

from __future__ import annotations
from typing import Protocol, runtime_checkable

# Re-export GameView so brains can import it from ai.base.
from engine.game import GameView  # noqa: F401
from engine.types import Direction


@runtime_checkable
class GhostBrain(Protocol):
    """Interface every ghost brain must implement.

    name  – human-readable label shown in the debug overlay.
    next_tile – return the tile this ghost will step onto this tick.
        Must be the ghost's current tile (stay) or one of its 4-neighbours
        that is ghost-walkable (the engine validates this and falls back to
        staying if the return value is illegal).
    """

    name: str

    def next_tile(self, view: "GameView", ghost_id: int) -> tuple[int, int]:
        """Return the (row, col) tile to move onto."""
        ...


@runtime_checkable
class PlayerAgent(Protocol):
    """Interface for a headless player (used in simulations and tests)."""

    def act(self, view: GameView) -> Direction:
        """Return the Direction to pass to game.step()."""
        ...
