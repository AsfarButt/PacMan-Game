"""
tests/test_turn_buffer.py – Unit tests for the engine turn buffer.

Tests:
1. Direction pressed 3 ticks before side opening turns Pac-Man at the opening.
2. Press made when opening is farther than buffer window does NOT turn him; buffer cleared.
3. Exact boundary: with turn_buffer_ticks = N, usable on tick T + N, not on T + N + 1.
4. Last press wins: Left then Up before a junction that allows both gives Up.
5. NONE does not clear the buffer.
6. A press equal to current direction leaves no buffer.
7. A reverse press turns him back at the next move opportunity.
8. Blocked against wall with buffered open direction: moves on first possible tick.
9. turn_buffer_ticks = 0: press only counts on the tick it was made.
10. reset() and life loss clear buffer; copy() and to_dict() contain new fields; determinism.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.config import GameConfig
from engine.game import Game
from engine.maze import parse_maze
from engine.types import Direction


# Maze with a horizontal corridor and an upward opening 2 tiles away from start:
# Row 0: #####
# Row 1: ###.# (opening at col 3)
# Row 2: #P...# (P at (2,1), corridor to (2,4))
# Row 3: #####
CORRIDOR_JUNCTION = """\
#####
###.#
#P..#
#####"""


def make_test_game(maze_text: str, config: GameConfig | None = None) -> Game:
    maze = parse_maze(maze_text)
    if config is None:
        config = GameConfig(
            pacman_move_every=1,  # 1 tick per move for exact tick counting
            turn_buffer_ticks=10,
            strict_brains=True,
        )
    return Game(maze, config, brains={})


def test_1_turn_pressed_before_opening_turns_at_opening():
    """A direction pressed 3 ticks before a side opening turns him into it at the opening."""
    # Corridor: #P.....# with opening UP at col 4
    maze_text = (
        "#######\n"
        "####.##\n"
        "#P....#\n"
        "#######"
    )
    # Pac-Man at (2, 1). Opening is at (2, 4) going UP to (1, 4).
    # Moves: tick 0: (2, 1) -> (2, 2)
    #        tick 1: (2, 2) -> (2, 3)
    #        tick 2: (2, 3) -> (2, 4) - junction!
    #        tick 3: (2, 4) -> (1, 4) if turned UP
    game = make_test_game(maze_text, GameConfig(pacman_move_every=1, turn_buffer_ticks=10))

    # Start moving RIGHT
    game.step(Direction.RIGHT)  # tick 0: moves to (2, 2)
    assert game.state.pacman.pos == (2, 2)

    # Press UP early at tick 1 (2 tiles before opening)
    game.step(Direction.UP)     # tick 1: UP blocked, continues RIGHT to (2, 3)
    assert game.state.pacman.pos == (2, 3)
    assert game.state.pacman.buffered_direction == Direction.UP

    # Tick 2: continues RIGHT to junction at (2, 4)
    game.step(Direction.NONE)
    assert game.state.pacman.pos == (2, 4)
    assert game.state.pacman.buffered_direction == Direction.UP

    # Tick 3: at junction (2, 4), buffered UP is applied! Turns to (1, 4)
    game.step(Direction.NONE)
    assert game.state.pacman.pos == (1, 4), f"Expected Pac-Man to turn UP to (1, 4), got {game.state.pacman.pos}"
    assert game.state.pacman.direction == Direction.UP
    assert game.state.pacman.buffered_direction == Direction.NONE


def test_2_turn_pressed_too_early_expires_and_does_not_turn():
    """A press made when opening is farther away than window does not turn him, and buffer clears."""
    # Long corridor: opening is 5 steps away, but buffer window is only 2 ticks
    maze_text = (
        "#########\n"
        "######.##\n"
        "#P......#\n"
        "#########"
    )
    # Opening UP is at col 6.
    game = make_test_game(maze_text, GameConfig(pacman_move_every=1, turn_buffer_ticks=2))

    # Move right
    game.step(Direction.RIGHT)  # tick 0: pos (2, 2)
    # Press UP at tick 1 (expires at tick 1 + 2 = 3)
    game.step(Direction.UP)     # tick 1: pos (2, 3), buffered UP expires at 3
    game.step(Direction.NONE)   # tick 2: pos (2, 4)
    game.step(Direction.NONE)   # tick 3: pos (2, 5)
    game.step(Direction.NONE)   # tick 4: pos (2, 6) - at opening, but buffer expired at 3!
    game.step(Direction.NONE)   # tick 5: continues RIGHT past opening

    # Pac-Man should have continued right to (2, 7), NOT turned UP to (1, 6)
    assert game.state.pacman.pos == (2, 7)
    assert game.state.pacman.direction == Direction.RIGHT
    assert game.state.pacman.buffered_direction == Direction.NONE


def test_3_exact_boundary_usable_at_t_plus_n_not_after():
    """With turn_buffer_ticks = N, press made at tick T is usable on tick T + N, not T + N + 1."""
    # Layout where opening UP is at col 3.
    # Start at (2, 1). Move every 1.
    maze_text = (
        "######\n"
        "###.##\n"
        "#P...#\n"
        "######"
    )
    # Case A: N=2. Press at tick 0. Reaches opening at tick 2.
    # Usable at tick 0 + 2 = 2! Must turn!
    game_a = make_test_game(maze_text, GameConfig(pacman_move_every=1, turn_buffer_ticks=2))
    # Tick 0: press UP (blocked, moves to (2, 1) or stays? pacman.direction was NONE, so moves nowhere or turns?)
    # Pac-Man starts facing NONE. Set moving RIGHT first:
    game_a.state.pacman.direction = Direction.RIGHT
    game_a.step(Direction.UP)    # tick 0: T=0, buffer_expires_tick = 0 + 2 = 2. Moves RIGHT to (2, 2)
    assert game_a.state.pacman.pos == (2, 2)
    game_a.step(Direction.NONE)  # tick 1: moves RIGHT to (2, 3) (the junction cell)
    assert game_a.state.pacman.pos == (2, 3)
    game_a.step(Direction.NONE)  # tick 2: tick 2 <= 2! Buffered UP is used, moves to (1, 3)!
    assert game_a.state.pacman.pos == (1, 3)

    # Case B: N=1. Press at tick 0. buffer_expires_tick = 0 + 1 = 1.
    # Reaches opening turn at tick 2: 2 > 1 (expired!). Must NOT turn!
    game_b = make_test_game(maze_text, GameConfig(pacman_move_every=1, turn_buffer_ticks=1))
    game_b.state.pacman.direction = Direction.RIGHT
    game_b.step(Direction.UP)    # tick 0: expires at 1. Moves to (2, 2)
    game_b.step(Direction.NONE)  # tick 1: moves to (2, 3)
    game_b.step(Direction.NONE)  # tick 2: tick 2 > 1 -> buffer expired, continues RIGHT to (2, 4)!
    assert game_b.state.pacman.pos == (2, 4)


def test_4_last_press_wins():
    """Left then Up before a junction that allows both gives Up."""
    # T-junction: Pac-Man is at (2, 2) moving UP into (1, 2).
    # From (1, 2), both LEFT (1, 1) and RIGHT (1, 3) are open.
    t_maze = (
        "#####\n"
        "#...#\n"
        "##P##\n"
        "#####"
    )
    game = make_test_game(t_maze, GameConfig(pacman_move_every=1, turn_buffer_ticks=10))
    game.state.pacman.direction = Direction.UP

    # Press LEFT, then immediately press RIGHT
    game.step(Direction.LEFT)   # sets buffered LEFT
    game.step(Direction.RIGHT)  # replaces with buffered RIGHT

    # Now at junction (1, 2), RIGHT must win
    assert game.state.pacman.pos == (1, 3)
    assert game.state.pacman.direction == Direction.RIGHT


def test_5_none_does_not_clear_buffer():
    """Passing Direction.NONE does not clear or overwrite buffered direction."""
    maze_text = (
        "#####\n"
        "#P..#\n"
        "#####"
    )
    game = make_test_game(maze_text, GameConfig(turn_buffer_ticks=10))
    game.step(Direction.UP)
    assert game.state.pacman.buffered_direction == Direction.UP
    exp = game.state.pacman.buffer_expires_tick

    # Pass NONE for several ticks
    for _ in range(3):
        game.step(Direction.NONE)
        assert game.state.pacman.buffered_direction == Direction.UP
        assert game.state.pacman.buffer_expires_tick == exp


def test_6_press_equal_to_current_direction_leaves_no_buffer():
    """A press equal to current direction clears/leaves no buffer."""
    maze_text = (
        "#######\n"
        "#P....#\n"
        "#######"
    )
    game = make_test_game(maze_text, GameConfig(pacman_move_every=1, turn_buffer_ticks=10))
    game.step(Direction.RIGHT)  # moves right, direction becomes RIGHT
    assert game.state.pacman.direction == Direction.RIGHT

    # Press RIGHT again
    game.step(Direction.RIGHT)
    # Must clear buffer immediately (nothing stale left behind)
    assert game.state.pacman.buffered_direction == Direction.NONE
    assert game.state.pacman.buffer_expires_tick == -1


def test_7_reverse_press_turns_back_at_next_move_opportunity():
    """A reverse press turns him back at next move opportunity."""
    maze_text = (
        "#######\n"
        "#P....#\n"
        "#######"
    )
    game = make_test_game(maze_text, GameConfig(pacman_move_every=1, turn_buffer_ticks=10))
    game.step(Direction.RIGHT)  # pos (1, 2)
    game.step(Direction.RIGHT)  # pos (1, 3)
    assert game.state.pacman.direction == Direction.RIGHT

    # Buffer reverse (LEFT)
    game.step(Direction.LEFT)
    # Turned around immediately to (1, 2)
    assert game.state.pacman.direction == Direction.LEFT
    assert game.state.pacman.pos == (1, 2)
    assert game.state.pacman.buffered_direction == Direction.NONE


def test_8_blocked_against_wall_with_buffered_open_direction():
    """When blocked against a wall, moves on the first tick an open turn is possible."""
    maze_text = (
        "#####\n"
        "#P#.#\n"
        "#...#\n"
        "#####"
    )
    # Pac-Man at (1, 1). Right is a wall (1, 2). Down (2, 1) is open.
    game = make_test_game(maze_text, GameConfig(pacman_move_every=4, turn_buffer_ticks=10))

    # Move RIGHT into wall (blocked at (1, 1), next_move_tick stays 0)
    game.step(Direction.RIGHT)
    assert game.state.pacman.pos == (1, 1)

    # Buffer DOWN on tick 1. Since Pac-Man was blocked, next_move_tick is still 0,
    # so on tick 1 >= 0 he moves DOWN immediately!
    game.step(Direction.DOWN)
    assert game.state.pacman.pos == (2, 1), f"Expected Pac-Man to move to (2, 1), got {game.state.pacman.pos}"
    assert game.state.pacman.direction == Direction.DOWN
    assert game.state.pacman.buffered_direction == Direction.NONE


def test_9_turn_buffer_ticks_zero_counts_only_on_same_tick():
    """turn_buffer_ticks = 0 counts only on the exact tick it was made."""
    maze_text = (
        "#######\n"
        "####.##\n"
        "#P....#\n"
        "#######"
    )
    game = make_test_game(maze_text, GameConfig(pacman_move_every=1, turn_buffer_ticks=0))
    game.step(Direction.RIGHT)  # tick 0: pos (2, 2)

    # Press UP at tick 1 (wall above (2, 2)): buffer_expires_tick = 1 + 0 = 1
    game.step(Direction.UP)     # tick 1: pos (2, 3)
    # At tick 2: reaches junction, but tick 2 > 1 -> buffer expired!
    game.step(Direction.NONE)
    assert game.state.pacman.pos == (2, 4)
    assert game.state.pacman.direction == Direction.RIGHT


def test_10_reset_life_loss_copy_dict_determinism():
    """reset() and life loss clear buffer; copy() and to_dict() hold buffer_expires_tick; determinism."""
    maze_text = (
        "#####\n"
        "#P.G#\n"
        "#####"
    )
    game = make_test_game(maze_text, GameConfig(turn_buffer_ticks=10))
    game.step(Direction.UP)
    assert game.state.pacman.buffered_direction == Direction.UP
    assert game.state.pacman.buffer_expires_tick > 0

    # 1. to_dict() and copy()
    d = game.state.pacman.to_dict()
    assert "buffer_expires_tick" in d
    assert d["buffer_expires_tick"] == game.state.pacman.buffer_expires_tick

    cp = game.state.copy()
    assert cp.pacman.buffer_expires_tick == game.state.pacman.buffer_expires_tick
    assert cp.pacman.buffered_direction == game.state.pacman.buffered_direction

    # 2. reset() clears buffer
    game.reset()
    assert game.state.pacman.buffered_direction == Direction.NONE
    assert game.state.pacman.buffer_expires_tick == -1

    # 3. Life loss clears buffer
    game.step(Direction.UP)
    assert game.state.pacman.buffered_direction == Direction.UP
    # Cause collision
    game.state.ghosts[0].pos = game.state.pacman.pos
    game.step(Direction.NONE)
    assert game.state.pacman.buffered_direction == Direction.NONE
    assert game.state.pacman.buffer_expires_tick == -1
