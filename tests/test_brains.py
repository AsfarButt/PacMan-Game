"""
tests/test_brains.py – Tests for the GhostBrain protocol, stubs, and registry.
"""

import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.types import Direction
from ai.stubs import StandStillBrain, RandomWalkBrain
from ai.registry import build_brains

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"
MAZE = load_maze(MAZE_PATH)


def make_game(config: GameConfig | None = None, brains=None) -> Game:
    if config is None:
        config = GameConfig(release_ticks=[0, 0, 0, 0], strict_brains=True)
    if brains is None:
        brains = {i: StandStillBrain() for i in range(4)}
    return Game(MAZE, config, brains)


def test_swapping_brain_config():
    """Changing one ghost_brains entry swaps only that ghost's brain."""
    config = GameConfig(
        ghost_brains={"blinky": "stand_still", "pinky": "random_walk",
                      "inky": "random_walk", "clyde": "random_walk"},
        release_ticks=[0, 0, 0, 0],
    )
    brains = build_brains(config, seed=42)
    assert isinstance(brains[0], StandStillBrain)
    assert isinstance(brains[1], RandomWalkBrain)
    assert isinstance(brains[2], RandomWalkBrain)
    assert isinstance(brains[3], RandomWalkBrain)


def test_illegal_brain_move_ghost_stays_counter_increments():
    """An illegal brain move: ghost stays put, counter increments, no crash."""
    class BadBrain:
        name = "bad"
        def next_tile(self, view, ghost_id):
            return (0, 0)   # always a wall – definitely illegal

    config = GameConfig(release_ticks=[0, 0, 0, 0], strict_brains=False)
    brains = {i: BadBrain() for i in range(4)}
    game = Game(MAZE, config, brains)

    # Run enough ticks for ghosts to exit house.
    for _ in range(100):
        game.step(Direction.NONE)

    assert game.illegal_brain_moves > 0


def test_illegal_brain_move_raises_in_strict_mode():
    """In strict mode, an illegal brain move raises RuntimeError."""
    class BadBrain:
        name = "bad"
        def next_tile(self, view, ghost_id):
            return (0, 0)   # wall – illegal

    config = GameConfig(release_ticks=[0, 0, 0, 0], strict_brains=True)
    brains = {i: BadBrain() for i in range(4)}
    game = Game(MAZE, config, brains)

    with pytest.raises(RuntimeError):
        for _ in range(200):
            game.step(Direction.NONE)


def test_gameview_is_readonly():
    """Attempting to set an attribute on GameView should raise AttributeError."""
    game = make_game()
    view = game.view()
    with pytest.raises(AttributeError):
        view.tick = 999  # type: ignore


def test_random_walk_brain_never_returns_illegal_tile():
    """RandomWalkBrain must always return a valid (current or neighbour) tile."""
    config = GameConfig(release_ticks=[0, 0, 0, 0], strict_brains=True)
    brains = {i: RandomWalkBrain(seed=42) for i in range(4)}
    game = Game(MAZE, config, brains)

    # Run 5000 ticks; strict_brains=True will raise on any illegal move.
    from engine.types import Status
    for _ in range(5000):
        if game.state.status != Status.RUNNING:
            game.reset()
        game.step(Direction.NONE)

    assert game.illegal_brain_moves == 0
