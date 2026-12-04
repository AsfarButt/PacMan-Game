"""
tests/test_input_tracker.py – Unit tests for InputTracker.

Zero pygame imports; pure Python logic tests.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.types import Direction
from gui.input_tracker import InputTracker


def test_idle_returns_none():
    """When no keys are pressed or pending, next_direction() returns Direction.NONE."""
    tracker = InputTracker()
    assert tracker.next_direction() == Direction.NONE
    assert tracker.next_direction() == Direction.NONE


def test_quick_tap_between_ticks_delivered_exactly_once():
    """A press and release before next_direction() is called delivers the direction once, then NONE."""
    tracker = InputTracker()
    tracker.press(Direction.UP)
    tracker.release(Direction.UP)

    # First tick: delivered
    assert tracker.next_direction() == Direction.UP
    # Second tick: tap was consumed, key is no longer held -> NONE
    assert tracker.next_direction() == Direction.NONE


def test_held_key_delivered_every_tick():
    """A key that remains held is delivered continuously on every tick."""
    tracker = InputTracker()
    tracker.press(Direction.RIGHT)

    for _ in range(10):
        assert tracker.next_direction() == Direction.RIGHT

    tracker.release(Direction.RIGHT)
    assert tracker.next_direction() == Direction.NONE


def test_two_keys_held_latest_wins_release_falls_back():
    """When multiple keys are held, latest wins; releasing latest falls back to previous held key."""
    tracker = InputTracker()
    tracker.press(Direction.RIGHT)
    assert tracker.next_direction() == Direction.RIGHT

    # Press UP while RIGHT is still held
    tracker.press(Direction.UP)
    assert tracker.next_direction() == Direction.UP
    assert tracker.next_direction() == Direction.UP

    # Release UP; should fall back to RIGHT
    tracker.release(Direction.UP)
    assert tracker.next_direction() == Direction.RIGHT

    # Release RIGHT; now idle
    tracker.release(Direction.RIGHT)
    assert tracker.next_direction() == Direction.NONE


def test_clear_empties_everything():
    """clear() removes all held keys and pending taps."""
    tracker = InputTracker()
    tracker.press(Direction.LEFT)
    tracker.press(Direction.DOWN)
    tracker.clear()

    assert tracker.next_direction() == Direction.NONE


def test_release_not_in_held_is_noop():
    """Releasing a direction that is not in held must be a harmless no-op."""
    t = InputTracker()
    # Release when empty
    t.release(Direction.UP)
    assert t.next_direction() == Direction.NONE

    # Release a key that was never pressed while another is held
    t.press(Direction.RIGHT)
    t.release(Direction.LEFT)  # Left was never pressed
    assert t.next_direction() == Direction.RIGHT
