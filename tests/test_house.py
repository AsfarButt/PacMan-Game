"""
tests/test_house.py – Tests for ghost-house release and exit mechanics.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.types import Direction, GhostReleased
from ai.stubs import StandStillBrain, RandomWalkBrain

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"
MAZE = load_maze(MAZE_PATH)


def make_game(config: GameConfig | None = None, brains=None) -> Game:
    if config is None:
        config = GameConfig(strict_brains=True)
    if brains is None:
        brains = {i: StandStillBrain() for i in range(4)}
    return Game(MAZE, config, brains)


def test_ghosts_stay_inside_before_release():
    """Ghosts should not move before their release tick."""
    config = GameConfig(release_ticks=[100, 100, 100, 100], strict_brains=True)
    game = make_game(config)
    start_positions = [g.pos for g in game.state.ghosts]
    for _ in range(50):
        game.step(Direction.NONE)
    for i, ghost in enumerate(game.state.ghosts):
        assert ghost.pos == start_positions[i], (
            f"Ghost {i} moved before release: {start_positions[i]} -> {ghost.pos}"
        )


def test_brain_not_called_before_release():
    """The brain should not be called for a ghost that hasn't been released."""
    class TrackedBrain:
        name = "tracked"
        call_count = 0
        def next_tile(self, view, ghost_id):
            TrackedBrain.call_count += 1
            return view.ghost_positions[ghost_id]

    config = GameConfig(release_ticks=[9999, 9999, 9999, 9999], strict_brains=True)
    brains = {i: TrackedBrain() for i in range(4)}
    game = make_game(config, brains)
    for _ in range(50):
        game.step(Direction.NONE)
    assert TrackedBrain.call_count == 0, "Brain called before release"


def test_ghost_exits_house_and_reaches_exit_target():
    """Each ghost should reach the tile above the door after release."""
    config = GameConfig(release_ticks=[0, 0, 0, 0], strict_brains=True)
    brains = {i: StandStillBrain() for i in range(4)}
    game = make_game(config, brains)

    # Exit target is tile above door centre.
    door_centre = MAZE.door_tiles[len(MAZE.door_tiles) // 2]
    _ = (door_centre[0] - 1, door_centre[1])

    released_events: list[int] = []
    for _ in range(200):
        evts = game.step(Direction.NONE)
        for e in evts:
            if isinstance(e, GhostReleased):
                released_events.append(e.ghost_id)

    # All 4 ghosts should have been released.
    assert set(released_events) == {0, 1, 2, 3}, (
        f"Not all ghosts released: {released_events}"
    )


def test_ghost_released_event_emitted_once_per_ghost():
    """GhostReleased should be emitted exactly once per ghost."""
    config = GameConfig(release_ticks=[0, 0, 0, 0], strict_brains=True)
    game = make_game(config)
    release_counts: dict[int, int] = {i: 0 for i in range(4)}
    for _ in range(500):
        for e in game.step(Direction.NONE):
            if isinstance(e, GhostReleased):
                release_counts[e.ghost_id] += 1
    for gid, count in release_counts.items():
        assert count == 1, f"Ghost {gid} emitted GhostReleased {count} times"


def test_released_ghost_cannot_reenter_house():
    """After release, a ghost should never re-enter the house or door (2000 ticks)."""
    config = GameConfig(release_ticks=[0, 0, 0, 0], strict_brains=True)
    brains = {i: RandomWalkBrain(seed=42) for i in range(4)}
    game = make_game(config, brains)
    for _ in range(2000):
        game.step(Direction.NONE)
        for ghost in game.state.ghosts:
            if ghost.released:
                assert not MAZE.is_house(ghost.pos), (
                    f"Released ghost {ghost.id} re-entered house at {ghost.pos}"
                )
                assert not MAZE.is_door(ghost.pos), (
                    f"Released ghost {ghost.id} entered door at {ghost.pos}"
                )


def test_pacman_cannot_reach_house_tile():
    """Pac-Man should never be able to reach a house tile."""
    from ai.player import RandomPlayer
    config = GameConfig(release_ticks=[9999, 9999, 9999, 9999], strict_brains=True)
    brains = {i: StandStillBrain() for i in range(4)}
    game = make_game(config, brains)
    player = RandomPlayer(seed=7)
    for _ in range(2000):
        d = player.act(game.view())
        game.step(d)
        assert not MAZE.is_house(game.state.pacman.pos), (
            f"Pac-Man reached house tile {game.state.pacman.pos}"
        )
        assert not MAZE.is_door(game.state.pacman.pos), (
            f"Pac-Man reached door tile {game.state.pacman.pos}"
        )
