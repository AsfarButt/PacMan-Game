"""
gui/animation.py – Pure animation math. No pygame import.

This module is intentionally pure Python so it can be unit-tested without a
display and so the engine never needs to touch it.

The key idea:
  - The engine advances in discrete ticks.
  - Between two calls to game.step() the render loop fires many times at ~60 FPS.
  - alpha = how far we are through the current tick interval, in [0, 1).
  - We use move_from / last_move_tick stored in state to interpolate positions.

Formula for move_progress
--------------------------
Let T = last_move_tick (the tick number when the entity actually moved).
Let S = state.tick (the tick counter, incremented at the END of each step).
Let alpha = accumulator / tick_interval  (the sub-tick fraction, in [0, 1)).
Let N = move_every (how many ticks between each physical move).

After step T completes:
  - The entity moved on tick T.
  - state.tick is now T+1 (tick was incremented after the move).
  - On the first render after that step: alpha ≈ 0, elapsed_ticks ≈ 0 → progress = 0.
  - As alpha → 1 (just before step T+1): elapsed_ticks → 1 → for N=1, progress → 1.

After step T+1 completes (and no move happened this tick, N=2):
  - state.tick is now T+2.
  - elapsed_ticks = (T+2 - T - 1) + alpha = 1 + alpha.
  - progress = (1 + alpha) / 2 → reaches 1 when alpha=1 (end of T+1 tick). ✓

This gives smooth sliding that completes exactly one tick_interval after the move.
"""

from __future__ import annotations


def move_progress(
    last_move_tick: int,
    state_tick: int,
    alpha: float,
    move_every: int,
) -> float:
    """Return the animation progress for an entity.

    0.0 = still at the old tile (move_from).
    1.0 = fully arrived at the new tile (pos).

    Parameters
    ----------
    last_move_tick : int
        The state.tick value recorded when the entity last physically moved.
        -1 if the entity has never moved.
    state_tick : int
        The current state.tick (incremented at end of each step()).
    alpha : float
        Sub-tick fraction in [0, 1) – how far we are inside the current interval.
    move_every : int
        Config value: entity moves once per this many ticks.
    """
    if last_move_tick < 0:
        return 1.0  # never moved; always show at current tile

    # How many full ticks have elapsed since the move, plus the sub-tick fraction.
    # (state_tick - last_move_tick - 1) counts full ticks completed AFTER the move.
    # alpha adds the sub-tick progress within the current interval.
    elapsed_ticks = (state_tick - last_move_tick - 1) + alpha

    # Clamp to [0, 1].  Dividing by move_every scales the full slide to N ticks.
    return max(0.0, min(1.0, elapsed_ticks / move_every))


def lerp_tile(
    a: tuple[int, int],
    b: tuple[int, int],
    p: float,
) -> tuple[float, float]:
    """Interpolate between tile a (row_a, col_a) and tile b (row_b, col_b).

    Returns a (row, col) float position.

    If a and b are not 4-neighbours (Manhattan distance != 1) the entity
    snaps to b immediately (progress=0 also goes to b), so a reset never
    causes a cross-map slide.
    """
    r_a, c_a = a
    r_b, c_b = b

    # Only interpolate between adjacent tiles.
    manhattan = abs(r_b - r_a) + abs(c_b - c_a)
    if manhattan != 1:
        # Snap to b (no slide for teleports or resets).
        return float(r_b), float(c_b)

    return (r_a + (r_b - r_a) * p, c_a + (c_b - c_a) * p)
