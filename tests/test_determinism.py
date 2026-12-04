"""
tests/test_determinism.py – Tests for reproducibility and state cloning.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.types import Direction, Status
from ai.registry import build_brains
from ai.player import RandomPlayer

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"
MAZE = load_maze(MAZE_PATH)


def run_game(seed: int, ticks: int = 1000) -> list[dict]:
    """Run a game and return a snapshot dict for every tick."""
    config = GameConfig(seed=seed)
    brains = build_brains(config, seed=seed)
    game = Game(MAZE, config, brains, seed=seed)
    player = RandomPlayer(seed=seed)
    snapshots = []
    for _ in range(ticks):
        if game.state.status != Status.RUNNING:
            break
        d = game.view()
        direction = player.act(d)
        game.step(direction)
        snapshots.append(game.state.to_dict())
    return snapshots


def test_same_seed_same_outcome():
    """Two runs with the same seed must produce identical state at every tick."""
    s1 = run_game(seed=42)
    s2 = run_game(seed=42)
    assert s1 == s2, "Same seed produced different outputs"


def test_different_seeds_different_ghost_paths():
    """Different seeds should produce different ghost positions at some point.

    With slower ghost speed (0.7x), paths diverge after tick 216 once ghosts reach corridor forks.
    """
    s1 = run_game(seed=42, ticks=300)
    s2 = run_game(seed=99, ticks=300)
    # At least one tick should differ.
    diffs = sum(1 for a, b in zip(s1, s2) if a["ghosts"] != b["ghosts"])
    assert diffs > 0, "Different seeds produced identical ghost paths"


def test_state_copy_is_independent():
    """Mutating a copy of GameState must not affect the original."""
    config = GameConfig(seed=42)
    brains = build_brains(config, seed=42)
    game = Game(MAZE, config, brains)
    game.step(Direction.RIGHT)

    original = game.state
    copy = original.copy()

    # Mutate the copy.
    copy.score = 99999
    copy.lives = 0
    copy.pellets.discard(next(iter(copy.pellets)))  # remove one pellet
    copy.pacman.pos = (0, 0)

    # Original must be unchanged.
    assert original.score != 99999
    assert original.lives != 0
    assert original.pacman.pos != (0, 0)
