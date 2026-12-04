"""
gui/input_tracker.py – Pure Python keyboard state and tap tracker.

Zero pygame imports.

Maintains an ordered list of currently held directions and a one-shot tap_pending
slot so quick key taps between frames or ticks are never dropped.
"""

from __future__ import annotations
from engine.types import Direction


class InputTracker:
    """Tracks pressed and released direction keys.

    Behaviour:
    - press: appends direction to held list (no duplicates) and sets tap_pending.
    - release: removes direction from held list. Does NOT cancel tap_pending.
    - next_direction: returns tap_pending (and clears it) if set;
      otherwise returns the most recently pressed key still held (refreshes buffer);
      otherwise returns Direction.NONE.
    - clear: resets all held keys and pending taps.
    """

    def __init__(self) -> None:
        self._held: list[Direction] = []
        self._tap_pending: Direction = Direction.NONE

    def press(self, direction: Direction) -> None:
        """Record a key press event."""
        if direction == Direction.NONE:
            return
        if direction in self._held:
            self._held.remove(direction)
        self._held.append(direction)
        self._tap_pending = direction

    def release(self, direction: Direction) -> None:
        """Record a key release event."""
        if direction in self._held:
            self._held.remove(direction)

    def next_direction(self) -> Direction:
        """Return direction for the upcoming engine tick."""
        if self._tap_pending != Direction.NONE:
            d = self._tap_pending
            self._tap_pending = Direction.NONE
            return d
        if self._held:
            return self._held[-1]
        return Direction.NONE

    def clear(self) -> None:
        """Clear all held keys and pending taps."""
        self._held.clear()
        self._tap_pending = Direction.NONE
