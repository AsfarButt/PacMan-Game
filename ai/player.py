"""
ai/player.py – PlayerAgent protocol and RandomPlayer implementation.

The PlayerAgent protocol lets the game be driven headlessly (no keyboard),
which is used by simulate.py, text_play.py, and determinism tests.

The GUI does NOT use PlayerAgent; it feeds keyboard input directly.
"""

from __future__ import annotations
import random
from typing import Protocol, runtime_checkable

from engine.game import GameView
from engine.types import Direction


@runtime_checkable
class PlayerAgent(Protocol):
    """Interface for a headless player controller."""

    def act(self, view: GameView) -> Direction:
        """Return the direction to pass to game.step() this tick."""
        ...


class RandomPlayer:
    """A player that presses a random direction every tick.

    Used as a lightweight fuzzer / headless test driver.  The same seed
    always produces the same sequence of moves.
    """

    def __init__(self, seed: int) -> None:
        self._rng = random.Random(seed)

    def act(self, view: GameView) -> Direction:
        """Return a uniformly random direction (excluding NONE)."""
        choices = [Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT]
        return self._rng.choice(choices)


class IdlePlayer:
    """A player that stands still (always returns Direction.NONE)."""

    def act(self, view: GameView) -> Direction:
        return Direction.NONE
